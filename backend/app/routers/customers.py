from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, func
from typing import Optional, List
from ..database import get_db
from ..models import Customer, Checkin, CheckinStatus
from ..auth import get_current_user, require_admin
from pydantic import BaseModel, validator
from datetime import date
import re

router = APIRouter(prefix="/api/customers", tags=["customers"])


class CustomerCreate(BaseModel):
    first_name: str
    last_name: str
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    id_type: str
    id_number: str
    date_of_birth: Optional[date] = None
    nationality: str = "Indian"
    gender: Optional[str] = None
    is_vip: bool = False

    @validator("phone")
    def validate_phone(cls, v):
        if not re.match(r"^\d{10}$", v):
            raise ValueError("Phone must be exactly 10 digits")
        return v

    @validator("gender", "email", "address", "nationality")
    def empty_to_none(cls, v):
        if v == "":
            return None
        return v


class CustomerUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    id_type: Optional[str] = None
    id_number: Optional[str] = None
    date_of_birth: Optional[date] = None
    nationality: Optional[str] = None
    gender: Optional[str] = None
    is_vip: Optional[bool] = None
    blacklisted: Optional[bool] = None
    blacklist_reason: Optional[str] = None

    @validator("gender", "email", "address", "nationality")
    def empty_to_none(cls, v):
        if v == "":
            return None
        return v


def customer_to_dict(c: Customer, include_history: bool = False):
    # Compute last_room safely (sorted by checkin_datetime, most recent)
    sorted_checkins = sorted(c.checkins or [], key=lambda x: x.checkin_datetime, reverse=True) if c.checkins else []
    last_room = sorted_checkins[0].room.room_number if sorted_checkins and sorted_checkins[0].room else None
    data = {
        "customer_id": c.customer_id,
        "first_name": c.first_name,
        "last_name": c.last_name,
        "full_name": f"{c.first_name} {c.last_name}",
        "phone": c.phone,
        "email": c.email,
        "address": c.address,
        "id_type": c.id_type,
        "id_number": c.id_number,
        "id_proof_path": c.id_proof_path,
        "date_of_birth": c.date_of_birth.isoformat() if c.date_of_birth else None,
        "nationality": c.nationality,
        "gender": c.gender,
        "total_visits": c.total_visits,
        "is_vip": c.is_vip,
        "blacklisted": c.blacklisted,
        "blacklist_reason": c.blacklist_reason,
        "imported_from_excel": c.imported_from_excel,
        "is_active": c.is_active,
        "current_stay": next((
            {
                "checkin_id": ch.checkin_id,
                "room_number": ch.room.room_number if ch.room else None,
                "room_type": ch.room.room_type if ch.room else None,
                "checkin_datetime": ch.checkin_datetime.isoformat(),
                "tariff_per_night": float(ch.tariff_per_night)
            }
            for ch in (c.checkins or [])
            if ch.status == CheckinStatus.active
        ), None),
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }
    if include_history:
        data["checkin_history"] = [
            {
                "checkin_id": ch.checkin_id,
                "room_number": ch.room.room_number if ch.room else None,
                "room_type": ch.room.room_type if ch.room else None,
                "checkin_datetime": ch.checkin_datetime.isoformat(),
                "actual_checkout": ch.actual_checkout.isoformat() if ch.actual_checkout else None,
                "expected_checkout": ch.expected_checkout.isoformat() if ch.expected_checkout else None,
                "members_count": ch.members_count,
                "deposit_amount": float(ch.deposit_amount),
                "total_amount": float(ch.total_amount) if ch.total_amount else None,
                "status": ch.status,
                "payment_mode": ch.payment_mode,
            }
            for ch in sorted(c.checkins, key=lambda x: x.checkin_datetime, reverse=True)
        ]
        data["stats"] = {
            "total_nights": sum(
                (ch.total_nights or 0) for ch in c.checkins if ch.status == CheckinStatus.checked_out
            ),
            "total_spent": float(sum(
                (ch.total_amount or 0) for ch in c.checkins if ch.status == CheckinStatus.checked_out
            )),
            "last_room": last_room,
        }
    return data


