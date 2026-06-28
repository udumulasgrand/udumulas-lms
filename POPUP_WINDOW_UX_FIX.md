# Popup / Sub-window UX Fix

## Problem reviewed
Several screens used different popup implementations and z-index levels (`z-50`, `z-60`, `z-70`, `z-80`). When a booking/check-in/customer/details window opened after another sub-window, the screen could look overlapped or clipped. Some long forms also used their own scroll areas, which made the layout feel cramped on laptops and mobile screens.

## Implemented fixes
- Added one shared premium modal system in `frontend/src/index.css`:
  - `modal-backdrop`
  - `modal-box`
  - `modal-box-sm/md/lg/xl`
  - `modal-header`
  - `modal-body`
  - `modal-footer`
  - `modal-backdrop-confirm`
- Standardized all business popups/sub-windows to the shared modal system.
- Raised main modal z-index to `z-[100]` and nested confirmation dialogs to `z-[120]`.
- Added responsive sizing and safe viewport height using `100dvh`.
- Added internal body scrolling so the page behind the popup does not create weird overlap.
- Made New Booking wider and more professional (`modal-box-lg`) so fields have room.
- Made booking/customer/room/check-in grids responsive so they do not squeeze on smaller screens.
- Improved dropdown layering inside Booking and Check-in search fields.
- New Booking now closes any selected detail popup before opening, preventing accidental modal stacking.

## Screens covered
- New Booking / Edit Booking
- Booking Details
- New Check-in / Review Check-in
- Check-in discard confirmation
- Checkout and Late Checkout
- Invoice popup
- Customer add/edit/checkout popups
- Room add/details popups
- Agencies / Credentials / Details popups
- Alerts compose popup
- Settings preview popup
- User management popups

## Regression guard
Added `tests/ui_modal_guard.py` to prevent future ad-hoc full-screen popup overlays from being introduced in business screens.

## Validation
- Frontend production build passed.
- Backend compile passed.
- Existing QA automation passed.
- npm audit returned 0 vulnerabilities.
- UI modal static regression guard passed.
