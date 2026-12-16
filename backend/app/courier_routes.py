from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.auth import require_api_access, require_permission
from app.courier_service import (
    assert_customer_exists,
    assert_provider_assignable,
    build_usage,
    clean_optional_text,
    duplicate_external_message,
    next_order_no,
    normalize_courier_amounts,
    normalize_provider_code,
    suggest_provider_code,
)
from app.db import get_db
from app.models import CourierOrder, CourierProvider
from app.schemas import (
    CourierOrderCreate,
    CourierOrderOut,
    CourierProviderCreate,
    CourierProviderOut,
    CourierUsageOut,
)

router = APIRouter(prefix="/api", dependencies=[Depends(require_api_access)])


def _load_order(db: Session, order_id: int) -> CourierOrder | None:
    return db.scalar(
        select(CourierOrder)
        .options(selectinload(CourierOrder.customer), selectinload(CourierOrder.provider))
        .where(CourierOrder.id == order_id)
    )


def _serialize(obj: CourierOrder) -> CourierOrderOut:
    customer = obj.customer
    provider = obj.provider
    ongkir = float(obj.ongkir or 0)
    toll = float(obj.toll or 0)
    return CourierOrderOut(
        id=obj.id,
        order_no=obj.order_no,
        date=obj.date,
        provider_id=obj.provider_id,
        provider_name=provider.name if provider else "",
        booked_by=obj.booked_by,
        customer_id=obj.customer_id,
        customer_code=customer.code if customer else None,
        customer_name=customer.name if customer else None,
        external_order_no=obj.external_order_no,
        vehicle_plate=obj.vehicle_plate,
        driver_name=obj.driver_name,
        ongkir=ongkir,
        toll=toll,
        total=round(ongkir + toll, 2),
        remarks=obj.remarks,
        created_at=obj.created_at,
    )


def _filtered_query(
    date_from: date | None,
    date_to: date | None,
    provider_id: int | None,
    booked_by: str | None,
    customer_id: int | None,
):
    stmt = select(CourierOrder).options(
        selectinload(CourierOrder.customer), selectinload(CourierOrder.provider)
    )
    if date_from is not None:
        stmt = stmt.where(CourierOrder.date >= date_from)
    if date_to is not None:
        stmt = stmt.where(CourierOrder.date <= date_to)
    if provider_id is not None:
        stmt = stmt.where(CourierOrder.provider_id == provider_id)
    if booked_by:
        stmt = stmt.where(CourierOrder.booked_by == booked_by)
    if customer_id is not None:
        stmt = stmt.where(CourierOrder.customer_id == customer_id)
    return stmt.order_by(CourierOrder.date.desc(), CourierOrder.id.desc())


def _apply_payload(obj: CourierOrder, payload: CourierOrderCreate) -> None:
    ongkir, toll = normalize_courier_amounts(payload.booked_by, payload.ongkir, payload.toll)
    obj.date = payload.date
    obj.provider_id = payload.provider_id
    obj.booked_by = payload.booked_by
    obj.customer_id = payload.customer_id
    obj.external_order_no = clean_optional_text(payload.external_order_no)
    plate = clean_optional_text(payload.vehicle_plate)
    obj.vehicle_plate = plate.upper() if plate else None
    obj.driver_name = clean_optional_text(payload.driver_name)
    obj.ongkir = ongkir
    obj.toll = toll
    obj.remarks = clean_optional_text(payload.remarks)


def _commit(db: Session, provider_name: str) -> None:
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        message = str(exc).lower()
        if "uq_courier_orders_provider_external" in message or "external_order_no" in message:
            raise HTTPException(status_code=409, detail=duplicate_external_message(provider_name)) from exc
        if "ck_courier_orders_customer_booking" in message:
            raise HTTPException(
                status_code=400,
                detail="Order yang dipesan customer tidak boleh berisi ongkir atau tol.",
            ) from exc
        raise


@router.get(
    "/courier-orders",
    response_model=list[CourierOrderOut],
    dependencies=[Depends(require_permission("courier_orders:read"))],
)
def list_courier_orders(
    date_from: date | None = None,
    date_to: date | None = None,
    provider_id: int | None = None,
    booked_by: str | None = Query(default=None, pattern=r"^(company|customer)$"),
    customer_id: int | None = None,
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        _filtered_query(date_from, date_to, provider_id, booked_by, customer_id)
    ).all()
    return [_serialize(row) for row in rows]


