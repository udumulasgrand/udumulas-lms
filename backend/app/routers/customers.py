from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, func
from typing import Optional
from ..database import get_db
from ..models import Customer, Checkin, CheckinStatus, Invoice, Room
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


class CustomerUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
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


def customer_to_dict(c: Customer) -> dict:
    return {
        "id": c.customer_id,           # normalized — frontend uses c.id
        "customer_id": c.customer_id,
        "first_name": c.first_name,
        "last_name": c.last_name,
        "full_name": f"{c.first_name} {c.last_name}",
        "phone": c.phone,
        "email": c.email,
        "address": c.address,
        "city": c.address,             # alias for UI
        "state": None,
        "id_type": str(c.id_type.value) if c.id_type else None,
        "id_number": c.id_number,
        "nationality": c.nationality,
        "gender": c.gender,
        "is_vip": c.is_vip or False,
        "is_blacklisted": c.blacklisted or False,
        "blacklisted": c.blacklisted or False,
        "blacklist_reason": c.blacklist_reason,
        "total_stays": c.total_visits or 0,
        "is_active": c.is_active,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("/autocomplete")
def autocomplete_customer(phone: str = Query(...), db: Session = Depends(get_db),
                           current_user=Depends(get_current_user)):
    customers = db.query(Customer).filter(
        Customer.phone.like(f"{phone}%"), Customer.is_active == True
    ).limit(5).all()
    return [customer_to_dict(c) for c in customers]


@router.get("")
def list_customers(
    search: Optional[str] = None,
    is_vip: Optional[bool] = None,
    is_blacklisted: Optional[bool] = None,
    blacklisted: Optional[bool] = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = db.query(Customer).filter(Customer.is_active == True)
    if search:
        query = query.filter(or_(
            Customer.first_name.ilike(f"%{search}%"),
            Customer.last_name.ilike(f"%{search}%"),
            Customer.phone.ilike(f"%{search}%"),
            Customer.address.ilike(f"%{search}%"),
        ))
    if is_vip is True:
        query = query.filter(Customer.is_vip == True)
    bl = blacklisted if blacklisted is not None else is_blacklisted
    if bl is True:
        query = query.filter(Customer.blacklisted == True)

    total = query.count()
    customers = query.order_by(Customer.first_name).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "customers": [customer_to_dict(c) for c in customers]}


@router.get("/{customer_id}/history")
def get_customer_history(customer_id: int, db: Session = Depends(get_db),
                          current_user=Depends(get_current_user)):
    checkins = db.query(Checkin).filter(Checkin.customer_id == customer_id).order_by(
        Checkin.checkin_datetime.desc()
    ).all()
    result = []
    for ch in checkins:
        nights = ch.total_nights
        if not nights and ch.actual_checkout:
            nights = max(1, (ch.actual_checkout.date() - ch.checkin_datetime.date()).days)
        result.append({
            "id": ch.checkin_id,
            "room_number": ch.room.room_number if ch.room else None,
            "room_type": str(ch.room.room_type.value) if ch.room and ch.room.room_type else None,
            "check_in_date": ch.checkin_datetime.isoformat(),
            "check_out_date": ch.actual_checkout.isoformat() if ch.actual_checkout else None,
            "nights": nights or 0,
            "tariff_per_night": float(ch.tariff_per_night),
            "total_amount": float(ch.total_amount) if ch.total_amount else None,
            "status": str(ch.status.value) if ch.status else "active",
        })
    return result


@router.get("/{customer_id}")
def get_customer(customer_id: int, db: Session = Depends(get_db),
                 current_user=Depends(get_current_user)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer_to_dict(c)


@router.post("")
def create_customer(body: CustomerCreate, db: Session = Depends(get_db),
                    current_user=Depends(get_current_user)):
    existing = db.query(Customer).filter(Customer.phone == body.phone).first()
    if existing:
        raise HTTPException(status_code=409, detail="Phone number already registered")
    c = Customer(**body.dict())
    db.add(c)
    db.commit()
    db.refresh(c)
    return customer_to_dict(c)


@router.put("/{customer_id}")
def update_customer(customer_id: int, body: CustomerUpdate,
                    db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    for k, v in body.dict(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return customer_to_dict(c)


@router.patch("/{customer_id}/vip")
def toggle_vip(customer_id: int, body: dict, db: Session = Depends(get_db),
               current_user=Depends(require_admin)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    c.is_vip = body.get("is_vip", not c.is_vip)
    db.commit()
    return customer_to_dict(c)


@router.patch("/{customer_id}/blacklist")
def toggle_blacklist(customer_id: int, body: dict, db: Session = Depends(get_db),
                     current_user=Depends(require_admin)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    c.blacklisted = body.get("is_blacklisted", not c.blacklisted)
    c.blacklist_reason = body.get("blacklist_reason", c.blacklist_reason)
    db.commit()
    return customer_to_dict(c)


@router.delete("/{customer_id}")
def soft_delete_customer(customer_id: int, db: Session = Depends(get_db),
                          current_user=Depends(require_admin)):
    c = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    c.is_active = False
    db.commit()
    return {"success": True}
