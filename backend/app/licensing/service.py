"""Pemeriksaan lisensi yang terpasang di komputer ini."""

from __future__ import annotations

import hmac
import hashlib
import json
import os
import threading
import time
import base64
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

from app.licensing.codec import (
    LicenseError,
    parse_license_text,
    verify_activation_receipt,
    verify_license_document,
)
from app.licensing.hardware import HardwareIdError, hardware_id

_BACKEND_DIR = Path(__file__).resolve().parents[2]
PUBLIC_KEY_PATH = Path(__file__).with_name("vendor_public.pem")


def _license_data_dir() -> Path:
    override = os.environ.get("UP_DATA_DIR", "").strip()
    if override:
        return Path(override)
    return _BACKEND_DIR / "data"


_DATA_DIR = _license_data_dir()
LICENSE_PATH = _DATA_DIR / "license.lic"
STATE_PATH = _DATA_DIR / ".license_state.json"
BIND_PATH = _DATA_DIR / ".license_bind.json"

PUBLIC_HEADER = "-----BEGIN UANG PENGIRIMAN PUBLIC KEY-----"
PUBLIC_FOOTER = "-----END UANG PENGIRIMAN PUBLIC KEY-----"

# Menjaga berkas jam lokal agar tidak diubah manual. Bukan rahasia terhadap orang yang memegang kode sumber.
_STATE_PEPPER = hashlib.sha256(b"uang-pengiriman-license-state-v1").digest()
CLOCK_GRACE_SECONDS = 6 * 60 * 60
STATE_WRITE_INTERVAL = 300

_lock = threading.Lock()
_verified_cache: tuple[bytes, dict[str, Any]] | None = None


def load_public_key() -> bytes:
    try:
        text = PUBLIC_KEY_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        raise LicenseError("Kunci publik vendor belum dipasang.") from exc
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 3 or lines[0] != PUBLIC_HEADER or lines[2] != PUBLIC_FOOTER:
        raise LicenseError("Kunci publik vendor tidak valid.")
    try:
        raw = base64.b64decode(lines[1], validate=True)
    except ValueError as exc:
        raise LicenseError("Kunci publik vendor tidak valid.") from exc
    if len(raw) != 32:
        raise LicenseError("Kunci publik vendor tidak valid.")
    return raw


def current_status() -> dict[str, Any]:
    try:
        hw = hardware_id()
    except HardwareIdError as exc:
        return _status(False, "", str(exc))
    if not LICENSE_PATH.is_file():
        return _status(
            False,
            hw,
            "Lisensi belum dipasang. Salin Hardware ID, kirim ke penerbit lisensi, lalu unggah file lisensi yang diterima.",
        )
    try:
        text = LICENSE_PATH.read_text(encoding="utf-8")
        payload = _verify_cached(text, hw, date.today())
        _lock_to_machine(payload, hw, text, create=False)
        _enforce_clock(str(payload["license_id"]), hw)
    except LicenseError as exc:
        return _status(False, hw, str(exc))
    except OSError:
        return _status(False, hw, "Berkas lisensi tidak bisa dibaca.")
    return _status_from_payload(payload, hw, "Lisensi aktif.")


def activate_license(text: str) -> dict[str, Any]:
    global _verified_cache
    hw = hardware_id()
    payload = _verify_text(text, hw, date.today())
    _lock_to_machine(payload, hw, text, create=True)
    LICENSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    stored = text.strip() + "\n"
    _atomic_write(LICENSE_PATH, stored)
    _verified_cache = None
    _write_state(str(payload["license_id"]), hw, int(time.time()))
    return _status_from_payload(payload, hw, "Lisensi aktif.")


def _verify_cached(text: str, hw: str, today: date) -> dict[str, Any]:
    global _verified_cache
    public_key = load_public_key()
    token = hashlib.sha256(
        text.encode("utf-8") + b"\0" + hw.encode("utf-8") + b"\0" + public_key + today.isoformat().encode()
    ).digest()
    cached = _verified_cache
    if cached is not None and cached[0] == token:
        return cached[1]
    payload = _verify_text(text, hw, today)
    _verified_cache = (token, payload)
    return payload


def _verify_text(text: str, hw: str, today: date) -> dict[str, Any]:
    raw, signature = parse_license_text(text)
    return verify_license_document(
        raw,
        signature,
        public_key=load_public_key(),
        hardware_id=hw,
        today=today,
    )


def _lock_to_machine(payload: dict[str, Any], hw: str, text: str, *, create: bool) -> None:
    """Kunci lisensi tanpa Hardware ID ke komputer pertama yang memasangnya."""
    licensed = payload.get("hardware_id")
    if isinstance(licensed, str) and licensed:
        return
    if licensed is not None:
        raise LicenseError("Isi lisensi rusak.")

    url = payload.get("activation_url") or ""
    if url and not isinstance(url, str):
        raise LicenseError("Isi lisensi rusak.")
    license_id = str(payload["license_id"])
    state = _bind_state(_read_bind(), license_id, hw)
    if state == "ok":
        bind = _read_bind() or {}
        if url:
            try:
                verify_activation_receipt(
                    str(bind.get("receipt") or ""),
                    load_public_key(),
                    license_id=license_id,
                    hardware_id=hw,
                )
                return
            except LicenseError:
                state = "bad"
        else:
            return
    if state == "other":
        raise LicenseError("Lisensi ini sudah terikat ke komputer lain.")
    if not create:
        if state == "bad":
            raise LicenseError("Berkas ikatan lisensi rusak atau diubah.")
        raise LicenseError("Lisensi belum terkunci ke komputer ini. Pasang ulang file lisensi.")
    if url:
        receipt = _claim_remote(url, text, hw)
        verify_activation_receipt(receipt, load_public_key(), license_id=license_id, hardware_id=hw)
    else:
        if state == "bad":
            raise LicenseError("Berkas ikatan lisensi rusak atau diubah.")
        receipt = ""
    _write_bind(license_id, hw, receipt)


