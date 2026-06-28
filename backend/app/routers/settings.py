from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from ..database import get_db
from ..models import Setting, Room
from ..auth import get_current_user, require_admin
import os, shutil, base64

router = APIRouter(prefix="/api/settings", tags=["settings"])

# Keys whose values must NOT be returned to non-admin users (and the GET
# endpoint masks them). Includes both legacy and current names so a
# deployment populated with either is protected.
SENSITIVE_KEYS = {
    "sms_api_key",            # legacy generic SMS key
    "twilio_auth_token",      # current Twilio auth token (frontend writes this)
    "twilio_account_sid",     # account SID is also semi-sensitive
    "msg91_auth_key",         # MSG91 auth key
    "smtp_password",
    "agent_anthropic_key",    # Claude API key
    "agent_openai_key",       # OpenAI API key
}


# Tariff settings → room.base_tariff sync
# When admin updates a tariff_X setting, every room of that type should
# immediately reflect the new rate (so the New Check-in modal, Rooms grid,
# Room Detail modal etc. show the new default without a manual update).
TARIFF_SETTING_TO_ROOM_TYPE = {
    "tariff_deluxe_ac": "deluxe_ac",
    "tariff_ac": "ac",
    "tariff_non_ac": "non_ac",
    "tariff_house": "house",
}


def sync_room_tariff_from_setting(db: Session, setting_key: str, value) -> int:
    """If `setting_key` is a tariff_X key, propagate its value to
    `room.base_tariff` for every room of that type. Returns rows updated."""
    room_type = TARIFF_SETTING_TO_ROOM_TYPE.get(setting_key)
    if not room_type:
        return 0
    try:
        new_tariff = float(value)
    except (TypeError, ValueError):
        return 0
    if new_tariff < 0:
        return 0
    # bulk update — single SQL statement, no Python loop
    rows = (db.query(Room)
              .filter(Room.room_type == room_type)
              .update({"base_tariff": new_tariff}, synchronize_session=False))
    return rows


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
    """Public settings like hotel name, logo, tariffs - no auth needed."""
    public_keys = ["hotel_name", "hotel_tagline", "logo_path", "hotel_phone",
                   "hotel_email", "hotel_address", "primary_color", "accent_color",
                   "agent_enabled",
                   # Tariff defaults are needed on the New Check-in form so the
                   # rent field can pre-fill correctly. Not sensitive.
                   "tariff_deluxe_ac", "tariff_ac", "tariff_non_ac", "tariff_house",
                   "gst_rate", "gst_enabled", "gst_threshold",
                   "upi_id", "gpay_number", "phonepe_number", "paytm_number",
                   "guest_signature_required", "guest_declaration_text"]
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
    str_val = "" if body.value is None else str(body.value)
    if setting:
        setting.setting_value = str_val
        setting.updated_by = current_user.user_id
        # Backfill: if this key is sensitive but the row was created before
        # we tracked that, set the flag now.
        if setting_key in SENSITIVE_KEYS and not setting.is_sensitive:
            setting.is_sensitive = True
        action = "updated"
    else:
        # Auto-create instead of returning 404. Same auto-grouping as bulk.
        group = "system"
        for prefix, grp in (("hotel_", "hotel"), ("tariff_", "tariff"),
                            ("gst_", "tariff"), ("gstin", "tariff"),
                            ("sms_", "alerts"), ("twilio_", "alerts"),
                            ("smtp_", "alerts"), ("email_", "alerts"),
                            ("agent_", "agent"),
                            ("staff_token", "security"), ("admin_token", "security"),
                            ("guest_signature", "security"), ("guest_declaration", "security"),
                            ("staff_remote_access", "security"),
                            ("lodge_network", "security"),
                            ("upi_", "tariff"), ("phonepe_", "tariff"), ("gpay_", "tariff"),
                            ("paytm_", "tariff")):
            if setting_key.startswith(prefix):
                group = grp; break
        db.add(Setting(setting_key=setting_key, setting_value=str_val,
                       setting_group=group, description="Auto-created",
                       is_sensitive=(setting_key in SENSITIVE_KEYS),
                       updated_by=current_user.user_id))
        action = "created"
    # Auto-propagate tariff changes into rooms.base_tariff (R1).
    synced_rooms = sync_room_tariff_from_setting(db, setting_key, str_val)
    db.commit()
    return {
        "success": True,
        "setting_key": setting_key,
        "action": action,
        "message": f"Setting {action}",
        "rooms_synced": synced_rooms,
    }


