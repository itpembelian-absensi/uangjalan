"""Aturan nominal dan rekap Lalamove/Deliveree, tanpa database."""
from datetime import date

from fastapi import HTTPException

from app.courier_proofs import detect_image_type, status_after_edit, validate_category, ProofError
from app.courier_service import (
    build_usage,
    normalize_courier_amounts,
    prepare_order_stops,
    prepare_stop_lines,
)


def test_customer_booking_is_zero():
    ongkir, toll = normalize_courier_amounts("customer", 150000, 25000)
    assert ongkir == 0
    assert toll == 0


def test_company_amount_is_not_rounded_up():
    ongkir, toll = normalize_courier_amounts("company", 137500, 22500)
    assert ongkir == 137500
    assert toll == 22500
    assert ongkir + toll == 160000


def test_usage_splits_provider_and_keeps_customer_orders_at_zero():
    rows = [
        {"date": date(2026, 12, 16), "provider_id": 1, "provider_name": "Lalamove", "booked_by": "company", "ongkir": 137500, "toll": 22500},
        {"date": date(2026, 12, 16), "provider_id": 1, "provider_name": "Lalamove", "booked_by": "customer", "ongkir": 0, "toll": 0},
        {"date": date(2026, 12, 10), "provider_id": 2, "provider_name": "Deliveree", "booked_by": "company", "ongkir": 90000, "toll": 0},
    ]
    daily = build_usage(rows, "day")
    by_name = {item["provider_name"]: item for item in daily["providers"]}
    assert daily["all"]["order_count"] == 3
    assert daily["all"]["customer_count"] == 1
    assert daily["all"]["ongkir"] == 227500
    assert daily["all"]["toll"] == 22500
    assert daily["all"]["total"] == 250000
    assert by_name["Lalamove"]["order_count"] == 2
    assert by_name["Lalamove"]["total"] == 160000
    assert by_name["Deliveree"]["total"] == 90000

    day = next(period for period in daily["periods"] if period["key"] == "2026-12-16")
    lalamove = next(item for item in day["providers"] if item["provider_name"] == "Lalamove")
    assert lalamove["customer_count"] == 1
    assert lalamove["total"] == 160000

    weekly = build_usage(rows, "week")
    assert len(weekly["periods"]) == 2
    assert weekly["periods"][0]["key"] == "2026-12-07"
    assert weekly["periods"][1]["key"] == "2026-12-14"

    monthly = build_usage(rows, "month")
    assert len(monthly["periods"]) == 1
    assert monthly["periods"][0]["label"] == "Des 2026"
    assert monthly["periods"][0]["all"]["total"] == 250000


def test_one_shipment_accepts_several_customers_with_so():
    stops = prepare_order_stops([
        (7, " SO-1 ", " ent-1 "),
        (8, "SO-2"),
        (7, "so-3", None),
    ])
    assert stops == [
        (7, "SO-1", "ent-1"),
        (8, "SO-2", None),
        (7, "so-3", None),
    ]


def test_customer_can_have_several_items():
    lines = prepare_stop_lines([("  Semen ", 2), ("", 1), ("Paku", 1.5)])
    assert lines == [("Semen", 2.0), ("Paku", 1.5)]


def test_duplicate_customer_and_so_is_rejected():
    try:
        prepare_order_stops([(7, "SO-1"), (7, "so-1")])
    except HTTPException as exc:
        assert exc.status_code == 400
        return
    raise AssertionError("duplikat harus ditolak")


def test_sales_cannot_change_approved_order():
    from types import SimpleNamespace
    from app.courier_routes import _assert_sales_can_change

    order = SimpleNamespace(finance_status="approved")
    try:
        _assert_sales_can_change(order, SimpleNamespace(role="marketing"))
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("sales tidak boleh mengubah order yang sudah disetujui")
    _assert_sales_can_change(order, SimpleNamespace(role="finance"))
    _assert_sales_can_change(SimpleNamespace(finance_status="pending"), SimpleNamespace(role="marketing"))


def test_sales_edit_sends_rejected_order_back_to_finance():
    assert status_after_edit("rejected", actor_is_finance=False) == "pending"
    assert status_after_edit("rejected", actor_is_finance=True) == "rejected"
    assert status_after_edit("approved", actor_is_finance=False) == "approved"
    assert status_after_edit("pending", actor_is_finance=False) == "pending"


def test_photo_type_accepts_common_images_only():
    assert detect_image_type(b"\xff\xd8\xff\x00") == "image/jpeg"
    assert detect_image_type(b"\x89PNG\r\n\x1a\n") == "image/png"
    assert detect_image_type(b"GIF89a") == "image/gif"
    assert detect_image_type(b"RIFF\x00\x00\x00\x00WEBP") == "image/webp"
    assert detect_image_type(b"nota order") is None
    try:
        validate_category("nota")
    except ProofError:
        return
    raise AssertionError("jenis bukti tidak dikenal harus ditolak")


def test_missing_so_is_rejected():
    try:
        prepare_order_stops([(7, "  ")])
    except HTTPException as exc:
        assert exc.status_code == 400
        return
    raise AssertionError("nomor SO kosong harus ditolak")


if __name__ == "__main__":
    test_customer_booking_is_zero()
    test_company_amount_is_not_rounded_up()
    test_usage_splits_provider_and_keeps_customer_orders_at_zero()
    test_one_shipment_accepts_several_customers_with_so()
    test_customer_can_have_several_items()
    test_duplicate_customer_and_so_is_rejected()
    test_missing_so_is_rejected()
    test_sales_cannot_change_approved_order()
    test_sales_edit_sends_rejected_order_back_to_finance()
    test_photo_type_accepts_common_images_only()
    print("ok")
