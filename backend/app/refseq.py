"""Concurrency-safe generation of human-readable document references.

Invoice numbers and booking refs were previously derived from row counts
(`db.query(Invoice).count() + 1`). Both columns carry UNIQUE constraints, so
when two reception desks checked out (or booked) at the same moment, both
requests computed the same next number and one of them failed at COMMIT with
an IntegrityError — surfacing to the operator as a generic "Server error"
and a checkout/booking that silently didn't happen.

On PostgreSQL we serialize reference generation with a transaction-scoped
advisory lock (released automatically at commit/rollback, so it can never be
leaked). The second transaction blocks for the few milliseconds the first
needs to commit, then sees the committed row and picks the next number.
On SQLite (single-writer) the lock is a no-op and the bump-while-exists loop
below is sufficient.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session


def acquire_ref_lock(db: Session, name: str) -> None:
    """Serialize reference generation across concurrent transactions (PG only).

    Uses pg_advisory_xact_lock so the lock is bound to the current transaction
    and is released automatically on commit or rollback.
    """
    try:
        dialect = db.get_bind().dialect.name
    except Exception:
        dialect = ""
    if dialect == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:name))"), {"name": name})


def next_unique_ref(db: Session, model, column, prefix: str, width: int = 4) -> str:
    """Return the next free reference of the form ``{prefix}{NNNN}``.

    Counts existing rows sharing the prefix, then bumps past any collisions
    (e.g. legacy rows numbered under an older scheme). Call
    :func:`acquire_ref_lock` first inside the same transaction to make this
    race-free under concurrency on PostgreSQL.
    """
    seq = db.query(model).filter(column.like(prefix + "%")).count() + 1
    while db.query(column).filter(column == f"{prefix}{seq:0{width}d}").first():
        seq += 1
    return f"{prefix}{seq:0{width}d}"
