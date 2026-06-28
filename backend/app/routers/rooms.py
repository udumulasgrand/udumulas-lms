from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from ..database import get_db
from ..models import Room, RoomStatus, Checkin, CheckinStatus, Customer
from ..auth import get_current_user, require_admin, require_permission
from pydantic import BaseModel
from datetime import date, datetime
from ..timezone import now_ist

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


def room_to_dict(r: Room, include_active_checkin: bool = True):
    active_checkin = None
    ac = None
    if include_active_checkin:
        ac = next((ch for ch in r.checkins if ch.status == CheckinStatus.active), None)
        if ac:
            active_checkin = {
                "checkin_id": ac.checkin_id,
                "customer_id": ac.customer_id,
                "customer_name": f"{ac.customer.first_name} {ac.customer.last_name}" if ac.customer else "Unknown",
                "customer_phone": ac.customer.phone if ac.customer else "N/A",
                "checkin_datetime": ac.checkin_datetime.isoformat(),
                "expected_checkout": ac.expected_checkout.isoformat() if ac.expected_checkout else None,
                "deposit_amount": float(ac.deposit_amount),
                "members_count": ac.members_count,
                "tariff_per_night": float(ac.tariff_per_night),
            }

    # Determine effective status. expected_checkout is a DateTime, so compare
    # against datetime.now() — a 10:30 AM checkout should only flip to
    # "checkout_due" once 10:30 has actually passed.
    effective_status = r.status
    if ac and r.status == "occupied":
        exp_checkout = ac.expected_checkout
        if exp_checkout:
            # If it's a date object (not datetime), convert it to datetime
            if not isinstance(exp_checkout, datetime) and isinstance(exp_checkout, date):
                exp_checkout = datetime.combine(exp_checkout, datetime.min.time())
            
            # If Postgres returns a timezone-aware datetime, make it naive for comparison
            if isinstance(exp_checkout, datetime) and exp_checkout.tzinfo is not None:
                exp_checkout = exp_checkout.replace(tzinfo=None)
                
            if exp_checkout <= now_ist():
                effective_status = "checkout_due"

    return {
        "room_id": r.room_id,
        "room_number": r.room_number,
        "floor": r.floor,
        "room_type": r.room_type,
        "has_ac": r.has_ac,
        "base_tariff": float(r.base_tariff),
        "max_occupancy": r.max_occupancy,
        "amenities": r.amenities,
        "status": effective_status,
        "is_active": r.is_active,
        "description": r.description,
        "active_checkin": active_checkin,
    }


@router.get("")
def list_rooms(
    type: Optional[str] = None,
    status: Optional[str] = None,
    floor: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = db.query(Room).filter(Room.is_active == True)

    if type:
        if type == "deluxe":
            query = query.filter(Room.room_type == "deluxe_ac")
        else:
            query = query.filter(Room.room_type == type)

    if status and status != "all":
        if status == "checkout_due":
            # Special: occupied rooms whose expected_checkout (datetime) has passed.
            now = now_ist()
            rooms = db.query(Room).filter(Room.status == RoomStatus.occupied, Room.is_active == True).all()
            return [room_to_dict(r) for r in rooms
                    if any(ch.status == CheckinStatus.active and ch.expected_checkout
                           and (datetime.combine(ch.expected_checkout, datetime.min.time()) if isinstance(ch.expected_checkout, date) and not isinstance(ch.expected_checkout, datetime) else ch.expected_checkout) <= now for ch in r.checkins)]
        else:
            query = query.filter(Room.status == status)

    if floor:
        query = query.filter(Room.floor == floor)

    rooms = query.order_by(Room.room_number).all()
    return [room_to_dict(r) for r in rooms]


@router.get("/available")
def get_available_rooms(type: Optional[str] = None, db: Session = Depends(get_db),
                        current_user=Depends(get_current_user)):
    query = db.query(Room).filter(Room.status == RoomStatus.available, Room.is_active == True)
    if type:
        if type == "ac":
            query = query.filter(Room.has_ac == True)
        elif type == "non_ac":
            query = query.filter(Room.has_ac == False)
        elif type == "deluxe":
            query = query.filter(Room.room_type == "deluxe_ac")
    return [room_to_dict(r) for r in query.order_by(Room.room_number).all()]


@router.get("/{room_id}")
def get_room(room_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(Room).filter(Room.room_id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return room_to_dict(room, include_active_checkin=True)


class RoomStatusUpdate(BaseModel):
    status: str
    description: Optional[str] = None


@router.put("/{room_id}/status")
def update_room_status(room_id: int, body: RoomStatusUpdate,
                       db: Session = Depends(get_db), current_user=Depends(require_permission("rooms.write"))):
    room = db.query(Room).filter(Room.room_id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")

    try:
        new_status = RoomStatus(body.status)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid room status. Use available, occupied, maintenance, or blocked.",
        )

    active_checkin = db.query(Checkin).filter(
        Checkin.room_id == room.room_id,
        Checkin.status == CheckinStatus.active,
    ).first()

    if active_checkin and new_status != RoomStatus.occupied:
        raise HTTPException(
            status_code=409,
            detail="Room has an active guest. Please process checkout before marking it available, maintenance, or blocked.",
        )
    if not active_checkin and new_status == RoomStatus.occupied:
        raise HTTPException(
            status_code=409,
            detail="Cannot mark a room occupied without an active check-in. Use New Check-in instead.",
        )

    room.status = new_status.value
    if body.description is not None:
        room.description = body.description
    db.commit()
    return {"success": True, "room_number": room.room_number, "status": room.status}
    
class RoomCreate(BaseModel):
    room_number: str
    floor: int
    room_type: str
    base_tariff: float
    max_occupancy: int = 2
    has_ac: bool = False
    amenities: Optional[str] = None
    description: Optional[str] = None

@router.post("")
def create_room(body: RoomCreate, db: Session = Depends(get_db), current_user=Depends(require_permission("rooms.write"))):
    existing = db.query(Room).filter(Room.room_number == body.room_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="Room number already exists")
    room = Room(**body.dict())
    db.add(room)
    db.commit()
    db.refresh(room)
    return room_to_dict(room)


class RoomTariffUpdate(BaseModel):
    base_tariff: float
    max_occupancy: Optional[int] = None
    amenities: Optional[str] = None


@router.put("/{room_id}/tariff")
def update_room_tariff(room_id: int, body: RoomTariffUpdate,
                       db: Session = Depends(get_db), current_user=Depends(require_permission("rooms.write"))):
    room = db.query(Room).filter(Room.room_id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    room.base_tariff = body.base_tariff
    if body.max_occupancy:
        room.max_occupancy = body.max_occupancy
    if body.amenities is not None:
        room.amenities = body.amenities
    db.commit()
    return {"success": True, "message": "Room updated"}
