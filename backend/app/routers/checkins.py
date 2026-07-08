from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime, date
import os, shutil, re, json, uuid, math, base64, binascii

from ..database import get_db
from ..models import (Checkin, CheckinStatus, Customer, Room, RoomStatus,
                      Invoice, Setting, IDType)
from ..auth import get_current_user, require_permission
from ..services.alert_service import trigger_checkin_alerts, trigger_checkout_alerts, get_setting
from ..timezone import now_ist
from ..payment_modes import normalize_payment_mode

router = APIRouter(prefix="/api/checkins", tags=["checkins"])

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")


def validate_id_number(id_type: str, id_number: str) -> bool:
    patterns = {
        "aadhar": r"^\d{12}$",
        "driving_license": r"^[A-Z]{2}\d{2}[A-Z0-9]{11}$",
        "voter_id": r"^[A-Z]{3}\d{7}$",
        "passport": r"^[A-Z]\d{7}$",
        "pan": r"^[A-Z]{5}\d{4}[A-Z]$"
    }
    pattern = patterns.get(id_type)
    if not pattern:
        return True
    return bool(re.match(pattern, id_number.upper()))


def parse_checkout_datetime(value: Optional[str]) -> Optional[datetime]:
    """Accept either an ISO datetime ('2026-05-08T10:30') or a plain date
    ('2026-05-08', for backward-compatibility). Returns None if unparseable."""
    if not value:
        return None
    s = value.strip()
    # Try datetime first (datetime-local sends 'YYYY-MM-DDTHH:MM')
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        pass
    # Fall back to date-only — default to 12:00 noon checkout that day
    try:
        d = date.fromisoformat(s)
        return datetime.combine(d, datetime.min.time().replace(hour=12))
    except ValueError:
        return None


def _truthy_form(value: Optional[str]) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on", "accepted"}


def _is_indian_nationality(value: Optional[str]) -> bool:
    return (value or "Indian").strip().lower() in {"indian", "india", "in", "bharat"}


def save_signature_data_url(data_url: Optional[str], customer_id: int) -> Optional[str]:
    """Persist a browser canvas signature data URL to uploads/signatures.

    The UI sends a PNG data URL. We validate format and size before writing so
    reception cannot accidentally upload arbitrary huge blobs. The DB stores
    only the relative path.
    """
    if not data_url:
        return None
    raw = data_url.strip()
    if not raw:
        return None
    if not raw.startswith("data:image/png;base64,"):
        raise HTTPException(status_code=400, detail="Signature must be a PNG data URL")
    encoded = raw.split(",", 1)[1]
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="Signature image is invalid")
    if len(content) < 300:
        raise HTTPException(status_code=400, detail="Guest signature is too small or blank")
    if len(content) > 1024 * 1024:
        raise HTTPException(status_code=400, detail="Guest signature must be under 1MB")

    fname = f"checkin_{customer_id}_{uuid.uuid4().hex}.png"
    key = f"signatures/{fname}"
    try:
        from ..storage import save_bytes, StorageError
        save_bytes(key, content)
    except StorageError as e:
        raise HTTPException(status_code=500, detail=f"Could not save guest signature: {e}")
    return key


def checkin_to_dict(ch: Checkin):
    return {
        "checkin_id": ch.checkin_id,
        "customer_id": ch.customer_id,
        "customer": {
            "first_name": ch.customer.first_name,
            "last_name": ch.customer.last_name,
            "phone": ch.customer.phone,
            "email": ch.customer.email,
            "address": ch.customer.address,
            "id_type": ch.customer.id_type,
            "id_number": ch.customer.id_number,
            "nationality": ch.customer.nationality,
            "gender": ch.customer.gender,
        } if ch.customer else None,
        "room_id": ch.room_id,
        "room_number": ch.room.room_number if ch.room else None,
        "room_type": ch.room.room_type if ch.room else None,
        "checkin_datetime": ch.checkin_datetime.isoformat(),
        "expected_checkout": ch.expected_checkout.isoformat() if ch.expected_checkout else None,
        "actual_checkout": ch.actual_checkout.isoformat() if ch.actual_checkout else None,
        "members_count": ch.members_count,
        "deposit_amount": float(ch.deposit_amount),
        "advance_paid": float(ch.advance_paid or 0),
        "booking_id": ch.booking_id,
        "tariff_per_night": float(ch.tariff_per_night),
        "total_nights": ch.total_nights,
        "total_amount": float(ch.total_amount) if ch.total_amount else None,
        "discount_amount": float(ch.discount_amount) if ch.discount_amount else 0,
        "additional_charges": float(ch.additional_charges) if ch.additional_charges else 0,
        "gst_amount": float(ch.gst_amount) if ch.gst_amount else 0,
        "payment_mode": ch.payment_mode,
        "late_checkout_fee": float(ch.late_checkout_fee or 0),
        "late_checkout_notes": ch.late_checkout_notes,
        "customer_signature_path": ch.customer_signature_path,
        "signature_captured_at": ch.signature_captured_at.isoformat() if ch.signature_captured_at else None,
        "signature_captured_by": ch.signature_captured_by,
        "signature_captured_by_name": ch.signature_staff.full_name if ch.signature_staff else None,
        "signature_captured_by_username": ch.signature_staff.username if ch.signature_staff else None,
        "house_rules_accepted": bool(ch.house_rules_accepted),
        "verification_notes": ch.verification_notes,
        "vehicle_number": ch.vehicle_number,
        "purpose_of_visit": ch.purpose_of_visit,
        "foreign_guest_flag": bool(ch.foreign_guest_flag),
        "form_c_required": bool(ch.form_c_required),
        "form_c_status": ch.form_c_status,
        "status": ch.status,
        "special_notes": ch.special_notes,
        "sms_alert_preference": ch.sms_alert_preference or "yes",
        "invoice_number": ch.invoice.invoice_number if ch.invoice else None,
        "created_at": ch.created_at.isoformat() if ch.created_at else None,
    }


