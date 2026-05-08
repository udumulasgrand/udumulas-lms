# Changes — May 2026 follow-up release

This release implements the seven requirements (R1–R7) plus the five
extras (R8) confirmed in the requirement-confirmation round.

**Verification status:** Backend syntax-clean (`python -m compileall`).
Frontend bundle-validated with esbuild from `src/main.jsx` (no errors,
488 KB output). End-to-end browser testing was not run; please smoke-test
in a staging environment before deploying.

---

## R1 — Custom rent per check-in + live propagation from Settings

**Backend (`routers/settings.py`)** — A new helper
`sync_room_tariff_from_setting` is invoked from both the single-setting
`PUT /settings/{key}` and the bulk `PUT /settings` endpoints. When admin
saves a `tariff_*` value, every room of that type has its `base_tariff`
column updated in a single SQL statement. The response includes a
`rooms_synced` count.

`/settings/public` now also exposes the tariff values so the New
Check-in modal can pre-fill rent fields with the live default for any
logged-in user.

**Backend (`routers/checkins.py`)** — `create_checkin` accepts an
optional `tariff_per_night` (per-room, see R3). When omitted, falls
back to the live setting via `resolve_default_tariff`. Historical
snapshot is preserved — the Checkin row's `tariff_per_night` stays
constant after creation.

**Frontend (`CheckinModal.jsx`)** — A "Rent / night (₹)" field per room,
pre-filled with the live default, fully editable. When the user types
something different, an "Overridden — default ₹X" hint appears. Review
screen also flags overridden rents.

---

## R2 — ID proof attachment mandatory + unique filename

**Backend (`routers/checkins.py`)** — Returns `400 Bad Request` if no
ID file is attached AND the customer has no `id_proof_path` on file.
Returning guests with an ID already on file are exempt.

On-disk filename changed from `FIRSTNAME_LASTNAME_TIMESTAMP.ext` to
`{customer_id}_{uuid_hex}{ext}` — globally unique, grouped by
customer, no PII in the filename.

**Frontend (`CheckinModal.jsx`)** — ID upload field marked required and
validated client-side. If returning guest already has an ID on file,
upload card is replaced with a green "✓ Previous ID on file" banner
that includes a "Replace" affordance.

---

## R3 — One customer, multiple rooms (Option A)

**Backend (`routers/checkins.py`)** — `create_checkin` accepts a
`rooms` JSON-encoded array:

```json
[
  {"room_id": 102, "tariff_per_night": 1500, "deposit_amount": 500},
  {"room_id": 103, "tariff_per_night": 1500, "deposit_amount": 500}
]
```

Old single-room fields still work for back-compat. All rooms are
locked and validated *before* any are mutated; if any one is taken,
the whole transaction rolls back. Each room can be checked out
independently via the existing endpoint.

**Frontend (`CheckinModal.jsx`)** — "Add another room" button. Each row
picks a room and has its own rent + deposit. Same room can't be
double-booked within one form. Review screen shows all rooms, their
rents, total deposit, and estimated charges.

---

## R4 — Dashboard reorganization

**`pages/Dashboard.jsx`**

1. Quick Action icons (✅ 🔍 🏨 ⚠️) moved to the top under the header.
2. Duplicate "New Check-in" button in the header was removed.
3. KPI cards reordered by attention priority:
   Overdue → Due Checkout → Available → Occupied → Today's Revenue →
   Occupancy % → Total Guests → Total Rooms → Blocked → Maintenance.
4. Outstanding Dues link points to `/checkins?status=overdue` instead
   of `/reports`.
5. Activity feed shows relative time ("2h ago") with absolute time as
   a hover tooltip.
6. Refetches on `window.focus` (covers R8a).

---

## R5 — Existing customer auto-fill on check-in

**`CheckinModal.jsx`** — When phone autocomplete picks a returning
guest, the ten guest-detail input fields collapse into a single one-line
summary card showing name, badges (⭐ VIP, 🛡 ID on file), phone, and
visit count. "Edit details" expands the section back. Reception sees
only check-in-specific fields by default. ID upload auto-hides when an
ID is already on file (per R2).

---

## R6 — Customer edit form: unlock all fields + bug fixes

**`pages/Customers.jsx`** — Lock removed completely. All fields editable
for every customer. New fields: ID Type, ID Number, Replace ID Proof
file upload. Edit Guest and Check In buttons visible to all roles
(previously the entire actions panel was admin-only).

**`routers/customers.py`** —
- `PUT /customers/{id}` does a phone uniqueness check; returns
  `409 Conflict` with the colliding guest's name.
- New endpoint `POST /customers/{id}/id-proof` accepts a file upload
  and replaces the guest's ID image. Same `{customer_id}_{uuid}.ext`
  naming as R2.

