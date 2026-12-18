from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.auth import require_api_access, require_permission
from app.courier_proofs import (
    MAX_PHOTOS,
    PHOTO_LABELS,
    ProofError,
    clean_caption,
    delete_photo_file,
    proof_path,
    remove_order_proofs,
    status_after_edit,
    store_image,
    validate_category,
)
from app.courier_service import (
    assert_customer_exists,
    assert_provider_assignable,
    build_usage,
    clean_optional_text,
    duplicate_external_message,
    next_order_no,
    normalize_courier_amounts,
    normalize_provider_code,
    prepare_order_stops,
    prepare_stop_lines,
    suggest_provider_code,
)
from app.db import get_db
from app.models import (
    CourierOrder,
    CourierOrderPhoto,
    CourierOrderStop,
    CourierOrderStopLine,
    CourierProvider,
    User,
)
from app.roles import Role
from app.schemas import (
    CourierApprovalAlert,
    CourierFinanceDecision,
    CourierOrderCreate,
    CourierOrderLineOut,
    CourierOrderOut,
    CourierOrderPhotoOut,
    CourierOrderStopOut,
    CourierProviderCreate,
    CourierProviderOut,
    CourierUsageOut,
)

router = APIRouter(prefix="/api", dependencies=[Depends(require_api_access)])


_FINANCE_ROLES = {Role.ADMIN.value, Role.FINANCE.value}

_ORDER_LOAD = (
    selectinload(CourierOrder.customer),
    selectinload(CourierOrder.provider),
    selectinload(CourierOrder.finance_reviewer),
    selectinload(CourierOrder.photos),
    selectinload(CourierOrder.stops).selectinload(CourierOrderStop.customer),
    selectinload(CourierOrder.stops).selectinload(CourierOrderStop.lines),
)


def _is_finance(user: User) -> bool:
    return user.role in _FINANCE_ROLES


def _load_order(db: Session, order_id: int) -> CourierOrder | None:
    return db.scalar(
        select(CourierOrder).options(*_ORDER_LOAD).where(CourierOrder.id == order_id)
    )


def _serialize_stops(obj: CourierOrder) -> list[CourierOrderStopOut]:
    stops = sorted(obj.stops or [], key=lambda stop: (stop.sort_order, stop.id))
    rows: list[CourierOrderStopOut] = []
    for stop in stops:
        customer = stop.customer
        rows.append(
            CourierOrderStopOut(
                id=stop.id,
                customer_id=stop.customer_id,
                customer_code=customer.code if customer else None,
                customer_name=customer.name if customer else None,
                so_number=stop.so_number,
                entity_code=stop.entity_code,
                items=[
                    CourierOrderLineOut(
                        id=line.id,
                        item_name=line.item_name,
                        quantity=float(line.quantity or 0),
                        sort_order=line.sort_order,
                    )
                    for line in sorted(stop.lines or [], key=lambda line: (line.sort_order, line.id))
                ],
                sort_order=stop.sort_order,
            )
        )
    return rows


def _serialize_photos(obj: CourierOrder) -> list[CourierOrderPhotoOut]:
    photos = sorted(obj.photos or [], key=lambda photo: (photo.created_at, photo.id))
    return [
        CourierOrderPhotoOut(
            id=photo.id,
            category=photo.category,
            category_label=PHOTO_LABELS.get(photo.category, photo.category),
            caption=photo.caption,
            original_name=photo.original_name,
            content_type=photo.content_type,
            size_bytes=photo.size_bytes,
            created_at=photo.created_at,
        )
        for photo in photos
    ]