@router.get("")
def list_checkins(
    status: Optional[str] = "active",
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    page_size: Optional[int] = None,  # alias for `limit` (frontend uses this name)
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    # Allow `page_size` from the UI to override `limit`.
    effective_limit = page_size or limit

    query = db.query(Checkin)

    if status == "overdue":
        # "Overdue" = active check-ins whose expected_checkout has passed.
        # This is a virtual status (not present in CheckinStatus enum) so it
        # has to be handled explicitly — otherwise SQLAlchemy will try to
        # cast "overdue" into the enum and raise.
        now = now_ist()
        query = query.filter(
            Checkin.status == CheckinStatus.active,
            Checkin.expected_checkout.isnot(None),
            Checkin.expected_checkout < now,
        )
    elif status and status != "all":
        # Validate against the enum so an unknown value raises a clear 400
        # instead of an opaque DB error.
        try:
            CheckinStatus(status)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown status '{status}'. Use one of: "
                       "active, checked_out, cancelled, overdue, all."
            )
        query = query.filter(Checkin.status == status)

    if search:
        like = f"%{search}%"
        query = query.join(Customer).join(Room).filter(
            Customer.first_name.ilike(like)
            | Customer.last_name.ilike(like)
            | Customer.phone.like(like)
            | Room.room_number.like(like)
        )

    total = query.count()
    checkins = (
        query.order_by(Checkin.checkin_datetime.desc())
             .offset((page - 1) * effective_limit)
             .limit(effective_limit)
             .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": effective_limit,
        "data": [checkin_to_dict(ch) for ch in checkins],
    }


TARIFF_KEY_MAP = {
    "deluxe_ac": "tariff_deluxe_ac",
    "ac": "tariff_ac",
    "non_ac": "tariff_non_ac",
    "house": "tariff_house",
}


def resolve_default_tariff(db: Session, room: Room) -> float:
    """Default rent for a room: setting (live) overrides room.base_tariff."""
    key = TARIFF_KEY_MAP.get(room.room_type, "tariff_non_ac")
    setting_val = get_setting(db, key, str(float(room.base_tariff)))
    try:
        return float(setting_val)
    except (TypeError, ValueError):
        return float(room.base_tariff)


def parse_rooms_payload(rooms_json: Optional[str], legacy_room_id: Optional[int],
                        legacy_deposit: Optional[float],
                        legacy_tariff: Optional[float]) -> List[dict]:
    """
    Multi-room support (R3, Option A).

    The frontend sends `rooms` as a JSON array:
        [{"room_id": 12, "tariff_per_night": 1500, "deposit_amount": 500}, ...]
    For backward compatibility we also accept the old single-room form fields
    (room_id + deposit_amount [+ tariff_per_night]).
    """
    if rooms_json:
        try:
            data = json.loads(rooms_json)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="`rooms` must be valid JSON")
        if not isinstance(data, list) or not data:
            raise HTTPException(status_code=400, detail="`rooms` must be a non-empty array")
        cleaned = []
        seen = set()
        for i, item in enumerate(data):
            if not isinstance(item, dict) or "room_id" not in item:
                raise HTTPException(status_code=400, detail=f"rooms[{i}] missing room_id")
            rid = int(item["room_id"])
            if rid in seen:
                raise HTTPException(status_code=400, detail=f"Room id {rid} listed twice")
            seen.add(rid)
            cleaned.append({
                "room_id": rid,
                "tariff_per_night": (
                    float(item["tariff_per_night"])
                    if item.get("tariff_per_night") not in (None, "", "null") else None
                ),
                "deposit_amount": (
                    float(item["deposit_amount"])
                    if item.get("deposit_amount") not in (None, "", "null") else None
                ),
            })
        return cleaned
    if legacy_room_id is None:
        raise HTTPException(status_code=400, detail="Either `rooms` or `room_id` is required")
    return [{
        "room_id": legacy_room_id,
        "tariff_per_night": legacy_tariff,
        "deposit_amount": legacy_deposit,
    }]


