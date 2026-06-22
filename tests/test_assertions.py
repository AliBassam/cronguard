"""Tests for the assertion engine."""

import sqlite3
import tempfile
import time
from pathlib import Path

import pytest

from cronguard.assertions import evaluate


# ── sql ───────────────────────────────────────────────────────────────────────

def _make_db(sql: str) -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    conn = sqlite3.connect(tmp.name)
    conn.executescript(sql)
    conn.close()
    return tmp.name


def test_sql_min_passes():
    db = _make_db("CREATE TABLE t (n INTEGER); INSERT INTO t VALUES (5);")
    result = evaluate({
        "type": "sql", "name": "row-check",
        "dsn": f"sqlite:///{db}", "query": "SELECT n FROM t", "min": 1,
    })
    assert result.passed


def test_sql_min_fails():
    db = _make_db("CREATE TABLE t (n INTEGER); INSERT INTO t VALUES (0);")
    result = evaluate({
        "type": "sql", "name": "row-check",
        "dsn": f"sqlite:///{db}", "query": "SELECT n FROM t", "min": 1,
    })
    assert not result.passed
    assert "0" in result.detail


def test_sql_equals():
    db = _make_db("CREATE TABLE t (n INTEGER); INSERT INTO t VALUES (42);")
    result = evaluate({
        "type": "sql", "name": "exact",
        "dsn": f"sqlite:///{db}", "query": "SELECT n FROM t", "equals": 42,
    })
    assert result.passed


def test_sql_no_rows():
    db = _make_db("CREATE TABLE t (n INTEGER);")
    result = evaluate({
        "type": "sql", "name": "empty",
        "dsn": f"sqlite:///{db}", "query": "SELECT n FROM t", "min": 1,
    })
    assert not result.passed
    assert "no rows" in result.detail.lower()


# ── file_newer_than ───────────────────────────────────────────────────────────

def test_file_newer_than_passes():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"ok")
        path = f.name
    result = evaluate({
        "type": "file_newer_than", "name": "fresh-file",
        "path": path, "max_age_seconds": 60,
    })
    assert result.passed


def test_file_newer_than_fails_old(tmp_path):
    old_file = tmp_path / "old.txt"
    old_file.write_text("old")
    # set mtime to 2 hours ago
    old_time = time.time() - 7200
    import os
    os.utime(old_file, (old_time, old_time))

    result = evaluate({
        "type": "file_newer_than", "name": "old-file",
        "path": str(old_file), "max_age_seconds": 3600,
    })
    assert not result.passed


def test_file_newer_than_missing():
    result = evaluate({
        "type": "file_newer_than", "name": "missing",
        "path": "/nonexistent/path/file.txt", "max_age_seconds": 60,
    })
    assert not result.passed
    assert "not found" in result.detail.lower()


# ── command ───────────────────────────────────────────────────────────────────

def test_command_passes():
    result = evaluate({
        "type": "command", "name": "echo-test",
        "command": "echo hello",
    })
    assert result.passed


def test_command_fails_nonzero():
    result = evaluate({
        "type": "command", "name": "fail-test",
        "command": "exit 1" if __import__("sys").platform != "win32" else "cmd /c exit 1",
    })
    assert not result.passed


def test_command_stdout_match():
    result = evaluate({
        "type": "command", "name": "stdout-match",
        "command": "echo 42",
        "stdout_matches": r"\d+",
    })
    assert result.passed


def test_command_stdout_no_match():
    result = evaluate({
        "type": "command", "name": "stdout-no-match",
        "command": "echo hello",
        "stdout_matches": r"^\d+$",
    })
    assert not result.passed


# ── unknown type ──────────────────────────────────────────────────────────────

def test_unknown_type():
    result = evaluate({"type": "bogus", "name": "bad"})
    assert not result.passed
