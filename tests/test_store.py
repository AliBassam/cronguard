"""Tests for the SQLite run history store."""

import time

import pytest

from cronguard.store import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.db")
    yield s
    s.close()


def test_save_and_retrieve(store):
    run_id = store.save_run(
        job_name="my-job",
        started_at=time.time(),
        duration_s=1.23,
        exit_code=0,
        assertions=[{"name": "check", "type": "sql", "passed": True, "detail": "OK"}],
        passed=True,
    )
    assert run_id == 1

    rec = store.last_run("my-job")
    assert rec is not None
    assert rec.job_name == "my-job"
    assert rec.passed is True
    assert rec.exit_code == 0
    assert len(rec.assertions) == 1


def test_no_history_returns_none(store):
    assert store.last_run("nonexistent") is None


def test_latest_runs_ordering(store):
    for i in range(5):
        store.save_run("job", time.time() + i, 1.0, 0, [], True)

    records = store.latest_runs("job", limit=3)
    assert len(records) == 3
    # Should be newest first
    assert records[0].started_at >= records[1].started_at


def test_latest_runs_all_jobs(store):
    store.save_run("job-a", time.time(), 1.0, 0, [], True)
    store.save_run("job-b", time.time(), 2.0, 1, [], False)

    records = store.latest_runs(limit=10)
    names = {r.job_name for r in records}
    assert "job-a" in names
    assert "job-b" in names


def test_failed_run_stored(store):
    store.save_run(
        "backup",
        time.time(),
        5.0,
        0,
        [{"name": "file-check", "type": "file_newer_than", "passed": False, "detail": "File is 7200s old"}],
        passed=False,
    )
    rec = store.last_run("backup")
    assert rec.passed is False
    assert rec.assertions[0]["passed"] is False
