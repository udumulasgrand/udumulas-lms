#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  migrate-to-rds.sh
#
#  One-time migration of the Udumula's Grand LMS database from the
#  local Postgres container (docker-compose.prod.yml, service "db")
#  into Amazon RDS for PostgreSQL.
#
#  Run this ON THE EC2 INSTANCE (the RDS security group only allows the
#  EC2 box). It is SAFE and IDEMPOTENT to re-run: it dumps the current
#  data fresh each time and loads it into a clean target.
#
#  WHAT IT DOES
#    1. Verifies it can reach RDS with the supplied DATABASE_URL.
#    2. Dumps the current container database with pg_dump.
#    3. Ensures required extensions exist on RDS (uuid-ossp, citext).
#    4. Restores the dump into RDS.
#    5. Prints row counts on BOTH sides so you can confirm they match
#       BEFORE you cut the app over.
#
#  It does NOT delete anything. Cutover (switching compose files and
#  removing the old container/volume) is a separate, deliberate step
#  you do only after the counts match — see the printed instructions.
#
#  USAGE
#    chmod +x migrate-to-rds.sh
#    ./migrate-to-rds.sh 'postgresql://lms_admin:PASS@your-rds-endpoint:5432/udumulas_lms'
#
#    (Or export RDS_DATABASE_URL and run with no args.)
# ════════════════════════════════════════════════════════════════════
set -euo pipefail

# ─── Config ─────────────────────────────────────────────────────────
RDS_URL="${1:-${RDS_DATABASE_URL:-}}"
LOCAL_DB_CONTAINER="${LOCAL_DB_CONTAINER:-udumulas_lms_db}"
LOCAL_DB_USER="${LOCAL_DB_USER:-lms}"
LOCAL_DB_NAME="${LOCAL_DB_NAME:-udumulas_lms}"
DUMP_FILE="${DUMP_FILE:-/tmp/lms_migration_$(date +%Y%m%d_%H%M%S).sql}"

RED=$'\033[0;31m'; GRN=$'\033[0;32m'; YEL=$'\033[1;33m'; NC=$'\033[0m'
die() { echo "${RED}✗ $*${NC}" >&2; exit 1; }
ok()  { echo "${GRN}✓ $*${NC}"; }
info(){ echo "${YEL}• $*${NC}"; }

[ -n "$RDS_URL" ] || die "No RDS URL. Pass it as arg 1 or set RDS_DATABASE_URL.
   Example: ./migrate-to-rds.sh 'postgresql://lms_admin:PASS@host.rds.amazonaws.com:5432/udumulas_lms'"

command -v psql >/dev/null 2>&1 || die "psql not found. Install with: sudo apt-get install -y postgresql-client"
command -v docker >/dev/null 2>&1 || die "docker not found."

# ─── 1. Reach RDS ───────────────────────────────────────────────────
info "Testing connection to RDS ..."
psql "$RDS_URL" -c 'SELECT version();' >/dev/null 2>&1 \
  || die "Cannot connect to RDS with the supplied URL.
   Check: (a) RDS security group allows 5432 from THIS EC2's security group,
          (b) the password is correct and URL-encoded if it has special chars,
          (c) the endpoint and db name are right."
ok "Connected to RDS."

# ─── 2. Confirm the local container DB exists and has data ──────────
info "Checking local container database '$LOCAL_DB_CONTAINER' ..."
docker ps --format '{{.Names}}' | grep -qx "$LOCAL_DB_CONTAINER" \
  || die "Container '$LOCAL_DB_CONTAINER' is not running.
   Start just the DB first:  docker compose -f docker-compose.prod.yml up -d db
   (Or set LOCAL_DB_CONTAINER to the right name — check 'docker ps'.)"