@router.get(
    "/courier-orders/summary",
    response_model=CourierUsageOut,
    dependencies=[Depends(require_permission("courier_orders:read"))],
)
def courier_order_summary(
    group: str = Query(default="day", pattern=r"^(day|week|month)$"),
    date_from: date | None = None,
    date_to: date | None = None,
    provider_id: int | None = None,
    booked_by: str | None = Query(default=None, pattern=r"^(company|customer)$"),
    customer_id: int | None = None,
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        _filtered_query(date_from, date_to, provider_id, booked_by, customer_id)
    ).all()
    payload = [
        {
            "date": row.date,
            "provider_id": row.provider_id,
            "provider_name": row.provider.name if row.provider else "",
            "booked_by": row.booked_by,
            "ongkir": float(row.ongkir or 0),
            "toll": float(row.toll or 0),
        }
        for row in rows
    ]
    return build_usage(payload, group)


@router.get(
    "/courier-orders/{order_id}",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:read"))],
)
def get_courier_order(order_id: int, db: Session = Depends(get_db)):
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    return _serialize(obj)


@router.post(
    "/courier-orders",
    response_model=CourierOrderOut,
    status_code=201,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def create_courier_order(payload: CourierOrderCreate, db: Session = Depends(get_db)):
    assert_customer_exists(db, payload.customer_id)
    provider = assert_provider_assignable(db, payload.provider_id)
    obj = CourierOrder(order_no=next_order_no(db, provider.code, payload.date))
    _apply_payload(obj, payload)
    db.add(obj)
    _commit(db, provider.name)
    saved = _load_order(db, obj.id)
    return _serialize(saved)


@router.put(
    "/courier-orders/{order_id}",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def update_courier_order(order_id: int, payload: CourierOrderCreate, db: Session = Depends(get_db)):
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    assert_customer_exists(db, payload.customer_id)
    provider = assert_provider_assignable(
        db, payload.provider_id, current_provider_id=obj.provider_id
    )
    _apply_payload(obj, payload)
    _commit(db, provider.name)
    return _serialize(_load_order(db, order_id))


@router.delete(
    "/courier-orders/{order_id}",
    status_code=204,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def delete_courier_order(order_id: int, db: Session = Depends(get_db)):
    obj = db.get(CourierOrder, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    db.delete(obj)
    db.commit()


def _provider_fields(
    db: Session, payload: CourierProviderCreate, *, exclude_id: int | None = None
) -> tuple[str, str]:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Nama penyedia wajib diisi")
    same_name = db.scalar(
        select(CourierProvider).where(func.lower(CourierProvider.name) == name.lower())
    )
    if same_name and same_name.id != exclude_id:
        raise HTTPException(status_code=409, detail="Nama penyedia sudah ada")
    taken = {
        row.code
        for row in db.scalars(select(CourierProvider)).all()
        if row.id != exclude_id
    }
    raw_code = clean_optional_text(payload.code)
    if raw_code:
        code = normalize_provider_code(raw_code)
        if len(code) < 2:
            raise HTTPException(status_code=400, detail="Kode penyedia minimal 2 huruf atau angka")
        if code in taken:
            raise HTTPException(status_code=409, detail="Kode penyedia sudah dipakai")
    else:
        code = suggest_provider_code(name, taken)
    return name, code


@router.get(
    "/courier-providers",
    response_model=list[CourierProviderOut],
    dependencies=[Depends(require_permission("courier_providers:read"))],
)
def list_courier_providers(db: Session = Depends(get_db)):
    return db.scalars(select(CourierProvider).order_by(CourierProvider.name.asc())).all()


@router.post(
    "/courier-providers",
    response_model=CourierProviderOut,
    status_code=201,
    dependencies=[Depends(require_permission("courier_providers:write"))],
)
def create_courier_provider(payload: CourierProviderCreate, db: Session = Depends(get_db)):
    name, code = _provider_fields(db, payload)
    obj = CourierProvider(name=name, code=code, is_active=payload.is_active)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.put(
    "/courier-providers/{provider_id}",
    response_model=CourierProviderOut,
    dependencies=[Depends(require_permission("courier_providers:write"))],
)
def update_courier_provider(
    provider_id: int, payload: CourierProviderCreate, db: Session = Depends(get_db)
):
    obj = db.get(CourierProvider, provider_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Penyedia tidak ditemukan")
    name, code = _provider_fields(db, payload, exclude_id=provider_id)
    obj.name = name
    obj.code = code
    obj.is_active = payload.is_active
    db.commit()
    db.refresh(obj)
    return obj


@router.delete(
    "/courier-providers/{provider_id}",
    status_code=204,
    dependencies=[Depends(require_permission("courier_providers:write"))],
)
def delete_courier_provider(provider_id: int, db: Session = Depends(get_db)):
    obj = db.get(CourierProvider, provider_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Penyedia tidak ditemukan")
    in_use = db.scalar(
        select(func.count()).select_from(CourierOrder).where(CourierOrder.provider_id == provider_id)
    )
    if in_use:
        raise HTTPException(
            status_code=409,
            detail="Penyedia masih dipakai di order. Nonaktifkan jika tidak ingin dipilih lagi.",
        )
    db.delete(obj)
    db.commit()
