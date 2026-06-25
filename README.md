# Udumula's Grand — Lodge Management System v3.0

A full-stack property/lodge management system for **Udumula's Grand** (21 rooms across 3 floors), with:
- **OTA / agency-partner integration** so that travel agencies (Goibibo, MakeMyTrip, Booking.com, etc.) can directly create bookings via API.
- **Operational AI Agent** that lets staff perform check-ins, checkouts, bookings, room management, and lookups by typing or speaking in plain English.

---

## What's new in v3.0 — Operational AI Agent

The biggest leap forward is the **AI Agent** built into every page. It's not a chatbot for FAQ — it's an assistant that performs the same actions a human user does, by calling tools on the database directly.

**What it can do (out of the box):**

- Natural-language check-ins: *"Check in Ravi Kumar to room 102 for 3 nights with ₹500 deposit"* → searches the customer, falls back to creating a new record if needed, locks the room, applies the right tariff from settings, triggers SMS alerts.
- Checkouts with auto-invoice: *"Check out room 102"* → finds the active stay, calculates nights × tariff + GST − discount, generates an `INV-YYYYMM-NNNN` invoice, frees the room.
- Booking creation & cancellation (with webhook dispatch back to the agency partner if applicable).
- Customer search by name or phone, with full stay history.
- Housekeeping: *"Mark room 105 maintenance"* / *"Mark room 102 clean"*.
- Live dashboard, overdue list, upcoming arrivals, revenue reports for any range.
- One-tap **quick actions** (`/dashboard`, `/overdue`, `/arrivals`, `/active`, `/available`, `/revenue`) that bypass the LLM round-trip entirely for instant results.
- VIP flagging, custom SMS/email alerts to specific guests.
- Admin-only: agency partner status changes.

**Three engine choices, picked automatically:**

| Engine | When | Notes |
|---|---|---|
| **Anthropic Claude** | If `ANTHROPIC_API_KEY` is set (env or Settings) | Recommended — best tool use |
| **OpenAI**  | If `OPENAI_API_KEY` is set and Anthropic isn't | `gpt-4o-mini` by default |
| **Heuristic** | If no key is configured | Pattern-matches common requests; ships so the feature works on every install |

**Speed & flexibility design points**

- Tools call the SQLAlchemy layer **directly** — not HTTP back to FastAPI. Sub-50 ms per tool call.
- Multiple tool calls in one turn run in **parallel** via `asyncio.gather()`.
- Streaming SSE responses (`/api/agent/chat`), so text appears as it generates.
- Configurable confirmation policy (`Settings → AI Agent → Confirmation Mode`): from `all` (paranoid) through `writes_only` (default) to `none` (fastest, runs everything immediately).
- Conversation history is persisted per user — pick up where you left off.
- Adding a new tool is a single decorator: `@tool(name=..., description=..., input_schema=..., write=True)`.

**Try it**

Click the gold sparkle button bottom-right of any page. Or go to **Settings → AI Agent** to wire up your key and watch the live status indicator flip from "Basic mode" to "Anthropic Claude · claude-sonnet-4-6 · 18 tools".

---

## What's new in v2.0

- **Agency Partner system**: Admin creates agencies in the UI, generates an API key + secret, and shares them with the partner. Partners then call `/api/partner/v1/*` to check availability, create bookings, and cancel.
- **Webhook delivery** with HMAC-SHA256 signatures so partners can verify event authenticity. Built-in retry queue (5 attempts, exponential dispatch by scheduler).
- **Bookings module** (separate from check-ins). A booking is the *intent* (future stay); a check-in is the actual occupancy. They link via `booking_id`.
- **Audit log** of every meaningful action (admin action, partner booking, status change) — admin-viewable.
- **Per-agency config**: commission %, rate markup %, allowed room types, daily booking limit, max advance days.
- **Auto-deploy from GitHub** to a single EC2 instance on every push to `main`.
- **Bug fixes**: SMS preference now persisted (was hardcoded), best-room-type computed from data (was hardcoded "Deluxe AC"), retry-alert endpoint now `POST` (was `GET` mismatched against frontend), unsafe `[-1]` indexing in customers replaced with sorted lookup.
- **Dynamic UI**: new Bookings & Partners pages with filters, modals, copy-to-clipboard credentials reveal, status badges.

---

## Quick start (local dev)

