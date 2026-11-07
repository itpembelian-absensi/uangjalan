"""Bangun paket ruas + matriks gerbang Trans Jawa Palimanan–Surabaya."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT = Path(__file__).resolve().parents[1] / "data" / "bpjt_trans_jawa_pantura_surabaya.json"


def rates(i: int, ii: int, iv: int) -> dict[str, int]:
    return {"I": i, "II": ii, "III": ii, "IV": iv, "V": iv}


def from_i(i: int) -> dict[str, int]:
    ii = int(round(i * 1.5 / 500.0) * 500)
    iv = int(round(i * 2.0 / 500.0) * 500)
    return rates(i, ii, iv)


def add_pair(bucket: dict[tuple[str, str], dict], entry: str, exit_: str, r: dict[str, int]) -> None:
    if entry == exit_:
        return
    bucket[(entry, exit_)] = r
    bucket.setdefault((exit_, entry), r)


def fare_list(bucket: dict[tuple[str, str], dict]) -> list[dict]:
    rows = []
    for (entry, exit_), r in sorted(bucket.items(), key=lambda x: (x[0][0], x[0][1])):
        rows.append({"entry": entry, "exit": exit_, "rates": r})
    return rows


def variant_sections(base_name: str, length_km: float, fares: list[dict], start_sort: int) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    items = []
    sort_order = start_sort
    for fare in fares:
        key = (fare["entry"], fare["exit"])
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "sort_order": sort_order,
                "name": f"{base_name} · {fare['entry']} → {fare['exit']}",
                "origin_name": fare["entry"],
                "destination_name": fare["exit"],
                "length_km": length_km,
                "rates": fare["rates"],
            }
        )
        sort_order += 1
    return items


def main() -> None:
    palikanci: dict[tuple[str, str], dict] = {}
    add_pair(palikanci, "Palimanan", "Plumbon", rates(3000, 4000, 7000))
    add_pair(palikanci, "Palimanan", "Ciperna", rates(7000, 10000, 16000))
    add_pair(palikanci, "Palimanan", "Kanci", rates(13500, 19500, 32000))
    add_pair(palikanci, "Plumbon", "Ciperna", rates(4000, 5500, 9500))
    add_pair(palikanci, "Plumbon", "Kanci", rates(10500, 15000, 25000))
    add_pair(palikanci, "Ciperna", "Kanci", rates(6500, 9500, 15500))

    kanci_pejagan: dict[tuple[str, str], dict] = {}
    add_pair(kanci_pejagan, "Kanci", "Ciledug", rates(17000, 25500, 34000))
    add_pair(kanci_pejagan, "Kanci", "Pejagan", rates(31500, 47500, 63500))
    add_pair(kanci_pejagan, "Ciledug", "Pejagan", rates(15000, 22000, 29500))

    pejagan: dict[tuple[str, str], dict] = {}
    add_pair(pejagan, "Pejagan", "Brebes Barat", rates(16500, 24500, 32500))
    add_pair(pejagan, "Pejagan", "Brebes Timur", rates(23000, 35000, 46500))
    add_pair(pejagan, "Pejagan", "Tegal Timur", rates(35000, 53000, 70500))
    add_pair(pejagan, "Pejagan", "Pemalang", rates(66000, 99000, 132000))
    add_pair(pejagan, "Brebes Barat", "Brebes Timur", rates(7000, 10500, 14000))
    add_pair(pejagan, "Brebes Barat", "Tegal Timur", rates(19000, 28500, 37500))
    add_pair(pejagan, "Brebes Barat", "Pemalang", rates(50000, 74500, 99500))
    add_pair(pejagan, "Brebes Timur", "Tegal Timur", rates(12000, 18000, 24000))
    add_pair(pejagan, "Brebes Timur", "Pemalang", rates(43000, 64500, 86000))
    add_pair(pejagan, "Tegal Timur", "Pemalang", rates(31000, 46500, 62000))

    pemalang: dict[tuple[str, str], dict] = {}
    add_pair(pemalang, "Pemalang/Sewaka", "Pemalang", rates(7500, 11000, 14500))
    add_pair(pemalang, "Pemalang/Sewaka", "Pekalongan", rates(33000, 49500, 66000))
    add_pair(pemalang, "Pemalang/Sewaka", "Batang", rates(47500, 71000, 95000))
    add_pair(pemalang, "Pemalang/Sewaka", "Pasekaran", rates(53000, 79500, 106000))
    add_pair(pemalang, "Pemalang", "Pekalongan", rates(25500, 38500, 51000))
    add_pair(pemalang, "Pemalang", "Batang", rates(40000, 60000, 80000))
    add_pair(pemalang, "Pemalang", "Pasekaran", rates(46000, 68500, 91500))
    add_pair(pemalang, "Pekalongan", "Batang", rates(14500, 21500, 29000))
    add_pair(pemalang, "Pekalongan", "Pasekaran", rates(20000, 30500, 40500))
    add_pair(pemalang, "Batang", "Pasekaran", rates(5500, 8500, 11500))

    # Kepmen PU 18/KPTS/M/2026 (berlaku 7 Mar 2026) — Gol I JawaPos; Gol II/IV resmi untuk ruas penuh.
    # Kalikangkung = gerbang keluar Trans Jawa ke Kota Semarang.
    GT_KALIKANGKUNG = "Kalikangkung (Semarang)"
    GT_BANYUMANIK = "Banyumanik (Semarang)"
    batang: dict[tuple[str, str], dict] = {}
    gol_i_batang = {
        ("Batang/Pasekaran", "Kandeman"): 6000,
        ("Batang/Pasekaran", "KIT Batang"): 51000,
        ("Batang/Pasekaran", "Weleri"): 76000,
        ("Batang/Pasekaran", "Kendal"): 97000,
        ("Batang/Pasekaran", "Kaliwungu"): 123000,
        ("Batang/Pasekaran", GT_KALIKANGKUNG): 144500,
        ("Kandeman", "KIT Batang"): 45000,
        ("Kandeman", "Weleri"): 69500,
        ("Kandeman", "Kendal"): 91000,
        ("Kandeman", "Kaliwungu"): 117000,
        ("Kandeman", GT_KALIKANGKUNG): 138000,
        ("KIT Batang", "Weleri"): 24500,
        ("KIT Batang", "Kendal"): 46000,
        ("KIT Batang", "Kaliwungu"): 72000,
        ("KIT Batang", GT_KALIKANGKUNG): 93500,
        ("Weleri", "Kendal"): 21000,
        ("Weleri", "Kaliwungu"): 47000,
        ("Weleri", GT_KALIKANGKUNG): 68500,
        ("Kendal", "Kaliwungu"): 26000,
        ("Kendal", GT_KALIKANGKUNG): 47500,
        ("Kaliwungu", GT_KALIKANGKUNG): 21500,
    }
    official_ii_iv = {
        ("Batang/Pasekaran", "Kandeman"): (9500, 12500),
        ("Batang/Pasekaran", "KIT Batang"): (76500, 102000),
        ("Batang/Pasekaran", "Weleri"): (113500, 151500),
        ("Batang/Pasekaran", "Kendal"): (145500, 194000),
        ("Batang/Pasekaran", "Kaliwungu"): (184500, 246000),
        ("Batang/Pasekaran", GT_KALIKANGKUNG): (216500, 289000),
        ("Kaliwungu", GT_KALIKANGKUNG): (32000, 43000),
        ("Kendal", GT_KALIKANGKUNG): (71000, 95000),
    }
    for (a, b), gol_i in gol_i_batang.items():
        if (a, b) in official_ii_iv:
            ii, iv = official_ii_iv[(a, b)]
            add_pair(batang, a, b, rates(gol_i, ii, iv))
        else:
            add_pair(batang, a, b, from_i(gol_i))

    abc_gates = [
        GT_KALIKANGKUNG,
        "Krapyak (Semarang)",
        "Manyaran (Semarang)",
        "Jatingaleh (Semarang)",
        "Tembalang (Semarang)",
        "Srondol (Semarang)",
        "Gayamsari (Semarang)",
        "Muktiharjo (Semarang)",
        GT_BANYUMANIK,
    ]
    abc: dict[tuple[str, str], dict] = {}
    abc_rate = rates(6000, 9000, 12000)
    for i, a in enumerate(abc_gates):
        for b in abc_gates[i + 1 :]:
            add_pair(abc, a, b, abc_rate)

    solo: dict[tuple[str, str], dict] = {}
    add_pair(solo, GT_BANYUMANIK, "Ungaran", rates(10500, 15500, 21000))
    add_pair(solo, GT_BANYUMANIK, "Bawen", rates(22000, 33000, 43500))
    add_pair(solo, GT_BANYUMANIK, "Salatiga", rates(47000, 70000, 93500))
    add_pair(solo, GT_BANYUMANIK, "Boyolali", rates(80000, 120500, 160500))
    add_pair(solo, GT_BANYUMANIK, "Kartasura", rates(92000, 138500, 184500))
    add_pair(solo, GT_BANYUMANIK, "Colomadu", rates(92000, 138500, 184500))
    add_pair(solo, "Ungaran", "Bawen", rates(11500, 17000, 23000))
    add_pair(solo, "Ungaran", "Salatiga", rates(36500, 54500, 72500))
    add_pair(solo, "Ungaran", "Boyolali", rates(70000, 104500, 139500))
    add_pair(solo, "Ungaran", "Kartasura", rates(81500, 122500, 163500))
    add_pair(solo, "Bawen", "Salatiga", rates(25000, 37500, 50000))
    add_pair(solo, "Bawen", "Boyolali", rates(58500, 87500, 116500))
    add_pair(solo, "Bawen", "Kartasura", rates(70500, 105500, 140500))
    add_pair(solo, "Salatiga", "Boyolali", rates(33500, 50000, 67000))
    add_pair(solo, "Salatiga", "Kartasura", rates(45500, 68000, 91000))
    add_pair(solo, "Boyolali", "Kartasura", rates(12000, 18000, 24000))

    ngawi: dict[tuple[str, str], dict] = {}
    # Kepmen penyesuaian Solo-Ngawi 5 Jan 2026 (Kompas)
    add_pair(ngawi, "Kartasura", "Colomadu", rates(1000, 2000, 2500))
    add_pair(ngawi, "Kartasura", "Bandara Adi Soemarmo", rates(10000, 15000, 20000))
    add_pair(ngawi, "Kartasura", "Ngemplak", rates(21500, 32000, 43000))
    add_pair(ngawi, "Kartasura", "Purwodadi", rates(26000, 39000, 52500))
    add_pair(ngawi, "Kartasura", "Karanganyar", rates(39500, 59500, 79000))
    add_pair(ngawi, "Kartasura", "Sragen", rates(64500, 96500, 129000))
    add_pair(ngawi, "Kartasura", "Sragen Timur", rates(94500, 141500, 188500))
    add_pair(ngawi, "Kartasura", "Ngawi", rates(156500, 234500, 312500))
    add_pair(ngawi, "Kartasura", "Klitik", rates(163500, 245500, 327000))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Colomadu", rates(8500, 13000, 17500))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Ngemplak", rates(11500, 17500, 23000))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Purwodadi", rates(16500, 24500, 32500))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Karanganyar", rates(29500, 44500, 59500))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Sragen", rates(54500, 82000, 109000))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Sragen Timur", rates(84500, 126500, 169000))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Ngawi", rates(146500, 219500, 293000))
    add_pair(ngawi, "Bandara Adi Soemarmo", "Klitik", rates(153500, 230500, 307500))
    add_pair(ngawi, "Ngawi", "Colomadu", rates(155000, 233000, 310500))
    add_pair(ngawi, "Ngawi", "Ngemplak", rates(135000, 202500, 270000))
    add_pair(ngawi, "Ngawi", "Purwodadi", rates(130000, 195500, 260500))
    add_pair(ngawi, "Ngawi", "Karanganyar", rates(117000, 175000, 233500))
    add_pair(ngawi, "Ngawi", "Sragen", rates(92000, 138000, 184000))
    add_pair(ngawi, "Ngawi", "Sragen Timur", rates(62000, 93000, 124000))
    add_pair(ngawi, "Ngawi", "Klitik", rates(7000, 11000, 14500))

    kertosono: dict[tuple[str, str], dict] = {}
    add_pair(kertosono, "Klitik", "Madiun", rates(22500, 33500, 44500))
    add_pair(kertosono, "Klitik", "Caruban", rates(31500, 47500, 63500))
    add_pair(kertosono, "Klitik", "Nganjuk", rates(71000, 106500, 141500))
    add_pair(kertosono, "Klitik", "Kertosono", rates(102000, 153000, 204000))
    add_pair(kertosono, "Ngawi", "Kertosono", rates(102000, 153000, 204000))
    add_pair(kertosono, "Madiun", "Caruban", rates(9500, 14000, 19000))
    add_pair(kertosono, "Madiun", "Nganjuk", rates(48500, 73000, 97000))
    add_pair(kertosono, "Madiun", "Kertosono", rates(76000, 113500, 151500))
    add_pair(kertosono, "Caruban", "Nganjuk", rates(39000, 59000, 78500))
    add_pair(kertosono, "Caruban", "Kertosono", rates(66500, 99500, 132500))
    add_pair(kertosono, "Nganjuk", "Kertosono", rates(27000, 40500, 54500))

    moker: dict[tuple[str, str], dict] = {}
    add_pair(moker, "Bandar", "Jombang", rates(20000, 33500, 40000))
    add_pair(moker, "Bandar", "Mojokerto Barat", rates(47000, 79000, 94000))
    add_pair(moker, "Bandar", "Mojokerto", rates(55000, 82500, 110000))
    add_pair(moker, "Jombang", "Mojokerto Barat", rates(27000, 45500, 54000))
    add_pair(moker, "Jombang", "Mojokerto", rates(34000, 56500, 68000))
    add_pair(moker, "Mojokerto Barat", "Mojokerto", rates(7000, 11500, 13500))

    sumo: dict[tuple[str, str], dict] = {}
    add_pair(sumo, "Waru", "Sepanjang", rates(3000, 5000, 7000))
    add_pair(sumo, "Waru", "Warugunung", rates(8500, 14000, 21000))
    add_pair(sumo, "Warugunung", "Driyorejo", rates(6500, 10500, 16000))
    add_pair(sumo, "Warugunung", "Krian", rates(14000, 23500, 35500))
    add_pair(sumo, "Warugunung", "Wringinanom", rates(20000, 32500, 49500))
    add_pair(sumo, "Warugunung", "Mojokerto", rates(43500, 65250, 87000))
    add_pair(sumo, "Driyorejo", "Krian", rates(7500, 12500, 19000))
    add_pair(sumo, "Driyorejo", "Wringinanom", rates(13500, 22000, 33500))
    add_pair(sumo, "Driyorejo", "Mojokerto", rates(28500, 46500, 70500))
    add_pair(sumo, "Krian", "Wringinanom", rates(5500, 9500, 14000))
    add_pair(sumo, "Krian", "Mojokerto", rates(20500, 34000, 51000))
    add_pair(sumo, "Wringinanom", "Mojokerto", rates(15000, 24500, 37000))

    mains = [
        (300, "Palimanan-Kanci (Palikanci)", "Palimanan", "Kanci", 26.3, palikanci[("Palimanan", "Kanci")]),
        (301, "Kanci-Pejagan", "Kanci", "Pejagan", 35.0, kanci_pejagan[("Kanci", "Pejagan")]),
        (302, "Pejagan-Pemalang", "Pejagan", "Pemalang", 57.5, pejagan[("Pejagan", "Pemalang")]),
        (303, "Pemalang-Batang", "Pemalang/Sewaka", "Pasekaran", 39.2, pemalang[("Pemalang/Sewaka", "Pasekaran")]),
        (304, "Batang-Semarang", "Batang/Pasekaran", GT_KALIKANGKUNG, 75.0, batang[("Batang/Pasekaran", GT_KALIKANGKUNG)]),
        (305, "Semarang Seksi ABC", GT_KALIKANGKUNG, "Muktiharjo (Semarang)", 24.75, abc_rate),
        (306, "Semarang-Solo", GT_BANYUMANIK, "Colomadu", 72.64, solo[(GT_BANYUMANIK, "Colomadu")]),
        (307, "Solo-Ngawi", "Kartasura", "Klitik", 90.12, ngawi[("Kartasura", "Klitik")]),
        (308, "Ngawi-Kertosono", "Ngawi", "Kertosono", 87.02, kertosono[("Ngawi", "Kertosono")]),
        (309, "Kertosono-Mojokerto", "Bandar", "Mojokerto", 40.5, moker[("Bandar", "Mojokerto")]),
        (310, "Mojokerto-Surabaya", "Mojokerto", "Warugunung", 36.27, sumo[("Mojokerto", "Warugunung")]),
    ]

    matrices_src = [
        ("Palimanan-Kanci (Palikanci)", 26.3, palikanci, 320),
        ("Kanci-Pejagan", 35.0, kanci_pejagan, 340),
        ("Pejagan-Pemalang", 57.5, pejagan, 360),
        ("Pemalang-Batang", 39.2, pemalang, 400),
        ("Batang-Semarang", 75.0, batang, 440),
        ("Semarang Seksi ABC", 24.75, abc, 500),
        ("Semarang-Solo", 72.64, solo, 530),
        ("Solo-Ngawi", 90.12, ngawi, 590),
        ("Ngawi-Kertosono", 87.02, kertosono, 660),
        ("Kertosono-Mojokerto", 40.5, moker, 700),
        ("Mojokerto-Surabaya", 36.27, sumo, 730),
    ]

    sections = [
        {
            "sort_order": sort_order,
            "name": name,
            "origin_name": origin,
            "destination_name": dest,
            "length_km": length,
            "rates": r,
        }
        for sort_order, name, origin, dest, length, r in mains
    ]
    matrices = []
    for name, length, bucket, start_sort in matrices_src:
        fares = fare_list(bucket)
        matrices.append({"section_name": name, "fares": fares})
        sections.extend(variant_sections(name, length, fares, start_sort))

    pack = {
        "source_title": "Tarif Tol Trans Jawa - Palimanan sampai Surabaya (gerbang per gerbang)",
        "source_url": "https://bpjt.pu.go.id/tarif_dan_golongan/tarif-tol-transjawa/",
        "pdf_url": "https://bpjt.pu.go.id/wp-content/uploads/Tarif-Tol-TransJawa.pdf",
        "network": "Trans Jawa",
        "note": (
            "Ruas penuh plus matriks gerbang. Batang–Semarang: Kepmen PU 18/KPTS/M/2026. "
            "Solo–Ngawi: penyesuaian 5 Jan 2026. Semarang–Solo: Kepmen PUPR 1541/KPTS/M/2023. "
            "Palikanci–Pemalang–Kertosono: matriks gerbang tertutup. "
            "Mojokerto–Warugunung memakai tarif ruas penuh 2026."
        ),
        "sections": sections,
        "matrices": matrices,
    }
    OUT.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    n_fares = sum(len(m["fares"]) for m in matrices)
    print(f"Wrote {len(sections)} sections, {n_fares} fare pairs -> {OUT}")


if __name__ == "__main__":
    main()
