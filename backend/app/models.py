from sqlalchemy import (Column, Integer, String, Text, DateTime, Date, Numeric,
                        Boolean, Enum, ForeignKey, func, Index)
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
    phonepe = "phonepe"
    gpay = "gpay"
    paytm = "paytm"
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
    booking = "booking"
    booking_cancelled = "booking_cancelled"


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


class BookingStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    checked_in = "checked_in"
    completed = "completed"
    cancelled = "cancelled"
    no_show = "no_show"


class BookingSource(str, enum.Enum):
    walk_in = "walk_in"
    direct = "direct"
    agency = "agency"
    corporate = "corporate"


class AgencyStatus(str, enum.Enum):
    active = "active"
    suspended = "suspended"
    revoked = "revoked"


class WebhookStatus(str, enum.Enum):
    pending = "pending"
    delivered = "delivered"
    failed = "failed"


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

    # ── Per-staff RBAC ────────────────────────────────────────────────
    # JSON-encoded list of permission strings (e.g. ["checkins.read",
    # "checkins.write"]). NULL/empty => fall back to the role's default
    # permission set (see auth.py DEFAULT_ROLE_PERMISSIONS). Admins always
    # have every permission regardless of this column.
    permissions = Column(Text, nullable=True)

    # ── Two-factor login ──────────────────────────────────────────────
    # otp_mode: "none" (password only), "sms" (6-digit code texted to the
    # admin phone), or "pin" (a static 4-8 digit PIN the staff types).
    otp_mode = Column(String(10), default="none")
    # bcrypt hash of the static PIN when otp_mode == "pin".
    static_pin_hash = Column(String(255), nullable=True)
    # Transient SMS OTP state when otp_mode == "sms".
    otp_code = Column(String(10), nullable=True)
    otp_expires_at = Column(DateTime, nullable=True)

    checkins_done = relationship("Checkin", foreign_keys="Checkin.checked_in_by", back_populates="checkin_staff")
    checkouts_done = relationship("Checkin", foreign_keys="Checkin.checked_out_by", back_populates="checkout_staff")
    signatures_captured = relationship("Checkin", foreign_keys="Checkin.signature_captured_by", back_populates="signature_staff")


class Customer(Base):
    __tablename__ = "customers"

    customer_id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(50), nullable=False)
    last_name = Column(String(50), nullable=False)
    phone = Column(String(15), unique=True, nullable=False)
    email = Column(String(100))
    address = Column(Text)
    city = Column(String(50))
    state = Column(String(50))
    id_type = Column(String(20), nullable=False, default="aadhar")
    id_number = Column(String(30), nullable=False)
    id_proof_path = Column(String(255))
    date_of_birth = Column(Date)
    nationality = Column(String(50), default="Indian")
    gender = Column(String(10)) # M, F, Other
    total_visits = Column(Integer, default=0)
    is_vip = Column(Boolean, default=False)
    blacklisted = Column(Boolean, default=False)
    blacklist_reason = Column(Text)
    imported_from_excel = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    sms_opt_in = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    checkins = relationship("Checkin", back_populates="customer")
    bookings = relationship("Booking", back_populates="customer")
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
    room_type = Column(String(20), nullable=False)
    has_ac = Column(Boolean, nullable=False, default=False)
    base_tariff = Column(Numeric(10, 2), nullable=False)
    max_occupancy = Column(Integer, default=2)
    amenities = Column(Text)
    status = Column(String(20), default="available")
    is_active = Column(Boolean, default=True)
    description = Column(Text)
    housekeeping_clean = Column(Boolean, default=True)

    checkins = relationship("Checkin", back_populates="room")
    bookings = relationship("Booking", back_populates="room")

    __table_args__ = (
        Index("ix_rooms_status", "status"),
    )