def _serialize(obj: CourierOrder) -> CourierOrderOut:
    customer = obj.customer
    provider = obj.provider
    reviewer = obj.finance_reviewer
    stops = _serialize_stops(obj)
    photos = _serialize_photos(obj)
    first = stops[0] if stops else None
    ongkir = float(obj.ongkir or 0)
    toll = float(obj.toll or 0)
    return CourierOrderOut(
        id=obj.id,
        order_no=obj.order_no,
        date=obj.date,
        provider_id=obj.provider_id,
        provider_name=provider.name if provider else "",
        booked_by=obj.booked_by,
        customer_id=first.customer_id if first else obj.customer_id,
        customer_code=(first.customer_code if first else None) or (customer.code if customer else None),
        customer_name=(first.customer_name if first else None) or (customer.name if customer else None),
        stops=stops,
        external_order_no=obj.external_order_no,
        vehicle_plate=obj.vehicle_plate,
        driver_name=obj.driver_name,
        ongkir=ongkir,
        toll=toll,
        total=round(ongkir + toll, 2),
        remarks=obj.remarks,
        finance_status=obj.finance_status or "pending",
        finance_note=obj.finance_note,
        finance_reviewed_at=obj.finance_reviewed_at,
        finance_reviewed_by_name=reviewer.full_name if reviewer else None,
        photos=photos,
        photo_count=len(photos),
        created_at=obj.created_at,
    )


def _filtered_query(
    date_from: date | None,
    date_to: date | None,
    provider_id: int | None,
    booked_by: str | None,
    customer_id: int | None,
    finance_status: str | None,
):
    stmt = select(CourierOrder).options(*_ORDER_LOAD)
    if date_from is not None:
        stmt = stmt.where(CourierOrder.date >= date_from)
    if date_to is not None:
        stmt = stmt.where(CourierOrder.date <= date_to)
    if provider_id is not None:
        stmt = stmt.where(CourierOrder.provider_id == provider_id)
    if booked_by:
        stmt = stmt.where(CourierOrder.booked_by == booked_by)
    if finance_status:
        stmt = stmt.where(CourierOrder.finance_status == finance_status)
    if customer_id is not None:
        stmt = stmt.where(
            or_(
                CourierOrder.customer_id == customer_id,
                CourierOrder.stops.any(CourierOrderStop.customer_id == customer_id),
            )
        )
    return stmt.order_by(CourierOrder.date.desc(), CourierOrder.id.desc())


def _assert_sales_can_change(obj: CourierOrder, user: User) -> None:
    if obj.finance_status == "approved" and not _is_finance(user):
        raise HTTPException(
            status_code=403,
            detail="Order sudah disetujui finance dan tidak bisa diubah. Minta finance membatalkan persetujuan jika perlu koreksi.",
        )


def _require_finance(user: User) -> None:
    if not _is_finance(user):
        raise HTTPException(
            status_code=403,
            detail="Hanya Finance atau Admin yang dapat meninjau order kurir.",
        )


def _clean_finance_note(note: str | None, *, required: bool) -> str | None:
    text = (note or "").strip()
    if required and len(text) < 3:
        raise HTTPException(status_code=400, detail="Isi alasan penolakan, minimal 3 karakter.")
    if len(text) > 500:
        raise HTTPException(status_code=400, detail="Catatan finance maksimal 500 karakter.")
    return text or None


def _mark_reviewed(obj: CourierOrder, user: User, status: str, note: str | None) -> None:
    obj.finance_status = status
    obj.finance_note = note
    obj.finance_reviewed_at = datetime.now(timezone.utc)
    obj.finance_reviewed_by = user.id


def _stop_rows(payload: CourierOrderCreate) -> list[tuple]:
    return [
        (stop.customer_id, stop.so_number, stop.entity_code)
        for stop in payload.stops
    ]


def _replace_stops(db: Session, obj: CourierOrder, payload: CourierOrderCreate) -> None:
    prepared = prepare_order_stops(_stop_rows(payload))
    for customer_id, _so_number, _entity_code in prepared:
        assert_customer_exists(db, customer_id)
    obj.customer_id = prepared[0][0]
    obj.stops.clear()
    db.flush()
    for index, (customer_id, so_number, entity_code) in enumerate(prepared):
        lines = prepare_stop_lines(
            [(item.item_name, item.quantity) for item in payload.stops[index].items]
        )
        stop = CourierOrderStop(
            customer_id=customer_id,
            so_number=so_number,
            entity_code=entity_code,
            sort_order=index,
        )
        for line_index, (item_name, quantity) in enumerate(lines):
            stop.lines.append(
                CourierOrderStopLine(
                    item_name=item_name,
                    quantity=quantity,
                    sort_order=line_index,
                )
            )
        obj.stops.append(stop)