---

## R7 — Settings page bugs + auto-reflect

**Backend (`routers/settings.py`)**

- Logo upload accepts file under either `logo` or `file` field name.
  Saved filename is timestamped (`hotel_logo_YYYYMMDDHHMMSS.ext`) for
  cache-busting.
- New `POST /settings/test-alert` endpoint takes
  `{channel: "sms"|"email"}`, sends to the admin's own contact info,
  and reports the *real* provider status. Clear `400` errors if the
  channel isn't enabled or admin contact isn't configured.

**Frontend (`pages/Settings.jsx`)**

- Logo upload uses the documented field name `logo`.
- Save errors surface the backend's `detail` message instead of a
  generic "Failed to save settings".

**Auto-reflect** — Layout sidebar already consumed `useSettings()`
reactively; `processSave()` already calls `refreshSettings()`. No extra
wiring needed — sidebar updates without a page reload.

---

## R8 — Extras

**R8(a) — Dashboard auto-refresh** — Refetches on `window.focus`. (See
R4.)

**R8(b) — Blacklist badge in autocomplete** — Phone-search dropdown
shows a red "⛔ Blacklisted" badge. Selecting a blacklisted guest is
blocked.

**R8(c) — RoomDetailModal running tab** — Billing card now shows the
live breakdown: Room charges + Additional − Discount − Deposit =
**Amount due from guest** (or **Refund** in green). Updates as admin
types charges/discount.

**R8(d) — "Check In" button on customer panel** — Navy button next to
"Edit Guest" navigates to `/checkins?customer={id}`. Hidden if
customer is already checked in or blacklisted.

**R8(e) — Friendlier daily report filename** — When `from == to`,
exports as `daily_revenue_07-May-2026.xlsx` instead of the noisy
two-date format. Range exports unchanged.

---

## Files touched

**Backend**
- `app/routers/settings.py` — tariff sync, test-alert, logo fix, public tariff
- `app/routers/checkins.py` — multi-room, per-room rent, mandatory ID, unique filename
- `app/routers/customers.py` — ID-proof upload, phone-clash check

**Frontend**
- `src/components/checkins/CheckinModal.jsx` — full rewrite
- `src/pages/Customers.jsx` — EditCustomerModal rewrite, Check In button
- `src/pages/Dashboard.jsx` — Quick Actions to top, KPI reorder, focus refetch
- `src/pages/Settings.jsx` — logo field name, error surfacing
- `src/pages/Checkins.jsx` — `?customer=ID` URL param
- `src/pages/Reports.jsx` — daily filename
- `src/components/rooms/RoomDetailModal.jsx` — running tab breakdown

---

## What was *not* changed

- The agent's `services/agent/tools.py` still creates one Checkin per
  call. The new multi-room HTTP endpoint is back-compatible with the
  old single-room form fields, so the agent continues to work without
  modification.
- No automated tests added; existing tests (if any) were not run.
- No breaking changes to API paths. All new fields are additive
  (`rooms`, `tariff_per_night` on POST `/checkins`; `rooms_synced` on
  PUT `/settings`; `id_proof` upload endpoint on customers).

---

# Follow-up gap fixes (after re-review)

After the user asked me to re-check for any not-fully-implemented pieces, I
found several real bugs and small missing features that had slipped through.
All listed below are now in this drop.

## Critical: Settings save was silently dropping ~16 keys

**`backend/app/routers/settings.py`** — both `PUT /settings/{key}` and
`PUT /settings` (bulk) used to silently skip any key that didn't already
exist in the `settings` table. About 16 keys the Settings page writes
(`twilio_auth_token`, `email_from_name`, `email_from_address`, `gst_threshold`,
`hotel_city`, `checkout_hour`, `daily_summary_*`, `overdue_alert_hour`,
`session_timeout_minutes`, `max_login_attempts`, `lockout_duration_minutes`,
`maintenance_mode`, `gstin`, `smtp_username`, `backup_hour`,
`checkout_reminder_hour`) had no row, so saving them looked successful but
the value was discarded — and that's why "Settings is not functioning".

Both endpoints now **auto-create** missing rows with a sensible
`setting_group` (inferred from the key prefix). The single-PUT response
includes `action: "updated"|"created"` and the bulk-PUT response includes
both `updated` and `created` arrays so admin can see what actually happened.

## Critical: Twilio + SMTP credentials never reached the providers

**`backend/app/services/alert_service.py`** — backend `send_sms` looked up
`sms_api_key`, but the Settings page writes `twilio_auth_token` (which is
also the actual Twilio terminology). Same story for SMTP: backend read
`smtp_user`, frontend writes `smtp_username`. Even with the auto-create
fix above, the alert services were reading the *wrong* keys.

