#!/usr/bin/env python3
"""
Static UI regression guard for modal/popup consistency.
Ensures business dialogs use the shared premium modal classes instead of
ad-hoc fixed overlays that can overlap or clip on small screens.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
ALLOWED_FIXED_OVERLAYS = {
    "components/Agent/AgentChat.jsx",  # chat drawer overlay, intentionally not a modal
    "components/Layout/Layout.jsx",     # mobile sidebar overlay, intentionally not a modal
}

errors = []
for path in SRC.rglob("*.jsx"):
    rel = path.relative_to(SRC).as_posix()
    text = path.read_text(encoding="utf-8")
    if rel not in ALLOWED_FIXED_OVERLAYS and "fixed inset-0" in text:
        errors.append(f"{rel}: uses ad-hoc fixed overlay instead of modal-backdrop")

css = (SRC / "index.css").read_text(encoding="utf-8")
for required in [".modal-backdrop", ".modal-box", ".modal-body", ".modal-footer", "z-[100]", "z-[120]"]:
    if required not in css:
        errors.append(f"index.css: missing required modal token {required}")

if errors:
    raise SystemExit("\n".join(errors))
print("UI MODAL GUARD PASSED: shared modal system is enforced")
