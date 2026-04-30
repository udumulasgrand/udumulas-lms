"""
Internal bookings router. Staff/admin manage all bookings (walk-in + agency).
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, date

from ..database import get_db
from ..models import (Booking, BookingStatus, BookingSource, Customer,
                      Room, RoomType, Checkin, CheckinStatus)
from ..auth import get_current_user, require_admin
from ..services.audit_service import log_audit

router = APIRouter(prefix="/api/bookings", tags=["bookings"])


def _to_dict(b: Booking) -> dict:
    return {
        "booking_id": b.booking_id,
        "booking_ref": b.booking_ref,
        "source": b.source.value if hasattr(b.source, "value") else b.source,
        "agency_id": b.agency_id,
        "agency_name": b.agency.name if b.agency else None,
        "agency_booking_ref": b.agency_booking_ref,
        "customer_id": b.customer_id,
        "guest_name": b.guest_name,
        "guest_phone": b.guest_phone,
        "guest_email": b.guest_email,
        "room_id": b.room_id,
        "room_number": b.room.room_number if b.room else None,
        "room_type_requested": (b.room_type_requested.value
                                if hasattr(b.room_type_requested, "value")
                                else b.room_type_requested),
        "checkin_date": b.checkin_date.isoformat(),
        "checkout_date": b.checkout_date.isoformat(),
        "nights": b.nights,
        "adults": b.adults, "children": b.children,
        "tariff_per_night": float(b.tariff_per_night),
        "total_amount": float(b.total_amount),
        "commission_amount": float(b.commission_amount or 0),
        "payment_status": b.payment_status,
        "status": b.status.value if hasattr(b.status, "value") else b.status,
        "cancelled_at": b.cancelled_at.isoformat() if b.cancelled_at else None,
        "cancellation_reason": b.cancellation_reason,
        "special_requests": b.special_requests,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "checkin_id": b.checkin.checkin_id if b.checkin else None,
    }


@router.get("")
def list_bookings(
    status: Optional[str] = None,
    source: Optional[str] = None,
    agency_id: Optional[int] = None,
    search: Optional[str] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    page: int = 1, limit: int = 50,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    q = db.query(Booking)
    if status:
        q = q.filter(Booking.status == status)
    if source:
        q = q.filter(Booking.source == source)
    if agency_id:
        q = q.filter(Booking.agency_id == agency_id)
    if from_date:
        q = q.filter(Booking.checkin_date >= from_date)
    if to_date:
        q = q.filter(Booking.checkin_date <= to_date)
    if search:
        like = f"%{search}%"
        q = q.filter(or_(
            Booking.guest_name.ilike(like),
            Booking.guest_phone.like(like),
            Booking.booking_ref.like(like),
            Booking.agency_booking_ref.like(like),
        ))
    total = q.count()
    rows = (q.order_by(Booking.created_at.desc())
            .offset(max(0, page - 1) * limit)
            .limit(min(limit, 200))
            .all())
    return {"total": total, "page": page, "data": [_to_dict(b) for b in rows]}


@router.get("/upcoming-arrivals")
def upcoming_arrivals(days: int = 7, db: Session = Depends(get_db),
                      current_user=Depends(get_current_user)):
    today = date.today()
    end = today
    from datetime import timedelta
    end = today + timedelta(days=max(1, min(days, 60)))
    rows = (db.query(Booking)
            .filter(Booking.status.in_([BookingStatus.confirmed, BookingStatus.pending]),
                    Booking.checkin_date >= today,
                    Booking.checkin_date <= end)
            .order_by(Booking.checkin_date)
            .all())
    return [_to_dict(b) for b in rows]


@router.get("/{booking_id}")
def get_booking(booking_id: int, db: Session = Depends(get_db),
                current_user=Depends(get_current_user)):
    b = db.query(Booking).filter(Booking.booking_id == booking_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Booking not found")
    return _to_dict(b)


class StaffBookingCreate(BaseModel):
    guest_name: str
    guest_phone: str
    guest_email: Optional[str] = None
    room_type: str
    checkin_date: date
    checkout_date: date
    adults: int = 1
    children: int = 0
    tariff_per_night: float
    special_requests: Optional[str] = None
    payment_status: str = "unpaid"


@router.post("", status_code=201)
def staff_create_booking(body: StaffBookingCreate, request: Request,
                         db: Session = Depends(get_db),
                         current_user=Depends(get_current_user)):
    """Staff creates a direct booking (phone reservation, walk-in for tomorrow, etc.)."""
    if body.checkout_date <= body.checkin_date:
        raise HTTPException(status_code=400, detail="checkout_date must be after checkin_date")
    if body.room_type not in [t.value for t in RoomType]:
        raise HTTPException(status_code=400, detail="Invalid room_type")

    nights = (body.checkout_date - body.checkin_date).days
    total = round(body.tariff_per_night * nights, 2)

    today = datetime.utcnow()
    prefix = f"UDM-{today.strftime('%Y%m')}-"
    last = (db.query(Booking).filter(Booking.booking_ref.like(prefix + "%"))
            .order_by(Booking.booking_id.desc()).first())
    seq = 1
    if last:
        try:
            seq = int(last.booking_ref.split("-")[-1]) + 1
        except Exception:
            seq = (last.booking_id or 0) + 1
    booking_ref = f"{prefix}{seq:04d}"

    b = Booking(
        booking_ref=booking_ref,
        source=BookingSource.direct,
        guest_name=body.guest_name,
        guest_phone=body.guest_phone,
        guest_email=body.guest_email,
        room_type_requested=RoomType(body.room_type),
        checkin_date=body.checkin_date,
        checkout_date=body.checkout_date,
        nights=nights,
        adults=body.adults, children=body.children,
        tariff_per_night=body.tariff_per_night,
        total_amount=total,
        payment_status=body.payment_status,
        status=BookingStatus.confirmed,
        special_requests=body.special_requests,
        created_by_user_id=current_user.user_id,
    )
    db.add(b)
    db.commit()
    db.refresh(b)

    log_audit(db, "booking.created",
              actor_user_id=current_user.user_id, actor_username=current_user.username,
              entity_type="booking", entity_id=b.booking_id,
              ip_address=request.client.host if request.client else None)
    return _to_dict(b)


@router.put("/{booking_id}/cancel")
def cancel_booking(booking_id: int, body: dict, request: Request,
                   db: Session = Depends(get_db),
                   current_user=Depends(get_current_user)):
    b = db.query(Booking).filter(Booking.booking_id == booking_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Booking not found")
    if b.status in [BookingStatus.cancelled, BookingStatus.completed,
                     BookingStatus.checked_in, BookingStatus.no_show]:
        raise HTTPException(status_code=400,
                            detail=f"Cannot cancel a booking in status: {b.status.value}")
    b.status = BookingStatus.cancelled
    b.cancelled_at = datetime.utcnow()
    b.cancellation_reason = body.get("reason", "Cancelled by staff")
    db.commit()

    log_audit(db, "booking.cancelled",
              actor_user_id=current_user.user_id, actor_username=current_user.username,
              entity_type="booking", entity_id=b.booking_id,
              details={"reason": b.cancellation_reason},
              ip_address=request.client.host if request.client else None)

    # If from agency, queue cancellation webhook
    if b.agency_id and b.agency:
        from ..services.webhook_service import queue_webhook
        queue_webhook(db, b.agency, b, "booking.cancelled")
    return _to_dict(b)
