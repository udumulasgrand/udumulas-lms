-- ────────────────────────────────────────────────────────────────────
-- Safe migration script for Udumula's Grand LMS.
--
-- Uses IF NOT EXISTS / ADD COLUMN IF NOT EXISTS so it is idempotent
-- and can be run on every deployment without risk.
-- ────────────────────────────────────────────────────────────────────

-- Add missing columns to customers table
ALTER TABLE customers ADD COLUMN IF NOT EXISTS city VARCHAR(50);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS state VARCHAR(50);
