#!/usr/bin/env python3
"""
Static responsive-layout guard.
Prevents regressions that caused popup/window overlap and mobile/tablet overflow:
- Tailwind must define xs breakpoint because the UI uses xs:* classes.
- Modal system must cap width/height with viewport units and safe-area padding.
- Main app shell must use dynamic viewport height on mobile browsers.
- Avoid unguarded two-column grids that force overlap on phones.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
errors = []

config = (ROOT / "frontend" / "tailwind.config.js").read_text(encoding="utf-8")
if "'xs': '480px'" not in config and '"xs": "480px"' not in config:
    errors.append("tailwind.config.js: missing xs 480px breakpoint")

css = (SRC / "index.css").read_text(encoding="utf-8")
for token in ["100dvh", "calc(100vw - 1.5rem)", "env(safe-area-inset", "@media (max-width: 479px)"]:
    if token not in css:
        errors.append(f"index.css: missing responsive modal token {token}")

layout = (SRC / "components" / "Layout" / "Layout.jsx").read_text(encoding="utf-8")
if "h-[100dvh]" not in layout:
    errors.append("Layout.jsx: app shell should use h-[100dvh] for mobile browser chrome")
if "overflow-x-hidden" not in layout:
    errors.append("Layout.jsx: main region should hide horizontal page overflow")

# A few selected hard regressions: grid-cols-2 on base width inside core modals/forms
# must be paired with xs/sm/md responsive behavior or it can overlap on phone screens.
for path in [
    SRC / "components" / "checkins" / "CheckinModal.jsx",
    SRC / "components" / "bookings" / "BookingModal.jsx",
    SRC / "pages" / "Settings.jsx",
    SRC / "pages" / "Import.jsx",
    SRC / "pages" / "Dashboard.jsx",
]:
    text = path.read_text(encoding="utf-8")
    for match in re.finditer(r'className="([^"]*grid grid-cols-2[^"]*)"', text):
        klass = match.group(1)
        if "xs:grid-cols" not in klass and "sm:grid-cols" not in klass and "md:grid-cols" not in klass:
            rel = path.relative_to(ROOT).as_posix()
            errors.append(f"{rel}: unguarded mobile grid {klass}")

if errors:
    raise SystemExit("\n".join(errors))
print("RESPONSIVE LAYOUT GUARD PASSED: mobile/tablet/desktop overflow safeguards are present")
