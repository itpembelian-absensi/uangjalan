"""Format lisensi bertanda tangan Ed25519. Aplikasi hanya memverifikasi."""

from __future__ import annotations

import base64
import json
import re
import uuid
from datetime import date, timedelta
from typing import Any

from app.licensing.ed25519 import sign_message, verify_signature

PRODUCT = "uang-pengiriman"
SCHEMA = 1
HEADER = "UP-LIC1"
ACT_HEADER = "UP-ACT1"
HARDWARE_ID_RE = re.compile(r"^UP-(?:[0-9A-F]{4}-){7}[0-9A-F]{4}$")


class LicenseError(Exception):
    pass


def canonical_payload(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def build_payload(
    *,
    customer_name: str,
    hardware_id: str | None,
    issued_on: date,
    expires_on: date | None,
    license_id: str | None = None,
    activation_url: str | None = None,
) -> dict[str, Any]:
    name = " ".join(customer_name.split())
    if not name or len(name) > 120:
        raise LicenseError("Nama pemegang lisensi wajib diisi, maksimal 120 karakter.")
    if hardware_id is None:
        hw: str | None = None
    else:
        hw = hardware_id.strip().upper()
        if not HARDWARE_ID_RE.fullmatch(hw):
            raise LicenseError("Format Hardware ID tidak valid.")
    url = _clean_activation_url(activation_url)
    if expires_on is not None and expires_on < issued_on:
        raise LicenseError("Tanggal berakhir tidak boleh sebelum tanggal terbit.")
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "product": PRODUCT,
        "license_id": license_id or str(uuid.uuid4()),
        "customer_name": name,
        "hardware_id": hw,
        "issued_at": issued_on.isoformat(),
        "expires_at": expires_on.isoformat() if expires_on else None,
    }
    if url:
        payload["activation_url"] = url
    return payload


def render_license(seed: bytes, payload: dict[str, Any]) -> str:
    raw = canonical_payload(payload)
    signature = sign_message(raw, seed)
    body = base64.b64encode(raw).decode("ascii")
    sig = base64.b64encode(signature).decode("ascii")
    return f"{HEADER}\n{body}\n{sig}\n"


def parse_license_text(text: str) -> tuple[bytes, bytes]:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) != 3 or lines[0] != HEADER:
        raise LicenseError("Format lisensi tidak dikenali.")
    try:
        raw = base64.b64decode(lines[1], validate=True)
        signature = base64.b64decode(lines[2], validate=True)
    except ValueError as exc:
        raise LicenseError("Format lisensi tidak dikenali.") from exc
    if not raw or not signature:
        raise LicenseError("Format lisensi tidak dikenali.")
    return raw, signature


def verify_license_document(
    raw: bytes,
    signature: bytes,
    *,
    public_key: bytes,
    hardware_id: str,
    today: date,
) -> dict[str, Any]:
    if not verify_signature(raw, signature, public_key):
        raise LicenseError("Tanda tangan lisensi tidak sah.")

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LicenseError("Isi lisensi rusak.") from exc
    if not isinstance(payload, dict):
        raise LicenseError("Isi lisensi rusak.")
    if payload.get("schema") != SCHEMA or payload.get("product") != PRODUCT:
        raise LicenseError("Lisensi ini bukan untuk aplikasi Uang Pengiriman.")
    if "hardware_id" not in payload:
        raise LicenseError("Isi lisensi rusak.")
    claimed_hw = payload.get("hardware_id")
    if claimed_hw is None:
        pass
    elif not isinstance(claimed_hw, str) or claimed_hw != hardware_id:
        raise LicenseError("Lisensi tidak cocok dengan komputer ini.")
    if "activation_url" in payload and not isinstance(payload.get("activation_url"), str):
        raise LicenseError("Isi lisensi rusak.")

    customer = payload.get("customer_name")
    license_id = payload.get("license_id")
    if not isinstance(customer, str) or not customer.strip():
        raise LicenseError("Isi lisensi rusak.")
    if not isinstance(license_id, str) or not license_id.strip():
        raise LicenseError("Isi lisensi rusak.")

    issued = _parse_day(payload.get("issued_at"), "Tanggal terbit lisensi tidak valid.")
    if issued > today + timedelta(days=2):
        raise LicenseError("Tanggal terbit lisensi tidak valid.")

    expires_raw = payload.get("expires_at", "missing")
    if expires_raw is None:
        expires = None
    elif expires_raw == "missing":
        raise LicenseError("Isi lisensi rusak.")
    else:
        expires = _parse_day(expires_raw, "Tanggal berakhir lisensi tidak valid.")
        if expires < issued:
            raise LicenseError("Isi lisensi rusak.")
        if today > expires:
            raise LicenseError("Lisensi kedaluwarsa.")

    payload["customer_name"] = customer.strip()
    return payload


def render_activation(seed: bytes, license_id: str, hardware_id: str) -> str:
    payload = {
        "hardware_id": hardware_id,
        "license_id": license_id,
        "product": PRODUCT,
        "schema": SCHEMA,
        "type": "activation",
    }
    raw = canonical_payload(payload)
    signature = sign_message(raw, seed)
    body = base64.b64encode(raw).decode("ascii")
    sig = base64.b64encode(signature).decode("ascii")
    return f"{ACT_HEADER}\n{body}\n{sig}\n"


def verify_activation_receipt(
    text: str,
    public_key: bytes,
    *,
    license_id: str,
    hardware_id: str,
) -> None:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) != 3 or lines[0] != ACT_HEADER:
        raise LicenseError("Bukti aktivasi tidak valid.")
    try:
        raw = base64.b64decode(lines[1], validate=True)
        signature = base64.b64decode(lines[2], validate=True)
    except ValueError as exc:
        raise LicenseError("Bukti aktivasi tidak valid.") from exc
    if not raw or not signature or not verify_signature(raw, signature, public_key):
        raise LicenseError("Bukti aktivasi tidak sah.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LicenseError("Bukti aktivasi tidak valid.") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("schema") != SCHEMA
        or payload.get("product") != PRODUCT
        or payload.get("type") != "activation"
        or payload.get("license_id") != license_id
        or payload.get("hardware_id") != hardware_id
    ):
        raise LicenseError("Lisensi ini sudah terikat ke komputer lain.")


def _clean_activation_url(value: str | None) -> str:
    if value is None:
        return ""
    url = value.strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")) or len(url) > 300 or any(ch.isspace() for ch in url):
        raise LicenseError("Alamat server aktivasi tidak valid.")
    return url.rstrip("/")


def _parse_day(value: object, message: str) -> date:
    if not isinstance(value, str):
        raise LicenseError(message)
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise LicenseError(message) from exc