```bash
# 1. Postgres via docker
docker compose up -d db

# 2. Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 3. Frontend
cd frontend
npm install
npm run dev

# Open http://localhost:5173
# Login: admin / Admin@1234
```

Or just `docker compose up` (uses `docker-compose.yml`).

---

## Production deploy on EC2

This is the **one-command setup** the user requested.

### One-time on a fresh Ubuntu 22.04 EC2 instance

```bash
# As the ubuntu user
curl -fsSL https://raw.githubusercontent.com/<your-repo>/main/ec2-bootstrap.sh | bash
# … or copy ec2-bootstrap.sh from this repo and `bash ec2-bootstrap.sh`
```

This installs Docker, sets up `/opt/udumulas-lms`, generates a secure `.env.production`, writes the nginx vhost, and configures the firewall.

### Add 3 GitHub secrets

In your GitHub repo → Settings → Secrets and variables → Actions:

| Secret           | Value                                                            |
| ---------------- | ---------------------------------------------------------------- |
| `EC2_HOST`       | EC2 public DNS or IP                                             |
| `EC2_USER`       | `ubuntu`                                                         |
| `EC2_SSH_KEY`    | Private key whose pubkey is in `~/.ssh/authorized_keys` on EC2   |

### Push to main

GitHub Actions runs `.github/workflows/deploy.yml`, which:

1. **Builds both Docker images on the GitHub runner** (a fast 4-vCPU / 16 GB
   machine), with Docker layer caching across runs (`type=gha`).
2. Ships the finished images to EC2 over SSH (`docker save | gzip | scp`).
3. On EC2: `docker load` + `docker compose up -d` — **no compilation happens on
   the EC2 box**, so even a t3.micro deploys quickly.
4. Runs idempotent DB migrations, then `curl /api/health` to verify.

Every push to `main` redeploys.

> **Why this is fast:** the previous setup compiled the frontend (Vite) and
> installed all Python deps *on the EC2 instance*. On a 1 GB RAM box the Vite
> build alone took ~6 minutes (memory thrashing into swap). Building on the
> runner instead drops that to ~60-90s, and the GitHub Actions layer cache makes
> repeat deploys near-instant when dependencies haven't changed. The **first**
> run after this change is still a cold build (no cache yet); subsequent runs are
> fast.

### Optional: HTTPS

```bash
sudo certbot --nginx -d your-domain.example.com
```

---

## How the partner / agency integration works

### Admin side (you)

1. Log in as admin → click **Partners** in the sidebar
2. Click **New Partner** → fill in name, code, contact, webhook URL, commission %, markup %, etc.
3. After creation you see the credentials **once**:
   - `api_key` (lms_pk_…) — sent as `X-API-Key`
   - `api_secret` (lms_sk_…) — sent as `X-API-Secret`
   - `webhook_secret` — used by partner to verify HMAC signatures
4. Send these to the partner over a secure channel.
5. Lost the secret? Click **Regen Secret** (the old one stops working immediately).

### Partner side (the OTA)

```bash
BASE=https://your-domain.example.com/api/partner/v1
KEY=lms_pk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
SEC=lms_sk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Verify creds
curl "$BASE/me" -H "X-API-Key: $KEY" -H "X-API-Secret: $SEC"

# Check availability
curl "$BASE/availability?checkin_date=2026-05-15&checkout_date=2026-05-17" \
     -H "X-API-Key: $KEY" -H "X-API-Secret: $SEC"

# Create a booking
curl -X POST "$BASE/bookings" \
     -H "X-API-Key: $KEY" -H "X-API-Secret: $SEC" \
     -H "Content-Type: application/json" \
     -d '{
       "agency_booking_ref": "GOIBIBO-AB12CD34",
       "room_type": "deluxe_ac",
       "checkin_date": "2026-05-15",
       "checkout_date": "2026-05-17",
       "adults": 2, "children": 0,
       "guest": {"name":"Ravi Kumar","phone":"9876543210","email":"r@x.com"}
     }'
```

### Webhook deliveries

When a booking is confirmed/cancelled, we POST JSON to the partner's `webhook_url`:

```
POST {webhook_url}
Content-Type:      application/json
X-LMS-Event:       booking.confirmed
X-LMS-Delivery-Id: 1234
X-LMS-Signature:   sha256=<hex hmac of body using webhook_secret>

{
  "event": "booking.confirmed",
  "delivered_at": "2026-04-30T...",
  "data": { "booking_ref": "UDM-202604-0001", ... }
}
```

