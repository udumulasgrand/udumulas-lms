"""
Scheduler service using APScheduler for automated tasks.
"""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, date, timedelta
import subprocess, os, logging

# The lodge runs on IST while containers/EC2 run on UTC. Every "daily at X"
# job must fire at X *IST*, and every business-date computation must use the
# IST calendar — the DB stores IST-naive datetimes (see app/timezone.py).
from ..timezone import IST, now_ist, today_ist

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def get_db_session():
    from ..database import SessionLocal
    return SessionLocal()


def send_booking_arrival_reminders():
    """Daily at 10 AM: Send reminders to guests with bookings arriving in 2 days."""
    db = get_db_session()
    try:
        from ..models import Booking, BookingStatus
        from .alert_service import (is_sms_enabled, is_email_enabled, get_hotel_name,
                                     get_hotel_phone, build_booking_reminder_sms,
                                     send_sms, send_email)

        target_date = today_ist() + timedelta(days=2)
        bookings = db.query(Booking).filter(
            Booking.status.in_([BookingStatus.confirmed, BookingStatus.pending]),
            Booking.checkin_date == target_date,
        ).all()

        if not bookings:
            return

        hotel_name = get_hotel_name(db)
        hotel_phone = get_hotel_phone(db)

        for b in bookings:
            rtype = b.room_type_requested.value if hasattr(b.room_type_requested, "value") else b.room_type_requested
            ci_date = b.checkin_date.strftime("%d %b %Y")

            if is_sms_enabled(db) and b.guest_phone:
                msg = build_booking_reminder_sms(
                    hotel_name, b.guest_name, b.booking_ref,
                    ci_date, b.rooms_count or 1, rtype, hotel_phone)
                send_sms(db, b.guest_phone, msg, event_type="reminder")

            if is_email_enabled(db) and b.guest_email:
                co_date = b.checkout_date.strftime("%d %b %Y")
                room_type_label = rtype.replace("_", " ").title()
                subject = f"Arrival Reminder - {b.booking_ref} | {hotel_name}"
                body = f"""
                <html><body style="font-family:Arial;padding:20px;background:#FDF8EE">
                <div style="max-width:500px;margin:0 auto;background:#fff;padding:30px;border-radius:12px">
                  <h2 style="color:#1B2A4A">{hotel_name}</h2>
                  <p>Dear {b.guest_name},</p>
                  <p>This is a reminder that your reservation <strong>{b.booking_ref}</strong>
                  is coming up on <strong>{ci_date}</strong>.</p>
                  <div style="background:#f8f9fa;padding:15px;border-radius:8px;margin:15px 0">
                    <p style="margin:5px 0"><strong>Room:</strong> {room_type_label} x {b.rooms_count or 1}</p>
                    <p style="margin:5px 0"><strong>Check-in:</strong> {ci_date}</p>
                    <p style="margin:5px 0"><strong>Check-out:</strong> {co_date}</p>
                    <p style="margin:5px 0"><strong>Nights:</strong> {b.nights}</p>
                  </div>
                  <p>We look forward to welcoming you! Contact us at <strong>{hotel_phone}</strong> for any changes.</p>
                  <p style="color:#666;font-size:12px">Thank you for choosing {hotel_name}.</p>
                </div></body></html>"""
                send_email(db, b.guest_email, subject, body, event_type="reminder")

        logger.info(f"Sent booking arrival reminders for {len(bookings)} reservations arriving on {target_date}")
    except Exception as e:
        logger.error(f"Booking arrival reminder job failed: {e}")
    finally:
        db.close()


def send_checkout_reminders():
    """Daily at 10 AM: Send reminders to guests checking out tomorrow."""
    db = get_db_session()
    try:
        from ..models import Checkin, CheckinStatus, Customer, Room
        from .alert_service import is_sms_enabled, is_email_enabled, get_hotel_name, build_reminder_sms
        from .alert_service import send_sms, send_email, get_hotel_phone

        # expected_checkout is a DateTime — match any checkout that lands
        # tomorrow regardless of the time-of-day stored.
        tomorrow = today_ist() + timedelta(days=1)
        tomorrow_start = datetime.combine(tomorrow, datetime.min.time())
        tomorrow_end = datetime.combine(tomorrow, datetime.max.time())
        checkins = db.query(Checkin).filter(
            Checkin.status == CheckinStatus.active,
            Checkin.expected_checkout >= tomorrow_start,
            Checkin.expected_checkout <= tomorrow_end,
        ).all()

        hotel_name = get_hotel_name(db)
        for checkin in checkins:
            customer = checkin.customer
            room = checkin.room
            date_str = tomorrow.strftime("%d %b %Y")

            if is_sms_enabled(db) and customer.phone:
                msg = build_reminder_sms(hotel_name, customer.first_name, room.room_number, date_str)
                send_sms(db, customer.phone, msg, checkin.checkin_id, customer.customer_id, "reminder")

            if is_email_enabled(db) and customer.email:
                subject = f"Checkout Reminder - {hotel_name}"
                body = f"""
                <html><body style="font-family:Arial;padding:20px;background:#FDF8EE">
                <div style="max-width:500px;margin:0 auto;background:#fff;padding:30px;border-radius:12px">
                  <h2 style="color:#1B2A4A">{hotel_name}</h2>
                  <p>Dear {customer.first_name},</p>
                  <p>This is a reminder that your checkout from Room <strong>{room.room_number}</strong>
                  is scheduled for <strong>{date_str}</strong>.</p>
                  <p>If you wish to extend your stay, please contact the reception desk.</p>
                  <p style="color:#666;font-size:12px">Thank you for choosing {hotel_name}.</p>
                </div></body></html>"""
                send_email(db, customer.email, subject, body, checkin.checkin_id, customer.customer_id, "reminder")

        logger.info(f"Sent checkout reminders for {len(checkins)} guests")
    except Exception as e:
        logger.error(f"Checkout reminder job failed: {e}")
    finally:
        db.close()


