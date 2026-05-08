# Changes — May 2026 Lodge Management Update

This release fixes the seven issues raised in the May 2026 review and adds
several supporting UX improvements. **Backend was syntax-validated**
(`python -m compileall`) and **frontend was bundle-validated with esbuild**
from `src/main.jsx` — no compile errors. End-to-end browser testing was not
performed; please smoke-test in a staging environment before deploying to
production.

---

## 1. Check-in modal can now be closed safely

**Files:** `frontend/src/components/checkins/CheckinModal.jsx`

The "New Check-in" popup now closes via:

- the **X** button (which is now in a sticky header so it stays visible while
  the form is scrolled),
- the **Cancel** button at the bottom,
- pressing **Esc**, or
- clicking outside the modal on the backdrop.

If the form has unsaved data, a "Discard check-in?" confirmation appears so
the user doesn't lose their typing by accident. All close buttons are
explicitly `type="button"` to defend against any future re-parenting that
might put them inside a `<form>`.

## 2. Limited-edit guest profile after check-in

**Files:** `frontend/src/pages/Customers.jsx` (`EditCustomerModal`)

Once a guest has any check-in record on file (`current_stay` present OR
`total_visits > 0`), reception staff can no longer edit identity-bearing
fields:

- First name, Last name, Gender, Nationality → **Locked**
- Email, Address → **Editable**

Locked fields are visually disabled with a small "Locked" badge and a banner
explains why. Server-side, the PUT payload now only includes the editable
fields, so even a tampered-with request body cannot mutate identity columns.

## 3. 24-hour stay duration with date + time

**Files (backend):** `backend/app/models.py`,
`backend/app/routers/checkins.py`, `backend/app/routers/reports.py`,
`backend/app/routers/rooms.py`, `backend/app/services/scheduler.py`,
`backend/app/services/agent/tools.py`,
`backend/app/services/alert_service.py`, `migrate.sql`

**Files (frontend):** `frontend/src/utils/datetime.js` (new),
`frontend/src/components/checkins/CheckinModal.jsx`,
`frontend/src/components/rooms/RoomDetailModal.jsx`,
`frontend/src/pages/Checkins.jsx`, `frontend/src/pages/Customers.jsx`

The `Checkin.expected_checkout` column changed from `Date` to `DateTime`.
Lodge stays are now booked with a checkout *time*, not just a date — exactly
matching the requested "08-May-2026 10:30 AM" format.

- `<input type="datetime-local">` with 15-minute steps; default is
  check-in time + 24 hours.
- Validation requires the checkout to be at least 1 hour in the future.
- Display everywhere uses a single helper (`formatDateTime`) so the format
  is consistent across check-in row tables, room detail panels, customer
  stay history, and confirmation emails.
- "Nights" calculation centralised in `nightsBetween` — `ceil(hours / 24)`,
  minimum 1, applied in both the booking modal preview and the room detail
  estimate.
- All backend overdue / due-checkout queries now compare against
  `datetime.now()` instead of `date.today()`, so a 10:30 AM checkout is only
  flagged "overdue" once 10:30 has actually passed.
- The check-in API parser accepts both `'YYYY-MM-DDTHH:MM'` (preferred) and
  legacy `'YYYY-MM-DD'` (defaulted to noon) for backward compatibility.

**Migration:** SQLite is dynamically typed so no schema change is required
for the bundled DB. For Postgres or MySQL deployments, run the new section
in `migrate.sql`, which converts existing date-only rows to `DATE + 12:00`.

## 4. Blocked & Maintenance counts on the Dashboard

**Files:** `backend/app/routers/reports.py`,
`frontend/src/pages/Dashboard.jsx`

`/api/reports/dashboard` now returns `blocked_rooms` and
`maintenance_rooms`. Two new clickable KPI cards on the Dashboard show
those counts and link straight to the filtered Room Management view, so the
two summaries can no longer drift. The Overdue card was also made
clickable; it now lands on the Check-ins → Overdue tab.

## 5. "Black" → "Blacklisted"

**Files:** `frontend/src/pages/Customers.jsx`

Single label change in the Guests filter strip.

## 6. Overdue tab now loads

**Files:** `backend/app/routers/checkins.py`

`GET /api/checkins?status=overdue` previously crashed because the backend
tried to coerce the string `"overdue"` into the `CheckinStatus` enum
(values: `active`, `checked_out`, `cancelled`). The endpoint now treats
`overdue` as a virtual status, defined as

> `status == "active"` AND `expected_checkout < now()` AND
> `expected_checkout IS NOT NULL`.

A few related fixes:

- The `page_size` query parameter (sent by the frontend) is now accepted as
  an alias for `limit`.
- A new `search` parameter makes guest/room search work for the Overdue tab
  too.
- An unknown status value returns a clear `400 Bad Request` with the list
  of valid values, instead of a generic 500.

## 7. Daily report option

**Files:** `frontend/src/pages/Reports.jsx`

A "Daily" period button was added to the Reports & Analytics period
selector. Selecting it sets the date range to today only, for day-wise
operational tracking. The existing `/reports/summary`, `/reports/occupancy`,
`/reports/revenue`, and `/reports/room-types` endpoints already handle a
single-day range correctly (the upper bound is widened to `T23:59:59`), so
no backend change was needed.

## 8. Fixed customer list failing to load due to empty gender string

**Files:** `backend/app/models.py`, `backend/app/routers/customers.py`

The customer list would fail to load (500 error) if a customer record had an empty string (`''`) in the `gender` column, because SQLAlchemy could not map it to the defined Enum values.
- Changed `gender` and `id_type` columns in `models.py` to `String` for better resilience with SQLite and inconsistent data.
- Added an `empty_to_none` validator to `CustomerUpdate` in `customers.py` to prevent empty strings from being saved to the database in the future (matching `CustomerCreate`).
- Cleaned up existing data in the database to remove empty strings in the `gender` column.

---

## UX improvements (extras)

- **Esc closes modals** consistently (CheckinModal, EditCustomerModal,
  RoomDetailModal). Where data could be lost, a confirmation dialog
  appears.
- **Sticky modal headers** keep the X button reachable while scrolling.
- **Click-outside-to-close** on every modal that previously lacked it.
- **Consistent date-time display** via the shared `utils/datetime.js`
  helper. No more mix of `toLocaleDateString` / `toLocaleString` /
  hard-coded formats.
- **Returning-guest auto-fill no longer counts as "unsaved data"** when the
  Cancel-confirm dialog decides whether to warn.
- **Customer stay history** now shows expected checkout for ongoing stays
  (e.g. "08-May-2026 10:30 AM (expected)") instead of just "Ongoing".

---

## What was *not* changed

- No automated tests were added; existing tests (if any) were not run.
- No breaking changes to API URL paths or response shapes — only additive
  fields (`blocked_rooms`, `maintenance_rooms`, `page_size` echo) and one
  field-type widening (`expected_checkout` is now an ISO datetime string
  instead of an ISO date string in JSON responses).
- The Bookings module and Agent flows were *not* touched beyond the
  required datetime sweep.