The partner verifies the signature like:

```python
import hmac, hashlib
expected = "sha256=" + hmac.new(webhook_secret.encode(), raw_body, hashlib.sha256).hexdigest()
# compare with X-LMS-Signature header (constant-time)
```

We retry failed webhooks up to 5 times via the scheduler (every 5 minutes).

---

## Endpoint reference

### Internal (staff/admin) — JWT-authenticated

| Path                           | Method   | Notes                              |
| ------------------------------ | -------- | ---------------------------------- |
| `/api/auth/login`              | POST     | Returns JWT                        |
| `/api/dashboard`               | GET      | Stats                              |
| `/api/rooms`                   | GET      | All rooms with status              |
| `/api/customers`               | GET/POST | Search, create                     |
| `/api/checkins`                | GET/POST | Active + history                   |
| `/api/checkins/{id}/checkout`  | POST     | Generates invoice                  |
| `/api/bookings`                | GET/POST | All reservations (any source)      |
| `/api/bookings/{id}/cancel`    | PUT      | Cancel; webhooks fire if agency    |
| `/api/bookings/upcoming-arrivals` | GET   | For dashboard tile                 |
| `/api/agencies`                | GET/POST | (admin) Manage partners            |
| `/api/agencies/{id}/regenerate-secret` | POST | (admin) Rotate secret      |
| `/api/agencies/{id}/api-calls` | GET      | (admin) Per-partner audit          |
| `/api/audit`                   | GET      | (admin) Global audit log           |
| `/api/reports/summary`         | GET      | Date-range stats                   |
| `/api/settings`                | GET/PUT  | Hotel + alerts + tariff config     |

### Partner (public) — API-key-authenticated

| Path                                    | Method   |
| --------------------------------------- | -------- |
| `/api/partner/v1/me`                    | GET      |
| `/api/partner/v1/availability`          | GET      |
| `/api/partner/v1/rates`                 | GET      |
| `/api/partner/v1/bookings`              | POST/GET |
| `/api/partner/v1/bookings/{ref}`        | GET      |
| `/api/partner/v1/bookings/{ref}/cancel` | POST     |

Auto-generated OpenAPI: `/docs`

---

## Project layout

```
udumulas-lms/
├── .github/workflows/deploy.yml      # Auto-deploy to EC2 on push
├── ec2-bootstrap.sh                  # One-time EC2 setup
├── docker-compose.yml                # Local dev
├── docker-compose.prod.yml           # EC2 production
├── .env.production.example           # Template — real one is generated
├── init.sql                          # Postgres init
├── backend/
│   └── app/
│       ├── main.py                   # FastAPI app, routers, scheduler
│       ├── models.py                 # SQLAlchemy: User, Customer, Room,
│       │                             #   Checkin, Invoice, Alert, Setting,
│       │                             #   Booking, Agency, AuditLog,
│       │                             #   WebhookDelivery, AgencyApiCall
│       ├── partner_auth.py           # X-API-Key / X-API-Secret dep
│       ├── routers/
│       │   ├── auth.py / customers.py / rooms.py / checkins.py /
│       │   │   alerts.py / reports.py / settings.py / import_excel.py
│       │   ├── bookings.py           # Internal bookings CRUD
│       │   ├── agencies.py           # Admin: manage partners
│       │   ├── partner_api.py        # Public OTA partner endpoints
│       │   └── audit.py              # Admin: view audit log
│       └── services/
│           ├── alert_service.py      # SMS / email
│           ├── webhook_service.py    # HMAC-signed webhook dispatch + retry
│           ├── audit_service.py      # log_audit() helper
│           └── scheduler.py          # APScheduler cron jobs
└── frontend/
    └── src/
        ├── pages/
        │   ├── Dashboard.jsx / Rooms.jsx / Customers.jsx /
        │   │   Checkins.jsx / Alerts.jsx / Reports.jsx /
        │   │   Import.jsx / Users.jsx / Settings.jsx / Login.jsx
        │   ├── Bookings.jsx          # NEW: all reservations (any source)
        │   └── Agencies.jsx          # NEW: admin partner manager
        ├── services/api.js           # Wired to all endpoints incl. agencies
        └── components/Layout/Layout.jsx
```

---

## Default credentials

```
admin / Admin@1234
```

