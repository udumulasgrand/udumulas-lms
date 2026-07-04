-- ────────────────────────────────────────────────────────────────────
-- Safe migration script for Udumula's Grand LMS.
--
-- Uses IF NOT EXISTS / ADD COLUMN IF NOT EXISTS so it is idempotent
-- and can be run on every deployment without risk.
-- ────────────────────────────────────────────────────────────────────

-- Add missing columns to customers table
ALTER TABLE customers ADD COLUMN IF NOT EXISTS city VARCHAR(50);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS state VARCHAR(50);

-- ────────────────────────────────────────────────────────────────────
-- 2026-05 release: expected_checkout is now a TIMESTAMP / DATETIME so
-- 24-hour lodge stays can store the actual checkout time
-- (e.g. 08-May-2026 10:30 AM). Existing DATE values are preserved by
-- defaulting to noon of that day. SQLite users do not need to run
-- this — SQLite is dynamically typed, so the model change is enough.
-- ────────────────────────────────────────────────────────────────────

-- PostgreSQL:
ALTER TABLE checkins
    ALTER COLUMN expected_checkout TYPE TIMESTAMP
    USING (expected_checkout::timestamp + INTERVAL '12 hours');

-- MySQL (uncomment if applicable; can't be combined with the Postgres line above):
-- ALTER TABLE checkins MODIFY COLUMN expected_checkout DATETIME;
-- UPDATE checkins SET expected_checkout = TIMESTAMPADD(HOUR, 12, expected_checkout)
--   WHERE TIME(expected_checkout) = '00:00:00';


-- ────────────────────────────────────────────────────────────────────
-- 2026-05 release: advance bookings.
--   bookings.rooms_count          — N rooms reserved under one booking
--   bookings.advance_amount       — prepayment collected at reservation
--   bookings.advance_payment_mode — how the advance was paid
--   checkins.advance_paid         — advance carried into the actual stay
--   invoices.advance_adjusted     — advance credited against the final bill
-- SQLite deployments do NOT need this — the app auto-migrates on startup
-- (see backend/app/auto_migrate.py). This block is for PostgreSQL / MySQL.
-- ────────────────────────────────────────────────────────────────────

ALTER TABLE bookings ADD COLUMN IF NOT EXISTS rooms_count          INTEGER       DEFAULT 1 NOT NULL;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS advance_amount       NUMERIC(10,2) DEFAULT 0 NOT NULL;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS advance_payment_mode VARCHAR(20)   DEFAULT 'cash';
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS advance_paid         NUMERIC(10,2) DEFAULT 0;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS advance_adjusted     NUMERIC(10,2) DEFAULT 0;

-- ────────────────────────────────────────────────────────────────────
-- 2026-05 release: booking alerts.
--   alerts.booking_id — link alerts to bookings (for booking confirmation,
--                        cancellation, and pre-arrival reminder SMS/emails)
-- ────────────────────────────────────────────────────────────────────

ALTER TABLE alerts ADD COLUMN IF NOT EXISTS booking_id INTEGER REFERENCES bookings(booking_id);

-- ────────────────────────────────────────────────────────────────────
-- 2026-06 release: staff RBAC + two-factor login.
--   users.permissions      — JSON list of per-staff module permissions
--   users.otp_mode         — none | sms | pin
--   users.static_pin_hash  — bcrypt hash of the static PIN (pin mode)
--   users.otp_code         — transient SMS OTP
--   users.otp_expires_at   — SMS OTP expiry
-- ────────────────────────────────────────────────────────────────────

ALTER TABLE users ADD COLUMN IF NOT EXISTS permissions     TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS otp_mode        VARCHAR(10) DEFAULT 'none';
ALTER TABLE users ADD COLUMN IF NOT EXISTS static_pin_hash VARCHAR(255);
ALTER TABLE users ADD COLUMN IF NOT EXISTS otp_code        VARCHAR(10);
ALTER TABLE users ADD COLUMN IF NOT EXISTS otp_expires_at  TIMESTAMP;

-- ────────────────────────────────────────────────────────────────────
-- 2026-06 release: late checkout + invoice late fee.
--   checkins.late_checkout_fee    — accumulated late-checkout fee on the stay
--   checkins.late_checkout_notes  — timestamped late-checkout remarks
--   invoices.late_checkout_fee    — late fee shown as its own invoice line
-- ────────────────────────────────────────────────────────────────────

ALTER TABLE checkins ADD COLUMN IF NOT EXISTS late_checkout_fee   NUMERIC(10,2) DEFAULT 0;
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS late_checkout_notes TEXT;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS late_checkout_fee   NUMERIC(10,2) DEFAULT 0;

ALTER TABLE checkins ADD COLUMN IF NOT EXISTS customer_signature_path VARCHAR(255);
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS signature_captured_at TIMESTAMP;
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS signature_captured_by INTEGER REFERENCES users(user_id);
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS house_rules_accepted BOOLEAN DEFAULT FALSE;
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS verification_notes TEXT;
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS vehicle_number VARCHAR(20);
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS purpose_of_visit VARCHAR(100);
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS foreign_guest_flag BOOLEAN DEFAULT FALSE;
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS form_c_required BOOLEAN DEFAULT FALSE;
ALTER TABLE checkins ADD COLUMN IF NOT EXISTS form_c_status VARCHAR(20) DEFAULT 'not_required';

