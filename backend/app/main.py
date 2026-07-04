from fastapi import FastAPI, Request, Depends
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import os, logging, uuid, enum, json
from decimal import Decimal
from dotenv import load_dotenv


# ─── Custom JSON encoder that handles Enums and Decimals globally ─────
class EnumSafeJSONResponse(JSONResponse):
    """JSONResponse subclass that properly serializes Enum and Decimal types."""
    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
            default=self._default,
        ).encode("utf-8")

    @staticmethod
    def _default(obj):
        if isinstance(obj, enum.Enum):
            return obj.value
        if isinstance(obj, Decimal):
            return float(obj)
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

load_dotenv()

from .database import Base, engine, get_db
from .routers import (auth, customers, rooms, checkins, alerts, reports,
                      settings, import_excel, agencies, partner_api,
                      bookings, audit, agent, files)
from .services.scheduler import start_scheduler, stop_scheduler

# ─── Logging ──────────────────────────────────────────────────────────
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(),
              logging.FileHandler("logs/app.log", mode="a")],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Udumula's Grand LMS...")
    # Wait for the database to accept connections before doing anything. On a
    # cold `docker compose up` (especially on a small EC2 instance) Postgres may
    # still be initializing when the backend boots; without this the process
    # would crash and the deploy would fail. Retry for ~60s, then give up.
    import time as _time
    from sqlalchemy import text as _text
    last_err = None
    for attempt in range(1, 31):
        try:
            with engine.connect() as conn:
                conn.execute(_text("SELECT 1"))
            if attempt > 1:
                logger.info("Database became ready after %d attempt(s).", attempt)
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            logger.warning("DB not ready (attempt %d/30): %s", attempt, str(e)[:120])
            _time.sleep(2)
    else:
        logger.error("Database never became ready: %s", last_err)
        raise RuntimeError("Database connection could not be established on startup")

    # Schema management on startup.
    #
    # In production, the pipeline's "database" stage owns schema changes (the
    # versioned migrations in db/migrations/). Set DB_AUTO_MIGRATE=false there
    # so the app never races the pipeline or silently alters the schema.
    #
    # In local dev (default), the app still auto-creates tables and applies
    # additive column migrations so you can run with zero setup.
    auto_migrate = os.getenv("DB_AUTO_MIGRATE", "true").strip().lower() != "false"
    if auto_migrate:
        Base.metadata.create_all(bind=engine)
        try:
            from .auto_migrate import run_additive_migrations
            run_additive_migrations(engine)
        except Exception as e:
            logger.error("Auto-migration failed: %s", e)
    else:
        logger.info("DB_AUTO_MIGRATE=false — skipping startup schema changes (pipeline owns migrations)")
    seed_initial_data()
    start_scheduler()
    logger.info("Application started successfully")
    yield
    stop_scheduler()
    logger.info("Application shutdown")