@router.post("")
async def create_checkin(
    first_name: str = Form(...),
    last_name: str = Form(...),
    phone: str = Form(...),
    members_count: int = Form(...),
    id_type: str = Form(...),
    id_number: str = Form(...),
    # ── multi-room ─────────────────────────────────────────────────────────
    # New: send `rooms` as a JSON-encoded list. Each item may carry its own
    # tariff_per_night and deposit_amount (per-room rent override, R1).
    rooms: Optional[str] = Form(None),
    # Legacy single-room fields — kept for backward compatibility.
    room_id: Optional[int] = Form(None),
    deposit_amount: Optional[float] = Form(None),
    tariff_per_night: Optional[float] = Form(None),
    # ── rest of the form ───────────────────────────────────────────────────
    checkin_datetime: Optional[str] = Form(None),
    expected_checkout: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    nationality: str = Form("Indian"),
    gender: Optional[str] = Form(None),
    special_notes: Optional[str] = Form(None),
    sms_alert_preference: str = Form("yes"),
    payment_mode: str = Form("cash"),
    guest_signature: Optional[str] = Form(None),
    house_rules_accepted: Optional[str] = Form("false"),
    verification_notes: Optional[str] = Form(None),
    vehicle_number: Optional[str] = Form(None),
    purpose_of_visit: Optional[str] = Form(None),
    form_c_status: Optional[str] = Form(None),
    # When a check-in is created from a confirmed booking, the frontend passes
    # the booking_id (to link the records) and the advance already collected
    # at reservation time (credited against the final bill at checkout).
    booking_id: Optional[int] = Form(None),
    advance_paid: Optional[float] = Form(None),
    id_proof: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user=Depends(require_permission("checkins.write")),
):
    if members_count < 1 or members_count > 6:
        raise HTTPException(status_code=400, detail="No. of guests must be between 1 and 6")
    payment_mode = normalize_payment_mode(payment_mode)

    # Validate phone
    if not re.match(r"^\d{10}$", phone):
        raise HTTPException(status_code=400, detail="Phone must be exactly 10 digits")

    # Validate ID number format
    if not validate_id_number(id_type, id_number):
        raise HTTPException(status_code=400, detail=f"Invalid {id_type.replace('_', ' ')} number format")

    rooms_payload = parse_rooms_payload(rooms, room_id, deposit_amount, tariff_per_night)

    # ── Parse dates EARLY (before any file I/O) so invalid input fails fast
    # and doesn't leave an orphaned ID image on disk. ─────────────────────
    exp_checkout = parse_checkout_datetime(expected_checkout)
    if expected_checkout and not exp_checkout:
        raise HTTPException(
            status_code=400,
            detail="expected_checkout must be ISO format ('YYYY-MM-DDTHH:MM' or 'YYYY-MM-DD').",
        )
    chk_datetime = parse_checkout_datetime(checkin_datetime) if checkin_datetime else now_ist()
    if chk_datetime is None:
        raise HTTPException(status_code=400, detail="checkin_datetime is invalid.")
    if exp_checkout and exp_checkout <= chk_datetime:
        raise HTTPException(
            status_code=400,
            detail="Expected checkout must be after the check-in time.",
        )

    # ── Validate ID file shape early too (extension + size). Same reason. ──
    if id_proof and id_proof.filename:
        _ext = os.path.splitext(id_proof.filename)[1].lower()
        if _ext not in [".jpg", ".jpeg", ".png", ".pdf"]:
            raise HTTPException(status_code=400, detail="ID proof must be JPG, PNG, or PDF")
        # Read+size-check happens later, after we have a customer_id for the
        # filename. For now we'll just defer.

    # Lock + validate every room atomically before changing anything.
    # If any one is unavailable we abort and the DB rolls back cleanly.
    locked_rooms: List[Room] = []
    for item in rooms_payload:
        rm = (db.query(Room)
                .filter(Room.room_id == item["room_id"])
                .with_for_update()
                .first())
        if not rm:
            raise HTTPException(status_code=404, detail=f"Room id {item['room_id']} not found")
        if rm.status != RoomStatus.available:
            raise HTTPException(
                status_code=409,
                detail=f"Room {rm.room_number} is no longer available. "
                       "Please re-select rooms and try again.",
            )
        locked_rooms.append(rm)

    # ── Customer: create or fetch ─────────────────────────────────────────
    customer = db.query(Customer).filter(Customer.phone == phone).first()
    is_new_customer = customer is None

    if customer:
        if customer.blacklisted:
            raise HTTPException(status_code=403, detail=f"Guest is blacklisted: {customer.blacklist_reason}")
        # Allow returning-guest fields to be updated by reception.
        customer.first_name = first_name
        customer.last_name = last_name
        if email:
            customer.email = email
        if address:
            customer.address = address
        if nationality:
            customer.nationality = nationality
        if gender:
            g = gender.strip().upper()
            if g.startswith("M"):
                customer.gender = "M"
            elif g.startswith("F"):
                customer.gender = "F"
            elif g.startswith("O"):
                customer.gender = "Other"
    else:
        # Normalize empty strings -> None
        email = email if email else None
        address = address if address else None
        gender = gender if gender else None
        special_notes_norm = special_notes if special_notes else None

        normalized_gender = None
        if gender:
            g = gender.strip().upper()
            if g.startswith("M"): normalized_gender = "M"
            elif g.startswith("F"): normalized_gender = "F"
            elif g.startswith("O"): normalized_gender = "Other"

        customer = Customer(
            first_name=first_name, last_name=last_name, phone=phone,
            email=email, address=address, id_type=id_type, id_number=id_number,
            nationality=nationality, gender=normalized_gender,
        )
        db.add(customer)
        db.flush()
        special_notes = special_notes_norm

    # ── R2: ID proof handling ─────────────────────────────────────────────
    # Mandatory unless the customer already has one on file (skip re-scan
    # for returning guests — reception said they don't want to re-photograph
    # the same Aadhaar every visit). Extension was validated early above.
    has_existing_id = bool(customer.id_proof_path)
    if id_proof and id_proof.filename:
        ext = os.path.splitext(id_proof.filename)[1].lower()
        content = await id_proof.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="ID proof must be under 5MB")

        # R2: unique on-disk filename: {customer_id}_{uuid_hex}{ext}.
        # Customer-id prefix keeps related files grouped; uuid hex guarantees
        # uniqueness even if two reception desks save in the same second.
        fname = f"{customer.customer_id}_{uuid.uuid4().hex}{ext}"
        key = f"id_proofs/{fname}"
        try:
            from ..storage import save_bytes, StorageError
            save_bytes(key, content)
            customer.id_proof_path = key
        except StorageError as e:
            raise HTTPException(status_code=500, detail=f"Could not save ID image: {e}")
    elif not has_existing_id:
        # No file attached AND no previous file on record — block.
        raise HTTPException(
            status_code=400,
            detail="ID proof image is mandatory. Upload a JPG/PNG/PDF of the guest's ID.",
        )

    # Update ID type/number on the customer record (latest given wins)
    customer.id_type = id_type
    customer.id_number = id_number
    db.flush()

    # ── Guest verification / signature controls ─────────────────────────
    require_signature = get_setting(db, "guest_signature_required", "true").lower() == "true"
    accepted_house_rules = _truthy_form(house_rules_accepted)
    if not accepted_house_rules:
        raise HTTPException(
            status_code=400,
            detail="Guest must accept house rules / check-in declaration before check-in.",
        )
    signature_path = save_signature_data_url(guest_signature, customer.customer_id)
    if require_signature and not signature_path:
        raise HTTPException(status_code=400, detail="Guest signature is mandatory for check-in")

    is_foreign_guest = not _is_indian_nationality(nationality)
    if is_foreign_guest and id_type != "passport":
        raise HTTPException(status_code=400, detail="Foreign guest check-in should use Passport as ID type")
    normalized_form_c_status = (form_c_status or ("pending" if is_foreign_guest else "not_required")).strip().lower()
    if normalized_form_c_status not in {"not_required", "pending", "submitted"}:
        normalized_form_c_status = "pending" if is_foreign_guest else "not_required"
    if not is_foreign_guest:
        normalized_form_c_status = "not_required"

    # ── Resolve & validate the linked booking, if this check-in came from one.
    linked_booking = None
    if booking_id:
        from ..models import Booking, BookingStatus
        linked_booking = db.query(Booking).filter(Booking.booking_id == booking_id).first()
        if not linked_booking:
            raise HTTPException(status_code=404, detail="Linked booking not found")
        if linked_booking.checkin or linked_booking.status == BookingStatus.checked_in:
            raise HTTPException(status_code=400, detail="This booking is already checked in.")

    # The advance is a single sum for the whole stay — apply it to the first
    # room only so it isn't multiplied across a multi-room check-in.
    advance_to_apply = 0.0
    if advance_paid is not None and advance_paid > 0:
        advance_to_apply = round(float(advance_paid), 2)
    elif linked_booking is not None:
        advance_to_apply = round(float(linked_booking.advance_amount or 0), 2)

    # ── Create one Checkin row per room ───────────────────────────────────
    created = []
    for idx, (rm, item) in enumerate(zip(locked_rooms, rooms_payload)):
        # R1: per-room rent override. If the user typed a rent for this room,
        # use it; otherwise fall back to the live default (settings-synced).
        default_tariff = resolve_default_tariff(db, rm)
        per_room_tariff = item.get("tariff_per_night")
        if per_room_tariff is None or per_room_tariff <= 0:
            per_room_tariff = default_tariff

        per_room_deposit = item.get("deposit_amount")
        if per_room_deposit is None or per_room_deposit < 0:
            per_room_deposit = default_tariff  # sensible default = 1 night

        estimated_nights = None
        estimated_total = None
        if exp_checkout:
            total_hours = (exp_checkout - chk_datetime).total_seconds() / 3600
            estimated_nights = max(1, math.ceil(total_hours / 24))
            estimated_total = round(estimated_nights * float(per_room_tariff), 2)

        ch = Checkin(
            customer_id=customer.customer_id,
            room_id=rm.room_id,
            booking_id=linked_booking.booking_id if linked_booking else None,
            checkin_datetime=chk_datetime,
            expected_checkout=exp_checkout,
            members_count=members_count,
            deposit_amount=per_room_deposit,
            # Advance only on the first room of the group.
            advance_paid=(advance_to_apply if idx == 0 else 0),
            tariff_per_night=per_room_tariff,
            total_nights=estimated_nights,
            total_amount=estimated_total,
            payment_mode=payment_mode,
            customer_signature_path=signature_path,
            signature_captured_at=chk_datetime if signature_path else None,
            signature_captured_by=current_user.user_id if signature_path else None,
            house_rules_accepted=accepted_house_rules,
            verification_notes=verification_notes,
            vehicle_number=(vehicle_number or None),
            purpose_of_visit=(purpose_of_visit or None),
            foreign_guest_flag=is_foreign_guest,
            form_c_required=is_foreign_guest,
            form_c_status=normalized_form_c_status,
            status=CheckinStatus.active,
            special_notes=special_notes,
            sms_alert_preference=sms_alert_preference,
            checked_in_by=current_user.user_id,
        )
        db.add(ch)
        rm.status = RoomStatus.occupied
        created.append((ch, rm))

    customer.total_visits = (customer.total_visits or 0) + 1

    # Mark the booking checked-in (link is set per-row above via booking_id).
    if linked_booking is not None:
        from ..models import BookingStatus
        linked_booking.status = BookingStatus.checked_in

    db.commit()
    for ch, _ in created:
        db.refresh(ch)

    # Trigger alerts for each room. Alert failures must not block the response.
    for ch, rm in created:
        try:
            trigger_checkin_alerts(db, ch, customer, rm, sms_alert_preference)
        except Exception:
            pass

    return {
        "success": True,
        "customer_id": customer.customer_id,
        "count": len(created),
        "checkins": [
            {
                "checkin_id": ch.checkin_id,
                "room_id": rm.room_id,
                "room_number": rm.room_number,
                "tariff_per_night": float(ch.tariff_per_night),
                "deposit_amount": float(ch.deposit_amount),
                "customer_signature_path": ch.customer_signature_path,
                "signature_captured_by": ch.signature_captured_by,
                "signature_captured_by_name": current_user.full_name if ch.signature_captured_by else None,
                "form_c_required": bool(ch.form_c_required),
                "form_c_status": ch.form_c_status,
            }
            for ch, rm in created
        ],
        # Back-compat fields for old callers that expect a single object.
        "checkin_id": created[0][0].checkin_id,
        "room_number": created[0][1].room_number,
        "tariff_per_night": float(created[0][0].tariff_per_night),
        "message": (
            f"{len(created)} room(s) checked in" if len(created) > 1 else "Check-in successful"
        ),
    }


