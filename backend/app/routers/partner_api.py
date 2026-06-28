"""
═══════════════════════════════════════════════════════════════════════
  PARTNER PUBLIC API — /api/partner/v1/*
═══════════════════════════════════════════════════════════════════════

Once an admin creates an agency in /api/agencies, that agency receives an
api_key + api_secret. They send those on EVERY request as headers:

    X-API-Key:    lms_pk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    X-API-Secret: lms_sk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

Endpoints exposed to partners:

    GET    /api/partner/v1/me                  - Verify creds, see config
    GET    /api/partner/v1/availability        - Check available rooms by date+type
    GET    /api/partner/v1/rates               - Get current rates (with their markup)
    POST   /api/partner/v1/bookings            - Create a new booking
    GET    /api/partner/v1/bookings            - List THIS agency's bookings
    GET    /api/partner/v1/bookings/{ref}      - Get one booking
    POST   /api/partner/v1/bookings/{ref}/cancel - Cancel a booking

All responses include:
    X-Request-Id (echoed if sent, else generated) for correlation.

Rate limiting & quotas honored from agency config (daily_booking_limit, etc.).
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_
from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List
from datetime import date
from decimal import Decimal
import re, uuid

from ..database import get_db
from ..models import (Agency, AgencyApiCall, Booking, BookingStatus, BookingSource,
                      Customer, Room, RoomType, RoomStatus, IDType, Setting,
                      Checkin, CheckinStatus)
from ..partner_auth import get_agency, log_agency_response
from ..services.audit_service import log_audit
from ..timezone import now_ist, today_ist
from ..services.webhook_service import queue_webhook

router = APIRouter(prefix="/api/partner/v1", tags=["partner-api"])


# ─── Helpers ───────────────────────────────────────────────────────────
def _get_setting(db: Session, key: str, default: str = "") -> str:
    s = db.query(Setting).filter(Setting.setting_key == key).first()
    return s.setting_value if s else default


def _tariff_for_room_type(db: Session, room_type: str) -> float:
    key_map = {
        "deluxe_ac": "tariff_deluxe_ac",
        "ac": "tariff_ac",
        "non_ac": "tariff_non_ac",
        "house": "tariff_house",
    }
    raw = _get_setting(db, key_map.get(room_type, ""), "0")
    try:
        return float(raw)
    except ValueError:
        return 0.0


def _apply_markup(base: float, markup_pct: float) -> float:
    return round(base * (1 + (markup_pct or 0) / 100), 2)


def _rooms_available_for_dates(db: Session, room_type: str,
                               checkin_dt: date, checkout_dt: date) -> List[Room]:
    """Return rooms of given type with no booking/check-in conflict.

    Operational rule: partner availability must also respect rooms that staff
    marked Maintenance/Blocked, and current walk-in check-ins that may not have
    an agency Booking row.
    """
    rooms = (db.query(Room)
             .filter(Room.room_type == room_type, Room.is_active == True)
             .all())
    if not rooms:
        return []

    # A booking conflicts if its date range overlaps requested range AND status
    # is still operationally active.
    busy_room_ids = {
        r[0] for r in db.query(Booking.room_id).filter(
            Booking.room_id.isnot(None),
            Booking.status.in_([BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.pending]),
            Booking.checkin_date < checkout_dt,
            Booking.checkout_date > checkin_dt,
        ).all() if r[0] is not None
    }

    # Walk-in/active check-ins are another source of occupancy and must block
    # availability when their stay overlaps the requested date window.
    busy_room_ids.update({
        r[0] for r in db.query(Checkin.room_id).filter(
            Checkin.room_id.isnot(None),
            Checkin.status == CheckinStatus.active,
            func.date(Checkin.checkin_datetime) < checkout_dt.isoformat(),
            or_(
                Checkin.expected_checkout.is_(None),
                func.date(Checkin.expected_checkout) > checkin_dt.isoformat(),
            ),
        ).all() if r[0] is not None
    })

    closed_statuses = {RoomStatus.maintenance, RoomStatus.blocked}
    return [
        r for r in rooms
        if r.room_id not in busy_room_ids and r.status not in closed_statuses
    ]


def _next_booking_ref(db: Session) -> str:
    today = now_ist()
    prefix = f"UDM-{today.strftime('%Y%m')}-"
    last = (db.query(Booking)
            .filter(Booking.booking_ref.like(prefix + "%"))
            .order_by(Booking.booking_id.desc())
            .first())
    seq = 1
    if last:
        try:
            seq = int(last.booking_ref.split("-")[-1]) + 1
        except (ValueError, IndexError):
            seq = (last.booking_id or 0) + 1
    return f"{prefix}{seq:04d}"


def _booking_response(b: Booking) -> dict:
    return {
        "booking_ref": b.booking_ref,
        "agency_booking_ref": b.agency_booking_ref,
        "status": b.status.value if hasattr(b.status, "value") else b.status,
        "guest": {
            "name": b.guest_name,
            "phone": b.guest_phone,
            "email": b.guest_email,
        },
        "stay": {
            "checkin_date": b.checkin_date.isoformat(),
            "checkout_date": b.checkout_date.isoformat(),
            "nights": b.nights,
            "adults": b.adults,
            "children": b.children,
            "room_type": (b.room_type_requested.value
                          if hasattr(b.room_type_requested, "value")
                          else b.room_type_requested),
            "room_number": b.room.room_number if b.room else None,
        },
        "pricing": {
            "tariff_per_night": float(b.tariff_per_night),
            "total_amount": float(b.total_amount),
            "commission_amount": float(b.commission_amount or 0),
            "currency": "INR",
            "payment_status": b.payment_status,
        },
        "special_requests": b.special_requests,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "updated_at": b.updated_at.isoformat() if b.updated_at else None,
    }


# ─── Schemas ───────────────────────────────────────────────────────────
class GuestInfo(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    phone: str
    email: Optional[EmailStr] = None
    id_type: Optional[str] = "aadhar"
    id_number: Optional[str] = None

    @validator("phone")
    def _phone_check(cls, v):
        v = re.sub(r"\D", "", v)
        if len(v) < 10:
            raise ValueError("phone must contain at least 10 digits")
        return v[-10:]  # use last 10


class CreateBookingRequest(BaseModel):
    agency_booking_ref: str = Field(..., min_length=1, max_length=60,
                                    description="Your own ref id; must be unique per agency")
    room_type: str = Field(..., description="deluxe_ac | ac | non_ac | house")
    checkin_date: date
    checkout_date: date
    adults: int = Field(default=1, ge=1, le=10)
    children: int = Field(default=0, ge=0, le=10)
    guest: GuestInfo
    special_requests: Optional[str] = None
    payment_status: str = Field(default="unpaid",
                                description="unpaid | prepaid | partial")

    @validator("room_type")
    def _rt(cls, v):
        if v not in ("deluxe_ac", "ac", "non_ac", "house"):
            raise ValueError("invalid room_type")
        return v

    @validator("checkout_date")
    def _co(cls, v, values):
        ci = values.get("checkin_date")
        if ci and v <= ci:
            raise ValueError("checkout_date must be after checkin_date")
        return v


class CancelBookingRequest(BaseModel):
    reason: Optional[str] = "Cancelled by partner"


# ─── Endpoints ─────────────────────────────────────────────────────────
@router.get("/me")
def whoami(request: Request, db: Session = Depends(get_db),
           agency: Agency = Depends(get_agency)):
    res = {
        "agency_id": agency.agency_id,
        "name": agency.name,
        "code": agency.code,
        "status": agency.status.value if hasattr(agency.status, "value") else agency.status,
        "config": {
            "commission_pct": float(agency.commission_pct or 0),
            "rate_markup_pct": float(agency.rate_markup_pct or 0),
            "allowed_room_types": (agency.allowed_room_types or "").split(","),
            "max_advance_days": agency.max_advance_days,
            "daily_booking_limit": agency.daily_booking_limit,
        },
        "stats": {
            "total_bookings": agency.total_bookings,
            "total_revenue": float(agency.total_revenue or 0),
        },
    }
    log_agency_response(request, db, 200)
    return res


@router.get("/availability")
def check_availability(request: Request,
                       checkin_date: date = Query(...),
                       checkout_date: date = Query(...),
                       room_type: Optional[str] = None,
                       db: Session = Depends(get_db),
                       agency: Agency = Depends(get_agency)):
    """Check available room counts by type for a date range."""
    if checkout_date <= checkin_date:
        log_agency_response(request, db, 400, "checkout_date <= checkin_date")
        raise HTTPException(status_code=400, detail="checkout_date must be after checkin_date")

    if (checkin_date - today_ist()).days > agency.max_advance_days:
        log_agency_response(request, db, 400, "Beyond max_advance_days")
        raise HTTPException(status_code=400,
                            detail=f"Bookings allowed up to {agency.max_advance_days} days in advance")

    allowed = set((agency.allowed_room_types or "").split(","))
    types_to_check = [room_type] if room_type else list(allowed)

    result = {}
    for rt in types_to_check:
        if rt not in allowed:
            continue
        avail_rooms = _rooms_available_for_dates(db, rt, checkin_date, checkout_date)
        base = _tariff_for_room_type(db, rt)
        result[rt] = {
            "available_rooms": len(avail_rooms),
            "base_tariff_per_night": base,
            "your_rate_per_night": _apply_markup(base, float(agency.rate_markup_pct or 0)),
            "max_occupancy_per_room": max((r.max_occupancy or 2) for r in avail_rooms) if avail_rooms else 0,
        }

    nights = (checkout_date - checkin_date).days
    response = {
        "checkin_date": checkin_date.isoformat(),
        "checkout_date": checkout_date.isoformat(),
        "nights": nights,
        "currency": "INR",
        "rates_include_markup_pct": float(agency.rate_markup_pct or 0),
        "by_room_type": result,
    }
    log_agency_response(request, db, 200)
    return response


@router.get("/rates")
def get_rates(request: Request, db: Session = Depends(get_db),
              agency: Agency = Depends(get_agency)):
    """Current rate card for this agency (with their markup applied)."""
    allowed = (agency.allowed_room_types or "").split(",")
    rates = {}
    for rt in allowed:
        base = _tariff_for_room_type(db, rt)
        rates[rt] = {
            "base_tariff": base,
            "your_rate": _apply_markup(base, float(agency.rate_markup_pct or 0)),
        }
    log_agency_response(request, db, 200)
    return {"currency": "INR", "rates": rates,
            "markup_pct": float(agency.rate_markup_pct or 0)}


@router.post("/bookings", status_code=201)
def create_booking(body: CreateBookingRequest, request: Request,
                   db: Session = Depends(get_db),
                   agency: Agency = Depends(get_agency)):
    """Create a confirmed booking."""
    # Allowed room type?
    allowed = set((agency.allowed_room_types or "").split(","))
    if body.room_type not in allowed:
        log_agency_response(request, db, 403, f"Room type {body.room_type} not allowed")
        raise HTTPException(status_code=403,
                            detail=f"Your account is not allowed to book {body.room_type}")

    # Date sanity
    if body.checkin_date < today_ist():
        log_agency_response(request, db, 400, "checkin_date in past")
        raise HTTPException(status_code=400, detail="checkin_date cannot be in the past")
    if (body.checkin_date - today_ist()).days > agency.max_advance_days:
        log_agency_response(request, db, 400, "Beyond max_advance_days")
        raise HTTPException(status_code=400,
                            detail=f"Cannot book more than {agency.max_advance_days} days in advance")

    # Idempotency: same agency_booking_ref → return existing
    existing = (db.query(Booking)
                .filter(Booking.agency_id == agency.agency_id,
                        Booking.agency_booking_ref == body.agency_booking_ref)
                .first())
    if existing:
        log_agency_response(request, db, 200, "Idempotent reuse")
        return _booking_response(existing)

    # Daily limit?
    if agency.daily_booking_limit and agency.daily_booking_limit > 0:
        from sqlalchemy import cast, Date as SqlDate
        today = today_ist()
        today_count = (db.query(Booking)
                       .filter(Booking.agency_id == agency.agency_id,
                               cast(Booking.created_at, SqlDate) == today)
                       .count())
        if today_count >= agency.daily_booking_limit:
            log_agency_response(request, db, 429, "Daily limit reached")
            raise HTTPException(status_code=429,
                                detail=f"Daily booking limit ({agency.daily_booking_limit}) reached")

    # Inventory
    avail = _rooms_available_for_dates(db, body.room_type, body.checkin_date, body.checkout_date)
    if not avail:
        log_agency_response(request, db, 409, "No rooms available")
        raise HTTPException(status_code=409,
                            detail=f"No {body.room_type} rooms available for these dates")
    chosen_room = avail[0]

    # Pricing
    base = _tariff_for_room_type(db, body.room_type)
    nightly = _apply_markup(base, float(agency.rate_markup_pct or 0))
    nights = (body.checkout_date - body.checkin_date).days
    total = round(nightly * nights, 2)
    commission = round(total * float(agency.commission_pct or 0) / 100, 2)

    # Customer (find/create by phone)
    customer = (db.query(Customer)
                .filter(Customer.phone == body.guest.phone)
                .first())
    if not customer:
        # We don't yet have full ID validation here — agency may not collect Aadhar.
        # We create a minimal record; upon physical check-in staff will complete it.
        customer = Customer(
            first_name=body.guest.name.split(" ")[0][:50],
            last_name=" ".join(body.guest.name.split(" ")[1:])[:50] or "Guest",
            phone=body.guest.phone,
            email=body.guest.email,
            id_type=IDType(body.guest.id_type) if body.guest.id_type in [t.value for t in IDType] else IDType.aadhar,
            id_number=body.guest.id_number or "PENDING",
        )
        db.add(customer)
        db.flush()
    elif customer.blacklisted:
        log_agency_response(request, db, 403, "Guest blacklisted")
        raise HTTPException(status_code=403, detail="Guest is blacklisted")

    booking = Booking(
        booking_ref=_next_booking_ref(db),
        source=BookingSource.agency,
        agency_id=agency.agency_id,
        agency_booking_ref=body.agency_booking_ref,
        customer_id=customer.customer_id,
        guest_name=body.guest.name,
        guest_phone=body.guest.phone,
        guest_email=body.guest.email,
        room_id=chosen_room.room_id,
        room_type_requested=RoomType(body.room_type),
        checkin_date=body.checkin_date,
        checkout_date=body.checkout_date,
        nights=nights,
        adults=body.adults,
        children=body.children,
        tariff_per_night=Decimal(str(nightly)),
        total_amount=Decimal(str(total)),
        commission_amount=Decimal(str(commission)),
        payment_status=body.payment_status,
        status=BookingStatus.confirmed,
        special_requests=body.special_requests,
    )
    db.add(booking)
    agency.total_bookings = (agency.total_bookings or 0) + 1
    agency.total_revenue = (agency.total_revenue or 0) + Decimal(str(total))
    db.commit()
    db.refresh(booking)

    log_audit(db, "booking.created",
              actor_username=agency.code, actor_type="agency",
              entity_type="booking", entity_id=booking.booking_id,
              details={"agency_code": agency.code, "ref": booking.booking_ref,
                       "agency_ref": body.agency_booking_ref})

    queue_webhook(db, agency, booking, "booking.confirmed")

    log_agency_response(request, db, 201)
    return _booking_response(booking)


@router.get("/bookings")
def list_partner_bookings(request: Request,
                          status: Optional[str] = None,
                          from_date: Optional[date] = None,
                          to_date: Optional[date] = None,
                          page: int = 1, limit: int = 50,
                          db: Session = Depends(get_db),
                          agency: Agency = Depends(get_agency)):
    q = db.query(Booking).filter(Booking.agency_id == agency.agency_id)
    if status:
        q = q.filter(Booking.status == status)
    if from_date:
        q = q.filter(Booking.checkin_date >= from_date)
    if to_date:
        q = q.filter(Booking.checkin_date <= to_date)
    total = q.count()
    rows = (q.order_by(Booking.created_at.desc())
            .offset(max(0, (page - 1)) * limit)
            .limit(min(limit, 200))
            .all())
    log_agency_response(request, db, 200)
    return {"total": total, "page": page, "limit": limit,
            "data": [_booking_response(b) for b in rows]}


@router.get("/bookings/{booking_ref}")
def get_partner_booking(booking_ref: str, request: Request,
                        db: Session = Depends(get_db),
                        agency: Agency = Depends(get_agency)):
    b = (db.query(Booking)
         .filter(Booking.agency_id == agency.agency_id,
                 or_(Booking.booking_ref == booking_ref,
                     Booking.agency_booking_ref == booking_ref))
         .first())
    if not b:
        log_agency_response(request, db, 404)
        raise HTTPException(status_code=404, detail="Booking not found")
    log_agency_response(request, db, 200)
    return _booking_response(b)


@router.post("/bookings/{booking_ref}/cancel")
def cancel_partner_booking(booking_ref: str, body: CancelBookingRequest,
                           request: Request,
                           db: Session = Depends(get_db),
                           agency: Agency = Depends(get_agency)):
    b = (db.query(Booking)
         .filter(Booking.agency_id == agency.agency_id,
                 or_(Booking.booking_ref == booking_ref,
                     Booking.agency_booking_ref == booking_ref))
         .first())
    if not b:
        log_agency_response(request, db, 404)
        raise HTTPException(status_code=404, detail="Booking not found")

    if b.status in [BookingStatus.cancelled, BookingStatus.completed,
                     BookingStatus.checked_in, BookingStatus.no_show]:
        log_agency_response(request, db, 400, f"Cannot cancel: {b.status}")
        raise HTTPException(status_code=400,
                            detail=f"Cannot cancel a booking in status: {b.status.value}")

    b.status = BookingStatus.cancelled
    b.cancelled_at = now_ist()
    b.cancellation_reason = body.reason
    db.commit()
    db.refresh(b)

    log_audit(db, "booking.cancelled",
              actor_username=agency.code, actor_type="agency",
              entity_type="booking", entity_id=b.booking_id,
              details={"reason": body.reason})

    queue_webhook(db, agency, b, "booking.cancelled")

    log_agency_response(request, db, 200)
    return _booking_response(b)