class Checkin(Base):
    __tablename__ = "checkins"

    checkin_id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.room_id"), nullable=False)
    booking_id = Column(Integer, ForeignKey("bookings.booking_id"), nullable=True)
    checkin_datetime = Column(DateTime, nullable=False, default=func.now())
    # Stored as full DateTime so 24-hour lodge stays can specify check-out time
    # (e.g. 08-May-2026 10:30 AM). Legacy date-only values still parse correctly
    # when read from SQLite because they round-trip as midnight datetimes.
    expected_checkout = Column(DateTime)
    actual_checkout = Column(DateTime)
    members_count = Column(Integer, default=1)
    deposit_amount = Column(Numeric(10, 2), nullable=False, default=0)
    # Prepayment carried over from a Booking's advance_amount. Credited
    # against the final bill at checkout (distinct from the refundable deposit).
    advance_paid = Column(Numeric(10, 2), default=0)
    tariff_per_night = Column(Numeric(10, 2), nullable=False)
    total_nights = Column(Integer)
    total_amount = Column(Numeric(10, 2))
    discount_amount = Column(Numeric(10, 2), default=0)
    additional_charges = Column(Numeric(10, 2), default=0)
    gst_amount = Column(Numeric(10, 2), default=0)
    payment_mode = Column(String(20))
    # ── Late checkout ────────────────────────────────────────────────
    # When staff extend a guest's checkout past the standard time, the fee is
    # recorded here and rolled into the final invoice at checkout. The
    # extended time itself is stored in `expected_checkout` (updated in place).
    late_checkout_fee = Column(Numeric(10, 2), default=0)
    late_checkout_notes = Column(Text, nullable=True)

    # ── Guest verification / India lodge register controls ────────────────
    # Captures the guest's acknowledgement at check-in. The image is stored on
    # disk under uploads/signatures and referenced here; we do not keep large
    # base64 blobs in the DB. These fields support a more professional guest
    # register and safer customer-facing process.
    customer_signature_path = Column(String(255), nullable=True)
    signature_captured_at = Column(DateTime, nullable=True)
    signature_captured_by = Column(Integer, ForeignKey("users.user_id"), nullable=True)
    house_rules_accepted = Column(Boolean, default=False)
    verification_notes = Column(Text, nullable=True)
    vehicle_number = Column(String(20), nullable=True)
    purpose_of_visit = Column(String(100), nullable=True)
    foreign_guest_flag = Column(Boolean, default=False)
    form_c_required = Column(Boolean, default=False)
    form_c_status = Column(String(20), default="not_required")  # not_required | pending | submitted

    status = Column(String(20), default="active")
    special_notes = Column(Text)
    sms_alert_preference = Column(String(3), default="yes")
    checked_in_by = Column(Integer, ForeignKey("users.user_id"))
    checked_out_by = Column(Integer, ForeignKey("users.user_id"))
    created_at = Column(DateTime, default=func.now())

    customer = relationship("Customer", back_populates="checkins")
    room = relationship("Room", back_populates="checkins")
    booking = relationship("Booking", back_populates="checkin", foreign_keys=[booking_id])
    checkin_staff = relationship("User", foreign_keys=[checked_in_by], back_populates="checkins_done")
    checkout_staff = relationship("User", foreign_keys=[checked_out_by], back_populates="checkouts_done")
    signature_staff = relationship("User", foreign_keys=[signature_captured_by], back_populates="signatures_captured")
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
    # Advance/prepayment collected at booking time and credited against this
    # invoice's total. Shown as a deduction line on the bill.
    advance_adjusted = Column(Numeric(10, 2), default=0)
    additional_charges = Column(Numeric(10, 2), default=0)
    # Late-checkout fee charged when the guest's checkout was extended.
    # Tracked separately from generic additional_charges so it can be shown
    # as its own line on the invoice.
    late_checkout_fee = Column(Numeric(10, 2), default=0)
    discount = Column(Numeric(10, 2), default=0)
    gst_amount = Column(Numeric(10, 2), default=0)
    total_amount = Column(Numeric(10, 2), nullable=False)
    payment_mode = Column(String(20))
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
    booking_id = Column(Integer, ForeignKey("bookings.booking_id"), nullable=True)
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
        Index("ix_alerts_status_retry", "status", "retry_count"),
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