def send_overdue_alerts():
    """Daily at 9 AM: Alert admin about overdue checkouts."""
    db = get_db_session()
    try:
        from ..models import Checkin, CheckinStatus, Setting
        from .alert_service import get_setting, is_email_enabled, is_sms_enabled, send_email, send_sms

        # DB stores IST wall-clock naive datetimes; comparing them against
        # UTC datetime.now() made overdue detection lag by 5.5 hours.
        now = now_ist()
        overdue = db.query(Checkin).filter(
            Checkin.status == CheckinStatus.active,
            Checkin.expected_checkout < now,
            Checkin.expected_checkout.isnot(None),
        ).all()

        if not overdue:
            return

        hotel_name = get_setting(db, "hotel_name", "Udumula's Grand")
        admin_email = get_setting(db, "admin_email", "")
        admin_phone = get_setting(db, "admin_phone", "")
        overdue_list = "\n".join([
            f"- Room {c.room.room_number}: {c.customer.first_name} {c.customer.last_name} "
            f"(Expected: {c.expected_checkout.strftime('%d-%b-%Y %I:%M %p') if c.expected_checkout else '—'})"
            for c in overdue
        ])

        if is_sms_enabled(db) and admin_phone:
            msg = f"ALERT: {len(overdue)} overdue checkouts at {hotel_name}. Check dashboard."
            send_sms(db, admin_phone, msg, event_type="overdue")

        if is_email_enabled(db) and admin_email:
            subject = f"⚠️ Overdue Checkout Alert - {hotel_name}"
            body = f"""
            <html><body style="font-family:Arial;padding:20px">
            <h2 style="color:#C62828">Overdue Checkout Alert</h2>
            <p>{len(overdue)} guests have not checked out past their expected date:</p>
            <pre style="background:#f8f9fa;padding:15px;border-radius:8px">{overdue_list}</pre>
            <p>Please take necessary action.</p></body></html>"""
            send_email(db, admin_email, subject, body, event_type="overdue")

        logger.info(f"Overdue alert sent for {len(overdue)} guests")
    except Exception as e:
        logger.error(f"Overdue alert job failed: {e}")
    finally:
        db.close()


def send_daily_summary():
    """Daily at 9 AM: Send summary to admin."""
    db = get_db_session()
    try:
        from ..models import Checkin, CheckinStatus, Invoice, Customer
        from .alert_service import get_setting, is_email_enabled, send_email
        from sqlalchemy import func, cast
        from sqlalchemy import Date as SqlDate

        today = today_ist()
        yesterday = today - timedelta(days=1)

        hotel_name = get_setting(db, "hotel_name", "Udumula's Grand")
        admin_email = get_setting(db, "admin_email", "")

        if not is_email_enabled(db) or not admin_email:
            return

        checkins_today = db.query(Checkin).filter(
            cast(Checkin.checkin_datetime, SqlDate) == today
        ).count()
        checkouts_today = db.query(Checkin).filter(
            cast(Checkin.actual_checkout, SqlDate) == today
        ).count()
        active = db.query(Checkin).filter(Checkin.status == CheckinStatus.active).count()
        revenue = db.query(func.sum(Invoice.total_amount)).filter(
            cast(Invoice.created_at, SqlDate) == yesterday
        ).scalar() or 0

        subject = f"Daily Summary - {hotel_name} | {today.strftime('%d %b %Y')}"
        body = f"""
        <html><body style="font-family:Arial;background:#FDF8EE;padding:20px">
        <div style="max-width:600px;margin:0 auto;background:#fff;padding:30px;border-radius:12px">
          <h2 style="color:#1B2A4A">{hotel_name} - Daily Summary</h2>
          <p style="color:#666">{today.strftime('%A, %d %B %Y')}</p>
          <div style="display:flex;gap:20px;margin:20px 0;flex-wrap:wrap">
            <div style="background:#E8F5E9;padding:20px;border-radius:8px;flex:1;text-align:center">
              <div style="font-size:32px;font-weight:bold;color:#2E7D32">{checkins_today}</div>
              <div>Check-ins Today</div>
            </div>
            <div style="background:#FFEBEE;padding:20px;border-radius:8px;flex:1;text-align:center">
              <div style="font-size:32px;font-weight:bold;color:#C62828">{checkouts_today}</div>
              <div>Checkouts Today</div>
            </div>
            <div style="background:#E3F2FD;padding:20px;border-radius:8px;flex:1;text-align:center">
              <div style="font-size:32px;font-weight:bold;color:#1565C0">{active}</div>
              <div>Currently Occupied</div>
            </div>
          </div>
          <p><strong>Yesterday's Revenue:</strong> Rs. {revenue:.2f}</p>
        </div></body></html>"""
        send_email(db, admin_email, subject, body, event_type="daily_summary")
        logger.info("Daily summary email sent")
    except Exception as e:
        logger.error(f"Daily summary job failed: {e}")
    finally:
        db.close()