def _apply_payload(obj: CourierOrder, payload: CourierOrderCreate) -> None:
    ongkir, toll = normalize_courier_amounts(payload.booked_by, payload.ongkir, payload.toll)
    obj.date = payload.date
    obj.provider_id = payload.provider_id
    obj.booked_by = payload.booked_by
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
        if "uq_courier_order_stops_customer_so" in message:
            raise HTTPException(
                status_code=400,
                detail="Customer dengan nomor SO yang sama tidak boleh duplikat pada pengiriman ini.",
            ) from exc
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
    finance_status: str | None = Query(default=None, pattern=r"^(pending|approved|rejected)$"),
    customer_id: int | None = None,
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        _filtered_query(date_from, date_to, provider_id, booked_by, customer_id, finance_status)
    ).all()
    return [_serialize(row) for row in rows]


@router.get(
    "/courier-orders/approval-alert",
    response_model=CourierApprovalAlert,
    dependencies=[Depends(require_permission("courier_orders:read"))],
)
def courier_approval_alert(db: Session = Depends(get_db)):
    pending = db.scalar(
        select(func.count())
        .select_from(CourierOrder)
        .where(CourierOrder.finance_status == "pending")
    )
    return CourierApprovalAlert(pending=int(pending or 0))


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
    finance_status: str | None = Query(default=None, pattern=r"^(pending|approved|rejected)$"),
    customer_id: int | None = None,
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        _filtered_query(date_from, date_to, provider_id, booked_by, customer_id, finance_status)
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
    provider = assert_provider_assignable(db, payload.provider_id)
    first_customer = prepare_order_stops(_stop_rows(payload))[0][0]
    obj = CourierOrder(
        order_no=next_order_no(db, provider.code, payload.date),
        customer_id=first_customer,
        finance_status="pending",
    )
    _apply_payload(obj, payload)
    db.add(obj)
    _replace_stops(db, obj, payload)
    _commit(db, provider.name)
    saved = _load_order(db, obj.id)
    return _serialize(saved)


