# Payment & Signature Audit Upgrade

## Implemented

### 1. Staff signature capture audit
- Added `checkins.signature_captured_by` to permanently record which logged-in staff user captured the guest signature.
- Check-in details and room details now display:
  - signature captured status
  - captured date/time
  - staff full name
  - staff username in API response
- Existing `checked_in_by` remains available, but signature capture is now separately auditable.

### 2. PhonePe as a separate payment method
- PhonePe is no longer merged under generic UPI.
- Payment methods now support distinct reporting for:
  - Cash
  - PhonePe
  - GPay
  - Paytm
  - UPI / QR
  - Card
  - Bank Transfer
  - Online Transfer
  - Other

### 3. Advanced payment analytics API
Added:

`GET /api/reports/payment-methods`

Supports:
- `period=today`
- `period=week`
- `period=month`
- `period=year`
- `period=last_year`
- `period=last_years`
- `period=custom&from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`

Returns:
- total collected
- total bills
- cash total
- digital total
- digital share %
- average ticket
- method-wise totals and shares
- graph-ready trend data
- detailed recent collection rows
- signature capture audit by staff

### 4. Professional reports UI
Reports page now includes:
- Today / Week / Month / Year / Last Year / Last 5 Years / Custom filters
- stacked payment collection graph
- method-wise money received cards
- payment share and average ticket values
- signature capture audit table
- payment Excel export button

### 5. Payment export
Added `report=payments` support in:

`GET /api/reports/export?report=payments&format=xlsx`

The Excel file includes:
- invoice-level payment collection details
- payment method summary sheet

PDF export also supports `report=payments`.

## Validation
- Backend compile passed.
- QA automation passed.
- Frontend production build passed.
- npm audit returned 0 vulnerabilities.
