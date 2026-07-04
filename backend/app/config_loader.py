"""
Runtime config loader.

In production, secrets (DATABASE_URL, JWT_SECRET_KEY, DEFAULT_ADMIN_PASSWORD,
ANTHROPIC_API_KEY) live in AWS SSM Parameter Store, NOT in the container's
environment or image. This module fetches them at startup and injects them into
os.environ BEFORE the rest of the app reads them, so no other code needs to
change — database.py and main.py keep calling os.getenv(...) as before.

Activation is opt-in and safe:
  • If CONFIG_SOURCE=ssm and SSM_PREFIX is set, parameters under that prefix are
    loaded from Parameter Store (using the instance IAM role — no keys needed).
  • Otherwise (local dev, or CONFIG_SOURCE unset) this is a no-op and the app
    uses whatever is already in the environment / .env, exactly like today.

An existing environment variable is never overwritten, so you can still
override any single value locally for debugging.
"""
from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


def load_config() -> None:
    """Populate os.environ from SSM Parameter Store if configured. No-op otherwise."""
    if os.getenv("CONFIG_SOURCE", "env").strip().lower() != "ssm":
        return

    prefix = os.getenv("SSM_PREFIX", "").strip()
    if not prefix:
        logger.warning("CONFIG_SOURCE=ssm but SSM_PREFIX is empty; skipping SSM load.")
        return

    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")

    try:
        import boto3
    except ImportError:
        logger.error("CONFIG_SOURCE=ssm but boto3 is not installed; cannot load secrets.")
        return

    client = boto3.client("ssm", region_name=region) if region else boto3.client("ssm")

    loaded = 0
    try:
        paginator = client.get_paginator("get_parameters_by_path")
        for page in paginator.paginate(
            Path=prefix if prefix.endswith("/") else prefix + "/",
            Recursive=True,
            WithDecryption=True,
        ):
            for p in page.get("Parameters", []):
                # Key is the last path segment, e.g. /proj/env/DATABASE_URL -> DATABASE_URL
                key = p["Name"].rsplit("/", 1)[-1]
                # Never clobber an explicitly-set env var (allows local override).
                if key not in os.environ:
                    os.environ[key] = p["Value"]
                    loaded += 1
    except Exception as e:  # pragma: no cover - network/permission errors
        logger.error("Failed to load parameters from SSM (%s): %s", prefix, e)
        return

    logger.info("Loaded %d parameter(s) from SSM prefix %s", loaded, prefix)
