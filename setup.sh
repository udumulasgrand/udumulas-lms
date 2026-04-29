#!/bin/bash
set -e

# ─────────────────────────────────────────────────────────
#  Udumula's Grand LMS — One-click Setup (Linux / macOS)
# ─────────────────────────────────────────────────────────

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; NC='\033[0m'; BOLD='\033[1m'

info()    { echo -e "${CYAN}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC}   $1"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $1"; }
error()   { echo -e "${RED}[ERR]${NC}  $1"; exit 1; }

echo ""
echo -e "${BOLD}╔══════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}║  Udumula's Grand Lodge Management System     ║${NC}"
echo -e "${BOLD}║  Setup Script v1.0                           ║${NC}"
echo -e "${BOLD}╚══════════════════════════════════════════════╝${NC}"
echo ""

# ── 1. Check prerequisites ────────────────────────────────
info "Checking prerequisites..."
command -v python3 &>/dev/null || error "Python 3.9+ required. Install from https://python.org"
command -v node &>/dev/null    || error "Node.js 18+ required. Install from https://nodejs.org"
command -v psql &>/dev/null    || error "PostgreSQL required. Install from https://postgresql.org"

PY_VER=$(python3 -c 'import sys; print(sys.version_info.major*10+sys.version_info.minor)')
[ "$PY_VER" -ge 39 ] || error "Python 3.9+ required (found $(python3 --version))"

NODE_VER=$(node -e 'console.log(process.versions.node.split(".")[0])')
[ "$NODE_VER" -ge 18 ] || error "Node.js 18+ required (found $(node --version))"

success "All prerequisites met"

# ── 2. Configure PostgreSQL ───────────────────────────────
echo ""
echo -e "${BOLD}PostgreSQL Setup${NC}"
echo "─────────────────────────────────────────────"
read -p "PostgreSQL user to create DB with [postgres]: " PG_ADMIN
PG_ADMIN=${PG_ADMIN:-postgres}
read -p "App DB name [udumulas_lms]: " DB_NAME
DB_NAME=${DB_NAME:-udumulas_lms}
read -p "App DB user [lms_user]: " DB_USER
DB_USER=${DB_USER:-lms_user}
read -s -p "App DB password [lms_password]: " DB_PASS; echo
DB_PASS=${DB_PASS:-lms_password}
read -p "PostgreSQL port [5432]: " PG_PORT
PG_PORT=${PG_PORT:-5432}

info "Creating database and user..."
psql -U "$PG_ADMIN" -p "$PG_PORT" << SQL 2>/dev/null || warn "DB may already exist (continuing)"
CREATE USER $DB_USER WITH PASSWORD '$DB_PASS';
CREATE DATABASE $DB_NAME OWNER $DB_USER;
GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;
SQL
success "Database ready: $DB_NAME"

# ── 3. Backend setup ──────────────────────────────────────
echo ""
info "Setting up Python backend..."
cd backend

python3 -m venv venv
source venv/bin/activate

pip install --upgrade pip -q
pip install -r requirements.txt -q
success "Python dependencies installed"

# Write .env
cat > .env << ENV
DATABASE_URL=postgresql://${DB_USER}:${DB_PASS}@localhost:${PG_PORT}/${DB_NAME}
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=480
UPLOAD_DIR=./uploads
ENVIRONMENT=development
ENV

mkdir -p uploads/id_proofs uploads/backups
success "Backend configured"

cd ..

# ── 4. Frontend setup ─────────────────────────────────────
echo ""
info "Installing frontend dependencies..."
cd frontend
npm install --legacy-peer-deps -q
success "Frontend dependencies installed"
cd ..

# ── 5. Launch ─────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}══════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  Setup Complete! Starting application...  ${NC}"
echo -e "${GREEN}${BOLD}══════════════════════════════════════════${NC}"
echo ""
echo -e "  ${CYAN}Frontend:${NC}  http://localhost:3000"
echo -e "  ${CYAN}Backend:${NC}   http://localhost:8000"
echo -e "  ${CYAN}API Docs:${NC}  http://localhost:8000/docs"
echo ""
echo -e "  ${YELLOW}Default credentials:${NC}"
echo -e "  Username: admin"
echo -e "  Password: Admin@1234"
echo ""
echo -e "  Press ${BOLD}Ctrl+C${NC} to stop both servers"
echo ""

# Start backend
cd backend
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
cd ..

# Wait for backend to start
sleep 3

# Start frontend
cd frontend
npm run dev -- --port 3000 &
FRONTEND_PID=$!
cd ..

# Handle Ctrl+C
cleanup() {
    echo ""
    info "Stopping servers..."
    kill $BACKEND_PID $FRONTEND_PID 2>/dev/null
    success "Servers stopped. Goodbye!"
    exit 0
}
trap cleanup SIGINT SIGTERM

# Open browser
sleep 4
if command -v xdg-open &>/dev/null; then
    xdg-open http://localhost:3000 2>/dev/null &
elif command -v open &>/dev/null; then
    open http://localhost:3000 &
fi

wait
