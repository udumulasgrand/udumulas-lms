from sqlalchemy import (Column, Integer, String, Text, DateTime, Date, Numeric,
                        TIMESTAMP, Boolean, Enum, ForeignKey, func, Index)
from sqlalchemy.orm import relationship
from .database import Base
import enum


class UserRole(str, enum.Enum):
    admin = "admin"
    staff = "staff"


class RoomType(str, enum.Enum):
    deluxe_ac = "deluxe_ac"
    ac = "ac"
    non_ac = "non_ac"
    house = "house"


class RoomStatus(str, enum.Enum):
    available = "available"
    occupied = "occupied"
    maintenance = "maintenance"
    blocked = "blocked"


class CheckinStatus(str, enum.Enum):
    active = "active"
    checked_out = "checked_out"
    cancelled = "cancelled"


class PaymentMode(str, enum.Enum):
    cash = "cash"
    card = "card"
    upi = "upi"
    online = "online"


class AlertType(str, enum.Enum):
    sms = "sms"
    email = "email"


class AlertEvent(str, enum.Enum):
    checkin = "checkin"
    checkout = "checkout"
    reminder = "reminder"
    overdue = "overdue"
    custom = "custom"
    daily_summary = "daily_summary"


class AlertStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"
    skipped = "skipped"


class IDType(str, enum.Enum):
    aadhar = "aadhar"
    driving_license = "driving_license"
    voter_id = "voter_id"
    passport = "passport"
    pan = "pan"


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    role = Column(Enum(UserRole), default=UserRole.staff)
    email = Column(String(100))
    phone = Column(String(15))
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime)
    failed_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())

    checkins_done = relationship("Checkin", foreign_keys="Checkin.checked_in_by", back_populates="checkin_staff")
    checkouts_done = relationship("Checkin", foreign_keys="Checkin.checked_out_by", back_populates="checkout_staff")


class Customer(Base):
    __tablename__ = "customers"

    customer_id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(50), nullable=False)
    last_name = Column(String(50), nullable=False)
    phone = Column(String(15), unique=True, nullable=False)
    email = Column(String(100))
    address = Column(Text)
    id_type = Column(Enum(IDType), nullable=False)
    id_number = Column(String(30), nullable=False)
    id_proof_path = Column(String(255))
    date_of_birth = Column(Date)
    nationality = Column(String(50), default="Indian")
    gender = Column(Enum("M", "F", "Other", name="gender_enum"))
    total_visits = Column(Integer, default=0)
    is_vip = Column(Boolean, default=False)
    blacklisted = Column(Boolean, default=False)
    blacklist_reason = Column(Text)
    imported_from_excel = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    checkins = relationship("Checkin", back_populates="customer")
    alerts = relationship("Alert", back_populates="customer")

    __table_args__ = (
        Index("ix_customers_phone", "phone"),
        Index("ix_customers_id_number", "id_number"),
        Index("ix_customers_name", "first_name", "last_name"),
    )


class Room(Base):
    __tablename__ = "rooms"

    room_id = Column(Integer, primary_key=True, autoincrement=True)
    room_number = Column(String(10), unique=True, nullable=False)
    floor = Column(Integer, nullable=False)
    room_type = Column(Enum(RoomType), nullable=False)
    has_ac = Column(Boolean, nullable=False, default=False)
    base_tariff = Column(Numeric(10, 2), nullable=False)
    max_occupancy = Column(Integer, default=2)
    amenities = Column(Text)  # JSON string
    status = Column(Enum(RoomStatus), default=RoomStatus.available)
    is_active = Column(Boolean, default=True)
    description = Column(Text)

    checkins = relationship("Checkin", back_populates="room")

    __table_args__ = (
        Index("ix_rooms_status", "status"),
    )


