# Late Checkout & Today's Revenue Breakdown

Two features added, plus a fix to a pre-existing "Today's Revenue showed ₹0"
bug.

## 1. Late Checkout
Every active check-in now has a **Late Checkout** action (amber button on the
Check-ins page, both desktop and mobile rows).

- Opens a modal pre-filled with the guest's current expected checkout time.
- Staff can extend the checkout time (a `datetime-local` picker), add a
  **late-checkout fee**, and optionally record a note.
- The fee **accumulates** on the stay (repeated extensions add up) and is
  **rolled into the final invoice automatically at checkout** — it appears as
  its own "Late Checkout Fee" line on the PDF invoice, separate from generic
  additional charges.
- An SMS is sent to the guest confirming the new time and charge (best-effort;
  respects the guest's SMS preference and never blocks the extension).
- The fee and timestamped notes show in the check-in detail modal.

**API:** `PUT /api/checkins/{id}/late-checkout`
```json
{ "new_checkout_time": "2026-06-27 15:00", "late_fee": 400, "notes": "3pm requested" }
```
Requires the `checkins.write` permission (read-only staff are blocked). The new
checkout time must be later than the current one. Either field is optional —
omit the time to only add a fee/note.

**Schema:** `checkins.late_checkout_fee`, `checkins.late_checkout_notes`,
`invoices.late_checkout_fee` (added by both `auto_migrate.py` on startup and
`migrate.sql` for Postgres).

## 2. Today's Revenue breakdown
The dashboard "Today's Revenue" card now has a **Breakdown** toggle that expands
to show today's revenue split by payment mode:

Cash · UPI · Card · Bank Transfer · Online · Other

Only modes with revenue are shown. The breakdown always sums to the headline
Today's Revenue figure.

**API:** `GET /api/reports/dashboard` now returns a `revenue_breakdown` object:
```json
{ "cash": 1000, "upi": 2400, "card": 0, "bank_transfer": 0, "online": 0, "other": 0 }
```
Payment-mode strings are normalised into these buckets (e.g. `neft`, `rtgs`,
`imps`, `bank` → `bank_transfer`; `credit_card`/`debit_card` → `card`); anything
unrecognised falls into `other`.

## Bug fixed: Today's Revenue showed ₹0 on SQLite
While adding the breakdown I found that the dashboard's date filters used
`cast(column, Date) == today`, which silently matches **nothing** on SQLite —
so `today_revenue`, today's recent check-ins, and today's checkouts all read as
empty on SQLite deployments. (PostgreSQL was unaffected.) Replaced the four
affected filters with `func.date(column) == today.isoformat()`, which is correct
on both SQLite and PostgreSQL.

## Verification
End-to-end tested via the FastAPI test client: late-checkout records and
accumulates the fee, extends the time, rejects an earlier time, is blocked for
read-only staff, rolls the fee into the checkout total, renders on the PDF
invoice, and the dashboard breakdown buckets payments correctly and sums to the
total. Frontend builds clean.

> Note: as with the SMS OTP / alerts features, the late-checkout SMS only
> actually sends once an SMS provider (Twilio or MSG91) is configured in
> Settings; otherwise it logs as "skipped" and the extension still succeeds.
