# Owner Enhancement Patch – Udumula's Grand Lodge

This patch adds owner-focused improvements for a lodge application used in India, especially for daily front-desk, pilgrim/family stay, payment collection, and staff security operations.

## 1. Categorised Menu System

The old flat sidebar has been replaced with grouped navigation:

- **Front Desk** – Owner Dashboard, Check-ins, Room Board
- **Guests & Reservations** – Guest Records, Bookings, Partners/OTA
- **Operations** – Alerts, Import Guests
- **Business** – Reports
- **Admin & Security** – Staff & Access, Settings

Each group is collapsible and the active section opens automatically, making the app easier for owners and staff to use during rush hours.

## 2. Premium UI and Animation Upgrade

Added professional, lightweight animations suitable for a lodge business:

- Smooth page transitions
- Premium hover effects on cards and action buttons
- Gold accent treatment suitable for a temple-area lodge brand
- Collapsible sidebar animations
- Reduced-motion support for accessibility

The style is intentionally premium but not distracting, so staff can still operate quickly.

## 3. Owner Pulse Dashboard

The dashboard now highlights what a lodge owner needs first:

- Ready rooms
- Overdue checkouts
- Blocked rooms
- Revenue per occupied room
- Pilgrim rush readiness
- Quick owner actions for check-in, bookings, and payment setup

This makes the dashboard more useful as a live command center instead of only a data screen.

## 4. Stronger Staff Login Security

Added outside-lodge staff login protection.

New Settings:

- `staff_remote_access_mode`
  - `otp` – staff outside trusted lodge network must complete PIN/SMS/admin OTP
  - `block` – staff outside trusted lodge network cannot login
  - `allow` – no extra network restriction
- `lodge_network_cidrs` – lodge Wi-Fi/static IP/CIDR allowlist
- `lockout_duration_minutes`
- Existing `max_login_attempts` is respected dynamically

Admin users can view:

- Current access IP
- Whether the current IP is inside the configured lodge network
- Recent login attempts
- Trusted network count

Default staff creation now encourages PIN-based 2FA instead of no second factor.

## 5. Digital Payment Collection Improvements

Added payment collection settings:

- Primary UPI ID
- GPay number
- Paytm number

Check-in preview and final review now show the matching collection target when staff select UPI/GPay/Paytm/online payment. This reduces mistakes at the front desk.

## 6. Password and Access Improvements

- Password creation/reset/change now requires at least 8 characters.
- Fixed the frontend change-password call to match the backend API.
- Staff remote login attempts are captured and surfaced for owner review.

## 7. India Lodge Operational Fit

This enhancement is designed around an Indian lodge workflow:

- Owner-first dashboard
- Front-desk focused menu grouping
- Digital payment support for GPay/Paytm/UPI
- Stronger controls when staff access guest/payment records away from the lodge
- Premium visual identity suitable for a temple-area family/pilgrim lodge

## Validation

Validated with:

```bash
python -m compileall -q backend/app
cd frontend && npm run build
cd frontend && npm audit --audit-level=moderate
```

Smoke-tested backend imports and remote staff login behavior with SQLite/TestClient.
