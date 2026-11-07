"""Impor ruas Trans Jawa Palimanan–Surabaya ke database."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from app.bpjt_import_service import (
    DATA_DIR,
    _ensure_golongan,
    _import_gate_matrices_from_pack,
    _import_sections_from_pack,
    _load_json_pack,
    _section_key,
)
from app.db import SessionLocal, engine
from app.models import TollSection


def main() -> None:
    db = SessionLocal()
    try:
        pack = _load_json_pack(DATA_DIR / "bpjt_trans_jawa_pantura_surabaya.json")
        created, updated = _import_sections_from_pack(db, pack)
        gates = _import_gate_matrices_from_pack(db, pack, _ensure_golongan(db))
        pack_keys = {
            _section_key(
                pack.get("network") or "Trans Jawa",
                item["name"],
                item.get("origin_name"),
                item.get("destination_name"),
            )
            for item in pack.get("sections", [])
        }
        main_names = {item["name"] for item in pack.get("sections", []) if "·" not in item["name"]}
        deactivated = 0
        for row in db.query(TollSection).all():
            if not any(row.name == n or row.name.startswith(f"{n} ·") for n in main_names):
                continue
            key = _section_key(row.network or "", row.name, row.origin_name, row.destination_name)
            if key not in pack_keys and row.is_active:
                row.is_active = False
                deactivated += 1
        db.commit()
        print(f"Ruas lama nonaktif: {deactivated}")
        print(f"Ruas: {created} baru, {updated} diperbarui.")
        print(
            f"Gerbang: {gates['gates_created']} baru, "
            f"{gates['fares_created']} tarif pasangan, "
            f"dilewati: {gates['sections_skipped']}"
        )
        n_sec = db.execute(
            text(
                """
                SELECT COUNT(*) FROM toll_sections
                WHERE name LIKE '%·%'
                  AND (
                    name LIKE 'Palimanan-Kanci%'
                    OR name LIKE 'Kanci-Pejagan%'
                    OR name LIKE 'Pejagan-Pemalang%'
                    OR name LIKE 'Pemalang-Batang%'
                    OR name LIKE 'Batang-Semarang%'
                    OR name LIKE 'Semarang Seksi ABC%'
                    OR name LIKE 'Semarang-Solo%'
                    OR name LIKE 'Solo-Ngawi%'
                    OR name LIKE 'Ngawi-Kertosono%'
                    OR name LIKE 'Kertosono-Mojokerto%'
                    OR name LIKE 'Mojokerto-Surabaya%'
                  )
                """
            )
        ).scalar()
        n_fare = db.execute(text("SELECT COUNT(*) FROM toll_gate_fares")).scalar()
        print(f"Varian gerbang Palimanan–Surabaya: {n_sec}")
        print(f"Total tarif pasangan gerbang di DB: {n_fare}")
        print(f"Total baris ruas Trans Jawa baru/varian: {created + updated}")
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    main()
