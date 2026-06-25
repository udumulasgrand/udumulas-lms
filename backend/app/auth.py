from datetime import datetime, timedelta
from typing import Optional, List
import json
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import bcrypt
import os
from sqlalchemy.orm import Session
from .database import get_db
from .models import User

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "udumulas-secret-key")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "8"))

bearer_scheme = HTTPBearer()


# ════════════════════════════════════════════════════════════════════
#  PERMISSION CATALOGUE  (per-staff module RBAC)
# ════════════════════════════════════════════════════════════════════
# The full set of grantable permissions. The frontend Staff editor renders
# these grouped by module. Keep this list in sync with PERMISSION_CATALOG
# in the frontend (frontend/src/utils/permissions.js).
ALL_PERMISSIONS: List[str] = [
    "checkins.read", "checkins.write", "checkins.checkout",
    "bookings.read", "bookings.write",
    "customers.read", "customers.write",
    "rooms.read", "rooms.write",
    "housekeeping.read", "housekeeping.write",
    "maintenance.read", "maintenance.write",
    "billing.read", "billing.write",
    "reports.view",
    "shifts.read", "shifts.write",
    "alerts.read",
]

# Default permission set granted to a freshly-created "staff" user when the
# admin doesn't pick a custom set. A sensible front-desk baseline.
DEFAULT_STAFF_PERMISSIONS: List[str] = [
    "checkins.read", "checkins.write", "checkins.checkout",
    "bookings.read", "bookings.write",
    "customers.read", "customers.write",
    "rooms.read",
    "housekeeping.read", "housekeeping.write",
    "maintenance.read", "maintenance.write",
    "billing.read",
    "reports.view",
    "shifts.read", "shifts.write",
    "alerts.read",
]


def _role_value(user: User) -> str:
    return getattr(user.role, "value", user.role)


def is_admin_user(user: User) -> bool:
    return _role_value(user) == "admin"


def get_user_permissions(user: User) -> List[str]:
    """Return the effective permission list for a user.

    Admins implicitly hold every permission. A staff user with a custom
    `permissions` JSON column uses that exact set; otherwise they fall back
    to DEFAULT_STAFF_PERMISSIONS.
    """
    if is_admin_user(user):
        return list(ALL_PERMISSIONS)
    raw = getattr(user, "permissions", None)
    if raw:
        try:
            perms = json.loads(raw)
            if isinstance(perms, list):
                # Filter to only valid, known permissions.
                return [p for p in perms if p in ALL_PERMISSIONS]
        except (ValueError, TypeError):
            pass
    return list(DEFAULT_STAFF_PERMISSIONS)


def user_has_permission(user: User, permission: str) -> bool:
    if is_admin_user(user):
        return True
    return permission in get_user_permissions(user)


def require_permission(permission: str):
    """FastAPI dependency factory enforcing a single permission.

    Usage:  current_user = Depends(require_permission("checkins.write"))
    Admins always pass. Staff must hold the permission in their effective set.
    """
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if not user_has_permission(current_user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission required: {permission}",
            )
        return current_user
    return _checker


def require_any_permission(*permissions: str):
    """Dependency requiring at least one of several permissions."""
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if is_admin_user(current_user):
            return current_user
        held = set(get_user_permissions(current_user))
        if held.isdisjoint(permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission required: one of {', '.join(permissions)}",
            )
        return current_user
    return _checker


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))


def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.user_id == int(user_id), User.is_active == True).first()
    if user is None:
        raise credentials_exception
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if getattr(current_user.role, 'value', current_user.role) != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user
