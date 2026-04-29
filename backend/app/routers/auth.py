from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timedelta
from ..database import get_db
from ..models import User, LoginAttempt
from ..auth import verify_password, get_password_hash, create_access_token, get_current_user
import os

router = APIRouter(prefix="/api/auth", tags=["auth"])
MAX_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOCKOUT_MINUTES = 15


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: Optional[str] = None
    current_password: Optional[str] = None
    new_password: str


@router.post("/login")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"

    # Log attempt
    attempt = LoginAttempt(username=body.username, ip_address=ip)
    db.add(attempt)

    user = db.query(User).filter(User.username == body.username.lower().strip()).first()

    # Check lockout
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
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    attempt.success = True
    db.commit()

    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {
        "token": token,
        "user": {
            "user_id": user.user_id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "email": user.email
        }
    }


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"success": True, "message": "Logged out successfully"}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.user_id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "email": current_user.email,
        "phone": current_user.phone
    }


@router.put("/change-password")
def change_password(body: ChangePasswordRequest, current_user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    pwd = body.current_password or body.old_password
    if not pwd or not verify_password(pwd, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    user = db.query(User).filter(User.user_id == current_user.user_id).first()
    user.password_hash = get_password_hash(body.new_password)
    db.commit()
    return {"success": True, "message": "Password changed successfully"}


@router.get("/users")
def list_users(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if getattr(current_user.role, 'value', current_user.role) != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    users = db.query(User).all()
    return [{"user_id": u.user_id, "username": u.username, "full_name": u.full_name,
             "role": u.role, "email": u.email, "phone": u.phone, "is_active": u.is_active,
             "last_login": u.last_login} for u in users]


class CreateUserRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "staff"
    email: str = ""
    phone: str = ""


@router.post("/users")
def create_user(body: CreateUserRequest, current_user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if getattr(current_user.role, 'value', current_user.role) != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    existing = db.query(User).filter(User.username == body.username.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    user = User(
        username=body.username.lower(),
        password_hash=get_password_hash(body.password),
        full_name=body.full_name,
        role=body.role,
        email=body.email,
        phone=body.phone
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"user_id": user.user_id, "username": user.username, "message": "User created"}


@router.put("/users/{user_id}/toggle")
def toggle_user(user_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if getattr(current_user.role, 'value', current_user.role) != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = not user.is_active
    db.commit()
    return {"success": True, "is_active": user.is_active}