class BulkSettingUpdate(BaseModel):
    settings: dict


@router.put("")
def bulk_update_settings(body: BulkSettingUpdate,
                          db: Session = Depends(get_db), current_user=Depends(require_admin)):
    """Bulk-update many settings in one PUT.

    Auto-CREATES rows for keys that don't yet exist in the database, instead
    of silently dropping them. Many of the keys the frontend writes
    (`checkout_hour`, `daily_summary_enabled`, `email_from_name`, etc.)
    weren't seeded by init.sql — without this auto-create the admin would
    save a setting, see a green toast, and the value would be silently
    discarded. Returns separate `updated` and `created` lists so admin can
    see what actually happened.
    """
    updated = []
    created = []
    rooms_synced_total = 0
    for key, value in body.settings.items():
        setting = db.query(Setting).filter(Setting.setting_key == key).first()
        str_val = "" if value is None else str(value)
        if setting:
            setting.setting_value = str_val
            setting.updated_by = current_user.user_id
            # Backfill: secret-flag legacy rows for known sensitive keys.
            if key in SENSITIVE_KEYS and not setting.is_sensitive:
                setting.is_sensitive = True
            updated.append(key)
        else:
            # Auto-create. Group/description are inferred from the key prefix.
            group = "system"
            for prefix, grp in (("hotel_", "hotel"), ("tariff_", "tariff"),
                                ("gst_", "tariff"), ("gstin", "tariff"),
                                ("sms_", "alerts"), ("twilio_", "alerts"),
                                ("smtp_", "alerts"), ("email_", "alerts"),
                                ("agent_", "agent"),
                                ("checkout_", "system"), ("backup_", "system"),
                                ("daily_summary", "alerts"), ("overdue_", "alerts"),
                                ("session_", "system"), ("max_login", "system"),
                                ("lockout_", "system"), ("reminder_", "alerts"),
                                ("maintenance_", "system"),
                                ("staff_token", "security"), ("admin_token", "security"),
                                ("guest_signature", "security"), ("guest_declaration", "security"),
                                ("staff_remote_access", "security"),
                                ("lodge_network", "security"),
                                ("upi_", "tariff"), ("phonepe_", "tariff"), ("gpay_", "tariff"),
                                ("paytm_", "tariff")):
                if key.startswith(prefix):
                    group = grp
                    break
            db.add(Setting(setting_key=key, setting_value=str_val,
                           setting_group=group,
                           description=f"Auto-created by Settings save",
                           is_sensitive=(key in SENSITIVE_KEYS),
                           updated_by=current_user.user_id))
            created.append(key)
        # Auto-propagate tariff changes (R1).
        rooms_synced_total += sync_room_tariff_from_setting(db, key, str_val)
    db.commit()
    return {
        "success": True,
        "updated": updated,
        "created": created,
        "count": len(updated) + len(created),
        "rooms_synced": rooms_synced_total,
    }


@router.post("/logo")
async def upload_logo(
    logo: Optional[UploadFile] = File(None),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user=Depends(require_admin),
):
    """Upload a new logo for the hotel.

    Accepts the file under either field name `logo` or `file` — the frontend
    historically posted as `file`, the API doc says `logo`. We accept both
    so neither side has to know.
    """
    upload = logo or file
    if upload is None or not upload.filename:
        raise HTTPException(status_code=422, detail="No file provided (use field name 'logo' or 'file')")

    ext = os.path.splitext(upload.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".svg", ".webp"]:
        raise HTTPException(status_code=400, detail="Logo must be JPG, PNG, SVG, or WebP")
    content = await upload.read()
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Logo must be under 2MB")

    # Cache-bust by adding a timestamp to the filename so browsers refresh.
    from datetime import datetime as _dt
    ts = _dt.now().strftime("%Y%m%d%H%M%S")
    fname = f"hotel_logo_{ts}{ext}"
    save_dir = os.getenv("UPLOAD_DIR", "./uploads")
    os.makedirs(save_dir, exist_ok=True)
    save_path = os.path.join(save_dir, fname)
    with open(save_path, "wb") as f:
        f.write(content)

    logo_url = f"/uploads/{fname}"
    setting = db.query(Setting).filter(Setting.setting_key == "logo_path").first()
    if setting:
        setting.setting_value = logo_url
    else:
        db.add(Setting(setting_key="logo_path", setting_value=logo_url,
                       setting_group="hotel", description="Hotel logo path"))
    db.commit()
    return {"success": True, "logo_path": logo_url}