@router.put(
    "/courier-orders/{order_id}",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def update_courier_order(
    order_id: int,
    payload: CourierOrderCreate,
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    _assert_sales_can_change(obj, user)
    provider = assert_provider_assignable(
        db, payload.provider_id, current_provider_id=obj.provider_id
    )
    previous = obj.finance_status
    _apply_payload(obj, payload)
    _replace_stops(db, obj, payload)
    nxt = status_after_edit(previous, actor_is_finance=_is_finance(user))
    if nxt != previous:
        obj.finance_status = nxt
        obj.finance_reviewed_at = None
        obj.finance_reviewed_by = None
    _commit(db, provider.name)
    return _serialize(_load_order(db, order_id))


@router.delete(
    "/courier-orders/{order_id}",
    status_code=204,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def delete_courier_order(
    order_id: int,
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    _assert_sales_can_change(obj, user)
    stored = [(photo.order_id, photo.stored_name) for photo in obj.photos]
    db.delete(obj)
    db.commit()
    for photo_order_id, stored_name in stored:
        delete_photo_file(photo_order_id, stored_name)
    remove_order_proofs(order_id)


@router.post(
    "/courier-orders/{order_id}/photos",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
async def upload_courier_photos(
    order_id: int,
    files: list[UploadFile] = File(...),
    category: str = Form("lain_lain"),
    caption: str | None = Form(None),
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    _assert_sales_can_change(obj, user)
    if not files:
        raise HTTPException(status_code=400, detail="Pilih minimal satu foto.")
    try:
        kind = validate_category(category)
        note = clean_caption(caption)
    except ProofError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if len(obj.photos) + len(files) > MAX_PHOTOS:
        raise HTTPException(
            status_code=400,
            detail=f"Satu order paling banyak {MAX_PHOTOS} foto.",
        )
    stored: list[tuple[str, CourierOrderPhoto]] = []
    try:
        for upload in files:
            data = await upload.read()
            try:
                stored_name, content_type, size_bytes, original_name = store_image(
                    order_id, data, upload.filename
                )
            except ProofError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            photo = CourierOrderPhoto(
                category=kind,
                caption=note,
                original_name=original_name,
                stored_name=stored_name,
                content_type=content_type,
                size_bytes=size_bytes,
                uploaded_by=user.id,
            )
            obj.photos.append(photo)
            stored.append((stored_name, photo))
        db.commit()
    except HTTPException:
        db.rollback()
        for stored_name, _photo in stored:
            delete_photo_file(order_id, stored_name)
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        for stored_name, _photo in stored:
            delete_photo_file(order_id, stored_name)
        raise HTTPException(status_code=400, detail="Foto gagal disimpan.") from exc
    return _serialize(_load_order(db, order_id))


@router.get(
    "/courier-orders/{order_id}/photos/{photo_id}",
    dependencies=[Depends(require_permission("courier_orders:read"))],
)
def get_courier_photo(order_id: int, photo_id: int, db: Session = Depends(get_db)):
    photo = db.scalar(
        select(CourierOrderPhoto).where(
            CourierOrderPhoto.id == photo_id,
            CourierOrderPhoto.order_id == order_id,
        )
    )
    if not photo:
        raise HTTPException(status_code=404, detail="Foto tidak ditemukan")
    try:
        path = proof_path(order_id, photo.stored_name)
    except ProofError as exc:
        raise HTTPException(status_code=404, detail="Foto tidak ditemukan") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Berkas foto tidak ditemukan")
    return FileResponse(path, media_type=photo.content_type)


@router.delete(
    "/courier-orders/{order_id}/photos/{photo_id}",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def delete_courier_photo(
    order_id: int,
    photo_id: int,
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    _assert_sales_can_change(obj, user)
    photo = next((item for item in obj.photos if item.id == photo_id), None)
    if not photo:
        raise HTTPException(status_code=404, detail="Foto tidak ditemukan")
    stored_name = photo.stored_name
    db.delete(photo)
    db.commit()
    delete_photo_file(order_id, stored_name)
    return _serialize(_load_order(db, order_id))


@router.post(
    "/courier-orders/{order_id}/finance-approve",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def finance_approve_courier_order(
    order_id: int,
    payload: CourierFinanceDecision | None = None,
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    _require_finance(user)
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    if obj.finance_status == "approved":
        raise HTTPException(status_code=400, detail="Order sudah disetujui.")
    if not obj.photos:
        raise HTTPException(
            status_code=400,
            detail="Unggah minimal satu foto bukti sebelum disetujui.",
        )
    note = _clean_finance_note(payload.note if payload else None, required=False)
    _mark_reviewed(obj, user, "approved", note)
    db.commit()
    return _serialize(_load_order(db, order_id))


@router.post(
    "/courier-orders/{order_id}/finance-reject",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def finance_reject_courier_order(
    order_id: int,
    payload: CourierFinanceDecision,
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    _require_finance(user)
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    if obj.finance_status == "approved":
        raise HTTPException(
            status_code=400,
            detail="Batalkan persetujuan dulu sebelum menolak order.",
        )
    note = _clean_finance_note(payload.note, required=True)
    _mark_reviewed(obj, user, "rejected", note)
    db.commit()
    return _serialize(_load_order(db, order_id))


@router.post(
    "/courier-orders/{order_id}/finance-reopen",
    response_model=CourierOrderOut,
    dependencies=[Depends(require_permission("courier_orders:write"))],
)
def finance_reopen_courier_order(
    order_id: int,
    payload: CourierFinanceDecision | None = None,
    user: User = Depends(require_permission("courier_orders:write")),
    db: Session = Depends(get_db),
):
    _require_finance(user)
    obj = _load_order(db, order_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Order kurir tidak ditemukan")
    if obj.finance_status != "approved":
        raise HTTPException(status_code=400, detail="Order belum disetujui.")
    note = _clean_finance_note(payload.note if payload else None, required=False)
    obj.finance_status = "pending"
    obj.finance_note = note
    obj.finance_reviewed_at = None
    obj.finance_reviewed_by = None
    db.commit()
    return _serialize(_load_order(db, order_id))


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