@router.get("/history/{customer_id}")
def get_customer_checkin_history(customer_id: int, db: Session = Depends(get_db),
                                  current_user=Depends(get_current_user)):
    checkins = db.query(Checkin).filter(Checkin.customer_id == customer_id).order_by(
        Checkin.checkin_datetime.desc()).all()
    return [checkin_to_dict(ch) for ch in checkins]


@router.get("/{checkin_id}")
def get_checkin(checkin_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    ch = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).first()
    if not ch:
        raise HTTPException(status_code=404, detail="Check-in not found")
    return checkin_to_dict(ch)


from pydantic import BaseModel as PM


class CheckoutRequest(PM):
    additional_charges: float = 0
    discount: float = 0
    payment_mode: str = "cash"
    deposit_refunded: float = 0


class LateCheckoutRequest(PM):
    # New checkout datetime, e.g. "2026-06-25 15:00" or ISO format. If omitted,
    # the existing expected_checkout is left unchanged and only the fee/notes
    # are recorded.
    new_checkout_time: Optional[str] = None
    late_fee: float = 0
    notes: Optional[str] = None


class VerificationUpdateRequest(PM):
    form_c_status: Optional[str] = None  # pending | submitted | not_required
    verification_notes: Optional[str] = None


@router.put("/{checkin_id}/verification")
def update_checkin_verification(checkin_id: int, body: VerificationUpdateRequest,
                                db: Session = Depends(get_db),
                                current_user=Depends(require_permission("checkins.write"))):
    checkin = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).first()
    if not checkin:
        raise HTTPException(status_code=404, detail="Check-in not found")

    if body.form_c_status is not None:
        status_val = body.form_c_status.strip().lower()
        if status_val not in {"not_required", "pending", "submitted"}:
            raise HTTPException(status_code=400, detail="form_c_status must be pending, submitted, or not_required")
        if not checkin.form_c_required and status_val != "not_required":
            raise HTTPException(status_code=400, detail="Form C is not required for this guest")
        checkin.form_c_status = status_val

    if body.verification_notes is not None:
        checkin.verification_notes = body.verification_notes

    db.commit()
    db.refresh(checkin)
    return {
        "success": True,
        "checkin_id": checkin.checkin_id,
        "form_c_required": bool(checkin.form_c_required),
        "form_c_status": checkin.form_c_status,
        "verification_notes": checkin.verification_notes,
    }


