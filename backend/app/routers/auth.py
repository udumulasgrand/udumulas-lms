from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timedelta
import os, json, random

from ..database import get_db
from ..models import User, LoginAttempt, Setting
from ..auth import (
    verify_password, get_password_hash, create_access_token, get_current_user,
    require_admin, is_admin_user, get_user_permissions, ALL_PERMISSIONS,
    DEFAULT_STAFF_PERMISSIONS,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
MAX_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOCKOUT_MINUTES = 15
OTP_TTL_MINUTES = 5


# ───────────────────────── helpers ─────────────────────────
def _get_setting(db: Session, key: str, default: str = "") -> str:
    s = db.query(Setting).filter(Setting.setting_key == key).first()
    return s.setting_value if (s and s.setting_value) else default


def _user_public(user: User, db: Optional[Session] = None) -> dict:
    return {
        "user_id": user.user_id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "email": user.email,
        "phone": user.phone,
        "is_active": user.is_active,
        "otp_mode": getattr(user, "otp_mode", "none") or "none",
        "permissions": get_user_permissions(user),
        "last_login": user.last_login,
    }


def _normalize_perms(perms: Optional[List[str]]) -> Optional[str]:
    """Validate + JSON-encode a permission list. None => use defaults."""
    if perms is None:
        return None
    clean = [p for p in perms if p in ALL_PERMISSIONS]
    return json.dumps(clean)


# ───────────────────────── schemas ─────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class OtpVerifyRequest(BaseModel):
    username: str
    code: str  # the 6-digit SMS OTP or the static PIN


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "staff"
    email: str = ""
    phone: str = ""
    permissions: Optional[List[str]] = None  # None => role defaults
    otp_mode: str = "none"                    # none | sms | pin
    static_pin: Optional[str] = None          # required when otp_mode == "pin"


class UpdatePermissionsRequest(BaseModel):
    permissions: List[str]


class SetOtpModeRequest(BaseModel):
    otp_mode: str                  # none | sms | pin
    static_pin: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    new_password: str


def _validate_pin(pin: Optional[str]):
    if not pin or not pin.isdigit() or not (4 <= len(pin) <= 8):
        raise HTTPException(status_code=400,
                            detail="PIN must be 4-8 digits.")


# ════════════════════════════════════════════════════════════════════
#  LOGIN  (two-step when 2FA is enabled)
# ════════════════════════════════════════════════════════════════════
@router.post("/login")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"

    attempt = LoginAttempt(username=body.username, ip_address=ip)
    db.add(attempt)

    user = db.query(User).filter(User.username == body.username.lower().strip()).first()

    if user and user.locked_until and user.locked_until > datetime.utcnow():
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Account locked. Try again after {user.locked_until.strftime('%H:%M:%S')}"
        )

    if not user or not verify_password(body.password, user.password_hash):
        if user:
            user.failed_attempts = (user.failed_attempts or 0) + 1
            if user.failed_attempts >= MAX_ATTEMPTS:
                user.locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
                user.failed_attempts = 0
        attempt.success = False
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid username or password")

    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Account is inactive")

    otp_mode = (getattr(user, "otp_mode", "none") or "none").lower()

    # ── Second factor required? ──
    if otp_mode == "pin":
        attempt.success = True  # first factor passed
        db.commit()
        return {
            "requires_2fa": True,
            "otp_mode": "pin",
            "username": user.username,
            "message": "Enter your PIN to complete sign-in.",
        }

    if otp_mode == "sms":
        code = f"{random.randint(0, 999999):06d}"
        user.otp_code = code
        user.otp_expires_at = datetime.utcnow() + timedelta(minutes=OTP_TTL_MINUTES)
        attempt.success = True
        db.commit()

        admin_phone = _get_setting(db, "admin_phone", "") or (user.phone or "")
        sms_status = "no_phone"
        if admin_phone:
            try:
                from ..services.alert_service import send_sms, get_hotel_name
                hotel = get_hotel_name(db)
                msg = (f"{hotel} login code for {user.username}: {code}. "
                       f"Valid {OTP_TTL_MINUTES} min. Share only with that staff member.")
                alert = send_sms(db, admin_phone, msg, event_type="custom")
                sms_status = getattr(alert.status, "value", str(alert.status))
            except Exception:
                sms_status = "error"
        return {
            "requires_2fa": True,
            "otp_mode": "sms",
            "username": user.username,
            "sms_status": sms_status,
            "message": "A login code was sent to the admin phone. Ask the admin for it.",
        }

    # ── No 2FA → issue token immediately ──
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    attempt.success = True
    db.commit()

    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"token": token, "user": _user_public(user, db)}