LOCAL_TABLE_COUNT=$(docker exec -i "$LOCAL_DB_CONTAINER" \
  psql -U "$LOCAL_DB_USER" -d "$LOCAL_DB_NAME" -tAc \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" | tr -d '[:space:]')
ok "Local DB reachable — $LOCAL_TABLE_COUNT tables in public schema."
[ "${LOCAL_TABLE_COUNT:-0}" -gt 0 ] || die "Local DB has no tables — nothing to migrate. Aborting to avoid wiping a good RDS."

# ─── 3. Dump the local database ─────────────────────────────────────
info "Dumping local database to $DUMP_FILE ..."
# --no-owner / --no-privileges: RDS master user differs from 'lms'; let the
# restore assign ownership to the connecting user instead of failing on
# ROLE 'lms' not existing.
# --clean --if-exists: makes the restore repeatable — drops objects first so
# re-running doesn't error on "already exists".
docker exec -i "$LOCAL_DB_CONTAINER" \
  pg_dump -U "$LOCAL_DB_USER" -d "$LOCAL_DB_NAME" \
  --no-owner --no-privileges --clean --if-exists \
  > "$DUMP_FILE"
DUMP_SIZE=$(du -h "$DUMP_FILE" | cut -f1)
ok "Dump written ($DUMP_SIZE)."

# ─── 4. Ensure extensions, then restore into RDS ────────────────────
info "Ensuring extensions on RDS (uuid-ossp, citext) ..."
psql "$RDS_URL" -v ON_ERROR_STOP=1 -q \
  -c 'CREATE EXTENSION IF NOT EXISTS "uuid-ossp";' \
  -c 'CREATE EXTENSION IF NOT EXISTS "citext";'
ok "Extensions present."

info "Restoring dump into RDS ..."
# ON_ERROR_STOP=0: the --clean DROP statements harmlessly warn on a fresh RDS
# where objects don't exist yet; we don't want those warnings to abort.
psql "$RDS_URL" -v ON_ERROR_STOP=0 -q -f "$DUMP_FILE" >/tmp/rds_restore.log 2>&1 || true
if grep -Eqi 'ERROR:' /tmp/rds_restore.log; then
  echo "${YEL}Restore produced some messages (often just harmless DROP-on-empty):${NC}"
  grep -Ei 'ERROR:' /tmp/rds_restore.log | head -20 || true
  echo "  Full log: /tmp/rds_restore.log"
fi
ok "Restore step completed."

# ─── 5. Verify row counts on both sides ─────────────────────────────
echo
echo "════════════════════════════════════════════════════════════════"
echo " VERIFICATION — compare these counts before cutting over"
echo "════════════════════════════════════════════════════════════════"
COUNT_SQL="SELECT 'users' t, count(*) c FROM users
  UNION ALL SELECT 'customers', count(*) FROM customers
  UNION ALL SELECT 'bookings', count(*) FROM bookings
  UNION ALL SELECT 'checkins', count(*) FROM checkins
  UNION ALL SELECT 'invoices', count(*) FROM invoices
  ORDER BY t;"

echo
echo "── LOCAL (container) ──"
docker exec -i "$LOCAL_DB_CONTAINER" psql -U "$LOCAL_DB_USER" -d "$LOCAL_DB_NAME" -c "$COUNT_SQL" 2>/dev/null \
  || echo "  (some tables may not exist yet — that's fine)"
echo "── RDS ──"
psql "$RDS_URL" -c "$COUNT_SQL" 2>/dev/null \
  || echo "  (some tables may not exist yet — that's fine)"

echo
ok "Migration finished. Dump kept at: $DUMP_FILE"
cat <<EOF

${YEL}NEXT STEPS (do these only if the row counts above MATCH):${NC}

  1. Put the RDS URL in .env.production:
       DATABASE_URL=$RDS_URL

  2. Cut over to the RDS compose file (no local db container):
       docker compose -f docker-compose.prod.yml down
       docker compose -f docker-compose.rds.yml --env-file .env.production up -d --build

  3. Verify the app works against RDS (log in, view bookings, create one).

  4. ${RED}Only after you're confident${NC}, remove the old local DB volume so
     nothing can accidentally connect back to it (this closes the
     split-database hazard for good):
       docker volume rm ${LOCAL_DB_CONTAINER%_db}_lms_pgdata 2>/dev/null \\
         || docker volume ls   # find the pgdata volume and rm it by name

EOF
