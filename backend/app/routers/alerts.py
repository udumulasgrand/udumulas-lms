from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
from pydantic import BaseModel
from ..database import get_db
from ..models import Alert, AlertStatus, AlertType, AlertEvent
from ..auth import get_current_user, require_admin
from ..services.alert_service import send_sms, send_email, is_sms_enabled, is_email_enabled

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def alert_to_dict(a: Alert) -> dict:
    return {
        "id": a.alert_id,
        "alert_id": a.alert_id,
        "checkin_id": a.checkin_id,
        "customer_id": a.customer_id,
        "channel": a.alert_type,           # sms / email
        "alert_type": a.event_type,        # checkin / checkout / reminder / overdue / custom
        "recipient": a.recipient,
        "message": a.message_content,
        "status": a.status,
        "sent_at": a.sent_at.isoformat() if a.sent_at else None,
        "error_message": a.error_message,
        "retry_count": a.retry_count,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("")
def list_alerts(
    alert_type: Optional[str] = None,   # event type filter (checkin, checkout …)
    channel: Optional[str] = None,      # sms / email
    status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = db.query(Alert)
    if alert_type:
        query = query.filter(Alert.event_type == alert_type)
    if channel:
        query = query.filter(Alert.alert_type == channel)
    if status:
        query = query.filter(Alert.status == status)
    if search:
        query = query.filter(Alert.recipient.ilike(f"%{search}%") | Alert.message_content.ilike(f"%{search}%"))

    total = query.count()
    alerts_list = query.order_by(Alert.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {
        "total": total,
        "page": page,
        "alerts": [alert_to_dict(a) for a in alerts_list],
    }


class SendAlertRequest(BaseModel):
    channel: str        # "sms" or "email"
    recipient: str
    message: str
    subject: Optional[str] = "Notification from Udumula's Grand"
    alert_type: str = "custom"
    checkin_id: Optional[int] = None
    customer_id: Optional[int] = None


@router.post("/send")
def send_alert(body: SendAlertRequest, db: Session = Depends(get_db),
               current_user=Depends(get_current_user)):
    if body.channel == "sms":
        if not is_sms_enabled(db):
            raise HTTPException(status_code=400, detail="SMS is not enabled in Settings")
        alert = send_sms(db, body.recipient, body.message, body.checkin_id, body.customer_id, body.alert_type)
    elif body.channel == "email":
        if not is_email_enabled(db):
            raise HTTPException(status_code=400, detail="Email is not enabled in Settings")
        alert = send_email(db, body.recipient, body.subject or "Message", body.message,
                           body.checkin_id, body.customer_id, body.alert_type)
    else:
        raise HTTPException(status_code=400, detail="Channel must be 'sms' or 'email'")

    return alert_to_dict(alert)


@router.post("/{alert_id}/retry")
def retry_alert(alert_id: int, db: Session = Depends(get_db),
                current_user=Depends(get_current_user)):
    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.status == AlertStatus.sent:
        return {"message": "Already sent", "status": "sent"}

    alert.retry_count = (alert.retry_count or 0) + 1
    if alert.alert_type == "sms":
        result = send_sms(db, alert.recipient, alert.message_content,
                          alert.checkin_id, alert.customer_id, alert.event_type)
    else:
        result = send_email(db, alert.recipient, "Resent", alert.message_content,
                            alert.checkin_id, alert.customer_id, alert.event_type)
    return {"status": result.status, "message": f"Retry {result.status}"}


@router.post("/retry-failed")
def retry_all_failed(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    failed = db.query(Alert).filter(
        Alert.status.in_([AlertStatus.failed, AlertStatus.pending])
    ).all()
    queued = 0
    for alert in failed:
        alert.retry_count = (alert.retry_count or 0) + 1
        if alert.alert_type == "sms":
            send_sms(db, alert.recipient, alert.message_content, alert.checkin_id, alert.customer_id, alert.event_type)
        else:
            send_email(db, alert.recipient, "Resent", alert.message_content, alert.checkin_id, alert.customer_id, alert.event_type)
        queued += 1
    return {"queued": queued}


@router.get("/stats")
def get_alert_stats(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    rows = db.query(Alert.status, func.count(Alert.alert_id)).group_by(Alert.status).all()
    result = {"total": 0, "sent": 0, "failed": 0, "skipped": 0, "pending": 0}
    for status, count in rows:
        key = str(status.value if hasattr(status, "value") else status)
        result[key] = count
        result["total"] += count
    return result
