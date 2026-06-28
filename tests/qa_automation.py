"""
End-to-end automation smoke tests for Udumula's Grand LMS.

Run from project root:
  DATABASE_URL=sqlite:///./qa_automation.sqlite UPLOAD_DIR=./qa_uploads \
  DEFAULT_ADMIN_PASSWORD=Admin@1234 python tests/qa_automation.py

The suite uses FastAPI TestClient and validates the most important lodge flows:
login/security, dashboard/rooms sync, settings, check-in with signature/ID proof,
protected guest documents, checkout/invoice, reporting, and booking validation.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)

# Defaults are safe for local QA. Callers can override these env vars.
os.environ.setdefault("DATABASE_URL", f"sqlite:///{ROOT / 'qa_automation.sqlite'}")
os.environ.setdefault("UPLOAD_DIR", str(ROOT / "qa_uploads"))
os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", "Admin@1234")
os.environ.setdefault("JWT_SECRET_KEY", "qa-automation-secret")

# Start with a clean local QA DB/upload area when using the default paths.
db_url = os.environ["DATABASE_URL"]
if db_url.startswith("sqlite:///"):
    db_path = Path(db_url.replace("sqlite:///", "", 1))
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    for p in [db_path, Path(str(db_path) + "-wal"), Path(str(db_path) + "-shm")]:
        if p.exists():
            p.unlink()
upload_dir = Path(os.environ["UPLOAD_DIR"])
if not upload_dir.is_absolute():
    upload_dir = ROOT / upload_dir
if upload_dir.exists() and upload_dir.name == "qa_uploads":
    shutil.rmtree(upload_dir)

sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.timezone import now_ist  # noqa: E402


def assert_ok(resp, expected=200):
    assert resp.status_code == expected, f"{resp.request.method} {resp.request.url} => {resp.status_code}: {resp.text}"
    return resp


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def signature_data_url() -> str:
    # The backend validates PNG data URL shape and minimum byte size.
    payload = b"\x89PNG\r\n\x1a\n" + (b"signature-bytes" * 60)
    return "data:image/png;base64," + base64.b64encode(payload).decode("ascii")


def login(client: TestClient, username="admin", password="Admin@1234", headers=None):
    return client.post("/api/auth/login", json={"username": username, "password": password}, headers=headers or {})


def run():
    results: list[str] = []
    with TestClient(app) as client:
        # Basic health + admin login
        assert_ok(client.get("/api/health"))
        admin_login = assert_ok(login(client))
        admin_token = admin_login.json()["token"]
        admin = auth_header(admin_token)
        results.append("health/admin-login")

        # Settings update, public settings, and tariff-to-room sync
        assert_ok(client.put("/api/settings/tariff_ac", json={"value": "1350"}, headers=admin))
        public_settings = assert_ok(client.get("/api/settings/public")).json()
        assert public_settings["tariff_ac"] == "1350"
        ac_rooms = [r for r in assert_ok(client.get("/api/rooms", headers=admin)).json() if r["room_type"] == "ac"]
        assert ac_rooms and all(float(r["base_tariff"]) == 1350.0 for r in ac_rooms)
        results.append("settings/tariff-sync")

        # Staff PIN + 12-hour token + outside-lodge security policy
        assert_ok(client.put("/api/settings", json={"settings": {
            "staff_token_expiry_hours": "12",
            "lodge_network_cidrs": "10.10.0.0/16",
            "staff_remote_access_mode": "otp",
        }}, headers=admin))
        staff_payload = {
            "username": "qa_staff",
            "password": "Staff@1234",
            "full_name": "QA Staff",
            "role": "staff",
            "otp_mode": "pin",
            "static_pin": "2468",
        }
        assert_ok(client.post("/api/auth/users", json=staff_payload, headers=admin))
        outside = {"x-forwarded-for": "203.0.113.44"}
        first_factor = assert_ok(login(client, "qa_staff", "Staff@1234", headers=outside))
        body = first_factor.json()
        assert body["requires_2fa"] is True and body["otp_mode"] == "pin" and body["remote_access"] is True
        verified = assert_ok(client.post("/api/auth/verify-otp", json={"username": "qa_staff", "code": "2468"}, headers=outside)).json()
        assert verified["expires_in_hours"] == 12
        assert_ok(client.put("/api/settings/staff_remote_access_mode", json={"value": "block"}, headers=admin))
        blocked = login(client, "qa_staff", "Staff@1234", headers=outside)
        assert blocked.status_code == 403, blocked.text
        assert_ok(client.put("/api/settings/staff_remote_access_mode", json={"value": "otp"}, headers=admin))
        results.append("staff-security/token-expiry")

        # Dashboard/Rooms sync for blocked and maintenance rooms
        rooms = assert_ok(client.get("/api/rooms", headers=admin)).json()
        room_id = next(r["room_id"] for r in rooms if r["status"] == "available")
        assert_ok(client.put(f"/api/rooms/{room_id}/status", json={"status": "blocked"}, headers=admin))
        dash = assert_ok(client.get("/api/reports/dashboard", headers=admin)).json()
        assert dash["kpis"]["blocked_rooms"] == 1
        blocked_rooms = assert_ok(client.get("/api/rooms?status=blocked", headers=admin)).json()
        assert len(blocked_rooms) == 1 and blocked_rooms[0]["room_id"] == room_id
        assert_ok(client.put(f"/api/rooms/{room_id}/status", json={"status": "maintenance"}, headers=admin))
        dash = assert_ok(client.get("/api/reports/dashboard", headers=admin)).json()
        assert dash["kpis"]["maintenance_rooms"] == 1
        assert_ok(client.put(f"/api/rooms/{room_id}/status", json={"status": "available"}, headers=admin))
        results.append("rooms/dashboard-sync")

        # Customer search path must work under SQLite (no unsupported CONCAT)
        assert_ok(client.post("/api/customers", json={
            "first_name": "Search", "last_name": "Guest", "phone": "9000000001",
            "id_type": "aadhar", "id_number": "111122223333", "nationality": "Indian",
        }, headers=admin), expected=200)
        customer_search = assert_ok(client.get("/api/customers?search=Search", headers=admin)).json()
        assert customer_search["total"] >= 1
        results.append("customers/search")

        # Backend check-in validation: UI limits must be enforced server-side too.
        now = now_ist().replace(microsecond=0)
        expected = now + timedelta(days=2, hours=1)
        base_form = {
            "first_name": "QA", "last_name": "Guest", "phone": "9876543210",
            "members_count": "3", "id_type": "aadhar", "id_number": "123412341234",
            "room_id": str(room_id), "deposit_amount": "500", "tariff_per_night": "1000",
            "checkin_datetime": now.isoformat(timespec="minutes"),
            "expected_checkout": expected.isoformat(timespec="minutes"),
            "house_rules_accepted": "true", "guest_signature": signature_data_url(),
            "payment_mode": "gpay", "nationality": "Indian", "purpose_of_visit": "Temple visit",
            "vehicle_number": "AP39QA1234",
        }
        files = {"id_proof": ("id.jpg", b"qa-id-proof", "image/jpeg")}
        too_many = dict(base_form, phone="9876543211", members_count="7")
        assert client.post("/api/checkins", data=too_many, files=files, headers=admin).status_code == 400
        bad_payment = dict(base_form, phone="9876543212", payment_mode="invalidpay")
        assert client.post("/api/checkins", data=bad_payment, files=files, headers=admin).status_code == 400
        no_rules = dict(base_form, phone="9876543213", house_rules_accepted="false")
        assert client.post("/api/checkins", data=no_rules, files=files, headers=admin).status_code == 400
        foreign_bad_id = dict(base_form, phone="9876543214", nationality="USA", id_type="aadhar")
        assert client.post("/api/checkins", data=foreign_bad_id, files=files, headers=admin).status_code == 400
        results.append("checkin/validation")

        # Valid check-in with signature + protected ID proof.
        checkin = assert_ok(client.post("/api/checkins", data=base_form, files=files, headers=admin)).json()
        checkin_id = checkin["checkin_id"]
        detail = assert_ok(client.get(f"/api/checkins/{checkin_id}", headers=admin)).json()
        assert detail["members_count"] == 3
        assert detail["house_rules_accepted"] is True
        assert detail["customer_signature_path"]
        assert detail["signature_captured_by"] is not None
        assert detail["signature_captured_by_name"]
        assert detail["total_nights"] == 3 and detail["total_amount"] == 3000.0
        assert detail["payment_mode"] == "gpay"
        active_room = assert_ok(client.get(f"/api/rooms/{room_id}", headers=admin)).json()
        assert active_room["status"] == "occupied"
        conflict = client.put(f"/api/rooms/{room_id}/status", json={"status": "blocked"}, headers=admin)
        assert conflict.status_code == 409
        cust = assert_ok(client.get(f"/api/customers/{detail['customer_id']}", headers=admin)).json()
        id_path = cust["id_proof_path"]
        assert client.get(f"/uploads/{id_path}").status_code == 403
        assert_ok(client.get(f"/api/files/{id_path}", headers=admin))
        assert client.get(f"/uploads/{detail['customer_signature_path']}").status_code == 403
        assert_ok(client.get(f"/api/files/{detail['customer_signature_path']}", headers=admin))
        results.append("checkin/signature-protected-files")

        # Operations report should detect live compliance state.
        ops = assert_ok(client.get("/api/reports/operations", headers=admin)).json()
        assert ops["operational_kpis"]["active_stays"] >= 1
        assert "compliance_score" in ops["operational_kpis"]
        results.append("operations-report")

        # Checkout validations + invoice/payment mix.
        neg = client.put(f"/api/checkins/{checkin_id}/checkout", json={"additional_charges": -1}, headers=admin)
        assert neg.status_code == 400
        checkout = assert_ok(client.put(f"/api/checkins/{checkin_id}/checkout", json={
            "additional_charges": 150, "discount": 50, "deposit_refunded": 0, "payment_mode": "paytm",
        }, headers=admin)).json()
        assert checkout["success"] is True
        invoice = assert_ok(client.get(f"/api/settings/invoice/{checkin_id}", headers=admin)).json()
        assert invoice["invoice"]["payment_mode"] == "paytm"
        post_room = assert_ok(client.get(f"/api/rooms/{room_id}", headers=admin)).json()
        assert post_room["status"] == "available"
        results.append("checkout/invoice")

        # Booking validation and reporting route smoke checks.
        booking_bad = client.post("/api/bookings", json={
            "guest_name": "Book Bad", "guest_phone": "9000000002", "room_type": "ac",
            "rooms_count": 1, "checkin_date": now.date().isoformat(),
            "checkout_date": (now.date() + timedelta(days=1)).isoformat(),
            "adults": 1, "children": 0, "tariff_per_night": 1350,
            "advance_amount": 100, "advance_payment_mode": "badmode",
        }, headers=admin)
        assert booking_bad.status_code == 400
        booking_good = assert_ok(client.post("/api/bookings", json={
            "guest_name": "Book Good", "guest_phone": "9000000003", "room_type": "ac",
            "rooms_count": 1, "checkin_date": now.date().isoformat(),
            "checkout_date": (now.date() + timedelta(days=1)).isoformat(),
            "adults": 1, "children": 0, "tariff_per_night": 1350,
            "advance_amount": 100, "advance_payment_mode": "upi",
        }, headers=admin), expected=201).json()
        assert booking_good["advance_payment_mode"] == "upi"
        assert_ok(client.get("/api/bookings", headers=admin))
        payment_methods = assert_ok(client.get("/api/reports/payment-methods?period=month", headers=admin)).json()
        assert any(m["payment_mode"] == "paytm" and m["amount"] > 0 for m in payment_methods["by_method"])
        assert payment_methods["signature_capture_by_staff"]
        assert_ok(client.get("/api/reports/export?report=payments&format=xlsx", headers=admin))
        assert_ok(client.get("/api/reports/revenue", headers=admin))
        assert_ok(client.get("/api/reports/occupancy", headers=admin))
        assert_ok(client.get("/api/alerts/stats", headers=admin))
        results.append("bookings/reports/alerts")

    print("QA AUTOMATION PASSED:")
    for item in results:
        print(f" - {item}")


if __name__ == "__main__":
    run()
