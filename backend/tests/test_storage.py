"""
Tests for the pluggable storage layer (backend/app/storage.py).

Covers both backends:
  • local  — real temp-dir round-trips
  • s3     — against moto's mocked S3 (no real AWS)

Storage handles customer KYC documents (ID proofs, signatures), so these are
the highest-value tests in the suite: a regression here means lost or leaked
customer documents.
"""
import importlib
import os
import sys

import pytest


@pytest.fixture
def local_storage(tmp_path, monkeypatch):
    """Fresh storage module configured for the local backend in a temp dir."""
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    for m in list(sys.modules):
        if m == "app.storage":
            del sys.modules[m]
    import app.storage as storage
    importlib.reload(storage)
    return storage


# ── Local backend ───────────────────────────────────────────────────
def test_local_save_and_read_roundtrip(local_storage):
    key = local_storage.save_bytes("id_proofs/cust1.png", b"PNGDATA")
    assert key == "id_proofs/cust1.png"
    assert local_storage.read_bytes("id_proofs/cust1.png") == b"PNGDATA"


def test_local_save_creates_nested_dirs(local_storage):
    local_storage.save_bytes("signatures/deep/nested/sig.png", b"x")
    assert local_storage.read_bytes("signatures/deep/nested/sig.png") == b"x"


def test_local_delete(local_storage):
    local_storage.save_bytes("id_proofs/gone.png", b"x")
    local_storage.delete("id_proofs/gone.png")
    with pytest.raises(local_storage.StorageError):
        local_storage.read_bytes("id_proofs/gone.png")


def test_local_read_missing_raises(local_storage):
    with pytest.raises(local_storage.StorageError):
        local_storage.read_bytes("id_proofs/never.png")


def test_delete_missing_is_silent(local_storage):
    # delete() is best-effort and must never raise.
    local_storage.delete("id_proofs/never.png")


@pytest.mark.parametrize("bad_key", [
    "../../etc/passwd",
    "id_proofs/../../secret",
    "..\\..\\windows",
])
def test_path_traversal_blocked_on_save(local_storage, bad_key):
    with pytest.raises(local_storage.StorageError):
        local_storage.save_bytes(bad_key, b"x")


def test_path_traversal_blocked_on_read(local_storage):
    with pytest.raises(local_storage.StorageError):
        local_storage.read_bytes("../../etc/passwd")


@pytest.mark.parametrize("key,expected", [
    ("a/b.png", "image/png"),
    ("a/b.jpg", "image/jpeg"),
    ("a/b.jpeg", "image/jpeg"),
    ("a/b.pdf", "application/pdf"),
    ("a/b.bin", "application/octet-stream"),
])
def test_content_type_detection(local_storage, key, expected):
    assert local_storage.content_type_for(key) == expected


# ── S3 backend (moto-mocked) ────────────────────────────────────────
@pytest.fixture
def s3_storage(monkeypatch):
    moto = pytest.importorskip("moto")
    boto3 = pytest.importorskip("boto3")
    from moto import mock_aws

    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET", "test-uploads")
    monkeypatch.setenv("S3_PREFIX", "prod/")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="test-uploads")
        for m in list(sys.modules):
            if m == "app.storage":
                del sys.modules[m]
        import app.storage as storage
        importlib.reload(storage)
        # reset cached client so it binds to the mocked session
        storage._s3_client = None
        yield storage


def test_s3_save_read_roundtrip(s3_storage):
    key = s3_storage.save_bytes("id_proofs/c9.png", b"S3BYTES")
    assert key == "id_proofs/c9.png"
    assert s3_storage.read_bytes("id_proofs/c9.png") == b"S3BYTES"


def test_s3_prefix_applied(s3_storage):
    import boto3
    s3_storage.save_bytes("signatures/s1.png", b"z")
    # The object should live under the prefixed key.
    objs = boto3.client("s3", region_name="us-east-1").list_objects_v2(Bucket="test-uploads")
    keys = [o["Key"] for o in objs.get("Contents", [])]
    assert "prod/signatures/s1.png" in keys


def test_s3_read_missing_raises(s3_storage):
    with pytest.raises(s3_storage.StorageError):
        s3_storage.read_bytes("id_proofs/missing.png")


def test_s3_delete(s3_storage):
    s3_storage.save_bytes("id_proofs/del.png", b"z")
    s3_storage.delete("id_proofs/del.png")
    with pytest.raises(s3_storage.StorageError):
        s3_storage.read_bytes("id_proofs/del.png")


def test_s3_missing_bucket_raises(monkeypatch, s3_storage):
    monkeypatch.delenv("S3_BUCKET", raising=False)
    with pytest.raises(s3_storage.StorageError):
        s3_storage.save_bytes("id_proofs/x.png", b"z")
