# Staff RBAC, Two-Factor Login & MSG91 — Implementation Notes

This release adds per-staff module permissions (RBAC), two-factor staff login
(SMS OTP or static PIN), admin password reset, and MSG91 as a second SMS
provider alongside Twilio.

## What was added

### 1. Per-staff RBAC (module-level permissions)
- New `users.permissions` column (JSON list of permission strings).
- Admins implicitly hold **every** permission. Staff use either a custom set
  or a sensible front-desk default.
- Permission catalogue (backend `app/auth.py` `ALL_PERMISSIONS`, frontend
  `src/utils/permissions.js`):
  `checkins.read/write/checkout`, `bookings.read/write`,
  `customers.read/write`, `rooms.read/write`,
  `housekeeping.read/write`, `maintenance.read/write`,
  `billing.read/write`, `reports.view`, `shifts.read/write`, `alerts.read`.
- Enforced server-side via the `require_permission("...")` dependency on the
  write endpoints of check-ins, bookings, customers and rooms.
- Enforced client-side too: the sidebar hides modules the staff can't access,
  and direct-URL navigation to a gated page redirects to the dashboard.
  (Server enforcement is the real security boundary; the UI is convenience.)

### 2. Two-factor staff login
Set per staff via the 🔑 icon on the Staff page. Three modes:
- **Password only** (`none`) — default, unchanged behaviour.
- **SMS OTP** (`sms`) — on login, a 6-digit code (valid 5 min) is texted to the
  **admin phone** (Settings → Test Recipient / `admin_phone`); the staff member
  asks the admin for it. Falls back to the staff's own phone if no admin phone
  is set. Login is a two-step call: `POST /api/auth/login` returns
  `{requires_2fa: true, otp_mode: "sms"}`, then `POST /api/auth/verify-otp`.
- **Static PIN** (`pin`) — admin sets a 4–8 digit PIN; staff enters it as the
  second factor every login. No SMS needed. PIN is bcrypt-hashed.

### 3. Admin staff management
- **Create staff** with role, custom permissions, and a 2FA mode in one form.
- **Edit permissions** (per-module checkboxes, "select all" / "reset to
  default" / "clear all").
- **Reset password** (`PUT /api/auth/users/{id}/reset-password`) — also clears
  any lockout.
- **Set / change 2FA mode & PIN** (`PUT /api/auth/users/{id}/otp-mode`).

### 4. MSG91 SMS provider
- Settings → Alerts now has an **SMS Provider** selector (Twilio | MSG91).
- MSG91 uses the v5 Flow API with a DLT-registered template:
  `msg91_auth_key`, `msg91_sender_id`, `msg91_flow_id`. The flow template
  should expose a single `##body##` variable; the LMS passes the full message
  text as `body`.

## New / changed API endpoints
- `POST /api/auth/login` — now may return `requires_2fa` instead of a token.
- `POST /api/auth/verify-otp` — completes a 2FA login.
- `GET  /api/auth/me` — now also returns `otp_mode` and `permissions`.
- `GET  /api/auth/permissions-catalog`
- `POST /api/auth/users` — accepts `permissions`, `otp_mode`, `static_pin`.
- `PUT  /api/auth/users/{id}/permissions`
- `PUT  /api/auth/users/{id}/otp-mode`
- `PUT  /api/auth/users/{id}/reset-password`

## Migration
All new `users` columns are added automatically on startup by the existing
additive auto-migration (`app/auto_migrate.py`) — no manual SQL required.
Existing users default to `otp_mode = "none"` and inherit role defaults until
an admin assigns a custom permission set.

## Notes
- `httpx` is pinned to `0.27.2` (required by the FastAPI 0.109 / Starlette
  0.36 test client and stack).
- `requests` (already a dependency) is used for the MSG91 HTTP call.

## Review-pass hardening
A follow-up review closed several privilege gaps so the RBAC model can't be
bypassed:
- **ID-proof upload** (`POST /api/customers/{id}/id-proof`) now requires
  `customers.write` (was any logged-in user).
- **Excel import** (`POST /api/import/preview` and `/process`) now requires
  `customers.write` — bulk customer creation was previously open to any user.
- **AI Agent** (`POST /api/agent/chat` and `/confirm`) is now **admin-only**.
  Because the agent can create and modify records through its tools, leaving it
  open would have let a read-only staff member escalate by asking the agent to
  perform writes. The floating Agent badge is now hidden for non-admins too.
- Verified the two-factor lockout path: 5 wrong PIN/OTP attempts lock the
  account, a correct code is still rejected while locked, and an admin password
  reset clears the lock.
- Confirmed the Dashboard remains accessible to every authenticated user (its
  `/api/reports/dashboard` and `/api/bookings/upcoming-arrivals` endpoints are
  intentionally not permission-gated); its KPI/quick-action cards link to
  module pages that are themselves gated, so a staff member without access is
  safely redirected rather than shown a broken page.
