"""Application timezone helpers.

The lodge operates in India, so business dates/times must not depend on the
server host timezone (often UTC on EC2) or the operator browser timezone.
We store naive datetimes, but the naive value represents IST wall-clock time.
"""

from datetime import datetime, date
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    """Current India time as a naive datetime for DB compatibility."""
    return datetime.now(IST).replace(tzinfo=None)


def today_ist() -> date:
    """Current India date."""
    return now_ist().date()


def as_ist_naive(value: datetime) -> datetime:
    """Convert aware datetimes to IST-naive; leave naive values unchanged."""
    if value.tzinfo is None:
        return value
    return value.astimezone(IST).replace(tzinfo=None)
