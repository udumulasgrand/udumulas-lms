@echo off
setlocal enabledelayedexpansion
title Udumula's Grand LMS - Setup

echo.
echo  ╔══════════════════════════════════════════════╗
echo  ║  Udumula's Grand Lodge Management System     ║
echo  ║  Setup Script v1.0 (Windows)                 ║
echo  ╚══════════════════════════════════════════════╝
echo.

:: ── 1. Check prerequisites ─────────────────────────────────
echo [INFO] Checking prerequisites...

where python >nul 2>&1 || (
    echo [ERR] Python 3.9+ not found. Download from https://python.org
    pause & exit /b 1
)
where node >nul 2>&1 || (
    echo [ERR] Node.js 18+ not found. Download from https://nodejs.org
    pause & exit /b 1
)
where psql >nul 2>&1 || (
    echo [ERR] PostgreSQL not found. Download from https://postgresql.org
    echo [ERR] Make sure psql.exe is in your PATH.
    pause & exit /b 1
)
echo [OK] Prerequisites met.

:: ── 2. Configure PostgreSQL ────────────────────────────────
echo.
echo PostgreSQL Setup
echo -------------------------------------------
set /p PG_ADMIN="Admin user [postgres]: "
if "!PG_ADMIN!"=="" set PG_ADMIN=postgres
set /p DB_NAME="App DB name [udumulas_lms]: "
if "!DB_NAME!"=="" set DB_NAME=udumulas_lms
set /p DB_USER="App DB user [lms_user]: "
if "!DB_USER!"=="" set DB_USER=lms_user
set /p DB_PASS="App DB password [lms_password]: "
if "!DB_PASS!"=="" set DB_PASS=lms_password
set /p PG_PORT="PostgreSQL port [5432]: "
if "!PG_PORT!"=="" set PG_PORT=5432

echo [INFO] Creating database...
psql -U !PG_ADMIN! -p !PG_PORT! -c "CREATE USER !DB_USER! WITH PASSWORD '!DB_PASS!';" 2>nul
psql -U !PG_ADMIN! -p !PG_PORT! -c "CREATE DATABASE !DB_NAME! OWNER !DB_USER!;" 2>nul
psql -U !PG_ADMIN! -p !PG_PORT! -c "GRANT ALL PRIVILEGES ON DATABASE !DB_NAME! TO !DB_USER!;" 2>nul
echo [OK] Database ready.

:: ── 3. Backend setup ──────────────────────────────────────
echo.
echo [INFO] Setting up Python backend...
cd backend

python -m venv venv
call venv\Scripts\activate.bat

python -m pip install --upgrade pip -q
python -m pip install -r requirements.txt -q

:: Generate secret key
for /f %%i in ('python -c "import secrets; print(secrets.token_hex(32))"') do set SECRET_KEY=%%i

:: Write .env
(
echo DATABASE_URL=postgresql://!DB_USER!:!DB_PASS!@localhost:!PG_PORT!/!DB_NAME!
echo SECRET_KEY=!SECRET_KEY!
echo ALGORITHM=HS256
echo ACCESS_TOKEN_EXPIRE_MINUTES=480
echo UPLOAD_DIR=./uploads
echo ENVIRONMENT=development
) > .env

mkdir uploads\id_proofs 2>nul
mkdir uploads\backups 2>nul
echo [OK] Backend configured.
cd ..

:: ── 4. Frontend setup ─────────────────────────────────────
echo.
echo [INFO] Installing frontend dependencies...
cd frontend
npm install --legacy-peer-deps
echo [OK] Frontend ready.
cd ..

:: ── 5. Create start scripts ───────────────────────────────
echo.
echo [INFO] Creating start scripts...

(
echo @echo off
echo title LMS Backend
echo cd /d "%~dp0backend"
echo call venv\Scripts\activate.bat
echo uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
) > start-backend.bat

(
echo @echo off
echo title LMS Frontend
echo cd /d "%~dp0frontend"
echo npm run dev -- --port 3000
) > start-frontend.bat

(
echo @echo off
echo title LMS - Starting...
echo start "LMS Backend" cmd /c start-backend.bat
echo timeout /t 4 /nobreak ^>nul
echo start "LMS Frontend" cmd /c start-frontend.bat
echo timeout /t 5 /nobreak ^>nul
echo start http://localhost:3000
echo echo.
echo echo  Both servers are running!
echo echo  Frontend: http://localhost:3000
echo echo  Backend:  http://localhost:8000
echo echo  API Docs: http://localhost:8000/docs
echo echo.
echo echo  Close the backend and frontend windows to stop.
echo pause
) > start.bat

echo.
echo  ══════════════════════════════════════════
echo  Setup Complete!
echo  ══════════════════════════════════════════
echo.
echo   Run start.bat to launch the application
echo.
echo   Frontend:  http://localhost:3000
echo   Backend:   http://localhost:8000
echo   API Docs:  http://localhost:8000/docs
echo.
echo   Default credentials:
echo   Username: admin
echo   Password: Admin@1234
echo.
pause