def seed_initial_data():
    from .database import SessionLocal
    from .models import Room, Setting, User, RoomType, RoomStatus
    from .auth import get_password_hash

    db = SessionLocal()
    try:
        if db.query(Room).count() == 0:
            rooms_data = [
                {"room_number": "101", "floor": 1, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge"]'},
                {"room_number": "114", "floor": 1, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge"]'},
                {"room_number": "102", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "103", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "106", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "113", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "104", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "105", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "107", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "108", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "109", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "110", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "111", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "112", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "201", "floor": 2, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 3, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge","Balcony"]'},
                {"room_number": "202", "floor": 2, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 3, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge","Balcony"]'},
                {"room_number": "203", "floor": 2, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "205", "floor": 2, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "204", "floor": 2, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "206", "floor": 2, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "301", "floor": 3, "room_type": "house", "has_ac": True, "base_tariff": 2500, "max_occupancy": 6, "amenities": '["TV","WiFi","AC","Geyser","Kitchen","Living Room","Balcony"]'},
            ]
            for r in rooms_data:
                db.add(Room(**r, status=RoomStatus.available))
            logger.info(f"Seeded {len(rooms_data)} rooms")

        settings_data = [
                ("hotel_name", "Udumula's Grand", "hotel", "Hotel display name", False),
                ("hotel_tagline", "Luxury Vacations Rooms and Suites", "hotel", "Hotel tagline", False),
                ("hotel_address", "", "hotel", "Hotel postal address", False),
                ("hotel_phone", "", "hotel", "Hotel contact phone", False),
                ("hotel_email", "", "hotel", "Hotel email address", False),
                ("gst_number", "", "hotel", "GST registration number", False),
                ("logo_path", "/logo.jpg", "hotel", "Hotel logo URL/path", False),

                ("tariff_non_ac", "800", "tariff", "Nightly rate for Non A/C rooms (INR)", False),
                ("tariff_ac", "1200", "tariff", "Nightly rate for A/C rooms (INR)", False),
                ("tariff_deluxe_ac", "1800", "tariff", "Nightly rate for Deluxe A/C rooms (INR)", False),
                ("tariff_house", "2500", "tariff", "Nightly rate for House room (INR)", False),
                ("default_deposit", "500", "tariff", "Default deposit at check-in", False),
                ("late_checkout_charge", "200", "tariff", "Extra charge per hour for late checkout", False),
                ("gst_enabled", "false", "tariff", "Enable GST on invoices", False),
                ("gst_rate", "12", "tariff", "GST percentage", False),

                ("sms_enabled", "false", "alerts", "Master SMS alert toggle", False),
                ("email_enabled", "false", "alerts", "Master email alert toggle", False),
                ("sms_provider", "twilio", "alerts", "SMS gateway provider (twilio or msg91)", False),
                ("sms_api_key", "", "alerts", "SMS provider API key", True),
                ("sms_from_number", "", "alerts", "SMS sender number", False),
                ("twilio_account_sid", "", "alerts", "Twilio Account SID", True),
                ("twilio_auth_token", "", "alerts", "Twilio Auth Token", True),
                ("msg91_auth_key", "", "alerts", "MSG91 Auth Key", True),
                ("msg91_sender_id", "", "alerts", "MSG91 DLT Sender ID (6 chars)", False),
                ("msg91_flow_id", "", "alerts", "MSG91 approved DLT Flow/Template ID", False),
                ("smtp_host", "smtp.gmail.com", "alerts", "Email SMTP server", False),
                ("smtp_port", "587", "alerts", "SMTP port", False),
                ("smtp_user", "", "alerts", "SMTP username/email", False),
                ("smtp_password", "", "alerts", "SMTP password", True),
                ("admin_phone", "", "alerts", "Admin phone for notifications", False),
                ("admin_email", "", "alerts", "Admin email for daily summary", False),
                ("reminder_days_before", "1", "alerts", "Days before checkout to send reminder", False),

                ("session_timeout_min", "480", "system", "Session timeout in minutes", False),
                ("staff_token_expiry_hours", "12", "security", "Staff JWT/static-login session expiry in hours", False),
                ("admin_token_expiry_hours", "12", "security", "Admin JWT session expiry in hours", False),
                ("guest_signature_required", "true", "security", "Require customer digital signature during check-in", False),
                ("guest_declaration_text", "I confirm the guest details are correct, accept lodge rules, and agree to pay the displayed charges.", "security", "Text shown above the guest signature pad", False),
                ("max_login_attempts", "5", "system", "Max failed logins before lockout", False),
                ("backup_enabled", "true", "system", "Enable automatic daily DB backup", False),
                ("lockout_duration_minutes", "15", "system", "Account lockout duration after failed logins", False),
                ("session_timeout_minutes", "480", "system", "Session timeout in minutes", False),
                ("staff_remote_access_mode", "otp", "system", "Staff login outside lodge network: otp | block | allow", False),
                ("lodge_network_cidrs", "", "system", "Trusted lodge Wi-Fi/static IP/CIDR list for staff login", False),
                ("upi_id", "", "tariff", "Primary UPI ID shown during digital payment collection", False),
                ("gpay_number", "", "tariff", "GPay collection mobile number", False),
                ("phonepe_number", "", "tariff", "PhonePe collection mobile number", False),
                ("paytm_number", "", "tariff", "Paytm collection mobile number", False),

                # Partner / agency defaults
                ("partner_default_commission_pct", "10", "partner", "Default commission % for new agencies", False),
                ("partner_webhook_max_attempts", "5", "partner", "Max webhook retry attempts", False),

                # AI Agent
                ("agent_provider", "auto", "agent",
                 "LLM backend: auto | anthropic | openai | heuristic", False),
                ("agent_anthropic_key", "", "agent",
                 "Anthropic API key (overrides ANTHROPIC_API_KEY env var)", True),
                ("agent_anthropic_model", "claude-sonnet-4-6", "agent",
                 "Anthropic model name", False),
                ("agent_openai_key", "", "agent",
                 "OpenAI API key (overrides OPENAI_API_KEY env var)", True),
                ("agent_openai_model", "gpt-4o-mini", "agent",
                 "OpenAI model name", False),
                ("agent_confirmation_mode", "writes_only", "agent",
                 "When to ask user to confirm: all | writes_only | high_risk | none", False),
                ("agent_enabled", "true", "agent",
                 "Master toggle for the AI agent", False),
            ]
        # Additive / idempotent setting seeding: older deployments already have
        # settings rows, so new security/payment keys must be inserted even when
        # the table is not empty. Existing admin values are never overwritten.
        inserted_settings = 0
        for key, val, group, desc, sensitive in settings_data:
            exists = db.query(Setting).filter(Setting.setting_key == key).first()
            if not exists:
                db.add(Setting(setting_key=key, setting_value=val,
                               setting_group=group, description=desc, is_sensitive=sensitive))
                inserted_settings += 1
        if inserted_settings:
            logger.info(f"Seeded {inserted_settings} missing settings")

        if db.query(User).count() == 0:
            admin_pass = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@1234")
            admin = User(
                username="admin",
                password_hash=get_password_hash(admin_pass),
                full_name="System Administrator",
                role="admin",
                is_active=True,
            )
            db.add(admin)
            logger.info(f"Created default admin user (password: {admin_pass})")

        # Cleanup invalid data (empty strings in gender)
        from sqlalchemy import text
        try:
            result = db.execute(text("UPDATE customers SET gender = NULL WHERE gender = ''"))
            db.commit()
            if result.rowcount > 0:
                logger.info(f"Cleaned up {result.rowcount} customers with empty gender string.")
        except Exception as e:
            logger.error(f"Failed to clean up data: {e}")
            db.rollback()

        # Unlock admin account on startup if it exists
        admin = db.query(User).filter(User.username == "admin").first()
        if admin:
            admin.failed_attempts = 0
            admin.locked_until = None
            db.commit()
            logger.info("Unlocked admin account on startup.")

        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"Seeding failed: {e}")
    finally:
        db.close()


app = FastAPI(
    title="Udumula's Grand LMS",
    description="Lodge Management System with OTA / agency-partner API",
    version="2.0.0",
    lifespan=lifespan,
    default_response_class=EnumSafeJSONResponse,
)

# ─── CORS ─────────────────────────────────────────────────────────────
# Same-origin deployments (frontend + /api proxied by the same nginx) don't
# actually need CORS at all. But many deployments hit the API from a different
# origin (a raw EC2 IP, a domain, a dev box), and a mismatch here is the #1
# cause of a silent "Login failed" — the request succeeds server-side but the
# browser blocks the response. To make this robust:
#   * "*" (or CORS_ORIGINS unset to "*") allows any origin.
#   * Otherwise we honour the explicit list AND also allow any http(s) origin
#     via a permissive regex, so a missing entry doesn't silently break login.
# allow_credentials must be False when using a wildcard, so we branch.
_raw_cors = os.getenv("CORS_ORIGINS", "").strip()
cors_origins = [o.strip() for o in _raw_cors.split(",") if o.strip()]

if not cors_origins or "*" in cors_origins:
    # Wildcard mode. Credentials cannot be used with "*", and this app sends
    # the auth token in a header (not a cookie), so disabling credentials is
    # safe and avoids the silent-block failure mode entirely.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    # Explicit allow-list (credentials enabled) PLUS a permissive regex so an
    # origin that isn't listed verbatim (e.g. the server's public IP) still
    # works instead of failing login outright.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=r"https?://.*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# ─── Sensitive uploads guard ─────────────────────────────────────────
@app.middleware("http")
async def protect_sensitive_uploads(request: Request, call_next):
    path = request.url.path.replace("\\", "/")
    if path.startswith("/uploads/id_proofs/") or path.startswith("/uploads/signatures/"):
        return JSONResponse(status_code=403, content={"detail": "Protected customer document. Use /api/files with login."})
    return await call_next(request)


# ─── Static / uploads ─────────────────────────────────────────────────
os.makedirs("uploads/id_proofs", exist_ok=True)
os.makedirs("uploads/signatures", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


# ─── Request-id middleware (helps debug partner integrations) ─────────
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    rid = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    request.state.request_id = rid
    response = await call_next(request)
    response.headers["X-Request-Id"] = rid
    return response


# ─── Routers ──────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(customers.router)
app.include_router(rooms.router)
app.include_router(checkins.router)
app.include_router(alerts.router)
app.include_router(reports.router)
app.include_router(settings.router)
app.include_router(import_excel.router)
app.include_router(bookings.router)
app.include_router(agencies.router)
app.include_router(audit.router)
app.include_router(partner_api.router)
app.include_router(agent.router)
app.include_router(files.router)


@app.get("/")
def root():
    return {
        "service": "Udumula's Grand LMS",
        "version": "2.0.0",
        "docs": "/docs",
        "partner_api": "/api/partner/v1",
        "status": "running",
    }


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected", "version": "2.0.0"}
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "unhealthy", "database": "disconnected", "error": str(e)}
        )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Global error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "detail": str(exc),
            "type": type(exc).__name__,
            "path": request.url.path
        }
    )