⚠ Change immediately in production. Set `DEFAULT_ADMIN_PASSWORD` in `.env.production` before first start.

---

## Bugs fixed in v2.0

- `routers/alerts.py` — retry endpoint changed from `GET` to `POST` (matched frontend)
- `routers/checkins.py` — `sms_alert_preference` was returned as hardcoded `"yes"`; now persisted on the row and read back
- `routers/reports.py` — `best_room_type` was hardcoded as `"Deluxe AC"`; now computed from actual revenue per room type in the date window
- `routers/customers.py` — `c.checkins[-1]` (list-order is unreliable) replaced with `sorted(..., key=checkin_datetime, reverse=True)[0]`
- Removed: `frontend/dist/` checked into the repo, scratch scripts (`brute_db.py`, `check_db.py`, `reset_admin.py`, `unlock_account.py`, `test_password.py`, etc.), `.bat` launcher files, empty `.db` files, the literal `{routers,services,utils}/` directories created by accidental shell brace-expansion.

---

## AI Agent — configuration reference

### Environment variables (recommended for prod)

```bash
# Pick ONE of these (or set both — Anthropic is preferred when both are present)
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# Optional: force a specific provider regardless of which keys are set
AGENT_PROVIDER=auto      # auto | anthropic | openai | heuristic
```

### Settings (override env at runtime — admin-only UI)

Open **Settings → AI Agent** to set / change:

| Setting | Purpose |
|---|---|
| `agent_enabled` | Master toggle for the floating chat button |
| `agent_provider` | `auto` / `anthropic` / `openai` / `heuristic` |
| `agent_anthropic_key` | Overrides `ANTHROPIC_API_KEY` env var |
| `agent_anthropic_model` | Default `claude-sonnet-4-6` (or `claude-opus-4-7` for higher quality) |
| `agent_openai_key` | Overrides `OPENAI_API_KEY` env var |
| `agent_openai_model` | Default `gpt-4o-mini` |
| `agent_confirmation_mode` | `all` / `writes_only` (default) / `high_risk` / `none` |

### Example prompts

- `Show me today's status`
- `Who's checking in this week?`
- `Find customer 9876543210`
- `Check in Ravi Kumar to room 102 for 2 nights with ₹500 deposit`
- `Check out room 102`
- `Create a booking for Priya Sharma 9876543210, AC room, Dec 5 to Dec 8, ₹1500/night`
- `Mark room 105 maintenance`
- `Mark room 102 clean`
- `What rooms are available for 4 people with AC?`
- `Show revenue for last week`
- `Send an SMS to customer 12 saying their checkout is at 11 AM`

### Slash-command shortcuts

These run *without* an LLM round-trip — instant results.

```
/dashboard   — today's stats
/overdue     — overdue checkouts
/arrivals    — next 7 days' arrivals
/active      — currently staying
/available   — available rooms
/revenue     — last 30-day revenue
```

### Confirmation flow

By default (`writes_only`), the agent will run reads instantly but pause before
any destructive action (check-in, check-out, booking creation, cancellation).
You'll see a yellow card with a **Confirm & run** button.

If you want to live dangerously (or you're on a busy front desk and trust the
agent), switch to **`none`** for sub-second response times across the board.

### REST API (for integration)

```
POST /api/agent/chat                 — SSE stream chat
POST /api/agent/confirm              — confirm a pending tool call
GET  /api/agent/conversations        — list user's conversations
GET  /api/agent/conversations/{id}   — load a single conversation
DELETE /api/agent/conversations/{id} — delete
GET  /api/agent/status               — provider + model + tool count
GET  /api/agent/tools                — full tool catalog
POST /api/agent/quick/{action}       — direct tool invocation
```

### Adding a new tool

Drop a function into `backend/app/services/agent/tools.py`:

```python
@tool(
    name="suggest_upgrade",
    description="Suggest a room upgrade for a VIP guest based on availability and price.",
    input_schema={
        "type": "object",
        "required": ["customer_id"],
        "properties": {"customer_id": {"type": "integer"}},
    },
)
async def suggest_upgrade(ctx: ToolContext, customer_id: int):
    # talk to ctx.db, return a JSON-serializable dict
    ...
```

That's it. The tool is auto-registered, picked up by `/api/agent/tools`,
visible to the LLM with its description and JSON Schema, and (if you set
`write=True`) gated by the confirmation policy.
