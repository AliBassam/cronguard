"""SQLite-backed run history store."""

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path("cronguard.db")


@dataclass
class RunRecord:
    id: int
    job_name: str
    started_at: float
    duration_s: float
    exit_code: int
    assertions_json: str
    passed: bool

    @property
    def assertions(self) -> list[dict]:
        return json.loads(self.assertions_json)

    @property
    def started_at_iso(self) -> str:
        import datetime
        return datetime.datetime.fromtimestamp(self.started_at).isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path: Path | None = None):
        self._path = db_path or Path("cronguard.db")
        self._conn = sqlite3.connect(self._path)
        self._migrate()

    def _migrate(self) -> None:
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                job_name        TEXT NOT NULL,
                started_at      REAL NOT NULL,
                duration_s      REAL NOT NULL,
                exit_code       INTEGER NOT NULL,
                assertions_json TEXT NOT NULL,
                passed          INTEGER NOT NULL
            )
        """)
        self._conn.commit()

    def save_run(
        self,
        job_name: str,
        started_at: float,
        duration_s: float,
        exit_code: int,
        assertions: list[dict[str, Any]],
        passed: bool,
    ) -> int:
        cur = self._conn.execute(
            """
            INSERT INTO runs (job_name, started_at, duration_s, exit_code, assertions_json, passed)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (job_name, started_at, duration_s, exit_code, json.dumps(assertions), int(passed)),
        )
        self._conn.commit()
        return cur.lastrowid

    def latest_runs(self, job_name: str | None = None, limit: int = 20) -> list[RunRecord]:
        if job_name:
            cur = self._conn.execute(
                "SELECT id, job_name, started_at, duration_s, exit_code, assertions_json, passed "
                "FROM runs WHERE job_name = ? ORDER BY started_at DESC LIMIT ?",
                (job_name, limit),
            )
        else:
            cur = self._conn.execute(
                "SELECT id, job_name, started_at, duration_s, exit_code, assertions_json, passed "
                "FROM runs ORDER BY started_at DESC LIMIT ?",
                (limit,),
            )
        return [RunRecord(*row[:6], bool(row[6])) for row in cur.fetchall()]

    def last_run(self, job_name: str) -> RunRecord | None:
        cur = self._conn.execute(
            "SELECT id, job_name, started_at, duration_s, exit_code, assertions_json, passed "
            "FROM runs WHERE job_name = ? ORDER BY started_at DESC LIMIT 1",
            (job_name,),
        )
        row = cur.fetchone()
        return RunRecord(*row[:6], bool(row[6])) if row else None

    def close(self) -> None:
        self._conn.close()
