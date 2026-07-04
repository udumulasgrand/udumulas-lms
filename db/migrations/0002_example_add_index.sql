-- ────────────────────────────────────────────────────────────────────
-- Migration 0002: example — add helpful indexes.
--
-- HOW TO ADD A NEW MIGRATION:
--   1. Copy this file to db/migrations/NNNN_short_description.sql
--      (NNNN = next number, zero-padded, e.g. 0003_add_loyalty_table.sql)
--   2. Write forward-only, idempotent DDL (IF NOT EXISTS / ADD COLUMN
--      IF NOT EXISTS) so re-runs are safe.
--   3. Commit. The pipeline's "database" stage applies it exactly once.
--
-- Each file runs in a single transaction and is recorded in
-- schema_migrations, so it will never be applied twice.
-- ────────────────────────────────────────────────────────────────────

-- Speed up the common "overdue checkins" and customer lookups.
CREATE INDEX IF NOT EXISTS idx_checkins_expected_checkout ON checkins (expected_checkout);
CREATE INDEX IF NOT EXISTS idx_customers_phone            ON customers (phone);