class Checkin(Base):
    __tablename__ = "checkins"

    checkin_id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.room_id"), nullable=False)
    checkin_datetime = Column(DateTime, nullable=False, default=func.now())
    expected_checkout = Column(Date)
    actual_checkout = Column(DateTime)
    members_count = Column(Integer, default=1)
    deposit_amount = Column(Numeric(10, 2), nullable=False, default=0)
    tariff_per_night = Column(Numeric(10, 2), nullable=False)
    total_nights = Column(Integer)
    total_amount = Column(Numeric(10, 2))
    discount_amount = Column(Numeric(10, 2), default=0)
    additional_charges = Column(Numeric(10, 2), default=0)
    gst_amount = Column(Numeric(10, 2), default=0)
    payment_mode = Column(Enum(PaymentMode))
    status = Column(Enum(CheckinStatus), default=CheckinStatus.active)
    special_notes = Column(Text)
    checked_in_by = Column(Integer, ForeignKey("users.user_id"))
    checked_out_by = Column(Integer, ForeignKey("users.user_id"))
    created_at = Column(DateTime, default=func.now())

    customer = relationship("Customer", back_populates="checkins")
    room = relationship("Room", back_populates="checkins")
    checkin_staff = relationship("User", foreign_keys=[checked_in_by], back_populates="checkins_done")
    checkout_staff = relationship("User", foreign_keys=[checked_out_by], back_populates="checkouts_done")
    invoice = relationship("Invoice", back_populates="checkin", uselist=False)
    alerts = relationship("Alert", back_populates="checkin")

    __table_args__ = (
        Index("ix_checkins_customer", "customer_id"),
        Index("ix_checkins_room_status", "room_id", "status"),
        Index("ix_checkins_expected_checkout", "status", "expected_checkout"),
    )


class Invoice(Base):
    __tablename__ = "invoices"

    invoice_id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_number = Column(String(20), unique=True, nullable=False)
    checkin_id = Column(Integer, ForeignKey("checkins.checkin_id"), unique=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"))
    room_id = Column(Integer, ForeignKey("rooms.room_id"))
    checkin_datetime = Column(DateTime, nullable=False)
    checkout_datetime = Column(DateTime, nullable=False)
    nights = Column(Integer, nullable=False)
    tariff_per_night = Column(Numeric(10, 2), nullable=False)
    room_charges = Column(Numeric(10, 2), nullable=False)
    deposit_paid = Column(Numeric(10, 2), default=0)
    deposit_refunded = Column(Numeric(10, 2), default=0)
    additional_charges = Column(Numeric(10, 2), default=0)
    discount = Column(Numeric(10, 2), default=0)
    gst_amount = Column(Numeric(10, 2), default=0)
    total_amount = Column(Numeric(10, 2), nullable=False)
    payment_mode = Column(Enum(PaymentMode))
    is_printed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.now())

    checkin = relationship("Checkin", back_populates="invoice")
    customer = relationship("Customer")
    room = relationship("Room")


class Alert(Base):
    __tablename__ = "alerts"

    alert_id = Column(Integer, primary_key=True, autoincrement=True)
    checkin_id = Column(Integer, ForeignKey("checkins.checkin_id"), nullable=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=True)
    alert_type = Column(Enum(AlertType), nullable=False)
    event_type = Column(Enum(AlertEvent), nullable=False)
    recipient = Column(String(100), nullable=False)
    message_content = Column(Text, nullable=False)
    status = Column(Enum(AlertStatus), default=AlertStatus.pending)
    sent_at = Column(DateTime)
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())

    checkin = relationship("Checkin", back_populates="alerts")
    customer = relationship("Customer", back_populates="alerts")

    __table_args__ = (
        Index("ix_alerts_checkin_type", "checkin_id", "alert_type"),
    )


class Setting(Base):
    __tablename__ = "settings"

    setting_id = Column(Integer, primary_key=True, autoincrement=True)
    setting_key = Column(String(100), unique=True, nullable=False)
    setting_value = Column(Text, nullable=False)
    setting_group = Column(String(50))
    description = Column(String(255))
    is_sensitive = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    updated_by = Column(Integer, ForeignKey("users.user_id"), nullable=True)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50))
    ip_address = Column(String(45))
    success = Column(Boolean, default=False)
    attempted_at = Column(DateTime, default=func.now())