Now both services accept both names — whichever one has a value wins. So
existing deployments that have `sms_api_key` populated keep working, and
fresh installs that put the credential in `twilio_auth_token` work too.

Email sending also now respects the new `email_from_name` and
`email_from_address` settings if admin set them, falling back to the SMTP
user otherwise. Envelope sender stays as the SMTP user (some providers
reject mismatched MAIL FROM).

## R3 follow-up: customer panel only showed one of N rooms

**`backend/app/routers/customers.py`** — `customer_to_dict` returned
`current_stay` as `next(...)` which is just the first active check-in. For
multi-room guests (R3), the other rooms were invisible. Added
`current_stays` (plural, an array of all active stays). Kept
`current_stay` for back-compat.

**`frontend/src/pages/Customers.jsx`** — "Currently Occupying" panel now
iterates and shows one card per room, each with its own "Checkout"
button. Header reads "Currently Occupying (3 rooms)" when there are
multiple. Each card shows the per-room rent and expected checkout time.

## ID image: admin can now actually SEE the image on file

Previously, both `EditCustomerModal` and `CheckinModal` said "ID on file"
but never showed what was on file — admin couldn't verify the photo
matched the typed ID number.

- **`pages/Customers.jsx`** — customer detail panel got a "ID image on
  file [View →]" card under the ID number row.
- **`pages/Customers.jsx → EditCustomerModal`** — the "Replace ID Proof"
  block now has a "View existing →" link.
- **`components/checkins/CheckinModal.jsx`** — the returning-guest
  "Previous ID on file" green banner got a "View" link next to "Replace".

All three link to `/uploads/{id_proof_path}` which is already mounted as
public static files in `main.py`. (Note: that endpoint is currently
unauthenticated — adding auth on the upload mount is a separate concern.)

## ID upload at customer-creation time

**`components/customers/AddCustomerModal.jsx`** — the "Register New Guest"
form now has an optional ID file upload field. If admin attaches an
image, it's posted to `POST /customers/{id}/id-proof` right after the
customer is created. This means the first check-in for that guest will
skip the mandatory-ID prompt (per R2), saving a step at reception.

If the upload fails after the customer is already created (e.g. file
size error), admin gets a warning toast and can re-try via Edit Guest.
The customer record itself still saves successfully — no rollback.


---

# Second review-pass fixes

After the user asked me to review again for any remaining issues, I found
four real bugs by tracing the actual code rather than relying on my own
prior summaries. All four are now fixed.

## Critical billing bug — backend nights calc rounded DOWN

**`backend/app/routers/checkins.py`** — the checkout endpoint computed
`nights = max(1, delta.days)`. Python's `delta.days` is a floor: a
47-hour stay was being billed as **1 night instead of 2**. The frontend
running-tab card (which I added in the prior round) used the correct
24-hour `nightsBetween` ceil function, so what reception saw on the Room
Detail screen would not match what the invoice actually charged.

Now uses `math.ceil(total_seconds / 86400)`, exactly matching the
frontend's display. Anyone who deployed prior versions should know that
multi-day stays may have been undercharged — invoices generated since
deployment can be checked against `(actual_checkout - checkin_datetime)`
to find any that should have charged an extra night.

## Order-of-operations bug — orphan ID files on validation error

**`backend/app/routers/checkins.py`** — date validation happened AFTER
the ID image was already written to disk. If `expected_checkout` was
malformed, the request raised 400 but left an orphaned file in
`/uploads/id_proofs/`. Over time this leaks disk. Moved date parsing
and ID extension validation to the top of the function, before any
file I/O. The actual file write now happens only after every other
synchronous validation has passed.

The ID write itself is also now wrapped in try/except so OSError
(permissions, disk full) returns a 500 with a useful message instead
of bubbling.

## Security bug — Twilio auth token visible to non-admin staff

**`backend/app/routers/settings.py`** — the `SENSITIVE_KEYS` set
included `sms_api_key` (legacy), `smtp_password`, `twilio_account_sid`
— but **not** `twilio_auth_token`, which is the actual key the
Settings UI writes for Twilio. Same gap for `agent_anthropic_key` and
`agent_openai_key`.

Result: any staff user (non-admin) could read the admin's Twilio
credentials in cleartext via `GET /settings`. Now SENSITIVE_KEYS
includes all of these, and both the auto-create path and the existing
update path set/backfill `is_sensitive = True` on these keys. Existing
deployments will have the flag backfilled the next time admin saves
the setting.

## Cleanup — unused variable

**`frontend/src/components/rooms/RoomDetailModal.jsx`** — `estimatedAmount`
was a leftover from the old single-number Billing card. Removed.

