from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, Date
from typing import Optional
from datetime import datetime, timedelta
import io

from ..database import get_db
from ..models import (Checkin, CheckinStatus, Invoice, Customer, Room,
                      RoomStatus, Alert, Setting, User)
from ..auth import get_current_user, require_admin
from ..timezone import now_ist, today_ist
from ..payment_modes import PAYMENT_MODE_ALIASES

router = APIRouter(prefix="/api/reports", tags=["reports"])

PAYMENT_LABELS = {
    "cash": "Cash",
    "upi": "UPI / QR",
    "phonepe": "PhonePe",
    "gpay": "GPay",
    "paytm": "Paytm",
    "card": "Card",
    "bank_transfer": "Bank Transfer",
    "online": "Online Transfer",
    "other": "Other",
}
PAYMENT_ORDER = ["cash", "phonepe", "gpay", "paytm", "upi", "card", "bank_transfer", "online", "other"]
DIGITAL_PAYMENT_MODES = {"upi", "phonepe", "gpay", "paytm", "card", "bank_transfer", "online"}


def _canon_payment_mode(value: Optional[str]) -> str:
    raw = (value or "cash").strip().lower().replace(" ", "_").replace("-", "_")
    return PAYMENT_MODE_ALIASES.get(raw, "other")


def _payment_label(mode: str) -> str:
    return PAYMENT_LABELS.get(mode, (mode or "other").replace("_", " ").title())


def _parse_date_window(from_date: Optional[str], to_date: Optional[str], *, default_days: int = 30):
    if not from_date:
        from_dt = now_ist() - timedelta(days=default_days)
    else:
        from_dt = datetime.fromisoformat(from_date)
    if not to_date:
        to_dt = now_ist()
    else:
        to_dt = datetime.fromisoformat(to_date + "T23:59:59")
    return from_dt, to_dt


def _period_window(period: str, from_date: Optional[str] = None, to_date: Optional[str] = None):
    today = today_ist()
    p = (period or "custom").lower()
    if p == "today":
        start, end = today, today
    elif p == "week":
        start, end = today - timedelta(days=6), today
    elif p == "month":
        start, end = today.replace(day=1), today
    elif p == "year":
        start, end = today.replace(month=1, day=1), today
    elif p in {"last_year", "previous_year"}:
        year = today.year - 1
        start, end = today.replace(year=year, month=1, day=1), today.replace(year=year, month=12, day=31)
    elif p in {"last_years", "years", "last_5_years"}:
        start, end = today.replace(year=today.year - 4, month=1, day=1), today
    elif from_date or to_date:
        return _parse_date_window(from_date, to_date)
    else:
        start, end = today.replace(day=1), today
    return datetime.combine(start, datetime.min.time()), datetime.combine(end, datetime.max.time())


def _bucket_label(dt: Optional[datetime], bucket: str) -> str:
    if not dt:
        return "unknown"
    if bucket == "year":
        return dt.strftime("%Y")
    if bucket == "month":
        return dt.strftime("%Y-%m")
    if bucket == "week":
        iso = dt.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    return dt.strftime("%Y-%m-%d")