# ─── R7: Test alert endpoint ────────────────────────────────────────────────
# The Settings page has "Send test SMS" and "Send test email" buttons that
# previously hit a 404 because no endpoint existed. This handler uses the
# already-configured credentials and sends to the admin's own contact info
# (admin_phone / admin_email) so test traffic doesn't accidentally go to a guest.

class TestAlertRequest(BaseModel):
    channel: str  # "sms" | "email"


@router.post("/test-alert")
def test_alert(body: TestAlertRequest, db: Session = Depends(get_db),
               current_user=Depends(require_admin)):
    from ..services.alert_service import (
        get_setting, get_hotel_name, send_sms, send_email,
        is_sms_enabled, is_email_enabled,
    )
    channel = (body.channel or "").lower()
    if channel not in ("sms", "email"):
        raise HTTPException(status_code=400, detail="channel must be 'sms' or 'email'")

    hotel = get_hotel_name(db)

    if channel == "sms":
        if not is_sms_enabled(db):
            raise HTTPException(
                status_code=400,
                detail="SMS is not enabled. Turn on 'sms_enabled' in Settings and configure provider credentials first.",
            )
        target = get_setting(db, "admin_phone", "")
        if not target:
            raise HTTPException(
                status_code=400,
                detail="No 'admin_phone' configured in Settings. Set it before sending a test SMS.",
            )
        msg = f"[{hotel}] Test SMS from your Lodge Management System. If you received this, SMS is working."
        try:
            alert = send_sms(db, target, msg, event_type="custom")
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"SMS provider error: {e}")
        # send_sms returns the persisted Alert row; its status tells us what really happened.
        status_val = getattr(alert.status, "value", str(alert.status))
        if status_val != "sent":
            raise HTTPException(
                status_code=502,
                detail=f"SMS not sent (status={status_val}): {alert.error_message or 'unknown error'}",
            )
        return {"success": True, "channel": "sms", "sent_to": target}

    # email
    if not is_email_enabled(db):
        raise HTTPException(
            status_code=400,
            detail="Email is not enabled. Turn on 'email_enabled' in Settings and configure SMTP first.",
        )
    target = get_setting(db, "admin_email", "")
    if not target:
        raise HTTPException(
            status_code=400,
            detail="No 'admin_email' configured in Settings. Set it before sending a test email.",
        )
    subject = f"Test email from {hotel} LMS"
    body_html = f"""
    <html><body style="font-family:Arial;padding:20px;background:#FDF8EE">
      <div style="max-width:500px;margin:0 auto;background:#fff;padding:30px;border-radius:12px">
        <h2 style="color:#1B2A4A">{hotel}</h2>
        <p>This is a test email from your Lodge Management System.</p>
        <p>If you received this, email delivery is working correctly.</p>
        <p style="color:#666;font-size:12px;margin-top:20px">
          Triggered by: {current_user.username if hasattr(current_user, 'username') else 'admin'}
        </p>
      </div>
    </body></html>"""
    try:
        alert = send_email(db, target, subject, body_html, event_type="custom")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Email provider error: {e}")
    status_val = getattr(alert.status, "value", str(alert.status))
    if status_val != "sent":
        raise HTTPException(
            status_code=502,
            detail=f"Email not sent (status={status_val}): {alert.error_message or 'unknown error'}",
        )
    return {"success": True, "channel": "email", "sent_to": target}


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
            "advance_adjusted": float(invoice.advance_adjusted or 0),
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
