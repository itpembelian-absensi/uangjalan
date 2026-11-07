"""Alat vendor untuk membaca Hardware ID dan menerbitkan lisensi.

Kunci privat tidak boleh disalin ke komputer pelanggan.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT / "tools"))

from app.licensing.codec import LicenseError  # noqa: E402
from app.licensing.hardware import hardware_id, hardware_source_names  # noqa: E402
from vendor_store import create_keys, issue_license, key_status  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Penerbit lisensi Uang Pengiriman")
    sub = parser.add_subparsers(dest="cmd", required=True)

    show = sub.add_parser("id", help="Tampilkan Hardware ID komputer ini")
    show.add_argument("--verbose", action="store_true", help="Sebut sumber identitas yang terbaca")

    sub.add_parser("keygen", help="Buat pasangan kunci vendor (sekali saja)")

    issue = sub.add_parser("issue", help="Terbitkan file lisensi")
    issue.add_argument("--customer", required=True, help="Nama pemegang lisensi")
    issue.add_argument("--hardware-id", required=True, help="Hardware ID dari komputer pelanggan")
    issue.add_argument("--days", type=int, help="Masa berlaku dalam hari, dihitung dari hari ini")
    issue.add_argument("--perpetual", action="store_true", help="Lisensi tanpa tanggal berakhir")
    issue.add_argument("--out", default="", help="Lokasi file .lic yang ditulis")

    desk = sub.add_parser("desk", help="Buka aplikasi pembuat lisensi di browser")
    desk.add_argument("--port", type=int, default=8766)
    desk.add_argument("--no-browser", action="store_true")

    args = parser.parse_args()
    try:
        if args.cmd == "id":
            cmd_id(verbose=args.verbose)
        elif args.cmd == "keygen":
            print(create_keys())
        elif args.cmd == "issue":
            cmd_issue(args)
        elif args.cmd == "desk":
            cmd_desk(args)
    except LicenseError as exc:
        raise SystemExit(str(exc)) from exc


def cmd_id(*, verbose: bool) -> None:
    print(hardware_id())
    if verbose:
        names = ", ".join(hardware_source_names()) or "(tidak ada)"
        print(f"Sumber terbaca: {names}")


def cmd_issue(args: argparse.Namespace) -> None:
    if key_status() != "ready":
        raise SystemExit(
            "Kunci privat belum ada. Pulihkan cadangan, atau jalankan: "
            "python tools/license_admin.py keygen"
        )
    destination = Path(args.out) if args.out else None
    result = issue_license(
        customer=args.customer,
        hardware_id=args.hardware_id,
        days=args.days,
        perpetual=args.perpetual,
        destination=destination,
    )
    payload = result["payload"]
    print(f"Lisensi tertulis: {result['path']}")
    print(f"Pemegang: {payload['customer_name']}")
    print(f"Hardware ID: {payload['hardware_id']}")
    print(f"Berlaku sampai: {payload['expires_at'] or 'tanpa batas waktu'}")
    print("Kirim file ini ke pelanggan.")


def cmd_desk(args: argparse.Namespace) -> None:
    from license_desk import run_desk

    run_desk(port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