@router.get("/summary")
def get_summary_report(from_date: Optional[str] = None, to_date: Optional[str] = None,
                       db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    # Defaults to last 30 days if not provided
    if not from_date:
        from_dt = now_ist() - timedelta(days=30)
    else:
        from_dt = datetime.fromisoformat(from_date)
    
    if not to_date:
        to_dt = now_ist()
    else:
        to_dt = datetime.fromisoformat(to_date + "T23:59:59")

    # Metrics
    total_revenue = db.query(func.sum(Invoice.total_amount)).filter(
        Invoice.created_at >= from_dt, Invoice.created_at <= to_dt
    ).scalar() or 0
    
    checkins_count = db.query(Checkin).filter(
        Checkin.checkin_datetime >= from_dt, Checkin.checkin_datetime <= to_dt
    ).count()
    
    total_guests = db.query(func.sum(Checkin.members_count)).filter(
        Checkin.checkin_datetime >= from_dt, Checkin.checkin_datetime <= to_dt
    ).scalar() or 0
    
    new_customers = db.query(Customer).filter(
        Customer.created_at >= from_dt, Customer.created_at <= to_dt
    ).count()
    
    room_nights = db.query(func.sum(Checkin.total_nights)).filter(
        Checkin.status == CheckinStatus.checked_out,
        Checkin.actual_checkout >= from_dt, Checkin.actual_checkout <= to_dt
    ).scalar() or 0
    
    total_rooms = db.query(Room).filter(Room.is_active == True).count()
    days = (to_dt - from_dt).days or 1
    max_room_nights = total_rooms * days
    avg_occupancy = (room_nights / max_room_nights * 100) if max_room_nights else 0
    
    avg_rev_per_night = (float(total_revenue) / room_nights) if room_nights else 0

    # Compute best room type by revenue in window
    best_row = (db.query(Room.room_type, func.sum(Checkin.total_amount).label("rev"))
                .join(Checkin)
                .filter(Checkin.checkin_datetime >= from_dt,
                        Checkin.checkin_datetime <= to_dt,
                        Checkin.total_amount.isnot(None))
                .group_by(Room.room_type)
                .order_by(func.sum(Checkin.total_amount).desc())
                .first())
    rt_val = best_row[0].value if best_row and hasattr(best_row[0], "value") else (best_row[0] if best_row else None)
    best_room_type = (rt_val.replace("_", " ").upper() if rt_val else "—")

    return {
        "total_revenue": float(total_revenue),
        "checkins_count": checkins_count,
        "total_guests": int(total_guests),
        "new_customers": new_customers,
        "occupied_room_nights": int(room_nights),
        "avg_occupancy": round(avg_occupancy, 1),
        "avg_revenue_per_night": round(avg_rev_per_night, 2),
        "best_room_type": best_room_type
    }




@router.get("/operations")
def get_operations_report(from_date: Optional[str] = None, to_date: Optional[str] = None,
                          db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Owner-grade operational report.

    Highlights the controls a lodge owner needs every day: overdue stays, due
    checkouts, blocked/maintenance rooms, signature/ID compliance, foreign guest
    Form C status, payment mix, ADR and RevPAR.
    """
    from sqlalchemy import case

    if not from_date:
        from_dt = now_ist() - timedelta(days=30)
    else:
        from_dt = datetime.fromisoformat(from_date)
    if not to_date:
        to_dt = now_ist()
    else:
        to_dt = datetime.fromisoformat(to_date + "T23:59:59")

    today = today_ist()
    now = now_ist()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())

    active_q = db.query(Checkin).filter(Checkin.status == CheckinStatus.active)
    period_checkins_q = db.query(Checkin).filter(
        Checkin.checkin_datetime >= from_dt,
        Checkin.checkin_datetime <= to_dt,
    )
    invoices_q = db.query(Invoice).filter(
        Invoice.created_at >= from_dt,
        Invoice.created_at <= to_dt,
    )

    total_rooms = db.query(Room).filter(Room.is_active == True).count()
    active_stays = active_q.count()
    overdue = active_q.filter(Checkin.expected_checkout < now, Checkin.expected_checkout.isnot(None)).count()
    due_today = active_q.filter(Checkin.expected_checkout >= today_start, Checkin.expected_checkout <= today_end).count()
    missing_signatures = active_q.filter(Checkin.customer_signature_path.is_(None)).count()
    missing_id_files = active_q.join(Customer).filter(Customer.id_proof_path.is_(None)).count()
    form_c_pending = active_q.filter(Checkin.form_c_required == True, Checkin.form_c_status != "submitted").count()

    blocked_rooms = db.query(Room).filter(Room.is_active == True, Room.status == RoomStatus.blocked).count()
    maintenance_rooms = db.query(Room).filter(Room.is_active == True, Room.status == RoomStatus.maintenance).count()
    dirty_rooms = db.query(Room).filter(Room.is_active == True, Room.housekeeping_clean == False).count()

    invoices = invoices_q.all()
    revenue_total = sum(float(i.total_amount or 0) for i in invoices)
    gst_total = sum(float(i.gst_amount or 0) for i in invoices)
    discount_total = sum(float(i.discount or 0) for i in invoices)
    payment_mix = {mode: {"count": 0, "amount": 0.0} for mode in PAYMENT_ORDER}
    for inv in invoices:
        pm = _canon_payment_mode(inv.payment_mode)
        payment_mix.setdefault(pm, {"count": 0, "amount": 0.0})
        payment_mix[pm]["count"] += 1
        payment_mix[pm]["amount"] += float(inv.total_amount or 0)

    checked_out_stays = period_checkins_q.filter(Checkin.status == CheckinStatus.checked_out).all()
    room_nights = sum(int(ch.total_nights or 0) for ch in checked_out_stays)
    room_charges = sum(float((ch.tariff_per_night or 0)) * int(ch.total_nights or 0) for ch in checked_out_stays)
    days = max(1, (to_dt.date() - from_dt.date()).days + 1)
    adr = (room_charges / room_nights) if room_nights else 0
    revpar = (revenue_total / (total_rooms * days)) if total_rooms else 0

    compliance_score = 100
    if active_stays:
        compliance_score -= round((missing_signatures / active_stays) * 35)
        compliance_score -= round((missing_id_files / active_stays) * 35)
        compliance_score -= round((form_c_pending / max(1, active_stays)) * 20)
    if overdue:
        compliance_score -= min(10, overdue * 2)
    compliance_score = max(0, min(100, compliance_score))

    top_rooms = (db.query(Room.room_number, func.sum(Invoice.total_amount).label("revenue"), func.count(Invoice.invoice_id).label("bills"))
                   .join(Invoice, Invoice.room_id == Room.room_id)
                   .filter(Invoice.created_at >= from_dt, Invoice.created_at <= to_dt)
                   .group_by(Room.room_number)
                   .order_by(func.sum(Invoice.total_amount).desc())
                   .limit(5).all())

    signature_staff_rows = (
        db.query(User.full_name, User.username, func.count(Checkin.checkin_id).label("signatures"))
          .join(Checkin, Checkin.signature_captured_by == User.user_id)
          .filter(Checkin.signature_captured_at >= from_dt, Checkin.signature_captured_at <= to_dt)
          .group_by(User.user_id, User.full_name, User.username)
          .order_by(func.count(Checkin.checkin_id).desc())
          .all()
    )

    return {
        "range": {"from": from_dt.date().isoformat(), "to": to_dt.date().isoformat(), "days": days},
        "operational_kpis": {
            "active_stays": active_stays,
            "due_today": due_today,
            "overdue": overdue,
            "blocked_rooms": blocked_rooms,
            "maintenance_rooms": maintenance_rooms,
            "dirty_rooms": dirty_rooms,
            "missing_signatures": missing_signatures,
            "missing_id_files": missing_id_files,
            "form_c_pending": form_c_pending,
            "compliance_score": compliance_score,
        },
        "financial_kpis": {
            "revenue_total": round(revenue_total, 2),
            "gst_total": round(gst_total, 2),
            "discount_total": round(discount_total, 2),
            "adr": round(adr, 2),
            "revpar": round(revpar, 2),
            "room_nights": int(room_nights),
        },
        "payment_mix": [
            {
                "payment_mode": k,
                "label": _payment_label(k),
                "count": v["count"],
                "amount": round(v["amount"], 2),
                "share_pct": round((v["amount"] / revenue_total * 100) if revenue_total else 0, 1),
                "avg_ticket": round((v["amount"] / v["count"]) if v["count"] else 0, 2),
            }
            for k, v in sorted(payment_mix.items(), key=lambda item: item[1]["amount"], reverse=True)
            if v["count"] or v["amount"]
        ],
        "top_rooms": [
            {"room_number": r.room_number, "revenue": float(r.revenue or 0), "bills": int(r.bills or 0)}
            for r in top_rooms
        ],
        "signature_capture_by_staff": [
            {"staff_name": row.full_name, "username": row.username, "signatures": int(row.signatures or 0)}
            for row in signature_staff_rows
        ],
        "attention_items": [item for item in [
            {"severity": "high", "label": "Overdue checkouts", "count": overdue} if overdue else None,
            {"severity": "high", "label": "Form C pending", "count": form_c_pending} if form_c_pending else None,
            {"severity": "medium", "label": "Missing guest signatures", "count": missing_signatures} if missing_signatures else None,
            {"severity": "medium", "label": "Missing ID proofs", "count": missing_id_files} if missing_id_files else None,
            {"severity": "medium", "label": "Maintenance rooms", "count": maintenance_rooms} if maintenance_rooms else None,
            {"severity": "low", "label": "Dirty rooms", "count": dirty_rooms} if dirty_rooms else None,
        ] if item],
    }


@router.get("/payment-methods")
def get_payment_methods_report(
    period: str = Query("month", description="today | week | month | year | last_year | last_years | custom"),
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    bucket: str = Query("auto", description="day | week | month | year | auto"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Detailed payment collection analytics for owner reports.

    Separates India payment rails (PhonePe/GPay/Paytm/UPI) instead of merging
    them, returns graph-ready trend rows, and provides staff/signature audit
    context for secure reception operations.
    """
    from_dt, to_dt = _period_window(period, from_date, to_date)
    if bucket == "auto":
        days = max(1, (to_dt.date() - from_dt.date()).days + 1)
        if days <= 45:
            bucket = "day"
        elif days <= 120:
            bucket = "week"
        elif days <= 900:
            bucket = "month"
        else:
            bucket = "year"
    if bucket not in {"day", "week", "month", "year"}:
        bucket = "day"

    invoices = (db.query(Invoice)
                  .filter(Invoice.created_at >= from_dt, Invoice.created_at <= to_dt)
                  .order_by(Invoice.created_at.asc())
                  .all())

    totals = {mode: {"payment_mode": mode, "label": _payment_label(mode), "count": 0, "amount": 0.0} for mode in PAYMENT_ORDER}
    trend = {}
    collection_rows = []
    for inv in invoices:
        mode = _canon_payment_mode(inv.payment_mode)
        amount = float(inv.total_amount or 0)
        totals.setdefault(mode, {"payment_mode": mode, "label": _payment_label(mode), "count": 0, "amount": 0.0})
        totals[mode]["count"] += 1
        totals[mode]["amount"] += amount
        label = _bucket_label(inv.created_at, bucket)
        row = trend.setdefault(label, {"period": label, "total": 0.0, **{m: 0.0 for m in PAYMENT_ORDER}})
        row[mode] = round(float(row.get(mode, 0)) + amount, 2)
        row["total"] = round(float(row.get("total", 0)) + amount, 2)
        collection_rows.append({
            "invoice_number": inv.invoice_number,
            "date": inv.created_at.isoformat() if inv.created_at else None,
            "customer_name": f"{inv.customer.first_name} {inv.customer.last_name}" if inv.customer else "",
            "room_number": inv.room.room_number if inv.room else "",
            "payment_mode": mode,
            "payment_label": _payment_label(mode),
            "amount": round(amount, 2),
        })

    grand_total = sum(v["amount"] for v in totals.values())
    total_bills = sum(v["count"] for v in totals.values())
    digital_total = sum(v["amount"] for k, v in totals.items() if k in DIGITAL_PAYMENT_MODES)
    cash_total = totals.get("cash", {}).get("amount", 0.0)

    by_method = []
    for mode in PAYMENT_ORDER:
        v = totals.get(mode, {"count": 0, "amount": 0.0})
        by_method.append({
            "payment_mode": mode,
            "label": _payment_label(mode),
            "count": int(v["count"]),
            "amount": round(float(v["amount"]), 2),
            "share_pct": round((float(v["amount"]) / grand_total * 100) if grand_total else 0, 1),
            "avg_ticket": round((float(v["amount"]) / v["count"]) if v["count"] else 0, 2),
        })

    signature_staff_rows = (
        db.query(User.full_name, User.username, func.count(Checkin.checkin_id).label("signatures"))
          .join(Checkin, Checkin.signature_captured_by == User.user_id)
          .filter(Checkin.signature_captured_at >= from_dt, Checkin.signature_captured_at <= to_dt)
          .group_by(User.user_id, User.full_name, User.username)
          .order_by(func.count(Checkin.checkin_id).desc())
          .all()
    )

    return {
        "range": {
            "period": period,
            "from": from_dt.date().isoformat(),
            "to": to_dt.date().isoformat(),
            "bucket": bucket,
        },
        "summary": {
            "total_collected": round(grand_total, 2),
            "total_bills": int(total_bills),
            "cash_total": round(cash_total, 2),
            "digital_total": round(digital_total, 2),
            "digital_share_pct": round((digital_total / grand_total * 100) if grand_total else 0, 1),
            "avg_ticket": round((grand_total / total_bills) if total_bills else 0, 2),
        },
        "by_method": [m for m in by_method if m["count"] or m["amount"]],
        "trend": [trend[k] for k in sorted(trend.keys())],
        "collections": collection_rows[-200:],
        "signature_capture_by_staff": [
            {"staff_name": row.full_name, "username": row.username, "signatures": int(row.signatures or 0)}
            for row in signature_staff_rows
        ],
    }


@router.get("/room-types")
def get_room_type_stats(from_date: Optional[str] = None, to_date: Optional[str] = None,
                        db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    if not from_date: from_dt = now_ist() - timedelta(days=30)
    else: from_dt = datetime.fromisoformat(from_date)
    if not to_date: to_dt = now_ist()
    else: to_dt = datetime.fromisoformat(to_date + "T23:59:59")

    stats = db.query(
        Room.room_type,
        func.count(Checkin.checkin_id).label("stays"),
        func.sum(Checkin.total_nights).label("nights"),
        func.sum(Checkin.total_amount).label("revenue")
    ).join(Checkin).filter(
        Checkin.checkin_datetime >= from_dt,
        Checkin.checkin_datetime <= to_dt
    ).group_by(Room.room_type).all()

    total_revenue = sum(float(s.revenue or 0) for s in stats)
    
    return [
        {
            "room_type": (s.room_type.value if hasattr(s.room_type, "value") else s.room_type).replace("_", " ").upper(),
            "stays": s.stays,
            "nights": int(s.nights or 0),
            "revenue": float(s.revenue or 0),
            "pct": round((float(s.revenue or 0) / total_revenue * 100) if total_revenue else 0, 1),
            "avg_per_night": round((float(s.revenue or 0) / s.nights) if s.nights else 0, 2)
        }
        for s in stats
    ]


@router.get("/dashboard")
def get_dashboard_data(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    today = today_ist()
    now = now_ist()

    total_rooms = db.query(Room).filter(Room.is_active == True).count()
    available_rooms = db.query(Room).filter(
        Room.status == RoomStatus.available, Room.is_active == True
    ).count()
    occupied_rooms = db.query(Room).filter(
        Room.status == RoomStatus.occupied, Room.is_active == True
    ).count()
    # Blocked / maintenance counts so the Dashboard matches the Room Management
    # legend instead of silently hiding those rooms.
    blocked_rooms = db.query(Room).filter(
        Room.status == RoomStatus.blocked, Room.is_active == True
    ).count()
    maintenance_rooms = db.query(Room).filter(
        Room.status == RoomStatus.maintenance, Room.is_active == True
    ).count()
    # "Due checkout today" = active stays whose expected checkout falls today
    # (any time during the day).
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())
    due_checkout = db.query(Checkin).filter(
        Checkin.status == CheckinStatus.active,
        Checkin.expected_checkout >= today_start,
        Checkin.expected_checkout <= today_end,
    ).count()
    total_customers = db.query(Customer).filter(Customer.is_active == True).count()
    today_revenue = db.query(func.sum(Invoice.total_amount)).filter(
        func.date(Invoice.created_at) == today.isoformat()
    ).scalar() or 0
    # Breakdown of today's revenue by payment mode (Cash / UPI / Card / Bank
    # Transfer / Online / Other) for the "Today's Revenue" detail panel.
    today_invoices = db.query(Invoice).filter(
        func.date(Invoice.created_at) == today.isoformat()
    ).all()
    # Canonical payment-mode buckets — anything unrecognised falls into "other".
    _pm_aliases = {
        "cash": "cash",
        "upi": "upi", "bhim": "upi",
        "phonepe": "phonepe", "phone_pe": "phonepe", "phone_pay": "phonepe",
        "card": "card", "credit_card": "card", "debit_card": "card",
        "bank": "bank_transfer", "bank_transfer": "bank_transfer",
        "banktransfer": "bank_transfer", "neft": "bank_transfer",
        "imps": "bank_transfer", "rtgs": "bank_transfer",
        "gpay": "gpay", "google_pay": "gpay",
        "paytm": "paytm",
        "online": "online",
    }
    revenue_breakdown = {
        "cash": 0.0, "upi": 0.0, "phonepe": 0.0, "gpay": 0.0, "paytm": 0.0, "card": 0.0,
        "bank_transfer": 0.0, "online": 0.0, "other": 0.0,
    }
    for inv in today_invoices:
        raw = (inv.payment_mode or "cash").strip().lower().replace(" ", "_").replace("-", "_")
        bucket = _pm_aliases.get(raw, "other")
        revenue_breakdown[bucket] += float(inv.total_amount or 0)
    # Overdue = active stays whose expected checkout *time* has passed.
    overdue_count = db.query(Checkin).filter(
        Checkin.status == CheckinStatus.active,
        Checkin.expected_checkout < now,
        Checkin.expected_checkout.isnot(None)
    ).count()

    # Today's activity (last 10 events)
    recent_checkins = db.query(Checkin).filter(
        func.date(Checkin.checkin_datetime) == today.isoformat()
    ).order_by(Checkin.checkin_datetime.desc()).limit(5).all()
    recent_checkouts = db.query(Checkin).filter(
        Checkin.status == CheckinStatus.checked_out,
        func.date(Checkin.actual_checkout) == today.isoformat()
    ).order_by(Checkin.actual_checkout.desc()).limit(5).all()

    activity = []
    for ch in recent_checkins:
        if not ch.customer or not ch.room:
            continue
        activity.append({
            "type": "checkin", "icon": "🟢",
            "message": f"{ch.customer.first_name} {ch.customer.last_name} checked into Room {ch.room.room_number}",
            "time": ch.checkin_datetime.isoformat() if ch.checkin_datetime else ""
        })
    for ch in recent_checkouts:
        if not ch.customer or not ch.room or not ch.actual_checkout:
            continue
        activity.append({
            "type": "checkout", "icon": "🔴",
            "message": f"{ch.customer.first_name} {ch.customer.last_name} checked out of Room {ch.room.room_number}",
            "time": ch.actual_checkout.isoformat()
        })
    activity.sort(key=lambda x: x["time"], reverse=True)

    # Room type breakdown chart data
    from sqlalchemy import case
    room_breakdown = db.query(
        Room.room_type,
        func.count(Room.room_id).label("total"),
        func.sum(case((Room.status == RoomStatus.available, 1), else_=0)).label("available"),
        func.sum(case((Room.status == RoomStatus.occupied, 1), else_=0)).label("occupied"),
        func.sum(case((Room.status == RoomStatus.blocked, 1), else_=0)).label("blocked"),
        func.sum(case((Room.status == RoomStatus.maintenance, 1), else_=0)).label("maintenance")
    ).filter(Room.is_active == True).group_by(Room.room_type).all()

    chart_data = [{"room_type": r.room_type.value if hasattr(r.room_type, "value") else r.room_type,
                   "total": r.total,
                   "available": int(r.available or 0),
                   "occupied": int(r.occupied or 0),
                   "blocked": int(r.blocked or 0),
                   "maintenance": int(r.maintenance or 0)} for r in room_breakdown]

    # Last 30 days checkins
    thirty_days_ago = today - timedelta(days=30)
    daily_checkins = db.query(
        func.date(Checkin.checkin_datetime).label("day"),
        func.count(Checkin.checkin_id).label("count")
    ).filter(
        Checkin.checkin_datetime >= thirty_days_ago
    ).group_by(func.date(Checkin.checkin_datetime)).order_by(func.date(Checkin.checkin_datetime)).all()

    return {
        "kpis": {
            "total_rooms": total_rooms,
            "available_rooms": available_rooms,
            "occupied_rooms": occupied_rooms,
            "blocked_rooms": blocked_rooms,
            "maintenance_rooms": maintenance_rooms,
            "due_checkout_today": due_checkout,
            "total_customers": total_customers,
            "today_revenue": float(today_revenue),
            "overdue_count": overdue_count,
            "occupancy_rate": round((occupied_rooms / total_rooms * 100) if total_rooms else 0, 1)
        },
        "activity": activity[:10],
        "room_breakdown": chart_data,
        "revenue_breakdown": revenue_breakdown,
        "daily_checkins": [{"day": str(d.day), "count": d.count} for d in daily_checkins]
    }


@router.get("/occupancy")
def occupancy_report(from_date: Optional[str] = None, to_date: Optional[str] = None,
                     room_type: Optional[str] = None,
                     db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    query = db.query(Checkin)
    if from_date:
        query = query.filter(Checkin.checkin_datetime >= datetime.fromisoformat(from_date))
    if to_date:
        query = query.filter(Checkin.checkin_datetime <= datetime.fromisoformat(to_date + "T23:59:59"))
    if room_type:
        query = query.join(Room).filter(Room.room_type == room_type)

    checkins = query.all()
    total_checkins = len(checkins)
    total_nights = sum(ch.total_nights or 0 for ch in checkins)
    avg_stay = total_nights / total_checkins if total_checkins else 0

    if not from_date: from_dt = now_ist() - timedelta(days=30)
    else: from_dt = datetime.fromisoformat(from_date)
    if not to_date: to_dt = now_ist()
    else: to_dt = datetime.fromisoformat(to_date + "T23:59:59")

    by_room_type = {}
    for ch in checkins:
        rt = ch.room.room_type if ch.room else "unknown"
        by_room_type.setdefault(rt, {"count": 0, "nights": 0, "revenue": 0})
        by_room_type[rt]["count"] += 1
        by_room_type[rt]["nights"] += ch.total_nights or 0
        by_room_type[rt]["revenue"] += float(ch.total_amount or 0)

    # Return as flat array for chart
    chart_data = []
    curr = from_dt
    while curr <= to_dt:
        d_str = curr.strftime("%Y-%m-%d")
        # Simplified occupancy pct for this day
        # In a real app, we would calculate overlapping stays
        count = sum(1 for ch in checkins if ch.checkin_datetime.date() == curr.date())
        total_rooms = db.query(Room).count() or 1
        chart_data.append({
            "date": d_str,
            "occupancy_pct": round((count / total_rooms * 100), 1)
        })
        curr += timedelta(days=1)

    return chart_data


@router.get("/revenue")
def revenue_report(from_date: Optional[str] = None, to_date: Optional[str] = None,
                   db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    query = db.query(Invoice)
    if from_date:
        query = query.filter(Invoice.created_at >= datetime.fromisoformat(from_date))
    if to_date:
        query = query.filter(Invoice.created_at <= datetime.fromisoformat(to_date + "T23:59:59"))

    invoices = query.all()
    total_revenue = sum(float(inv.total_amount) for inv in invoices)
    total_gst = sum(float(inv.gst_amount or 0) for inv in invoices)
    total_discount = sum(float(inv.discount or 0) for inv in invoices)

    by_payment = {}
    for inv in invoices:
        pm = inv.payment_mode or "cash"
        by_payment.setdefault(pm, {"count": 0, "amount": 0})
        by_payment[pm]["count"] += 1
        by_payment[pm]["amount"] += float(inv.total_amount)

    by_day = {}
    for inv in invoices:
        day = inv.created_at.strftime("%Y-%m-%d") if inv.created_at else "unknown"
        by_day.setdefault(day, 0)
        by_day[day] += float(inv.total_amount)

    # Return as flat array for chart
    return [{"date": d, "revenue": v} for d, v in sorted(by_day.items())]


@router.get("/outstanding")
def outstanding_dues(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    now = now_ist()
    today = now.date()
    overdue = db.query(Checkin).filter(
        Checkin.status == CheckinStatus.active,
        Checkin.expected_checkout < now,
        Checkin.expected_checkout.isnot(None)
    ).all()

    result = []
    for ch in overdue:
        # expected_checkout is a DateTime — take .date() before subtracting
        # dates so we get whole-day overdue counts.
        days_overdue = (today - ch.expected_checkout.date()).days
        result.append({
            "checkin_id": ch.checkin_id,
            "customer_name": f"{ch.customer.first_name} {ch.customer.last_name}",
            "customer_phone": ch.customer.phone,
            "room_number": ch.room.room_number,
            "checkin_date": ch.checkin_datetime.isoformat(),
            "expected_checkout": ch.expected_checkout.isoformat(),
            "days_overdue": days_overdue,
            "deposit_amount": float(ch.deposit_amount),
            "estimated_charges": days_overdue * float(ch.tariff_per_night)
        })
    return result


@router.get("/export")
def export_report(
    report: str = Query(...),
    format: str = Query("xlsx"),
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Export reports as Excel or PDF."""
    if format == "pdf":
        return generate_pdf_report(report, from_date, to_date, db)

    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1B2A4A")

    if report == "checkins":
        ws.title = "Check-in History"
        headers = ["Checkin ID", "Customer", "Phone", "Room", "Room Type",
                   "Check-in", "Checkout", "Nights", "Amount", "Status"]
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill

        q = db.query(Checkin)
        if from_date:
            q = q.filter(Checkin.checkin_datetime >= datetime.fromisoformat(from_date))
        if to_date:
            q = q.filter(Checkin.checkin_datetime <= datetime.fromisoformat(to_date + "T23:59:59"))

        for row_idx, ch in enumerate(q.order_by(Checkin.checkin_datetime.desc()).all(), 2):
            ws.cell(row=row_idx, column=1, value=ch.checkin_id)
            ws.cell(row=row_idx, column=2, value=f"{ch.customer.first_name} {ch.customer.last_name}" if ch.customer else "")
            ws.cell(row=row_idx, column=3, value=ch.customer.phone if ch.customer else "")
            ws.cell(row=row_idx, column=4, value=ch.room.room_number if ch.room else "")
            ws.cell(row=row_idx, column=5, value=ch.room.room_type if ch.room else "")
            ws.cell(row=row_idx, column=6, value=ch.checkin_datetime.strftime("%d/%m/%Y %H:%M") if ch.checkin_datetime else "")
            ws.cell(row=row_idx, column=7, value=ch.actual_checkout.strftime("%d/%m/%Y %H:%M") if ch.actual_checkout else "")
            ws.cell(row=row_idx, column=8, value=ch.total_nights or "")
            ws.cell(row=row_idx, column=9, value=float(ch.total_amount) if ch.total_amount else "")
            ws.cell(row=row_idx, column=10, value=ch.status)

    elif report == "revenue":
        ws.title = "Revenue Report"
        headers = ["Invoice No", "Customer", "Room", "Checkout Date", "Nights",
                   "Room Charges", "GST", "Discount", "Total", "Payment Mode"]
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill

        q = db.query(Invoice)
        if from_date:
            q = q.filter(Invoice.created_at >= datetime.fromisoformat(from_date))
        if to_date:
            q = q.filter(Invoice.created_at <= datetime.fromisoformat(to_date + "T23:59:59"))

        for row_idx, inv in enumerate(q.order_by(Invoice.created_at.desc()).all(), 2):
            ws.cell(row=row_idx, column=1, value=inv.invoice_number)
            ws.cell(row=row_idx, column=2, value=f"{inv.customer.first_name} {inv.customer.last_name}" if inv.customer else "")
            ws.cell(row=row_idx, column=3, value=inv.room.room_number if inv.room else "")
            ws.cell(row=row_idx, column=4, value=inv.checkout_datetime.strftime("%d/%m/%Y") if inv.checkout_datetime else "")
            ws.cell(row=row_idx, column=5, value=inv.nights)
            ws.cell(row=row_idx, column=6, value=float(inv.room_charges))
            ws.cell(row=row_idx, column=7, value=float(inv.gst_amount or 0))
            ws.cell(row=row_idx, column=8, value=float(inv.discount or 0))
            ws.cell(row=row_idx, column=9, value=float(inv.total_amount))
            ws.cell(row=row_idx, column=10, value=_payment_label(_canon_payment_mode(inv.payment_mode)))

    elif report == "payments":
        ws.title = "Payment Collections"
        headers = ["Invoice No", "Date", "Customer", "Room", "Payment Method", "Amount"]
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill

        q = db.query(Invoice)
        if from_date:
            q = q.filter(Invoice.created_at >= datetime.fromisoformat(from_date))
        if to_date:
            q = q.filter(Invoice.created_at <= datetime.fromisoformat(to_date + "T23:59:59"))
        invoices = q.order_by(Invoice.created_at.desc()).all()
        totals = {mode: {"count": 0, "amount": 0.0} for mode in PAYMENT_ORDER}
        for row_idx, inv in enumerate(invoices, 2):
            mode = _canon_payment_mode(inv.payment_mode)
            amount = float(inv.total_amount or 0)
            totals.setdefault(mode, {"count": 0, "amount": 0.0})
            totals[mode]["count"] += 1
            totals[mode]["amount"] += amount
            ws.cell(row=row_idx, column=1, value=inv.invoice_number)
            ws.cell(row=row_idx, column=2, value=inv.created_at.strftime("%d/%m/%Y %H:%M") if inv.created_at else "")
            ws.cell(row=row_idx, column=3, value=f"{inv.customer.first_name} {inv.customer.last_name}" if inv.customer else "")
            ws.cell(row=row_idx, column=4, value=inv.room.room_number if inv.room else "")
            ws.cell(row=row_idx, column=5, value=_payment_label(mode))
            ws.cell(row=row_idx, column=6, value=amount)

        ws2 = wb.create_sheet("Payment Summary")
        headers2 = ["Payment Method", "Bills", "Amount", "Share %", "Avg Ticket"]
        for col, h in enumerate(headers2, 1):
            cell = ws2.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
        grand_total = sum(v["amount"] for v in totals.values())
        for row_idx, mode in enumerate(PAYMENT_ORDER, 2):
            v = totals.get(mode, {"count": 0, "amount": 0.0})
            if not v["count"] and not v["amount"]:
                continue
            ws2.cell(row=row_idx, column=1, value=_payment_label(mode))
            ws2.cell(row=row_idx, column=2, value=int(v["count"]))
            ws2.cell(row=row_idx, column=3, value=round(float(v["amount"]), 2))
            ws2.cell(row=row_idx, column=4, value=round((float(v["amount"]) / grand_total * 100) if grand_total else 0, 1))
            ws2.cell(row=row_idx, column=5, value=round((float(v["amount"]) / v["count"]) if v["count"] else 0, 2))

    elif report == "customers":
        ws.title = "Customers"
        headers = ["ID", "First Name", "Last Name", "Phone", "Email", "ID Type",
                   "Nationality", "Total Visits", "VIP", "Registered"]
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill

        customers = db.query(Customer).filter(Customer.is_active == True).all()
        for row_idx, c in enumerate(customers, 2):
            ws.cell(row=row_idx, column=1, value=c.customer_id)
            ws.cell(row=row_idx, column=2, value=c.first_name)
            ws.cell(row=row_idx, column=3, value=c.last_name)
            ws.cell(row=row_idx, column=4, value=c.phone)
            ws.cell(row=row_idx, column=5, value=c.email or "")
            ws.cell(row=row_idx, column=6, value=c.id_type)
            ws.cell(row=row_idx, column=7, value=c.nationality or "Indian")
            ws.cell(row=row_idx, column=8, value=c.total_visits or 0)
            ws.cell(row=row_idx, column=9, value="Yes" if c.is_vip else "No")
            ws.cell(row=row_idx, column=10, value=c.created_at.strftime("%d/%m/%Y") if c.created_at else "")

    # Auto-fit columns
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col) + 2
        ws.column_dimensions[col[0].column_letter].width = min(max_len, 30)

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)

    filename = f"{report}_report_{today_ist().isoformat()}.xlsx"
    return Response(
        content=stream.read(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


def generate_pdf_report(report: str, from_date: Optional[str], to_date: Optional[str], db: Session):
    """Helper to generate PDF reports using reportlab."""
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    import io

    buf = io.BytesIO()
    # Use landscape for reports with many columns
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), rightMargin=10*mm, leftMargin=10*mm,
                             topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    story = []

    # Hotel Header (fetch from settings)
    hotel_name = db.query(Setting).filter(Setting.setting_key == "hotel_name").first()
    hotel_name = hotel_name.setting_value if hotel_name else "Udumula's Grand"
    
    story.append(Paragraph(f"<b>{hotel_name}</b>", ParagraphStyle("title", fontSize=18, textColor=colors.HexColor("#1B2A4A"))))
    
    report_title = report.replace("_", " ").title() + " Report"
    date_range = f"({from_date or 'Start'} to {to_date or 'Today'})"
    story.append(Paragraph(f"{report_title} {date_range}", styles["Heading2"]))
    story.append(Spacer(1, 5*mm))

    data = []
    col_widths = []

    if report == "checkins":
        data.append(["ID", "Customer", "Phone", "Room", "Type", "Check-in", "Checkout", "Nights", "Amount", "Status"])
        col_widths = [15*mm, 45*mm, 30*mm, 15*mm, 25*mm, 35*mm, 35*mm, 15*mm, 25*mm, 25*mm]
        
        q = db.query(Checkin)
        if from_date:
            q = q.filter(Checkin.checkin_datetime >= datetime.fromisoformat(from_date))
        if to_date:
            q = q.filter(Checkin.checkin_datetime <= datetime.fromisoformat(to_date + "T23:59:59"))
        
        for ch in q.order_by(Checkin.checkin_datetime.desc()).all():
            data.append([
                str(ch.checkin_id),
                f"{ch.customer.first_name} {ch.customer.last_name}" if ch.customer else "",
                ch.customer.phone if ch.customer else "",
                ch.room.room_number if ch.room else "",
                ch.room.room_type if ch.room else "",
                ch.checkin_datetime.strftime("%d/%m/%y %H:%M") if ch.checkin_datetime else "",
                ch.actual_checkout.strftime("%d/%m/%y %H:%M") if ch.actual_checkout else "",
                str(ch.total_nights or ""),
                f"{float(ch.total_amount):.2f}" if ch.total_amount else "",
                ch.status
            ])

    elif report == "revenue":
        data.append(["Invoice No", "Customer", "Room", "Date", "Nights", "Charges", "GST", "Disc", "Total", "Mode"])
        col_widths = [35*mm, 45*mm, 20*mm, 30*mm, 15*mm, 25*mm, 25*mm, 25*mm, 25*mm, 25*mm]
        
        q = db.query(Invoice)
        if from_date:
            q = q.filter(Invoice.created_at >= datetime.fromisoformat(from_date))
        if to_date:
            q = q.filter(Invoice.created_at <= datetime.fromisoformat(to_date + "T23:59:59"))
            
        for inv in q.order_by(Invoice.created_at.desc()).all():
            data.append([
                inv.invoice_number,
                f"{inv.customer.first_name} {inv.customer.last_name}" if inv.customer else "",
                inv.room.room_number if inv.room else "",
                inv.checkout_datetime.strftime("%d/%m/%Y") if inv.checkout_datetime else "",
                str(inv.nights),
                f"{float(inv.room_charges):.2f}",
                f"{float(inv.gst_amount or 0):.2f}",
                f"{float(inv.discount or 0):.2f}",
                f"{float(inv.total_amount):.2f}",
                inv.payment_mode or ""
            ])

    elif report == "payments":
        data.append(["Invoice", "Date", "Customer", "Room", "Method", "Amount"])
        col_widths = [35*mm, 35*mm, 55*mm, 20*mm, 35*mm, 30*mm]
        q = db.query(Invoice)
        if from_date:
            q = q.filter(Invoice.created_at >= datetime.fromisoformat(from_date))
        if to_date:
            q = q.filter(Invoice.created_at <= datetime.fromisoformat(to_date + "T23:59:59"))
        for inv in q.order_by(Invoice.created_at.desc()).all():
            mode = _canon_payment_mode(inv.payment_mode)
            data.append([
                inv.invoice_number,
                inv.created_at.strftime("%d/%m/%Y") if inv.created_at else "",
                f"{inv.customer.first_name} {inv.customer.last_name}" if inv.customer else "",
                inv.room.room_number if inv.room else "",
                _payment_label(mode),
                f"{float(inv.total_amount or 0):.2f}",
            ])

    elif report == "customers":
        data.append(["ID", "Name", "Phone", "Email", "ID Type", "Nationality", "Visits", "VIP", "Registered"])
        col_widths = [15*mm, 45*mm, 30*mm, 45*mm, 30*mm, 30*mm, 15*mm, 15*mm, 30*mm]
        
        customers = db.query(Customer).filter(Customer.is_active == True).all()
        for c in customers:
            data.append([
                str(c.customer_id),
                f"{c.first_name} {c.last_name}",
                c.phone,
                c.email or "",
                c.id_type,
                c.nationality or "Indian",
                str(c.total_visits or 0),
                "Yes" if c.is_vip else "No",
                c.created_at.strftime("%d/%m/%Y") if c.created_at else ""
            ])

    if not data:
        story.append(Paragraph("No data found for the selected criteria.", styles["Normal"]))
    else:
        tbl = Table(data, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B2A4A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ]))
        story.append(tbl)

    doc.build(story)
    buf.seek(0)
    
    filename = f"{report}_report_{today_ist().isoformat()}.pdf"
    return Response(
        content=buf.read(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
