from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timedelta
import os, json, random, ipaddress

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


def _client_ip(request: Request) -> str:
    """Resolve the real client IP when app is behind nginx / load balancer."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def _truthy(value: str, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _trusted_networks(db: Session) -> List[str]:
    raw = _get_setting(db, "lodge_network_cidrs", os.getenv("LODGE_NETWORK_CIDRS", ""))
    # Accept comma-separated, newline-separated, or space-separated entries.
    chunks = raw.replace("\n", ",").replace(" ", ",").split(",")
    return [c.strip() for c in chunks if c.strip()]


def _is_trusted_ip(ip: str, networks: List[str]) -> bool:
    if not networks:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for net in networks:
        try:
            if "/" in net:
                if addr in ipaddress.ip_network(net, strict=False):
                    return True
            elif addr == ipaddress.ip_address(net):
                return True
        except ValueError:
            # Ignore malformed admin-entered entries instead of breaking login.
            continue
    return False


def _remote_staff_decision(user: User, db: Session, client_ip: str) -> dict:
    """Return whether this login is from lodge/trusted network and what policy applies.

    staff_remote_access_mode values:
      - otp   : staff outside lodge must complete PIN/SMS/admin OTP (default)
      - block : staff outside lodge cannot sign in
      - allow : do not add network-based restrictions
    """
    networks = _trusted_networks(db)
    inside = _is_trusted_ip(client_ip, networks)
    mode = (_get_setting(db, "staff_remote_access_mode", os.getenv("STAFF_REMOTE_ACCESS_MODE", "otp")) or "otp").lower().strip()
    if mode not in {"otp", "block", "allow"}:
        mode = "otp"
    staff = getattr(user.role, "value", user.role) == "staff"
    outside = bool(staff and networks and not inside)
    return {"staff": staff, "inside_lodge_network": inside, "outside_lodge_network": outside, "mode": mode, "networks": networks}


def _max_login_attempts(db: Session) -> int:
    raw = _get_setting(db, "max_login_attempts", str(MAX_ATTEMPTS))
    try:
        return max(3, min(20, int(raw)))
    except (TypeError, ValueError):
        return MAX_ATTEMPTS


def _lockout_minutes(db: Session) -> int:
    raw = _get_setting(db, "lockout_duration_minutes", str(LOCKOUT_MINUTES))
    try:
        return max(5, min(240, int(raw)))
    except (TypeError, ValueError):
        return LOCKOUT_MINUTES




def _token_expiry_hours(user: User, db: Session) -> int:
    """Admin-configurable JWT/session lifetime.

    Staff defaults to 12 hours as requested for static/PIN logins; admins also
    default to 12h but can be tuned separately in Settings → Security. Values
    are clamped so an accidental huge number cannot create never-expiring
    sessions.
    """
    key = "admin_token_expiry_hours" if is_admin_user(user) else "staff_token_expiry_hours"
    raw = _get_setting(db, key, "12")
    try:
        return max(1, min(72, int(raw)))
    except (TypeError, ValueError):
        return 12


def _issue_token(user: User, db: Session) -> str:
    return create_access_token(
        {"sub": str(user.user_id), "role": user.role},
        expires_delta=timedelta(hours=_token_expiry_hours(user, db)),
    )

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


def _validate_password(password: str):
    if len(password or "") < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")


def _validate_pin(pin: Optional[str]):
    if not pin or not pin.isdigit() or not (4 <= len(pin) <= 8):
        raise HTTPException(status_code=400,
                            detail="PIN must be 4-8 digits.")


# ════════════════════════════════════════════════════════════════════
#  LOGIN  (two-step when 2FA is enabled)
# ════════════════════════════════════════════════════════════════════
@router.post("/login")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    ip = _client_ip(request)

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
            if user.failed_attempts >= _max_login_attempts(db):
                user.locked_until = datetime.utcnow() + timedelta(minutes=_lockout_minutes(db))
                user.failed_attempts = 0
        attempt.success = False
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid username or password")

    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Account is inactive")

    remote = _remote_staff_decision(user, db, ip)
    if remote["outside_lodge_network"] and remote["mode"] == "block":
        attempt.success = False
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff login is blocked outside the configured lodge network. Ask an admin to approve remote access.",
        )

    otp_mode = (getattr(user, "otp_mode", "none") or "none").lower()
    remote_forced_sms = remote["outside_lodge_network"] and remote["mode"] == "otp" and otp_mode == "none"

    # ── Second factor required? ──
    if otp_mode == "pin":
        attempt.success = True  # first factor passed
        db.commit()
        return {
            "requires_2fa": True,
            "otp_mode": "pin",
            "username": user.username,
            "remote_access": remote["outside_lodge_network"],
            "message": "Enter your PIN to complete sign-in.",
        }

    if otp_mode == "sms" or remote_forced_sms:
        admin_phone = _get_setting(db, "admin_phone", "") or (user.phone or "")
        if not admin_phone and remote_forced_sms:
            attempt.success = False
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Remote staff login requires either a staff PIN or an Admin Phone in Settings → Alerts/System.",
            )

        code = f"{random.randint(0, 999999):06d}"
        user.otp_code = code
        user.otp_expires_at = datetime.utcnow() + timedelta(minutes=OTP_TTL_MINUTES)
        attempt.success = True
        db.commit()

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
            "remote_access": remote["outside_lodge_network"],
            "message": "A login code was sent to the admin phone. Ask the admin for it.",
        }

    # ── No 2FA → issue token immediately ──
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    attempt.success = True
    db.commit()

    token = _issue_token(user, db)
    return {"token": token, "expires_in_hours": _token_expiry_hours(user, db), "user": _user_public(user, db)}


@router.post("/verify-otp")
def verify_otp(request: Request, body: OtpVerifyRequest, db: Session = Depends(get_db)):
    """Second step of a 2FA login: verify the SMS OTP or the static PIN."""
    user = db.query(User).filter(User.username == body.username.lower().strip()).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if user.locked_until and user.locked_until > datetime.utcnow():
        raise HTTPException(status_code=429, detail="Account locked. Try again later.")

    otp_mode = (getattr(user, "otp_mode", "none") or "none").lower()
    # Network-forced remote staff OTP stores a transient SMS code even when the
    # user's configured otp_mode is "none". Treat that pending code as SMS here.
    if otp_mode == "none" and user.otp_code and user.otp_expires_at and user.otp_expires_at > datetime.utcnow():
        otp_mode = "sms"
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
        if user.failed_attempts >= _max_login_attempts(db):
            user.locked_until = datetime.utcnow() + timedelta(minutes=_lockout_minutes(db))
            user.failed_attempts = 0
        db.commit()
        raise HTTPException(status_code=401, detail="Incorrect code or PIN.")

    user.otp_code = None
    user.otp_expires_at = None
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    db.commit()

    token = _issue_token(user, db)
    return {"token": token, "expires_in_hours": _token_expiry_hours(user, db), "user": _user_public(user, db)}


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


@router.get("/security-status")
def security_status(request: Request, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    ip = _client_ip(request)
    networks = _trusted_networks(db)
    attempts = (db.query(LoginAttempt)
                  .order_by(LoginAttempt.attempted_at.desc())
                  .limit(12)
                  .all())
    return {
        "client_ip": ip,
        "lodge_network_cidrs": networks,
        "inside_lodge_network": _is_trusted_ip(ip, networks),
        "staff_remote_access_mode": _get_setting(db, "staff_remote_access_mode", "otp"),
        "staff_token_expiry_hours": _get_setting(db, "staff_token_expiry_hours", "12"),
        "admin_token_expiry_hours": _get_setting(db, "admin_token_expiry_hours", "12"),
        "remote_2fa_default": "Outside-lodge staff sign-ins require PIN/SMS/Admin OTP unless mode is allow or block.",
        "recent_attempts": [
            {
                "username": a.username,
                "ip_address": a.ip_address,
                "success": bool(a.success),
                "attempted_at": a.attempted_at,
            } for a in attempts
        ],
    }


@router.put("/change-password")
def change_password(body: ChangePasswordRequest, current_user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    _validate_password(body.new_password)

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
    _validate_password(body.password)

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
    _validate_password(body.new_password)
    user.password_hash = get_password_hash(body.new_password)
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()
    return {"success": True, "message": f"Password reset for {user.username}"}
