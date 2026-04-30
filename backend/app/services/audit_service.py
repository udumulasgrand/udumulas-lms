"""Tiny helper to write audit-log rows from anywhere in the app."""
import json, logging
from typing import Optional, Any
from sqlalchemy.orm import Session
from ..models import AuditLog

logger = logging.getLogger(__name__)


def log_audit(db: Session,
              action: str,
              actor_user_id: Optional[int] = None,
              actor_username: Optional[str] = None,
              actor_type: str = "user",
              entity_type: Optional[str] = None,
              entity_id: Optional[int] = None,
              details: Optional[Any] = None,
              ip_address: Optional[str] = None,
              commit: bool = True):
    try:
        row = AuditLog(
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_type=actor_type,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=json.dumps(details) if details is not None and not isinstance(details, str) else details,
            ip_address=ip_address,
        )
        db.add(row)
        if commit:
            db.commit()
    except Exception as e:
        logger.warning(f"Audit log write failed for action={action}: {e}")
