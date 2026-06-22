"""Config loading and validation for cronguard.yaml."""

import os
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG_PATH = Path("cronguard.yaml")


def load_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or Path(os.environ.get("CRONGUARD_CONFIG", DEFAULT_CONFIG_PATH))
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found: {cfg_path}")
    with open(cfg_path) as f:
        data = yaml.safe_load(f)
    _validate(data)
    return data


def _validate(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("Config must be a YAML mapping")
    jobs = data.get("jobs")
    if not jobs or not isinstance(jobs, dict):
        raise ValueError("Config must have a 'jobs' section")
    for job_name, job in jobs.items():
        if "command" not in job:
            raise ValueError(f"Job '{job_name}' missing 'command'")
        for assertion in job.get("assert", []):
            atype = assertion.get("type")
            if atype not in ("sql", "http", "file_newer_than", "command"):
                raise ValueError(
                    f"Job '{job_name}': unknown assertion type '{atype}'. "
                    "Expected: sql, http, file_newer_than, command"
                )