# ════════════════════════════════════════════════════════════════════
#  AGENCY / PARTNER INTEGRATION (Goibibo, MakeMyTrip, Booking.com etc.)
# ════════════════════════════════════════════════════════════════════
class Agency(Base):
    """A travel-agency / OTA partner. Each gets an api_key + api_secret."""
    __tablename__ = "agencies"

    agency_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    code = Column(String(30), unique=True, nullable=False)
    contact_email = Column(String(100), nullable=False)
    contact_phone = Column(String(15))
    contact_person = Column(String(100))
    address = Column(Text)
    website = Column(String(200))

    api_key = Column(String(64), unique=True, nullable=False, index=True)
    api_secret_hash = Column(String(255), nullable=False)

    webhook_url = Column(String(300))
    webhook_secret = Column(String(64))

    commission_pct = Column(Numeric(5, 2), default=10.00)
    rate_markup_pct = Column(Numeric(5, 2), default=0.00)
    allowed_room_types = Column(String(200), default="deluxe_ac,ac,non_ac,house")
    daily_booking_limit = Column(Integer, default=0)
    max_advance_days = Column(Integer, default=180)

    total_bookings = Column(Integer, default=0)
    total_revenue = Column(Numeric(12, 2), default=0)

    status = Column(Enum(AgencyStatus), default=AgencyStatus.active)
    last_used_at = Column(DateTime)
    created_at = Column(DateTime, default=func.now())
    created_by = Column(Integer, ForeignKey("users.user_id"))
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    bookings = relationship("Booking", back_populates="agency")
    api_calls = relationship("AgencyApiCall", back_populates="agency", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_agency_status", "status"),)


class AgencyApiCall(Base):
    __tablename__ = "agency_api_calls"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agency_id = Column(Integer, ForeignKey("agencies.agency_id"), nullable=False)
    method = Column(String(10), nullable=False)
    path = Column(String(255), nullable=False)
    ip_address = Column(String(45))
    status_code = Column(Integer)
    response_ms = Column(Integer)
    error_message = Column(Text)
    request_id = Column(String(40))
    called_at = Column(DateTime, default=func.now(), index=True)

    agency = relationship("Agency", back_populates="api_calls")


class Booking(Base):
    """A reservation (intent to stay). Walk-ins also create one for unified reporting."""
    __tablename__ = "bookings"

    booking_id = Column(Integer, primary_key=True, autoincrement=True)
    booking_ref = Column(String(20), unique=True, nullable=False, index=True)

    source = Column(Enum(BookingSource), default=BookingSource.direct, nullable=False)
    agency_id = Column(Integer, ForeignKey("agencies.agency_id"), nullable=True)
    agency_booking_ref = Column(String(60))

    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=True)
    guest_name = Column(String(100), nullable=False)
    guest_phone = Column(String(15), nullable=False)
    guest_email = Column(String(100))

    room_id = Column(Integer, ForeignKey("rooms.room_id"), nullable=True)
    room_type_requested = Column(Enum(RoomType), nullable=False)
    # Number of rooms reserved under this booking (phone reservations often
    # book several rooms of the same type for one group). Rooms are assigned
    # individually at actual check-in time.
    rooms_count = Column(Integer, default=1, nullable=False)
    checkin_date = Column(Date, nullable=False)
    checkout_date = Column(Date, nullable=False)
    nights = Column(Integer, nullable=False)
    adults = Column(Integer, default=1)
    children = Column(Integer, default=0)

    tariff_per_night = Column(Numeric(10, 2), nullable=False)
    total_amount = Column(Numeric(10, 2), nullable=False)
    # Advance / prepayment collected when the reservation is made. At
    # check-in this is carried into the stay as a prepaid credit against the
    # final bill (it is NOT the refundable security deposit).
    advance_amount = Column(Numeric(10, 2), default=0, nullable=False)
    advance_payment_mode = Column(String(20), default="cash")
    commission_amount = Column(Numeric(10, 2), default=0)
    payment_status = Column(String(20), default="unpaid")

    status = Column(Enum(BookingStatus), default=BookingStatus.pending, nullable=False)
    cancelled_at = Column(DateTime)
    cancellation_reason = Column(Text)
    special_requests = Column(Text)

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    created_by_user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True)

    customer = relationship("Customer", back_populates="bookings")
    room = relationship("Room", back_populates="bookings")
    agency = relationship("Agency", back_populates="bookings")
    checkin = relationship("Checkin", back_populates="booking", uselist=False, foreign_keys="Checkin.booking_id")

    __table_args__ = (
        Index("ix_bookings_dates", "checkin_date", "checkout_date"),
        Index("ix_bookings_status", "status"),
        Index("ix_bookings_agency", "agency_id", "status"),
    )


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agency_id = Column(Integer, ForeignKey("agencies.agency_id"), nullable=False)
    booking_id = Column(Integer, ForeignKey("bookings.booking_id"), nullable=True)
    event_type = Column(String(50), nullable=False)
    payload = Column(Text, nullable=False)
    status = Column(Enum(WebhookStatus), default=WebhookStatus.pending)
    response_code = Column(Integer)
    response_body = Column(Text)
    attempt_count = Column(Integer, default=0)
    last_attempt_at = Column(DateTime)
    created_at = Column(DateTime, default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor_user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True)
    actor_username = Column(String(50))
    actor_type = Column(String(20), default="user")
    action = Column(String(80), nullable=False)
    entity_type = Column(String(50))
    entity_id = Column(Integer)
    details = Column(Text)
    ip_address = Column(String(45))
    created_at = Column(DateTime, default=func.now(), index=True)

    __table_args__ = (Index("ix_audit_action_time", "action", "created_at"),)


# ════════════════════════════════════════════════════════════════════
#  AI AGENT — conversation persistence
# ════════════════════════════════════════════════════════════════════
class AgentConversation(Base):
    """One chat thread with the operational AI agent."""
    __tablename__ = "agent_conversations"

    conversation_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    title = Column(String(200))
    provider = Column(String(20))   # anthropic | openai | heuristic
    model = Column(String(80))
    total_tool_calls = Column(Integer, default=0)
    total_messages = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now(), index=True)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    messages = relationship("AgentMessage", back_populates="conversation",
                            cascade="all, delete-orphan",
                            order_by="AgentMessage.message_id")


class AgentMessage(Base):
    """A single message in an agent conversation (user, assistant, or tool result)."""
    __tablename__ = "agent_messages"

    message_id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("agent_conversations.conversation_id"),
                             nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user | assistant | tool
    content = Column(Text, nullable=False)      # JSON: text or list of blocks
    tool_calls_count = Column(Integer, default=0)
    latency_ms = Column(Integer)
    created_at = Column(DateTime, default=func.now())

    conversation = relationship("AgentConversation", back_populates="messages")
