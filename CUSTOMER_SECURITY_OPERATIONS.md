# Customer Security & Owner Operations Enhancements

## Customer check-in protection
- Added on-screen customer signature capture during check-in.
- Added mandatory house-rules/declaration acceptance before completing check-in.
- Added purpose of visit and vehicle number fields to the check-in workflow.
- Added foreign guest detection from nationality. Non-Indian guests require Passport ID type and are flagged for Form C follow-up.
- Added Form C status tracking: `not_required`, `pending`, `submitted`.
- Room detail view now shows guest verification status and lets authorized users mark Form C as submitted.

## Sensitive customer document security
- ID proofs and signatures are no longer opened through public `/uploads/id_proofs/...` or `/uploads/signatures/...` URLs.
- Added protected `/api/files/...` endpoint that requires login and customer/check-in/report permission.
- The frontend now opens ID proofs/signatures through authenticated protected downloads.
- Public lodge logo uploads continue to work under `/uploads/...`.

## Staff/session security
- Added configurable staff token/session expiry setting, default 12 hours.
- Added configurable admin token/session expiry setting, default 12 hours.
- Login responses now include token expiry hours.
- Security Settings screen shows and edits these expiry values.

## Owner monitoring and reports
- Added professional Owner Operations Monitor in Reports.
- Added backend operations report endpoint: `/api/reports/operations`.
- New KPIs include:
  - Active stays
  - Due today
  - Overdue checkout
  - Missing customer signatures
  - Missing ID proof files
  - Pending Form C
  - Blocked rooms
  - Maintenance rooms
  - Dirty rooms
  - Compliance score
  - ADR and RevPAR
  - Payment mode mix
  - Top revenue rooms

## Database changes
The additive migration adds the following columns to `checkins`:
- `customer_signature_path`
- `signature_captured_at`
- `house_rules_accepted`
- `verification_notes`
- `vehicle_number`
- `purpose_of_visit`
- `foreign_guest_flag`
- `form_c_required`
- `form_c_status`

No destructive migration is required.
