"""
Tests for the runtime config loader (backend/app/config_loader.py).

The loader pulls secrets from AWS SSM Parameter Store into os.environ at
startup. These tests verify:
  • it is a no-op in local dev (CONFIG_SOURCE unset)
  • it loads parameters when configured
  • it never clobbers a pre-set env var (local override wins)
  • it uses decryption for SecureString params
"""
import importlib
import sys

import pytest


def _fresh_loader():
    for m in list(sys.modules):
        if m == "app.config_loader":
            del sys.modules[m]
    import app.config_loader as cl
    importlib.reload(cl)
    return cl


def test_noop_when_config_source_unset(monkeypatch):
    monkeypatch.delenv("CONFIG_SOURCE", raising=False)
    cl = _fresh_loader()
    # Must not raise and must not require boto3.
    cl.load_config()


def test_noop_when_prefix_missing(monkeypatch):
    monkeypatch.setenv("CONFIG_SOURCE", "ssm")
    monkeypatch.delenv("SSM_PREFIX", raising=False)
    cl = _fresh_loader()
    cl.load_config()  # logs a warning, does nothing


def test_loads_parameters_from_ssm(monkeypatch):
    moto = pytest.importorskip("moto")
    boto3 = pytest.importorskip("boto3")
    from moto import mock_aws

    monkeypatch.setenv("CONFIG_SOURCE", "ssm")
    monkeypatch.setenv("SSM_PREFIX", "/udumulas-lms/staging")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    with mock_aws():
        ssm = boto3.client("ssm", region_name="us-east-1")
        ssm.put_parameter(
            Name="/udumulas-lms/staging/DATABASE_URL",
            Value="postgresql://u:p@rds:5432/db",
            Type="SecureString",
        )
        ssm.put_parameter(
            Name="/udumulas-lms/staging/JWT_SECRET_KEY",
            Value="s3cret",
            Type="SecureString",
        )
        cl = _fresh_loader()
        cl.load_config()

    import os
    assert os.environ["DATABASE_URL"] == "postgresql://u:p@rds:5432/db"
    assert os.environ["JWT_SECRET_KEY"] == "s3cret"


def test_does_not_clobber_preset_env(monkeypatch):
    moto = pytest.importorskip("moto")
    boto3 = pytest.importorskip("boto3")
    from moto import mock_aws

    monkeypatch.setenv("CONFIG_SOURCE", "ssm")
    monkeypatch.setenv("SSM_PREFIX", "/udumulas-lms/staging")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("JWT_SECRET_KEY", "LOCAL_OVERRIDE")

    with mock_aws():
        ssm = boto3.client("ssm", region_name="us-east-1")
        ssm.put_parameter(
            Name="/udumulas-lms/staging/JWT_SECRET_KEY",
            Value="FROM_SSM",
            Type="SecureString",
        )
        cl = _fresh_loader()
        cl.load_config()

    import os
    # The pre-set local value must win.
    assert os.environ["JWT_SECRET_KEY"] == "LOCAL_OVERRIDE"