def retry_failed_alerts():
    """Every 15 min: Retry failed alerts up to 3 times."""
    db = get_db_session()
    try:
        from ..models import Alert, AlertStatus, AlertType
        from .alert_service import send_sms, send_email

        failed = db.query(Alert).filter(
            Alert.status == AlertStatus.failed,
            Alert.retry_count < 3
        ).all()

        for alert in failed:
            alert.retry_count += 1
            try:
                if alert.alert_type == AlertType.sms:
                    send_sms(db, alert.recipient, alert.message_content,
                             alert.checkin_id, alert.customer_id, alert.event_type)
                else:
                    send_email(db, alert.recipient, "Resent Alert", alert.message_content,
                               alert.checkin_id, alert.customer_id, alert.event_type)
            except Exception:
                pass

        logger.info(f"Retry job processed {len(failed)} failed alerts")
    except Exception as e:
        logger.error(f"Alert retry job failed: {e}")
    finally:
        db.close()


def backup_database():
    """Daily at 2 AM: Backup PostgreSQL database."""
    db = get_db_session()
    try:
        from ..models import Setting
        from .alert_service import get_setting
        if get_setting(db, "backup_enabled", "true").lower() != "true":
            return

        backup_dir = "./backups"
        os.makedirs(backup_dir, exist_ok=True)
        timestamp = now_ist().strftime("%Y%m%d_%H%M%S")
        db_url = os.getenv("DATABASE_URL", "")
        backup_file = f"{backup_dir}/backup_{timestamp}.sql"

        result = subprocess.run(
            ["pg_dump", db_url, "-f", backup_file],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            logger.info(f"Database backup created: {backup_file}")
        else:
            logger.error(f"Backup failed: {result.stderr}")
    except Exception as e:
        logger.error(f"Backup job failed: {e}")
    finally:
        db.close()


def retry_pending_webhooks_job():
    """Every 5 min: dispatch any pending webhooks to partners."""
    db = get_db_session()
    try:
        from .webhook_service import retry_pending_webhooks
        n = retry_pending_webhooks(db)
        if n:
            logger.info(f"Webhook retry processed {n} deliveries")
    except Exception as e:
        logger.error(f"Webhook retry job failed: {e}")
    finally:
        db.close()


def mark_no_shows():
    """Daily at 11 PM: mark confirmed bookings whose checkin_date has passed without arrival as no_show."""
    db = get_db_session()
    try:
        from ..models import Booking, BookingStatus
        today = today_ist()
        rows = (db.query(Booking)
                .filter(Booking.status == BookingStatus.confirmed,
                        Booking.checkin_date < today)
                .all())
        for b in rows:
            b.status = BookingStatus.no_show
        if rows:
            db.commit()
            logger.info(f"Marked {len(rows)} bookings as no_show")
    except Exception as e:
        logger.error(f"No-show job failed: {e}")
    finally:
        db.close()


def start_scheduler():
    # timezone=IST is essential: without it APScheduler uses the container's
    # timezone (UTC), so "10 AM" reminders fired at 3:30 PM IST, the 11 PM
    # no-show sweep ran at 4:30 AM the NEXT day, and the "2 AM" backup ran
    # at 7:30 AM during morning checkouts.
    scheduler.add_job(send_booking_arrival_reminders, CronTrigger(hour=10, minute=0, timezone=IST), id="booking_arrival_reminder")
    scheduler.add_job(send_checkout_reminders, CronTrigger(hour=10, minute=5, timezone=IST), id="checkout_reminder")
    scheduler.add_job(send_overdue_alerts, CronTrigger(hour=9, minute=0, timezone=IST), id="overdue_alert")
    scheduler.add_job(send_daily_summary, CronTrigger(hour=9, minute=5, timezone=IST), id="daily_summary")
    scheduler.add_job(retry_failed_alerts, CronTrigger(minute="*/15", timezone=IST), id="retry_alerts")
    scheduler.add_job(retry_pending_webhooks_job, CronTrigger(minute="*/5", timezone=IST), id="retry_webhooks")
    scheduler.add_job(mark_no_shows, CronTrigger(hour=23, minute=0, timezone=IST), id="mark_no_shows")
    scheduler.add_job(backup_database, CronTrigger(hour=2, minute=0, timezone=IST), id="db_backup")
    scheduler.start()
    logger.info("Scheduler started with all cron jobs (incl. webhook retry + no-show)")


def stop_scheduler():
    scheduler.shutdown()
