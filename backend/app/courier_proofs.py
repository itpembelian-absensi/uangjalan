"""Foto bukti order kurir dan aturan status persetujuan finance."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

PROOF_ROOT = Path(__file__).resolve().parents[1] / "data" / "courier_proofs"
MAX_PHOTOS = 12
MAX_BYTES = 8 * 1024 * 1024

PHOTO_LABELS = {
    "bukti_order": "Bukti order",
    "bukti_bayar": "Bukti bayar",
    "foto_barang": "Foto barang",
    "lain_lain": "Lain-lain",
}

_CONTENT_EXT = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}

_STORED_NAME = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp|gif)$")


class ProofError(Exception):
    pass


def status_after_edit(current: str, *, actor_is_finance: bool) -> str:
    """Sales yang memperbaiki order ditolak mengajukan ulang ke finance."""
    if current == "rejected" and not actor_is_finance:
        return "pending"
    return current


def validate_category(category: str | None) -> str:
    value = (category or "lain_lain").strip()
    if value not in PHOTO_LABELS:
        raise ProofError("Jenis bukti tidak dikenal.")
    return value


def clean_caption(caption: str | None) -> str | None:
    text = (caption or "").strip()
    if not text:
        return None
    if len(text) > 200:
        raise ProofError("Keterangan foto maksimal 200 karakter.")
    return text


def clean_original_name(name: str | None) -> str:
    base = Path(name or "foto").name
    base = re.sub(r"[^\w.\- ()]+", "_", base, flags=re.UNICODE)
    base = base.strip(" .") or "foto"
    return base[:180]


def detect_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def order_proof_dir(order_id: int) -> Path:
    return PROOF_ROOT / str(int(order_id))


def proof_path(order_id: int, stored_name: str) -> Path:
    if not _STORED_NAME.match(stored_name or ""):
        raise ProofError("Berkas bukti tidak valid.")
    folder = order_proof_dir(order_id).resolve()
    path = (folder / stored_name).resolve()
    if path.parent != folder:
        raise ProofError("Berkas bukti tidak valid.")
    return path


def store_image(order_id: int, data: bytes, original_name: str | None) -> tuple[str, str, int, str]:
    if not data:
        raise ProofError("Foto kosong.")
    if len(data) > MAX_BYTES:
        raise ProofError("Setiap foto maksimal 8 MB.")
    content_type = detect_image_type(data)
    if not content_type:
        raise ProofError("Foto harus JPG, PNG, WEBP, atau GIF.")
    folder = order_proof_dir(order_id)
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{_CONTENT_EXT[content_type]}"
    path = folder / stored_name
    path.write_bytes(data)
    return stored_name, content_type, len(data), clean_original_name(original_name)


def delete_photo_file(order_id: int, stored_name: str) -> None:
    try:
        path = proof_path(order_id, stored_name)
    except ProofError:
        return
    path.unlink(missing_ok=True)


def remove_order_proofs(order_id: int) -> None:
    folder = order_proof_dir(order_id)
    if not folder.exists():
        return
    for path in folder.iterdir():
        if path.is_file():
            path.unlink(missing_ok=True)
    try:
        folder.rmdir()
    except OSError:
        return