def _bind_state(bind: dict[str, Any] | None, license_id: str, hw: str) -> str:
    if not bind:
        return "missing"
    if str(bind.get("license_id") or "") != license_id:
        return "other-license"
    if str(bind.get("hardware_id") or "") != hw:
        return "other"
    if not _bind_mac_ok(bind):
        return "bad"
    return "ok"


def _claim_remote(url: str, license_text: str, hw: str) -> str:
    endpoint = url.rstrip("/") + "/activate"
    body = json.dumps({"license_text": license_text, "hardware_id": hw}).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise LicenseError(_http_error_detail(exc)) from exc
    except urllib.error.URLError as exc:
        raise LicenseError("Server aktivasi tidak dapat dihubungi. Lisensi belum bisa dikunci.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LicenseError("Jawaban server aktivasi tidak valid.") from exc
    receipt = data.get("receipt") if isinstance(data, dict) else None
    if not isinstance(receipt, str) or not receipt.strip():
        raise LicenseError("Jawaban server aktivasi tidak valid.")
    return receipt


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        payload = json.loads(exc.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return "Server aktivasi menolak lisensi ini."
    detail = payload.get("detail") if isinstance(payload, dict) else None
    if isinstance(detail, str) and detail.strip():
        return detail.strip()
    return "Server aktivasi menolak lisensi ini."


def _read_bind() -> dict[str, Any] | None:
    if not BIND_PATH.is_file():
        return None
    try:
        data = json.loads(BIND_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LicenseError("Berkas ikatan lisensi rusak atau diubah.") from exc
    if not isinstance(data, dict):
        raise LicenseError("Berkas ikatan lisensi rusak atau diubah.")
    return data


def _write_bind(license_id: str, hw: str, receipt: str) -> None:
    body = {
        "license_id": license_id,
        "hardware_id": hw,
        "receipt": receipt,
        "mac": _bind_mac(license_id, hw, receipt),
    }
    BIND_PATH.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(BIND_PATH, json.dumps(body, separators=(",", ":")))


def _bind_mac(license_id: str, hw: str, receipt: str) -> str:
    message = f"bind|{license_id}|{hw}|{receipt}".encode("utf-8")
    return hmac.new(_STATE_PEPPER, message, hashlib.sha256).hexdigest()


def _bind_mac_ok(bind: dict[str, Any]) -> bool:
    expected = _bind_mac(
        str(bind.get("license_id") or ""),
        str(bind.get("hardware_id") or ""),
        str(bind.get("receipt") or ""),
    )
    actual = str(bind.get("mac") or "")
    return hmac.compare_digest(expected, actual)


def _enforce_clock(license_id: str, hw: str) -> None:
    now = int(time.time())
    with _lock:
        state = _read_state()
        if state and state.get("license_id") == license_id:
            if not _mac_ok(state, hw):
                raise LicenseError("Berkas status lisensi rusak atau diubah.")
            try:
                last = int(state["last_seen"])
            except (TypeError, ValueError) as exc:
                raise LicenseError("Berkas status lisensi rusak atau diubah.") from exc
            if now + CLOCK_GRACE_SECONDS < last:
                raise LicenseError(
                    "Jam komputer diubah mundur. Kembalikan jam sistem, lalu buka aplikasi lagi."
                )
            if last <= now <= last + STATE_WRITE_INTERVAL:
                return
            seen = max(now, last)
        else:
            seen = now
        _write_state(license_id, hw, seen)


def _read_state() -> dict[str, Any] | None:
    if not STATE_PATH.is_file():
        return None
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LicenseError(
            "Berkas status lisensi rusak. Hapus file .license_state.json di folder data aplikasi, lalu buka lagi."
        ) from exc
    if not isinstance(data, dict):
        raise LicenseError("Berkas status lisensi rusak atau diubah.")
    return data


def _write_state(license_id: str, hw: str, seen: int) -> None:
    body = {
        "license_id": license_id,
        "last_seen": seen,
        "mac": _mac(license_id, seen, hw),
    }
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(STATE_PATH, json.dumps(body, separators=(",", ":")))


def _mac(license_id: str, seen: int, hw: str) -> str:
    message = f"{license_id}|{seen}|{hw}".encode("utf-8")
    return hmac.new(_STATE_PEPPER, message, hashlib.sha256).hexdigest()


def _mac_ok(state: dict[str, Any], hw: str) -> bool:
    try:
        last = int(state.get("last_seen"))
    except (TypeError, ValueError):
        return False
    expected = _mac(str(state.get("license_id") or ""), last, hw)
    actual = str(state.get("mac") or "")
    return hmac.compare_digest(expected, actual)


def _atomic_write(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _status_from_payload(payload: dict[str, Any], hw: str, message: str) -> dict[str, Any]:
    expires = payload.get("expires_at")
    return _status(
        True,
        hw,
        message,
        customer_name=payload.get("customer_name"),
        issued_at=payload.get("issued_at"),
        expires_at=expires,
        license_id=payload.get("license_id"),
        perpetual=expires is None,
    )


def _status(
    ok: bool,
    hw: str,
    message: str,
    *,
    customer_name: str | None = None,
    issued_at: str | None = None,
    expires_at: str | None = None,
    license_id: str | None = None,
    perpetual: bool = False,
) -> dict[str, Any]:
    return {
        "ok": ok,
        "hardware_id": hw,
        "message": message,
        "customer_name": customer_name,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "license_id": license_id,
        "perpetual": perpetual,
    }
