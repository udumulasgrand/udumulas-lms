# Udumula's LMS Patch Summary

## Operational/Data Sync Fixes
- Added a shared `lms:data_changed` event after successful POST/PUT/PATCH/DELETE calls so Dashboard, Rooms, Check-ins, and modal views refresh immediately after room status, check-in, checkout, booking, or payment updates.
- Dashboard room KPIs now use the authoritative room status table, matching the Rooms tab counts for Available, Occupied, Blocked, and Maintenance.
- Rooms tab now has a Blocked filter, global room counts even while filtered, and supports Dashboard deep links such as `/rooms?filter=blocked` or `/rooms?room=<id>`.
- Room status changes are validated server-side: active guest rooms cannot be marked available/maintenance/blocked until checkout, and rooms cannot be manually marked occupied without a check-in.
- Partner/agency availability now excludes Maintenance/Blocked rooms and active walk-in check-ins, not only agency bookings.

## India/IST Time Fixes
- Added `backend/app/timezone.py` and switched India business-time operations to IST.
- Check-in defaults, overdue/due checkout, dashboard, reports, outstanding dues, booking references, booking dates, partner booking limits, and automation/agent tools now use IST business dates.
- Frontend date/time inputs and displays now treat datetime-local values as India wall-clock time, avoiding browser timezone drift.

## Check-in/Payment Enhancements
- No. of Guests is now a dropdown list with max 6 guests.
- Added GPay and Paytm payment modes in check-in, checkout, bookings, customer billing, dashboard revenue breakdown, backend enums, and AI/agent tool schemas.
- Check-in form now displays Stay Amount, Deposit, and Total to be paid after check-in/checkout dates are selected.
- Final review now shows the total amount to be paid before Confirm & Check-in.
- Backend stores estimated `total_nights` and `total_amount` at check-in time, then recalculates actual totals at checkout.

## Technical Improvements
- Fixed PDF report download path to use the existing blob download helper.
- Removed unused frontend `xlsx` dependency and upgraded Vite to 6.4.3.
- Frontend production build passes.
- Backend Python compile validation passes.
- `npm audit` reports 0 vulnerabilities after dependency cleanup.

## Validation Commands Run
```bash
python -m compileall backend/app
cd frontend && npm ci && npm run build && npm audit --audit-level=moderate
```
