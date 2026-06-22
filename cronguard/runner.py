"""Execute a job command and capture its result."""

import subprocess
import time
from dataclasses import dataclass


@dataclass
class RunResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration_s: float
    started_at: float  # unix timestamp

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0


def run_job(command: str, timeout: int | None = None) -> RunResult:
    started_at = time.time()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        duration_s = time.time() - started_at
        return RunResult(
            command=command,
            exit_code=proc.returncode,
            stdout=proc.stdout.strip(),
            stderr=proc.stderr.strip(),
            duration_s=round(duration_s, 3),
            started_at=started_at,
        )
    except subprocess.TimeoutExpired:
        duration_s = time.time() - started_at
        return RunResult(
            command=command,
            exit_code=-1,
            stdout="",
            stderr=f"Timed out after {timeout}s",
            duration_s=round(duration_s, 3),
            started_at=started_at,
        )