@router.get("/autocomplete")
def autocomplete_customer(phone: str = Query(...), db: Session = Depends(get_db),
                           current_user=Depends(get_current_user)):
    if len(phone) < 4:
        return []
    customers = db.query(Customer).filter(
        Customer.phone.like(f"%{phone}%"),
        Customer.is_active == True,
        Customer.blacklisted == False
    ).limit(10).all()
    def _last_room(c):
        sc = sorted(c.checkins or [], key=lambda x: x.checkin_datetime, reverse=True) if c.checkins else []
        return sc[0].room.room_number if sc and sc[0].room else None
    return [{"customer_id": c.customer_id, "full_name": f"{c.first_name} {c.last_name}",
             "phone": c.phone, "total_visits": c.total_visits,
             "last_room": _last_room(c)} for c in customers]


@router.get("")
def list_customers(
    search: Optional[str] = None,
    phone: Optional[str] = None,
    id_number: Optional[str] = None,
    is_vip: Optional[bool] = None,
    blacklisted: Optional[bool] = None,
    staying: Optional[bool] = None,
    page: int = 1, limit: int = 20,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = db.query(Customer).filter(Customer.is_active == True)

    if search:
        query = query.filter(or_(
            Customer.first_name.ilike(f"%{search}%"),
            Customer.last_name.ilike(f"%{search}%"),
            Customer.phone.like(f"%{search}%")
        ))
    if phone:
        query = query.filter(Customer.phone.like(f"%{phone}%"))
    if id_number:
        query = query.filter(Customer.id_number == id_number)
    if is_vip is not None:
        query = query.filter(Customer.is_vip == is_vip)
    if blacklisted is not None:
        query = query.filter(Customer.blacklisted == blacklisted)
    if staying:
        query = query.join(Checkin).filter(Checkin.status == CheckinStatus.active)

    total = query.count()
    customers = query.order_by(Customer.created_at.desc()).offset((page - 1) * limit).limit(limit).all()
    return {"total": total, "page": page, "limit": limit,
            "data": [customer_to_dict(c) for c in customers]}


@router.get("/{customer_id}")
def get_customer(customer_id: int, db: Session = Depends(get_db),
                 current_user=Depends(get_current_user)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer_to_dict(c, include_history=True)


@router.post("")
def create_customer(body: CustomerCreate, db: Session = Depends(get_db),
                    current_user=Depends(get_current_user)):
    existing = db.query(Customer).filter(Customer.phone == body.phone).first()
    if existing:
        raise HTTPException(status_code=400, detail="Phone number already registered")

    customer = Customer(**body.dict())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return {"customer_id": customer.customer_id, "message": "Customer created"}


@router.put("/{customer_id}")
def update_customer(customer_id: int, body: CustomerUpdate,
                    db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    for field, value in body.dict(exclude_unset=True).items():
        setattr(customer, field, value)
    db.commit()
    return {"success": True, "message": "Customer updated"}


@router.patch("/{customer_id}/vip")
def toggle_vip(customer_id: int, body: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.is_vip = body.get("is_vip", not customer.is_vip)
    db.commit()
    db.refresh(customer)
    return customer_to_dict(customer)

@router.patch("/{customer_id}/blacklist")
def toggle_blacklist(customer_id: int, body: dict, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.blacklisted = body.get("is_blacklisted", not customer.blacklisted)
    customer.blacklist_reason = body.get("blacklist_reason")
    db.commit()
    db.refresh(customer)
    return customer_to_dict(customer)

@router.get("/{customer_id}/history")
def get_customer_history(customer_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    res = customer_to_dict(c, include_history=True)
    return res["checkin_history"]

@router.delete("/{customer_id}")
def soft_delete_customer(customer_id: int, db: Session = Depends(get_db),
                         current_user=Depends(require_admin)):
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.is_active = False
    db.commit()
    return {"success": True, "message": "Customer deactivated"}
