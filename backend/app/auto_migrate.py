"""
Lightweight additive auto-migration.

`Base.metadata.create_all()` creates *new* tables but never alters existing
ones. When a release adds a column to a model that already has rows in the
database, the column is silently missing and every query touching it fails.

This module bridges that gap for the common, safe case: adding a nullable /
defaulted column to an existing table. It inspects the live schema and issues
`ALTER TABLE ... ADD COLUMN` for anything declared on the model but absent in
the database. It never drops or renames — only adds — so it is safe to run on
every startup.

For destructive changes, use a real migration tool (Alembic). This is only
for the additive column case.
"""
import logging
from sqlalchemy import inspect, text

logger = logging.getLogger(__name__)

# Columns this release adds. Keyed by table name. Each entry is
# (column_name, SQL type clause). Types are written in a dialect-portable
# way; SQLite and PostgreSQL both accept these.
_ADDITIVE_COLUMNS = {
    "users": [
        ("permissions",     "TEXT"),
        ("otp_mode",        "VARCHAR(10) DEFAULT 'none'"),
        ("static_pin_hash", "VARCHAR(255)"),
        ("otp_code",        "VARCHAR(10)"),
        ("otp_expires_at",  "TIMESTAMP"),
    ],
    "bookings": [
        ("rooms_count",          "INTEGER DEFAULT 1"),
        ("advance_amount",       "NUMERIC(10,2) DEFAULT 0"),
        ("advance_payment_mode", "VARCHAR(20) DEFAULT 'cash'"),
    ],
    "checkins": [
        ("advance_paid",              "NUMERIC(10,2) DEFAULT 0"),
        ("late_checkout_fee",         "NUMERIC(10,2) DEFAULT 0"),
        ("late_checkout_notes",       "TEXT"),
        ("customer_signature_path",   "VARCHAR(255)"),
        ("signature_captured_at",     "TIMESTAMP"),
        ("signature_captured_by",     "INTEGER REFERENCES users(user_id)"),
        ("house_rules_accepted",      "BOOLEAN DEFAULT FALSE"),
        ("verification_notes",        "TEXT"),
        ("vehicle_number",            "VARCHAR(20)"),
        ("purpose_of_visit",          "VARCHAR(100)"),
        ("foreign_guest_flag",        "BOOLEAN DEFAULT FALSE"),
        ("form_c_required",           "BOOLEAN DEFAULT FALSE"),
        ("form_c_status",             "VARCHAR(20) DEFAULT 'not_required'"),
    ],
    "invoices": [
        ("advance_adjusted",     "NUMERIC(10,2) DEFAULT 0"),
        ("late_checkout_fee",    "NUMERIC(10,2) DEFAULT 0"),
    ],
    "alerts": [
        ("booking_id",           "INTEGER REFERENCES bookings(booking_id)"),
    ],
}


def run_additive_migrations(engine):
    """Add any missing columns declared in _ADDITIVE_COLUMNS. Idempotent."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    for table, columns in _ADDITIVE_COLUMNS.items():
        if table not in existing_tables:
            # Table doesn't exist yet — create_all() will build it fresh with
            # all columns, so nothing to migrate.
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table)}
        for col_name, col_type in columns:
            if col_name in existing_cols:
                continue
            ddl = f'ALTER TABLE {table} ADD COLUMN {col_name} {col_type}'
            try:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                logger.info("Auto-migration: added %s.%s", table, col_name)
            except Exception as e:  # pragma: no cover - defensive
                # If two workers race, the second ADD COLUMN will fail
                # harmlessly ("duplicate column"). Log and continue.
                logger.warning("Auto-migration skipped %s.%s: %s",
                                table, col_name, e)