@router.post("/verify-otp")
def verify_otp(request: Request, body: OtpVerifyRequest, db: Session = Depends(get_db)):
    """Second step of a 2FA login: verify the SMS OTP or the static PIN."""
    user = db.query(User).filter(User.username == body.username.lower().strip()).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if user.locked_until and user.locked_until > datetime.utcnow():
        raise HTTPException(status_code=429, detail="Account locked. Try again later.")

    otp_mode = (getattr(user, "otp_mode", "none") or "none").lower()
    code = (body.code or "").strip()
    ok = False

    if otp_mode == "pin":
        ok = bool(user.static_pin_hash) and verify_password(code, user.static_pin_hash)
    elif otp_mode == "sms":
        valid = (user.otp_code and user.otp_expires_at
                 and user.otp_expires_at > datetime.utcnow())
        ok = bool(valid) and code == user.otp_code
    else:
        raise HTTPException(status_code=400, detail="No second factor configured.")

    if not ok:
        user.failed_attempts = (user.failed_attempts or 0) + 1
        if user.failed_attempts >= MAX_ATTEMPTS:
            user.locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
            user.failed_attempts = 0
        db.commit()
        raise HTTPException(status_code=401, detail="Incorrect code or PIN.")

    user.otp_code = None
    user.otp_expires_at = None
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    db.commit()

    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"token": token, "user": _user_public(user, db)}


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"success": True, "message": "Logged out successfully"}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_public(current_user, db)


@router.get("/permissions-catalog")
def permissions_catalog(current_user: User = Depends(get_current_user)):
    """The full list of grantable permissions + the staff default set."""
    return {
        "all_permissions": ALL_PERMISSIONS,
        "default_staff_permissions": DEFAULT_STAFF_PERMISSIONS,
    }


@router.put("/change-password")
def change_password(body: ChangePasswordRequest, current_user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    user = db.query(User).filter(User.user_id == current_user.user_id).first()
    user.password_hash = get_password_hash(body.new_password)
    db.commit()
    return {"success": True, "message": "Password changed successfully"}


# ════════════════════════════════════════════════════════════════════
#  STAFF MANAGEMENT  (admin only)
# ════════════════════════════════════════════════════════════════════
@router.get("/users")
def list_users(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).all()
    return [_user_public(u, db) for u in users]


@router.post("/users")
def create_user(body: CreateUserRequest, current_user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.username == body.username.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    role = body.role if body.role in ("staff", "admin") else "staff"
    otp_mode = body.otp_mode if body.otp_mode in ("none", "sms", "pin") else "none"

    pin_hash = None
    if otp_mode == "pin":
        _validate_pin(body.static_pin)
        pin_hash = get_password_hash(body.static_pin)

    perms_json = None if role == "admin" else _normalize_perms(body.permissions)

    user = User(
        username=body.username.lower(),
        password_hash=get_password_hash(body.password),
        full_name=body.full_name,
        role=role,
        email=body.email,
        phone=body.phone,
        permissions=perms_json,
        otp_mode=otp_mode,
        static_pin_hash=pin_hash,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"user_id": user.user_id, "username": user.username,
            "message": "User created", "user": _user_public(user, db)}


@router.put("/users/{user_id}/toggle")
def toggle_user(user_id: int, current_user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.user_id == current_user.user_id:
        raise HTTPException(status_code=400, detail="You cannot deactivate yourself")
    user.is_active = not user.is_active
    db.commit()
    return {"success": True, "is_active": user.is_active}


@router.put("/users/{user_id}/permissions")
def update_permissions(user_id: int, body: UpdatePermissionsRequest,
                       current_user: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if is_admin_user(user):
        raise HTTPException(status_code=400,
                            detail="Admins always have all permissions; cannot restrict.")
    user.permissions = _normalize_perms(body.permissions) or json.dumps([])
    db.commit()
    return {"success": True, "permissions": get_user_permissions(user)}


@router.put("/users/{user_id}/otp-mode")
def set_otp_mode(user_id: int, body: SetOtpModeRequest,
                 current_user: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    mode = body.otp_mode if body.otp_mode in ("none", "sms", "pin") else "none"

    if mode == "pin":
        _validate_pin(body.static_pin)
        user.static_pin_hash = get_password_hash(body.static_pin)
    else:
        user.static_pin_hash = None

    user.otp_mode = mode
    user.otp_code = None
    user.otp_expires_at = None
    db.commit()
    return {"success": True, "otp_mode": user.otp_mode}


@router.put("/users/{user_id}/reset-password")
def reset_password(user_id: int, body: ResetPasswordRequest,
                   current_user: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    user.password_hash = get_password_hash(body.new_password)
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()
    return {"success": True, "message": f"Password reset for {user.username}"}
