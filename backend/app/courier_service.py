from __future__ import annotations

from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CourierOrder, CourierProvider, Customer

_MONTHS = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
)


def empty_bucket() -> dict:
    return {
        "order_count": 0,
        "company_count": 0,
        "customer_count": 0,
        "ongkir": 0.0,
        "toll": 0.0,
        "total": 0.0,
    }


def _add_bucket(bucket: dict, *, booked_by: str, ongkir: float, toll: float) -> None:
    bucket["order_count"] += 1
    if booked_by == "customer":
        bucket["customer_count"] += 1
    else:
        bucket["company_count"] += 1
    bucket["ongkir"] = round(bucket["ongkir"] + ongkir, 2)
    bucket["toll"] = round(bucket["toll"] + toll, 2)
    bucket["total"] = round(bucket["ongkir"] + bucket["toll"], 2)


def normalize_courier_amounts(booked_by: str, ongkir: float, toll: float) -> tuple[float, float]:
    """Pesanan customer tidak memakai biaya perusahaan. Selain itu nominal disimpan apa adanya."""
    if booked_by == "customer":
        return 0.0, 0.0
    return round(float(ongkir or 0), 2), round(float(toll or 0), 2)


def clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def normalize_provider_code(code: str) -> str:
    cleaned = "".join(ch for ch in code.upper() if ch.isalnum())
    return cleaned[:8]


def suggest_provider_code(name: str, taken: set[str]) -> str:
    letters = normalize_provider_code(name) or "KR"
    candidate = letters[:2]
    extra = 2
    while candidate in taken:
        extra += 1
        if extra <= len(letters):
            candidate = letters[:extra]
        else:
            candidate = f"{letters[:2]}{extra}"[:8]
        if extra > 30:
            break
    return candidate


def next_order_no(db: Session, code: str, on_date: date) -> str:
    prefix = f"{normalize_provider_code(code)}{on_date.strftime('%y%m%d')}"
    last = db.scalar(
        select(CourierOrder.order_no)
        .where(CourierOrder.order_no.like(f"{prefix}%"))
        .order_by(CourierOrder.order_no.desc())
        .limit(1)
    )
    counter = 1
    if last and last.startswith(prefix) and len(last) == len(prefix) + 4:
        try:
            counter = int(last[-4:]) + 1
        except ValueError:
            counter = 1
    return f"{prefix}{counter:04d}"


def _bounded_code(value: str | None, label: str) -> str | None:
    text = clean_optional_text(value)
    if text and len(text) > 64:
        raise HTTPException(status_code=400, detail=f"{label} maksimal 64 karakter.")
    return text


def prepare_order_stops(stops: list[tuple]) -> list[tuple[int, str, str | None]]:
    """Satu pengiriman boleh beberapa customer. Customer + nomor SO yang sama tidak boleh dobel."""
    if not stops:
        raise HTTPException(status_code=400, detail="Minimal satu customer pada pengiriman ini.")
    seen: set[tuple[int, str]] = set()
    prepared: list[tuple[int, str, str | None]] = []
    for row in stops:
        customer_id = row[0]
        so_number = row[1] if len(row) > 1 else None
        entity_code = row[2] if len(row) > 2 else None
        so = (so_number or "").strip()
        if not so:
            raise HTTPException(status_code=400, detail="Nomor SO wajib diisi untuk setiap customer.")
        key = (int(customer_id), so.casefold())
        if key in seen:
            raise HTTPException(
                status_code=400,
                detail="Customer dengan nomor SO yang sama tidak boleh duplikat pada pengiriman ini.",
            )
        seen.add(key)
        prepared.append((int(customer_id), so, _bounded_code(entity_code, "Kode entity")))
    return prepared


def prepare_stop_lines(items: list[tuple[str | None, float | None]]) -> list[tuple[str, float]]:
    lines: list[tuple[str, float]] = []
    for name, quantity in items:
        cleaned = (name or "").strip()
        if not cleaned:
            continue
        try:
            qty = float(quantity)
        except (TypeError, ValueError):
            qty = 0
        if qty <= 0:
            raise HTTPException(
                status_code=400,
                detail=f"Quantity barang '{cleaned}' harus lebih dari 0.",
            )
        lines.append((cleaned, round(qty, 3)))
    if not lines:
        raise HTTPException(
            status_code=400,
            detail="Setiap customer wajib memiliki minimal 1 barang.",
        )
    return lines


def assert_customer_exists(db: Session, customer_id: int) -> Customer:
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=400, detail="Customer tidak ditemukan")
    return customer


def _format_day(value: date) -> str:
    return f"{value.day} {_MONTHS[value.month]} {value.year}"


def period_of(value: date, group: str) -> tuple[str, str]:
    if group == "week":
        start = value - timedelta(days=value.weekday())
        end = start + timedelta(days=6)
        label = f"{start.day} {_MONTHS[start.month]} – {end.day} {_MONTHS[end.month]} {end.year}"
        return start.isoformat(), label
    if group == "month":
        return f"{value.year:04d}-{value.month:02d}", f"{_MONTHS[value.month]} {value.year}"
    return value.isoformat(), _format_day(value)


def _pack_providers(store: dict[int, dict], names: dict[int, str]) -> list[dict]:
    packed = []
    for provider_id in sorted(store, key=lambda item: names.get(item, "").lower()):
        packed.append(
            {
                "provider_id": provider_id,
                "provider_name": names.get(provider_id, ""),
                **store[provider_id],
            }
        )
    return packed


def build_usage(rows: list[dict], group: str) -> dict:
    names: dict[int, str] = {}
    overall: dict[int, dict] = {}
    overall_all = empty_bucket()
    periods: dict[str, dict] = {}
    labels: dict[str, str] = {}

    for row in rows:
        key, label = period_of(row["date"], group)
        labels[key] = label
        slot = periods.get(key)
        if slot is None:
            slot = {"providers": {}, "all": empty_bucket()}
            periods[key] = slot
        provider_id = int(row["provider_id"])
        names[provider_id] = row["provider_name"]
        ongkir = float(row["ongkir"] or 0)
        toll = float(row["toll"] or 0)
        booked_by = row["booked_by"]
        slot["providers"].setdefault(provider_id, empty_bucket())
        overall.setdefault(provider_id, empty_bucket())
        _add_bucket(slot["providers"][provider_id], booked_by=booked_by, ongkir=ongkir, toll=toll)
        _add_bucket(slot["all"], booked_by=booked_by, ongkir=ongkir, toll=toll)
        _add_bucket(overall[provider_id], booked_by=booked_by, ongkir=ongkir, toll=toll)
        _add_bucket(overall_all, booked_by=booked_by, ongkir=ongkir, toll=toll)

    period_rows = [
        {
            "key": key,
            "label": labels[key],
            "providers": _pack_providers(periods[key]["providers"], names),
            "all": periods[key]["all"],
        }
        for key in sorted(periods)
    ]
    return {
        "group": group,
        "providers": _pack_providers(overall, names),
        "all": overall_all,
        "periods": period_rows,
    }


def duplicate_external_message(provider_name: str) -> str:
    return f"Nomor order {provider_name} ini sudah tercatat."


def assert_provider_assignable(
    db: Session, provider_id: int, *, current_provider_id: int | None = None
) -> CourierProvider:
    provider = db.get(CourierProvider, provider_id)
    if not provider:
        raise HTTPException(status_code=400, detail="Penyedia tidak ditemukan")
    if not provider.is_active and provider_id != current_provider_id:
        raise HTTPException(status_code=400, detail="Penyedia tidak aktif")
    return provider