@router.put("/{checkin_id}/late-checkout")
def set_late_checkout(checkin_id: int, body: LateCheckoutRequest,
                      db: Session = Depends(get_db),
                      current_user=Depends(require_permission("checkins.write"))):
    """Extend an active guest's checkout time and record a late-checkout fee.

    The fee accumulates on the check-in (so repeated extensions add up) and is
    rolled into the final invoice automatically at checkout. An SMS is sent to
    the guest confirming the new time and charge.
    """
    checkin = db.query(Checkin).filter(
        Checkin.checkin_id == checkin_id,
        Checkin.status == CheckinStatus.active,
    ).first()
    if not checkin:
        raise HTTPException(status_code=404, detail="Active check-in not found")

    if body.late_fee < 0:
        raise HTTPException(status_code=400, detail="Late fee cannot be negative")

    # Parse + apply the new checkout time if provided.
    new_time = None
    if body.new_checkout_time:
        new_time = parse_checkout_datetime(body.new_checkout_time)
        if not new_time:
            raise HTTPException(status_code=400,
                                detail="Invalid checkout time format")
        # The extended time must be after the current expected checkout (or
        # after now if none was set) — you can't "extend" to an earlier time.
        baseline = checkin.expected_checkout or now_ist()
        if new_time <= baseline:
            raise HTTPException(
                status_code=400,
                detail="New checkout time must be later than the current checkout time.",
            )
        checkin.expected_checkout = new_time

    # Accumulate the fee and append notes.
    prev_fee = float(checkin.late_checkout_fee or 0)
    checkin.late_checkout_fee = prev_fee + float(body.late_fee or 0)
    if body.notes:
        stamp = now_ist().strftime("%d-%b %H:%M")
        existing = (checkin.late_checkout_notes or "").strip()
        line = f"[{stamp}] {body.notes.strip()}"
        checkin.late_checkout_notes = f"{existing}\n{line}".strip() if existing else line

    db.commit()
    db.refresh(checkin)

    # SMS the guest (best-effort; never blocks the extension).
    sms_status = "skipped"
    try:
        if (checkin.sms_alert_preference or "yes").lower() != "no" and checkin.customer and checkin.customer.phone:
            from ..services.alert_service import send_sms, get_hotel_name
            hotel = get_hotel_name(db)
            when = (checkin.expected_checkout.strftime("%d %b %Y, %I:%M %p")
                    if checkin.expected_checkout else "the new time")
            fee_txt = (f" Additional charge: Rs.{float(body.late_fee):.0f}."
                       if body.late_fee else "")
            msg = (f"Dear {checkin.customer.first_name}, your checkout at {hotel} "
                   f"is extended to {when}.{fee_txt}")
            alert = send_sms(db, checkin.customer.phone, msg,
                             checkin_id=checkin.checkin_id,
                             customer_id=checkin.customer_id,
                             event_type="late_checkout")
            sms_status = getattr(alert.status, "value", str(alert.status))
    except Exception:
        sms_status = "error"

    return {
        "checkin_id": checkin.checkin_id,
        "expected_checkout": checkin.expected_checkout.isoformat() if checkin.expected_checkout else None,
        "late_checkout_fee": float(checkin.late_checkout_fee or 0),
        "late_fee_added": float(body.late_fee or 0),
        "late_checkout_notes": checkin.late_checkout_notes,
        "sms_status": sms_status,
        "message": "Late checkout recorded",
    }


