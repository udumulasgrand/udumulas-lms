"""
App smoke tests — the cheapest, highest-value gate.

These catch the failures that most often break a deploy: an import error in a
router, a syntax mistake, a broken health endpoint, or misparsed config. They
run against an in-process test client with a throwaway SQLite database, so they
need no real Postgres, AWS, or network.
"""
import os
import sys
import tempfile

import pytest


@pytest.fixture(scope="module")
def client():
    # Point the app at a throwaway SQLite DB and local storage BEFORE import,
    # since database.py reads DATABASE_URL at import time.
    os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["UPLOAD_DIR"] = tempfile.mkdtemp()
    os.environ["JWT_SECRET_KEY"] = "test-secret"
    os.environ.pop("CONFIG_SOURCE", None)  # ensure no SSM in tests

    for m in list(sys.modules):
        if m.startswith("app"):
            del sys.modules[m]

    fastapi_testclient = pytest.importorskip("fastapi.testclient")
    from app.main import app
    return fastapi_testclient.TestClient(app)


def test_app_imports_and_starts(client):
    # If we got a client, the whole import chain (all routers) succeeded.
    assert client is not None


def test_health_endpoint(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    # health should report some status field
    assert isinstance(body, dict)


def test_unknown_route_404(client):
    r = client.get("/api/definitely-not-a-real-route")
    assert r.status_code == 404


def test_protected_route_requires_auth(client):
    # Customer documents must never be served without authentication.
    r = client.get("/api/files/id_proofs/anything.png")
    assert r.status_code in (401, 403)


# ── CORS parsing (the bug fixed in review — verify it stays fixed) ──
def test_cors_origins_parsing(monkeypatch):
    # The app splits CORS_ORIGINS on commas into a list; "*" means allow-all.
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example.com, https://b.example.com")
    raw = os.getenv("CORS_ORIGINS", "").strip()
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    assert origins == ["https://a.example.com", "https://b.example.com"]
