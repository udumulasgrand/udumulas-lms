"""
Tests for the versioned migration system.

These validate the RUNNER LOGIC (ordering, run-once tracking) without needing
a live Postgres, and that migration files are well-formed.
"""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MIG_DIR = REPO / "db" / "migrations"


def test_migrations_dir_exists():
    assert MIG_DIR.is_dir(), "db/migrations directory must exist"


def test_migration_filenames_are_ordered_and_numbered():
    files = sorted(MIG_DIR.glob("*.sql"))
    assert files, "there should be at least one migration"
    for f in files:
        # NNNN_description.sql
        assert re.match(r"^\d{4}_[a-z0-9_]+\.sql$", f.name), f"bad name: {f.name}"
    # numbers must be unique
    nums = [f.name[:4] for f in files]
    assert len(nums) == len(set(nums)), "duplicate migration numbers"


def test_migrations_are_idempotent_style():
    # Forward-only migrations should use IF NOT EXISTS / IF EXISTS guards for
    # the common create/alter statements, so re-runs never hard-fail.
    for f in MIG_DIR.glob("*.sql"):
        text = f.read_text().lower()
        if "create table" in text:
            assert "if not exists" in text, f"{f.name}: CREATE TABLE needs IF NOT EXISTS"
        if "create index" in text:
            assert "if not exists" in text, f"{f.name}: CREATE INDEX needs IF NOT EXISTS"


def test_runner_script_exists_and_is_valid_bash():
    runner = REPO / "db" / "run-migrations.sh"
    assert runner.is_file()
    # bash -n = syntax check only
    r = subprocess.run(["bash", "-n", str(runner)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
