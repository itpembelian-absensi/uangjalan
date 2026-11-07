"""Penyimpanan kunci vendor dan penerbitan file lisensi. Jangan disalin ke pelanggan."""

from __future__ import annotations

import base64
import json
import secrets
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.licensing.codec import LicenseError, build_payload, render_license  # noqa: E402
from app.licensing.ed25519 import public_from_seed  # noqa: E402
from app.licensing.service import PUBLIC_FOOTER, PUBLIC_HEADER, PUBLIC_KEY_PATH  # noqa: E402

PRIVATE_KEY_PATH = ROOT / "tools" / "license-keys" / "vendor_ed25519.pem"
ISSUED_DIR = ROOT / "tools" / "license-keys" / "issued"
LEDGER_PATH = ROOT / "tools" / "license-keys" / "issued-licenses.json"
PRIVATE_HEADER = "-----BEGIN UANG PENGIRIMAN PRIVATE KEY-----"
PRIVATE_FOOTER = "-----END UANG PENGIRIMAN PRIVATE KEY-----"


def load_private() -> bytes:
    try:
        text = PRIVATE_KEY_PATH.read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        raw = base64.b64decode(lines[1], validate=True)
    except (OSError, IndexError, ValueError) as exc:
        raise LicenseError("File kunci privat tidak valid.") from exc
    if len(lines) != 3 or lines[0] != PRIVATE_HEADER or lines[2] != PRIVATE_FOOTER or len(raw) != 32:
        raise LicenseError("File kunci privat tidak valid.")
    return raw


def key_status() -> str:
    if PRIVATE_KEY_PATH.exists() and PUBLIC_KEY_PATH.exists():
        return "ready"
    if PUBLIC_KEY_PATH.exists() and not PRIVATE_KEY_PATH.exists():
        return "private-missing"
    return "missing"


def create_keys() -> str:
    PRIVATE_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if PRIVATE_KEY_PATH.exists() and PUBLIC_KEY_PATH.exists():
        return "Kunci vendor sudah ada."
    if PUBLIC_KEY_PATH.exists() and not PRIVATE_KEY_PATH.exists():
        raise LicenseError(
            "Kunci publik sudah ada, tetapi kunci privat hilang. "
            "Pulihkan cadangan vendor_ed25519.pem. Jangan membuat kunci baru."
        )
    seed = load_private() if PRIVATE_KEY_PATH.exists() else secrets.token_bytes(32)
    if not PRIVATE_KEY_PATH.exists():
        _write_key(PRIVATE_KEY_PATH, PRIVATE_HEADER, PRIVATE_FOOTER, seed)
    _write_key(PUBLIC_KEY_PATH, PUBLIC_HEADER, PUBLIC_FOOTER, public_from_seed(seed))
    return "Kunci vendor siap."


def issue_license(
    *,
    customer: str,
    hardware_id: str | None,
    days: int | None,
    perpetual: bool,
    destination: Path | None = None,
) -> dict[str, Any]:
    if perpetual == (days is not None):
        raise LicenseError("Pilih salah satu: jumlah hari atau tanpa batas waktu.")
    if days is not None and not 1 <= days <= 3650:
        raise LicenseError("Masa berlaku harus antara 1 dan 3650 hari.")
    if key_status() != "ready":
        raise LicenseError("Kunci privat belum ada.")
    hw = (hardware_id or "").strip() or None
    if hw is None:
        raise LicenseError("Hardware ID wajib diisi. Minta pelanggan mengirim Hardware ID komputernya.")
    today = date.today()
    expires = None if perpetual else today + timedelta(days=days or 0)
    payload = build_payload(
        customer_name=customer,
        hardware_id=hw,
        issued_on=today,
        expires_on=expires,
    )
    text = render_license(load_private(), payload)
    ISSUED_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{_slug(payload['customer_name'])}-{str(payload['license_id'])[:8]}.lic"
    path = destination or (ISSUED_DIR / filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    stored_here = path.resolve().parent == ISSUED_DIR.resolve()
    record = {
        "license_id": payload["license_id"],
        "customer_name": payload["customer_name"],
        "hardware_id": payload["hardware_id"],
        "issued_at": payload["issued_at"],
        "expires_at": payload["expires_at"],
        "filename": path.name if stored_here else "",
        "path": str(path),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    _append_ledger(record)
    return {"payload": payload, "text": text, "path": path, "record": record}


def list_issued() -> list[dict[str, Any]]:
    if not LEDGER_PATH.is_file():
        return []
    try:
        data = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    clean = [item for item in items if isinstance(item, dict)]
    clean.reverse()
    return clean


def issued_file(name: str) -> Path | None:
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    path = (ISSUED_DIR / name).resolve()
    if path.parent != ISSUED_DIR.resolve() or not path.is_file():
        return None
    return path


def _append_ledger(record: dict[str, Any]) -> None:
    items: list[dict[str, Any]] = []
    if LEDGER_PATH.is_file():
        try:
            data = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
            current = data.get("items") if isinstance(data, dict) else None
            if isinstance(current, list):
                items = [item for item in current if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError):
            items = []
    items.append(record)
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = LEDGER_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps({"items": items}, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(LEDGER_PATH)


def _write_key(path: Path, header: str, footer: str, raw: bytes) -> None:
    body = base64.b64encode(raw).decode("ascii")
    path.write_text(f"{header}\n{body}\n{footer}\n", encoding="utf-8")


def _slug(name: str) -> str:
    cleaned: list[str] = []
    for char in name.lower():
        if char.isalnum():
            cleaned.append(char)
        elif cleaned and cleaned[-1] != "-":
            cleaned.append("-")
    slug = "".join(cleaned).strip("-")[:40]
    return slug or "lisensi"
