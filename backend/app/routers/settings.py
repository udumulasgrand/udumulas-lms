from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from ..database import get_db
from ..models import Setting
from ..auth import get_current_user, require_admin
import os, shutil, base64

router = APIRouter(prefix="/api/settings", tags=["settings"])
SENSITIVE_KEYS = {"sms_api_key", "smtp_password", "twilio_account_sid"}


def setting_to_dict(s: Setting, mask_sensitive: bool = True):
    value = s.setting_value
    if mask_sensitive and s.is_sensitive and value:
        value = "••••••••" if len(value) > 0 else ""
    return {
        "setting_id": s.setting_id,
        "setting_key": s.setting_key,
        "setting_value": value,
        "setting_group": s.setting_group,
        "description": s.description,
        "is_sensitive": s.is_sensitive,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


@router.get("")
def get_all_settings(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    settings = db.query(Setting).order_by(Setting.setting_group, Setting.setting_key).all()
    # Staff can see settings but not sensitive values
    mask = getattr(current_user.role, 'value', current_user.role) != "admin"
    return [setting_to_dict(s, mask_sensitive=mask) for s in settings]


@router.get("/public")
def get_public_settings(db: Session = Depends(get_db)):
    """Public settings like hotel name, logo - no auth needed."""
    public_keys = ["hotel_name", "hotel_tagline", "logo_path", "hotel_phone",
                   "hotel_email", "hotel_address", "primary_color", "accent_color"]
    settings = db.query(Setting).filter(Setting.setting_key.in_(public_keys)).all()
    return {s.setting_key: s.setting_value for s in settings}


@router.get("/group/{group}")
def get_settings_by_group(group: str, db: Session = Depends(get_db),
                           current_user=Depends(get_current_user)):
    settings = db.query(Setting).filter(Setting.setting_group == group).all()
    return [setting_to_dict(s) for s in settings]


class SettingUpdate(BaseModel):
    value: str


@router.put("/{setting_key}")
def update_setting(setting_key: str, body: SettingUpdate,
                   db: Session = Depends(get_db), current_user=Depends(require_admin)):
    setting = db.query(Setting).filter(Setting.setting_key == setting_key).first()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found")
    setting.setting_value = body.value
    setting.updated_by = current_user.user_id
    db.commit()
    return {"success": True, "setting_key": setting_key, "message": "Setting updated"}


class BulkSettingUpdate(BaseModel):
    settings: dict


@router.put("")
def bulk_update_settings(body: BulkSettingUpdate,
                          db: Session = Depends(get_db), current_user=Depends(require_admin)):
    updated = []
    for key, value in body.settings.items():
        setting = db.query(Setting).filter(Setting.setting_key == key).first()
        if setting:
            setting.setting_value = str(value)
            setting.updated_by = current_user.user_id
            updated.append(key)
    db.commit()
    return {"success": True, "updated": updated, "count": len(updated)}


@router.post("/logo")
async def upload_logo(logo: UploadFile = File(...),
                      db: Session = Depends(get_db),
                      current_user=Depends(require_admin)):
    """Upload a new logo for the hotel."""
    ext = os.path.splitext(logo.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".svg", ".webp"]:
        raise HTTPException(status_code=400, detail="Logo must be JPG, PNG, SVG, or WebP")
    content = await logo.read()
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Logo must be under 2MB")

    save_path = os.path.join(os.getenv("UPLOAD_DIR", "./uploads"), f"hotel_logo{ext}")
    with open(save_path, "wb") as f:
        f.write(content)

    logo_url = f"/uploads/hotel_logo{ext}"
    setting = db.query(Setting).filter(Setting.setting_key == "logo_path").first()
    if setting:
        setting.setting_value = logo_url
    else:
        db.add(Setting(setting_key="logo_path", setting_value=logo_url,
                       setting_group="hotel", description="Hotel logo path"))
    db.commit()
    return {"success": True, "logo_path": logo_url}


@router.get("/invoice/{checkin_id}")
def get_invoice_details(checkin_id: int, db: Session = Depends(get_db),
                         current_user=Depends(get_current_user)):
    from ..models import Invoice, Checkin
    invoice = db.query(Invoice).filter(Invoice.checkin_id == checkin_id).first()
    checkin = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    hotel_name = db.query(Setting).filter(Setting.setting_key == "hotel_name").first()
    hotel_address = db.query(Setting).filter(Setting.setting_key == "hotel_address").first()
    hotel_phone = db.query(Setting).filter(Setting.setting_key == "hotel_phone").first()
    gst_number = db.query(Setting).filter(Setting.setting_key == "gst_number").first()

    return {
        "invoice": {
            "invoice_id": invoice.invoice_id,
            "invoice_number": invoice.invoice_number,
            "checkin_datetime": invoice.checkin_datetime.isoformat(),
            "checkout_datetime": invoice.checkout_datetime.isoformat(),
            "nights": invoice.nights,
            "tariff_per_night": float(invoice.tariff_per_night),
            "room_charges": float(invoice.room_charges),
            "additional_charges": float(invoice.additional_charges or 0),
            "gst_amount": float(invoice.gst_amount or 0),
            "discount": float(invoice.discount or 0),
            "deposit_paid": float(invoice.deposit_paid or 0),
            "deposit_refunded": float(invoice.deposit_refunded or 0),
            "total_amount": float(invoice.total_amount),
            "payment_mode": invoice.payment_mode,
            "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        },
        "customer": {
            "name": f"{invoice.customer.first_name} {invoice.customer.last_name}",
            "phone": invoice.customer.phone,
            "email": invoice.customer.email,
            "address": invoice.customer.address,
        },
        "room": {
            "room_number": invoice.room.room_number,
            "room_type": invoice.room.room_type,
        },
        "hotel": {
            "name": hotel_name.setting_value if hotel_name else "Udumula's Grand",
            "address": hotel_address.setting_value if hotel_address else "",
            "phone": hotel_phone.setting_value if hotel_phone else "",
            "gst_number": gst_number.setting_value if gst_number else "",
        }
    }


@router.post("/test-alert")
def test_alert(body: dict, db: Session = Depends(get_db), current_user=Depends(require_admin)):
    """Send a test SMS or email using current settings."""
    from ..services.alert_service import send_sms, send_email, is_sms_enabled, is_email_enabled
    channel = body.get("channel", "email")

    admin_email = None
    admin_phone = None
    s_email = db.query(Setting).filter(Setting.setting_key == "admin_email").first()
    s_phone = db.query(Setting).filter(Setting.setting_key == "admin_phone").first()
    if s_email:
        admin_email = s_email.setting_value
    if s_phone:
        admin_phone = s_phone.setting_value

    if channel == "sms":
        if not is_sms_enabled(db):
            raise HTTPException(status_code=400, detail="SMS is not enabled")
        if not admin_phone:
            raise HTTPException(status_code=400, detail="Set admin_phone in settings first")
        send_sms(db, admin_phone, "Test SMS from Udumula's Grand LMS ✓", None, None, "custom")
    else:
        if not is_email_enabled(db):
            raise HTTPException(status_code=400, detail="Email is not enabled")
        if not admin_email:
            raise HTTPException(status_code=400, detail="Set admin_email in settings first")
        send_email(db, admin_email, "Test Email from LMS", "This is a test notification from Udumula's Grand LMS ✓",
                   None, None, "custom")
    return {"success": True, "message": f"Test {channel} sent to configured admin contact"}
