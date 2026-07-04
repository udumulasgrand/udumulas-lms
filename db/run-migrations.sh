#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  run-migrations.sh — apply versioned SQL migrations to the database,
#  exactly once each, in order. Idempotent and safe to re-run.
#
#  This is the SINGLE, clear way database schema changes happen. Each
#  file in db/migrations/ (NNNN_name.sql) is applied once and recorded in
#  a schema_migrations table. Re-running skips already-applied files.
#
#  Usage:
#    DATABASE_URL=postgresql://user:pass@host:5432/db bash db/run-migrations.sh
#
#  Or point it at SSM (the pipeline does this):
#    SSM_PREFIX=/udumulas-lms/staging AWS_REGION=us-east-1 bash db/run-migrations.sh
# ════════════════════════════════════════════════════════════════════
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MIGRATIONS_DIR="${MIGRATIONS_DIR:-$SCRIPT_DIR/migrations}"

# ── Resolve DATABASE_URL (direct, or from SSM) ──────────────────────
DB_URL="${DATABASE_URL:-}"
if [ -z "$DB_URL" ] && [ -n "${SSM_PREFIX:-}" ]; then
  echo "Fetching DATABASE_URL from SSM ${SSM_PREFIX}/DATABASE_URL ..."
  DB_URL=$(aws ssm get-parameter --name "${SSM_PREFIX}/DATABASE_URL" \
    --with-decryption --query Parameter.Value --output text \
    --region "${AWS_REGION:-us-east-1}")
fi
[ -n "$DB_URL" ] || { echo "✗ No DATABASE_URL (set it directly or via SSM_PREFIX)."; exit 1; }

# psql wrapper — use a container if psql isn't on the host.
run_psql() {
  if command -v psql >/dev/null 2>&1; then
    psql "$DB_URL" "$@"
  else
    docker run --rm -i -v "${MIGRATIONS_DIR}:/migrations:ro" postgres:16-alpine \
      psql "$DB_URL" "$@"
  fi
}

echo "▶ Ensuring schema_migrations tracking table exists ..."
run_psql -v ON_ERROR_STOP=1 -q -c "
CREATE TABLE IF NOT EXISTS schema_migrations (
  version     TEXT PRIMARY KEY,
  applied_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  checksum    TEXT
);"

# ── Apply each pending migration in filename order ──────────────────
applied=0
skipped=0
shopt -s nullglob
for file in $(ls "$MIGRATIONS_DIR"/*.sql 2>/dev/null | sort); do
  version="$(basename "$file" .sql)"
  already=$(run_psql -tAc "SELECT 1 FROM schema_migrations WHERE version='${version}'" | tr -d '[:space:]')
  if [ "$already" = "1" ]; then
    skipped=$((skipped+1))
    continue
  fi
  echo "  → applying ${version} ..."
  checksum=$(sha256sum "$file" | cut -d' ' -f1)
  # Run the migration and record it in ONE transaction, so a failure
  # leaves nothing half-applied.
  if command -v psql >/dev/null 2>&1; then
    psql "$DB_URL" -v ON_ERROR_STOP=1 --single-transaction \
      -f "$file" \
      -c "INSERT INTO schema_migrations(version, checksum) VALUES ('${version}', '${checksum}');"
  else
    cat "$file" - <<SQL | docker run --rm -i postgres:16-alpine psql "$DB_URL" -v ON_ERROR_STOP=1 --single-transaction -f -
INSERT INTO schema_migrations(version, checksum) VALUES ('${version}', '${checksum}');
SQL
  fi
  applied=$((applied+1))
done

echo "✓ Migrations complete: ${applied} applied, ${skipped} already up to date."

# ── Report current schema state ─────────────────────────────────────
echo ""
echo "Current applied migrations:"
run_psql -c "SELECT version, applied_at FROM schema_migrations ORDER BY version;"