@router.put("/{checkin_id}/checkout")
def process_checkout(checkin_id: int, body: CheckoutRequest,
                     db: Session = Depends(get_db), current_user=Depends(require_permission("checkins.checkout"))):
    if body.additional_charges < 0 or body.discount < 0 or body.deposit_refunded < 0:
        raise HTTPException(status_code=400, detail="Checkout amounts cannot be negative")
    body.payment_mode = normalize_payment_mode(body.payment_mode)

    checkin = db.query(Checkin).filter(
        Checkin.checkin_id == checkin_id,
        Checkin.status == CheckinStatus.active
    ).first()
    if not checkin:
        raise HTTPException(status_code=404, detail="Active check-in not found")

    room = checkin.room
    customer = checkin.customer
    checkout_time = now_ist()

    # Calculate nights using the lodge 24-hour rule:
    # nights = ceil(total_hours / 24), minimum 1.  This MUST match the
    # frontend's `nightsBetween` (utils/datetime.js) so what the guest sees
    # in the Room Detail "Running tab" matches the invoice.
    # Plain `delta.days` would round DOWN — a 47-hour stay would be billed
    # as 1 night instead of 2. That's a real billing bug.
    delta = checkout_time - checkin.checkin_datetime
    total_hours = delta.total_seconds() / 3600
    nights = max(1, math.ceil(total_hours / 24))

    # Calculate amounts
    room_charges = nights * float(checkin.tariff_per_night)
    # Any late-checkout fee accumulated during the stay is added to the bill.
    late_fee = float(checkin.late_checkout_fee or 0)
    # The late fee is folded into the additional charges total so existing
    # downstream logic (GST base, invoice display) stays consistent, but it is
    # ALSO recorded as its own invoice line for transparency.
    additional = body.additional_charges + late_fee
    discount = body.discount

    # GST calculation
    gst_enabled = get_setting(db, "gst_enabled", "false").lower() == "true"
    gst_rate = float(get_setting(db, "gst_rate", "12"))
    gst_amount = 0
    if gst_enabled and float(checkin.tariff_per_night) > 1000:
        gst_amount = (room_charges + additional) * gst_rate / 100

    # Advance collected at booking time is credited against the bill.
    advance_adjusted = float(checkin.advance_paid or 0)

    total_amount = room_charges + additional + gst_amount - discount - advance_adjusted
    # The invoice total shouldn't go negative just because a large advance
    # was collected — clamp at zero (any surplus is handled as a refund).
    if total_amount < 0:
        total_amount = 0

    # Generate invoice number — race-free under concurrent checkouts.
    # The old `db.query(Invoice).count() + 1` gave two simultaneous checkouts
    # the same number; invoice_number is UNIQUE, so one desk's checkout
    # failed with a 500. Serialize via advisory lock + per-day sequence.
    from ..refseq import acquire_ref_lock, next_unique_ref
    date_str = checkout_time.strftime("%Y%m%d")
    acquire_ref_lock(db, "invoice_number")
    invoice_number = next_unique_ref(db, Invoice, Invoice.invoice_number, f"INV-{date_str}-")

    # Create invoice
    invoice = Invoice(
        invoice_number=invoice_number,
        checkin_id=checkin_id,
        customer_id=customer.customer_id,
        room_id=room.room_id,
        checkin_datetime=checkin.checkin_datetime,
        checkout_datetime=checkout_time,
        nights=nights,
        tariff_per_night=checkin.tariff_per_night,
        room_charges=room_charges,
        deposit_paid=checkin.deposit_amount,
        deposit_refunded=body.deposit_refunded,
        advance_adjusted=advance_adjusted,
        additional_charges=additional,
        late_checkout_fee=late_fee,
        discount=discount,
        gst_amount=gst_amount,
        total_amount=total_amount,
        payment_mode=body.payment_mode
    )
    db.add(invoice)

    # Update checkin
    checkin.status = CheckinStatus.checked_out
    checkin.actual_checkout = checkout_time
    checkin.total_nights = nights
    checkin.total_amount = total_amount
    checkin.additional_charges = additional
    checkin.discount_amount = discount
    checkin.gst_amount = gst_amount
    checkin.payment_mode = body.payment_mode
    checkin.checked_out_by = current_user.user_id

    # Free up room
    room.status = RoomStatus.available

    # If this stay came from a booking and all its rooms are now checked out,
    # mark the booking completed.
    if checkin.booking_id:
        from ..models import Booking, BookingStatus
        bk = db.query(Booking).filter(Booking.booking_id == checkin.booking_id).first()
        if bk:
            siblings_active = db.query(Checkin).filter(
                Checkin.booking_id == bk.booking_id,
                Checkin.status == CheckinStatus.active,
                Checkin.checkin_id != checkin_id,
            ).count()
            if siblings_active == 0:
                bk.status = BookingStatus.completed

    db.commit()
    db.refresh(invoice)

    # Trigger alerts
    try:
        trigger_checkout_alerts(db, checkin, invoice, customer, room)
    except Exception:
        pass

    return {
        "success": True,
        "invoice_id": invoice.invoice_id,
        "invoice_number": invoice_number,
        "nights": nights,
        "room_charges": room_charges,
        "additional_charges": additional,
        "late_checkout_fee": late_fee,
        "gst_amount": gst_amount,
        "discount": discount,
        "advance_adjusted": advance_adjusted,
        "total_amount": total_amount,
        "deposit_paid": float(checkin.deposit_amount),
        "deposit_refunded": body.deposit_refunded,
        "message": "Checkout successful"
    }


