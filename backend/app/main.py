from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import os, logging
from dotenv import load_dotenv

load_dotenv()

from .database import Base, engine
from .routers import auth, customers, rooms, checkins, alerts, reports, settings, import_excel
from .services.scheduler import start_scheduler, stop_scheduler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/app.log", mode="a"),
    ]
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting Udumula's Grand LMS...")
    Base.metadata.create_all(bind=engine)
    seed_initial_data()
    start_scheduler()
    logger.info("Application started successfully")
    yield
    # Shutdown
    stop_scheduler()
    logger.info("Application shutdown")


def seed_initial_data():
    """Seed database with initial rooms and settings if empty."""
    from .database import SessionLocal
    from .models import Room, Setting, User, RoomType, RoomStatus
    from .auth import get_password_hash

    db = SessionLocal()
    try:
        # Seed rooms if empty
        if db.query(Room).count() == 0:
            rooms_data = [
                # 1st Floor Deluxe AC
                {"room_number": "101", "floor": 1, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge"]'},
                {"room_number": "114", "floor": 1, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge"]'},
                # 1st Floor AC
                {"room_number": "102", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "103", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "106", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "113", "floor": 1, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                # 1st Floor Non-AC
                {"room_number": "104", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "105", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "107", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "108", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "109", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "110", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "111", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                {"room_number": "112", "floor": 1, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","Fan"]'},
                # 2nd Floor Deluxe AC
                {"room_number": "201", "floor": 2, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 3, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge","Balcony"]'},
                {"room_number": "202", "floor": 2, "room_type": "deluxe_ac", "has_ac": True, "base_tariff": 1800, "max_occupancy": 3, "amenities": '["TV","WiFi","AC","Geyser","Mini Fridge","Balcony"]'},
                # 2nd Floor AC
                {"room_number": "203", "floor": 2, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                {"room_number": "205", "floor": 2, "room_type": "ac", "has_ac": True, "base_tariff": 1200, "max_occupancy": 2, "amenities": '["TV","WiFi","AC","Geyser"]'},
                # 2nd Floor Non-AC
                {"room_number": "204", "floor": 2, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                {"room_number": "206", "floor": 2, "room_type": "non_ac", "has_ac": False, "base_tariff": 800, "max_occupancy": 2, "amenities": '["TV","WiFi","Fan"]'},
                # 3rd Floor House
                {"room_number": "301", "floor": 3, "room_type": "house", "has_ac": True, "base_tariff": 2500, "max_occupancy": 6, "amenities": '["TV","WiFi","AC","Geyser","Kitchen","Living Room","Balcony"]'},
            ]
            for r in rooms_data:
                db.add(Room(**r, status=RoomStatus.available))
            logger.info(f"Seeded {len(rooms_data)} rooms")

        # Seed settings if empty
        if db.query(Setting).count() == 0:
            settings_data = [
                # Hotel Info
                ("hotel_name", "Udumula's Grand", "hotel", "Hotel display name", False),
                ("hotel_tagline", "Luxury Vacations Rooms and Suites", "hotel", "Hotel tagline", False),
                ("hotel_address", "", "hotel", "Hotel postal address", False),
                ("hotel_phone", "", "hotel", "Hotel contact phone", False),
                ("hotel_email", "", "hotel", "Hotel email address", False),
                ("gst_number", "", "hotel", "GST registration number", False),
                ("logo_path", "/logo.jpg", "hotel", "Hotel logo URL/path", False),
                # Tariffs
                ("tariff_non_ac", "800", "tariff", "Nightly rate for Non A/C rooms (INR)", False),
                ("tariff_ac", "1200", "tariff", "Nightly rate for A/C rooms (INR)", False),
                ("tariff_deluxe_ac", "1800", "tariff", "Nightly rate for Deluxe A/C rooms (INR)", False),
                ("tariff_house", "2500", "tariff", "Nightly rate for House room (INR)", False),
                ("default_deposit", "500", "tariff", "Default deposit at check-in", False),
                ("late_checkout_charge", "200", "tariff", "Extra charge per hour for late checkout", False),
                ("gst_enabled", "false", "tariff", "Enable GST on invoices", False),
                ("gst_rate", "12", "tariff", "GST percentage", False),
                # Alerts - parameter-based
                ("sms_enabled", "false", "alerts", "Master SMS alert toggle", False),
                ("email_enabled", "false", "alerts", "Master email alert toggle", False),
                ("sms_provider", "twilio", "alerts", "SMS gateway provider", False),
                ("sms_api_key", "", "alerts", "SMS provider API key", True),
                ("sms_from_number", "", "alerts", "SMS sender number", False),
                ("twilio_account_sid", "", "alerts", "Twilio Account SID", True),
                ("smtp_host", "smtp.gmail.com", "alerts", "Email SMTP server", False),
                ("smtp_port", "587", "alerts", "SMTP port", False),
                ("smtp_user", "", "alerts", "SMTP username/email", False),
                ("smtp_password", "", "alerts", "SMTP password", True),
                ("admin_phone", "", "alerts", "Admin phone for notifications", False),
                ("admin_email", "", "alerts", "Admin email for daily summary", False),
                ("reminder_days_before", "1", "alerts", "Days before checkout to send reminder", False),
                ("checkout_reminder_hour", "10", "alerts", "Hour to send checkout reminder (24h)", False),
                ("overdue_alert_hour", "9", "alerts", "Hour to send overdue alert (24h)", False),
                ("daily_summary_hour", "9", "alerts", "Hour to send daily summary (24h)", False),
                ("daily_summary_enabled", "true", "alerts", "Enable daily summary emails", False),
                ("twilio_auth_token", "", "alerts", "Twilio Auth Token", True),
                ("smtp_username", "", "alerts", "SMTP username (alias)", False),
                ("email_from_name", "Udumula's Grand", "alerts", "Sender display name", False),
                ("email_from_address", "", "alerts", "Sender email address", False),
                # System
                ("session_timeout_min", "480", "system", "Session timeout in minutes", False),
                ("max_login_attempts", "5", "system", "Max failed logins before lockout", False),
                ("backup_enabled", "true", "system", "Enable automatic daily DB backup", False),
                ("backup_hour", "2", "system", "Hour to run DB backup (24h)", False),
                ("lockout_duration_minutes", "15", "system", "Account lockout duration in minutes", False),
                ("checkout_hour", "12", "system", "Standard checkout hour (24h)", False),
                ("gstin", "", "hotel", "GST Registration Number", False),
                ("gst_number", "", "hotel", "GST Registration Number (alias)", False),
            ]
            for key, val, group, desc, sensitive in settings_data:
                db.add(Setting(setting_key=key, setting_value=val,
                               setting_group=group, description=desc, is_sensitive=sensitive))
            logger.info(f"Seeded {len(settings_data)} settings")

        # Seed admin user if none exists
        if db.query(User).count() == 0:
            admin_pass = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@1234")
            admin = User(
                username="admin",
                password_hash=get_password_hash(admin_pass),
                full_name="System Administrator",
                role="admin",
                is_active=True
            )
            db.add(admin)
            logger.info(f"Created default admin user (password: {admin_pass})")

        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"Seeding failed: {e}")
    finally:
        db.close()


app = FastAPI(
    title="Udumula's Grand LMS",
    description="Lodge Management System - Complete API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for uploads
os.makedirs("uploads/id_proofs", exist_ok=True)
os.makedirs("logs", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Routers
app.include_router(auth.router)
app.include_router(customers.router)
app.include_router(rooms.router)
app.include_router(checkins.router)
app.include_router(alerts.router)
app.include_router(reports.router)
app.include_router(settings.router)
app.include_router(import_excel.router)


@app.get("/")
def root():
    return {"message": "Udumula's Grand LMS API", "version": "1.0.0", "status": "running"}


@app.get("/health")
def health():
    return {"status": "healthy", "service": "Udumula's Grand LMS"}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "A system error occurred. Please try again."})
