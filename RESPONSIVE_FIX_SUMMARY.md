# Responsive & Cross-Browser Fix Summary

This package applies the tablet/mobile/browser fixes on top of the uploaded latest source archive.

## Main fixes

- The permanent sidebar now appears only on a true desktop-sized fine-pointer device (`>=1280px`).
  Tablets, touch laptops, and browsers using “Desktop site” use a full-width page with a slide-out menu.
- Check-ins, bookings, alerts, and staff screens keep touch-friendly card layouts through tablet widths.
  Wide data tables are reserved for desktop screens.
- Customer records use a single-panel list/detail flow on tablets and use split-view only on wide desktops.
- Check-in, booking, customer, settings, room, and confirmation dialogs now resize and scroll safely inside the viewport.
- Form controls use 44px minimum touch targets and 16px font sizing on touch devices to prevent iOS/iPad auto-zoom.
- Fixed responsive column spans that could create unintended narrow columns on phones and tablets.
- Room cards remain at a practical density on tablets instead of showing six narrow cards across.
- Dashboard, reports, settings, and login screens use smaller responsive padding and less dense tablet grids.
- Added safe-area support, `100vh` fallbacks, `100dvh` support, horizontal-overflow protection, and old Safari media-query fallbacks.
- Production frontend Dockerfile now builds the current React source instead of copying a potentially stale `dist` directory.

## Browser/device targets

- Chrome and Edge desktop/tablet
- Firefox
- Safari and iPadOS Safari
- iOS Safari
- Samsung Internet and Android WebView
- Portrait and landscape tablet orientations

## Validation completed

- `python tests/responsive_layout_guard.py` — passed
- `python tests/ui_modal_guard.py` — passed
- `git diff --check` — passed
- Python source compilation — passed
- Merge patch applied cleanly to the uploaded archive

A full frontend `npm run build` could not be completed in the execution environment because the npm package registry returned HTTP 503 responses. The source and static regression checks passed. The production Docker build will compile the frontend when npm registry access is available.

## Deployment

```bash
docker compose -f docker-compose.prod.yml build --no-cache frontend
docker compose -f docker-compose.prod.yml up -d frontend
```

For RDS deployment, use the corresponding `docker-compose.rds.yml` file.
