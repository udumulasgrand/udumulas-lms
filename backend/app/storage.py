"""
Pluggable file storage for customer uploads (ID proofs, signatures, etc.).

Why this exists
---------------
Customer documents are application DATA, not disposable build artifacts. On a
single EC2 box they lived on local disk, which dies with the instance and is
invisible to any second box. In production we store them in Amazon S3, which is
durable, backed up, access-controlled, and shared across every instance and
environment.

Contract (unchanged from the old local-disk code)
-------------------------------------------------
Callers deal only in RELATIVE KEYS like "id_proofs/123_abc.png" or
"signatures/checkin_1_def.png". The database keeps storing exactly those keys,
so no schema or frontend change is needed. This module maps a key to either a
local file or an S3 object depending on STORAGE_BACKEND.

Environment
-----------
STORAGE_BACKEND = "local" (default) | "s3"
UPLOAD_DIR      = local base dir when backend=local (default "./uploads")

# S3 settings (when STORAGE_BACKEND=s3):
S3_BUCKET       = bucket name (required)
S3_PREFIX       = optional key prefix inside the bucket, e.g. "prod/" or "staging/"
AWS_REGION      = e.g. "us-east-1"
# Credentials come from the instance IAM role (preferred) or the standard
# AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY env vars. Do NOT hard-code keys.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


class StorageError(Exception):
    """Raised when a storage operation fails."""


def _backend() -> str:
    return os.getenv("STORAGE_BACKEND", "local").strip().lower()


# ── Key hygiene ─────────────────────────────────────────────────────
def _clean_key(key: str) -> str:
    """Normalize a relative key and refuse path traversal."""
    normalized = key.replace("\\", "/").lstrip("/")
    if ".." in Path(normalized).parts:
        raise StorageError("Invalid storage key")
    return normalized


# ── Local backend ───────────────────────────────────────────────────
def _local_base() -> Path:
    return Path(os.getenv("UPLOAD_DIR", "./uploads")).resolve()


def _local_save(key: str, content: bytes) -> str:
    base = _local_base()
    target = (base / key).resolve()
    # Ensure the resolved path stays within the base dir.
    try:
        target.relative_to(base)
    except ValueError:
        raise StorageError("Invalid storage key")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(target, "wb") as f:
            f.write(content)
    except OSError as e:
        raise StorageError(f"Could not write file: {e}")
    return key


def _local_read(key: str) -> bytes:
    base = _local_base()
    target = (base / key).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise StorageError("Invalid storage key")
    if not target.exists() or not target.is_file():
        raise StorageError("File not found")
    return target.read_bytes()


def _local_delete(key: str) -> None:
    base = _local_base()
    target = (base / key).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass


# ── S3 backend ──────────────────────────────────────────────────────
_s3_client = None


def _s3():
    """Lazily create a boto3 S3 client so boto3 is only needed when used."""
    global _s3_client
    if _s3_client is None:
        try:
            import boto3  # imported lazily
        except ImportError as e:
            raise StorageError(
                "STORAGE_BACKEND=s3 but boto3 is not installed. "
                "Add boto3 to requirements.txt."
            ) from e
        region = os.getenv("AWS_REGION")
        _s3_client = boto3.client("s3", region_name=region) if region else boto3.client("s3")
    return _s3_client


def _s3_bucket() -> str:
    bucket = os.getenv("S3_BUCKET")
    if not bucket:
        raise StorageError("STORAGE_BACKEND=s3 but S3_BUCKET is not set")
    return bucket


def _s3_full_key(key: str) -> str:
    prefix = os.getenv("S3_PREFIX", "").strip().lstrip("/")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    return f"{prefix}{key}"


def _guess_content_type(key: str) -> str:
    ext = os.path.splitext(key)[1].lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".pdf": "application/pdf",
    }.get(ext, "application/octet-stream")


def _s3_save(key: str, content: bytes) -> str:
    try:
        _s3().put_object(
            Bucket=_s3_bucket(),
            Key=_s3_full_key(key),
            Body=content,
            ContentType=_guess_content_type(key),
            # Bucket-level encryption is also enforced; this is belt-and-braces.
            ServerSideEncryption="AES256",
        )
    except Exception as e:  # boto ClientError etc.
        raise StorageError(f"Could not upload to S3: {e}")
    return key


def _s3_read(key: str) -> bytes:
    try:
        resp = _s3().get_object(Bucket=_s3_bucket(), Key=_s3_full_key(key))
        return resp["Body"].read()
    except Exception as e:
        raise StorageError("File not found") from e


def _s3_delete(key: str) -> None:
    try:
        _s3().delete_object(Bucket=_s3_bucket(), Key=_s3_full_key(key))
    except Exception:
        pass


# ── Public API ──────────────────────────────────────────────────────
def save_bytes(key: str, content: bytes) -> str:
    """Store raw bytes under a relative key. Returns the key (unchanged)."""
    key = _clean_key(key)
    if _backend() == "s3":
        return _s3_save(key, content)
    return _local_save(key, content)


def read_bytes(key: str) -> bytes:
    """Return the bytes stored under a relative key. Raises StorageError if absent."""
    key = _clean_key(key)
    if _backend() == "s3":
        return _s3_read(key)
    return _local_read(key)


def delete(key: str) -> None:
    """Best-effort delete. Never raises."""
    try:
        key = _clean_key(key)
    except StorageError:
        return
    if _backend() == "s3":
        _s3_delete(key)
    else:
        _local_delete(key)


def content_type_for(key: str) -> str:
    """Public helper for routers serving files."""
    return _guess_content_type(key)


def backend_name() -> str:
    return _backend()
