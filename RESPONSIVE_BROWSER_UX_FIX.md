# Responsive Browser UX Fix

This upgrade resolves popup/window overlap and layout overflow across common lodge operating devices:

- Mobile phones: 320px and up
- Small phones / large phones: 360px–480px
- Tablets: 768px and up
- Laptops: 1024px and up
- Desktops / wide monitors: 1280px and up

## What changed

1. Added a real Tailwind `xs` breakpoint at `480px` because the application already used `xs:*` classes but Tailwind was not generating them.
2. Changed the app shell to `100dvh` so mobile browser address bars do not cause clipped popups.
3. Hardened the modal system:
   - safe-area padding for mobile browsers
   - viewport-capped modal width/height
   - phone-specific modal sizing under 480px
   - internal scrolling inside modal bodies
   - consistent footer/button stacking on small screens
4. Converted unsafe fixed two-column grids to responsive single-column on mobile.
5. Improved responsive behavior for:
   - New Booking popup
   - Check-in popup and final review
   - Rooms grid and actions
   - Dashboard KPI cards
   - Booking filters and mobile cards
   - Customer summary grid
   - Import mapping preview
   - Settings grids
   - Reports KPI/payment cards
   - Staff/user management actions
   - AI assistant drawer layering
6. Added `tests/responsive_layout_guard.py` so future changes cannot remove the mobile/tablet safeguards by accident.

## Validation commands

```bash
python3 -m compileall -q backend/app
python3 tests/qa_automation.py
python3 tests/ui_modal_guard.py
python3 tests/responsive_layout_guard.py
cd frontend && npm run build
cd frontend && npm audit --audit-level=moderate
```

All validation passed for this package.