@router.get("/room/{room_id}/active")
def get_active_checkin_for_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Get the currently active check-in for a given room."""
    checkin = db.query(Checkin).filter(
        Checkin.room_id == room_id,
        Checkin.status == "active"
    ).first()
    if not checkin:
        raise HTTPException(status_code=404, detail="No active check-in for this room")
    return checkin_to_dict(checkin)


@router.get("/{checkin_id}/invoice/pdf")
def get_invoice_pdf(
    checkin_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Generate a simple PDF invoice for a checked-out stay."""
    from fastapi.responses import StreamingResponse
    import io

    invoice = db.query(Invoice).filter(Invoice.checkin_id == checkin_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    checkin = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).first()
    customer = checkin.customer if checkin else None
    room = checkin.room if checkin else None

    hotel_name = get_setting(db, "hotel_name", "Udumula's Grand")
    hotel_address = get_setting(db, "hotel_address", "")
    hotel_phone = get_setting(db, "hotel_phone", "")
    gst_number = get_setting(db, "gst_number", "")

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=20*mm, leftMargin=20*mm,
                                 topMargin=20*mm, bottomMargin=20*mm)
        styles = getSampleStyleSheet()
        story = []

        # Header
        story.append(Paragraph(hotel_name, ParagraphStyle("title", fontSize=20, fontName="Helvetica-Bold",
                                                            textColor=colors.HexColor("#1B2A4A"))))
        if hotel_address:
            story.append(Paragraph(hotel_address, styles["Normal"]))
        if hotel_phone:
            story.append(Paragraph(f"Tel: {hotel_phone}", styles["Normal"]))
        if gst_number:
            story.append(Paragraph(f"GSTIN: {gst_number}", styles["Normal"]))
        story.append(Spacer(1, 8*mm))

        # Invoice info
        story.append(Paragraph(f"<b>INVOICE</b>", ParagraphStyle("h2", fontSize=14, fontName="Helvetica-Bold")))
        story.append(Paragraph(f"Invoice No: {invoice.invoice_number}", styles["Normal"]))
        story.append(Paragraph(f"Date: {invoice.checkout_datetime.strftime('%d %b %Y') if invoice.checkout_datetime else 'N/A'}", styles["Normal"]))
        story.append(Spacer(1, 5*mm))

        # Guest info
        story.append(Paragraph("<b>Guest Details</b>", styles["Heading2"]))
        if customer:
            story.append(Paragraph(f"Name: {customer.first_name} {customer.last_name}", styles["Normal"]))
            story.append(Paragraph(f"Phone: {customer.phone}", styles["Normal"]))
        story.append(Spacer(1, 5*mm))

        # Stay details table
        data = [
            ["Description", "Details", "Amount (₹)"],
            ["Room", room.room_number if room else "N/A", ""],
            ["Check-in", invoice.checkin_datetime.strftime("%d %b %Y %H:%M") if invoice.checkin_datetime else "-", ""],
            ["Check-out", invoice.checkout_datetime.strftime("%d %b %Y %H:%M") if invoice.checkout_datetime else "-", ""],
            ["Nights", str(invoice.nights), ""],
            ["Tariff per night", f"₹{invoice.tariff_per_night:,.0f}", ""],
            ["Room Charges", "", f"₹{invoice.room_charges:,.2f}"],
        ]
        # `additional_charges` on the invoice includes the late-checkout fee
        # (folded in for GST/total consistency). Split it back out so the bill
        # shows a clean "Late Checkout Fee" line and a separate "Additional
        # Charges" line for everything else.
        late_fee = float(getattr(invoice, "late_checkout_fee", 0) or 0)
        other_additional = float(invoice.additional_charges or 0) - late_fee
        if other_additional > 0.005:
            data.append(["Additional Charges", "", f"₹{other_additional:,.2f}"])
        if late_fee > 0.005:
            data.append(["Late Checkout Fee", "", f"₹{late_fee:,.2f}"])
        if invoice.gst_amount:
            data.append(["GST", "", f"₹{invoice.gst_amount:,.2f}"])
        if invoice.discount:
            data.append(["Discount", "", f"-₹{invoice.discount:,.2f}"])
        if getattr(invoice, "advance_adjusted", 0):
            data.append(["Advance Adjusted", "", f"-₹{invoice.advance_adjusted:,.2f}"])
        data.append(["TOTAL PAYABLE", "", f"₹{invoice.total_amount:,.2f}"])
        data.append(["Deposit Paid", "", f"₹{invoice.deposit_paid:,.2f}"])
        if getattr(invoice, "deposit_refunded", 0):
            data.append(["Deposit Refunded", "", f"₹{invoice.deposit_refunded:,.2f}"])

        tbl = Table(data, colWidths=[90*mm, 60*mm, 40*mm])
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B2A4A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, -2), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, -2), (-1, -1), colors.HexColor("#FFF9E6")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 6),
            ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 8*mm))
        story.append(Paragraph("Thank you for staying with us. We look forward to welcoming you again!",
                                ParagraphStyle("footer", fontSize=10, textColor=colors.grey)))

        doc.build(story)
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/pdf",
                                  headers={"Content-Disposition": f"attachment; filename={invoice.invoice_number}.pdf"})
    except ImportError:
        raise HTTPException(status_code=500, detail="PDF generation requires reportlab. Install it in the backend.")
