"""Assertion engine — evaluate post-run conditions against live system state."""

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class AssertionResult:
    name: str
    assertion_type: str
    passed: bool
    detail: str


def evaluate(assertion: dict[str, Any]) -> AssertionResult:
    atype = assertion["type"]
    name = assertion.get("name", atype)
    try:
        if atype == "sql":
            return _assert_sql(name, assertion)
        elif atype == "http":
            return _assert_http(name, assertion)
        elif atype == "file_newer_than":
            return _assert_file_newer_than(name, assertion)
        elif atype == "command":
            return _assert_command(name, assertion)
        else:
            return AssertionResult(name, atype, False, f"Unknown assertion type: {atype}")
    except Exception as exc:
        return AssertionResult(name, atype, False, f"Error: {exc}")


def _assert_sql(name: str, assertion: dict) -> AssertionResult:
    """Run a SQL query and check the scalar result against a condition.

    Requires: dsn, query, and one of: min, max, equals, gt, lt.
    Supports SQLite (sqlite:///path) and PostgreSQL (postgresql://...) DSNs.
    """
    dsn: str = assertion["dsn"]
    query: str = assertion["query"]

    if dsn.startswith("sqlite:///"):
        import sqlite3
        db_path = dsn[len("sqlite:///"):]
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.execute(query)
            row = cursor.fetchone()
        finally:
            conn.close()
        value = row[0] if row else None
    else:
        try:
            import psycopg2
        except ImportError:
            return AssertionResult(name, "sql", False, "psycopg2 not installed; run: pip install psycopg2-binary")
        conn = psycopg2.connect(dsn)
        try:
            with conn.cursor() as cur:
                cur.execute(query)
                row = cur.fetchone()
        finally:
            conn.close()
        value = row[0] if row else None

    return _check_numeric(name, "sql", value, assertion)


def _assert_http(name: str, assertion: dict) -> AssertionResult:
    """GET a URL and optionally check status code and/or a JSON field value."""
    import urllib.request
    import json as json_mod

    url: str = assertion["url"]
    expected_status: int = assertion.get("status", 200)
    json_path: str | None = assertion.get("json_path")  # e.g. "data.count"

    req = urllib.request.Request(url, headers={"User-Agent": "cronguard/0.1"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        status = resp.status
        body = resp.read().decode()

    if status != expected_status:
        return AssertionResult(name, "http", False, f"HTTP {status} != expected {expected_status}")

    if json_path:
        data = json_mod.loads(body)
        value = _json_path_get(data, json_path)
        return _check_numeric(name, "http", value, assertion)

    return AssertionResult(name, "http", True, f"HTTP {status} OK")


def _assert_file_newer_than(name: str, assertion: dict) -> AssertionResult:
    """Check that a file exists and was modified within the last N seconds."""
    path = Path(assertion["path"])
    max_age_s: int = assertion["max_age_seconds"]

    if not path.exists():
        return AssertionResult(name, "file_newer_than", False, f"File not found: {path}")

    age_s = time.time() - path.stat().st_mtime
    if age_s > max_age_s:
        return AssertionResult(
            name, "file_newer_than", False,
            f"{path} is {int(age_s)}s old; max allowed: {max_age_s}s"
        )
    return AssertionResult(name, "file_newer_than", True, f"{path} is {int(age_s)}s old (OK)")


def _assert_command(name: str, assertion: dict) -> AssertionResult:
    """Run a shell command; assert its exit code == 0 (or a custom check)."""
    command: str = assertion["command"]
    expect_exit: int = assertion.get("expect_exit_code", 0)

    proc = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
    if proc.returncode != expect_exit:
        return AssertionResult(
            name, "command", False,
            f"Exit {proc.returncode} != expected {expect_exit}. stderr: {proc.stderr.strip()[:200]}"
        )

    # Optionally match stdout against a regex
    pattern = assertion.get("stdout_matches")
    if pattern:
        import re
        if not re.search(pattern, proc.stdout):
            return AssertionResult(
                name, "command", False,
                f"stdout did not match pattern /{pattern}/. Got: {proc.stdout.strip()[:200]}"
            )

    return AssertionResult(name, "command", True, f"Exit {proc.returncode}, stdout: {proc.stdout.strip()[:100]}")


# ── helpers ──────────────────────────────────────────────────────────────────

def _check_numeric(name: str, atype: str, value: Any, assertion: dict) -> AssertionResult:
    """Check a scalar value against min/max/equals/gt/lt constraints."""
    if value is None:
        return AssertionResult(name, atype, False, "Query returned no rows")

    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return AssertionResult(name, atype, False, f"Non-numeric result: {value!r}")

    if "equals" in assertion and numeric != assertion["equals"]:
        return AssertionResult(name, atype, False, f"Value {numeric} != expected {assertion['equals']}")
    if "min" in assertion and numeric < assertion["min"]:
        return AssertionResult(name, atype, False, f"Value {numeric} < min {assertion['min']}")
    if "max" in assertion and numeric > assertion["max"]:
        return AssertionResult(name, atype, False, f"Value {numeric} > max {assertion['max']}")
    if "gt" in assertion and numeric <= assertion["gt"]:
        return AssertionResult(name, atype, False, f"Value {numeric} not > {assertion['gt']}")
    if "lt" in assertion and numeric >= assertion["lt"]:
        return AssertionResult(name, atype, False, f"Value {numeric} not < {assertion['lt']}")

    return AssertionResult(name, atype, True, f"Value {numeric} OK")


def _json_path_get(data: Any, path: str) -> Any:
    """Traverse dot-separated keys/indices: 'data.items.0.count'."""
    parts = path.split(".")
    cur = data
    for part in parts:
        if isinstance(cur, dict):
            cur = cur[part]
        elif isinstance(cur, list):
            cur = cur[int(part)]
        else:
            raise KeyError(f"Cannot traverse {type(cur).__name__} with key '{part}'")
    return cur
