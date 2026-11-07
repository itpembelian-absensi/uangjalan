"""Catatan aktivasi vendor: satu lisensi hanya terkunci ke satu Hardware ID."""

from __future__ import annotations

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.licensing.codec import (
    HARDWARE_ID_RE,
    LicenseError,
    parse_license_text,
    render_activation,
    verify_license_document,
)

_lock = threading.Lock()


def list_claims(store_path: Path) -> dict[str, str]:
    with _lock:
        return dict(_load(store_path))


def claim(
    store_path: Path,
    license_text: str,
    hardware_id: str,
    *,
    private_seed: bytes,
    public_key: bytes,
    today: date,
) -> str:
    if not isinstance(hardware_id, str) or not HARDWARE_ID_RE.fullmatch(hardware_id.strip().upper()):
        raise LicenseError("Format Hardware ID tidak valid.")
    hw = hardware_id.strip().upper()
    raw, signature = parse_license_text(license_text)
    payload = verify_license_document(
        raw,
        signature,
        public_key=public_key,
        hardware_id=hw,
        today=today,
    )
    license_id = str(payload["license_id"])
    with _lock:
        current = _load(store_path)
        bound = current.get(license_id)
        if isinstance(bound, str) and bound != hw:
            raise LicenseError("Lisensi ini sudah terikat ke komputer lain.")
        if bound != hw:
            current[license_id] = hw
            _save(store_path, current)
    return render_activation(private_seed, license_id, hw)


def serve_activation(
    host: str,
    port: int,
    private_seed: bytes,
    public_key: bytes,
    store_path: Path,
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format: str, *_args: object) -> None:
            return

        def do_POST(self) -> None:  # noqa: N802
            if self.path.rstrip("/") != "/activate":
                _send(self, 404, {"detail": "Tidak ditemukan."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 100_000:
                    raise LicenseError("Permintaan tidak valid.")
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise LicenseError("Permintaan tidak valid.")
                receipt = claim(
                    store_path,
                    str(body.get("license_text") or ""),
                    str(body.get("hardware_id") or ""),
                    private_seed=private_seed,
                    public_key=public_key,
                    today=date.today(),
                )
            except LicenseError as exc:
                _send(self, 400, {"detail": str(exc)})
                return
            except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
                _send(self, 400, {"detail": "Permintaan tidak valid."})
                return
            _send(self, 200, {"receipt": receipt})

    return ThreadingHTTPServer((host, port), Handler)


def _load(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LicenseError("Catatan aktivasi rusak.") from exc
    licenses = data.get("licenses") if isinstance(data, dict) else None
    if not isinstance(licenses, dict):
        raise LicenseError("Catatan aktivasi rusak.")
    clean: dict[str, str] = {}
    for key, value in licenses.items():
        if isinstance(key, str) and isinstance(value, str):
            clean[key] = value
    return clean


def _save(path: Path, licenses: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps({"licenses": licenses}, indent=2), encoding="utf-8")
    temporary.replace(path)


def _send(handler: BaseHTTPRequestHandler, code: int, payload: dict[str, str]) -> None:
    raw = json.dumps(payload).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)
