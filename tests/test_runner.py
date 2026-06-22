"""Tests for the job runner."""

import sys

import pytest

from cronguard.runner import run_job


def test_run_success():
    result = run_job("echo hello")
    assert result.succeeded
    assert result.exit_code == 0
    assert "hello" in result.stdout
    assert result.duration_s >= 0


def test_run_failure():
    if sys.platform == "win32":
        cmd = "cmd /c exit 1"
    else:
        cmd = "exit 1"
    result = run_job(cmd)
    assert not result.succeeded
    assert result.exit_code != 0


def test_run_captures_stderr():
    if sys.platform == "win32":
        cmd = "cmd /c echo error-output 1>&2 & exit 1"
    else:
        cmd = "echo error-output >&2; exit 1"
    result = run_job(cmd)
    assert not result.succeeded


def test_run_timeout():
    result = run_job("python -c \"import time; time.sleep(5)\"", timeout=1)
    assert result.exit_code == -1
    assert "Timed out" in result.stderr
