"""CLI entry point for cronguard."""

import argparse
import sys
from pathlib import Path

from .assertions import evaluate
from .config import load_config
from .runner import run_job
from .store import Store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cronguard",
        description="Validate cron job business outcomes beyond exit codes.",
    )
    parser.add_argument("-c", "--config", metavar="PATH", help="Path to cronguard.yaml")
    parser.add_argument("-d", "--db", metavar="PATH", help="Path to SQLite DB (default: cronguard.db)")

    subparsers = parser.add_subparsers(dest="command")

    # run
    run_parser = subparsers.add_parser("run", help="Execute a job and validate its assertions")
    run_parser.add_argument("job", help="Job name defined in cronguard.yaml")
    run_parser.add_argument("--dry-run", action="store_true", help="Skip command execution, only evaluate assertions")

    # status
    subparsers.add_parser("status", help="Show last run status for all jobs")

    # history
    hist_parser = subparsers.add_parser("history", help="Show run history")
    hist_parser.add_argument("job", nargs="?", help="Filter by job name")
    hist_parser.add_argument("-n", "--limit", type=int, default=20, metavar="N")

    # check
    check_parser = subparsers.add_parser("check", help="Evaluate assertions for a job without running it")
    check_parser.add_argument("job", help="Job name")

    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    cfg_path = Path(args.config) if args.config else None
    db_path = Path(args.db) if args.db else None

    try:
        config = load_config(cfg_path)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    store = Store(db_path)

    try:
        if args.command == "run":
            return cmd_run(args, config, store)
        elif args.command == "status":
            return cmd_status(config, store)
        elif args.command == "history":
            return cmd_history(args, store)
        elif args.command == "check":
            return cmd_check(args, config)
    finally:
        store.close()

    return 0


def cmd_run(args, config: dict, store: Store) -> int:
    job_name = args.job
    jobs = config["jobs"]
    if job_name not in jobs:
        print(f"error: job '{job_name}' not defined in config", file=sys.stderr)
        return 2

    job = jobs[job_name]
    command = job["command"]
    timeout = job.get("timeout")
    alert_cfg = config.get("alerts", {})

    print(f"[cronguard] Running: {job_name}")
    print(f"  command: {command}")

    if args.dry_run:
        run_result = None
        print("  (dry-run: skipping command execution)")
        exit_code = 0
        duration_s = 0.0
        started_at = 0.0
    else:
        run_result = run_job(command, timeout=timeout)
        exit_code = run_result.exit_code
        duration_s = run_result.duration_s
        started_at = run_result.started_at
        status_icon = "✓" if run_result.succeeded else "✗"
        print(f"  exit={exit_code} duration={duration_s}s {status_icon}")
        if run_result.stdout:
            print(f"  stdout: {run_result.stdout[:300]}")
        if not run_result.succeeded:
            print(f"  stderr: {run_result.stderr[:300]}")

    # Evaluate assertions
    assertion_results = []
    all_passed = True
    for assertion in job.get("assert", []):
        result = evaluate(assertion)
        assertion_results.append({
            "name": result.name,
            "type": result.assertion_type,
            "passed": result.passed,
            "detail": result.detail,
        })
        icon = "✓" if result.passed else "✗"
        print(f"  [{icon}] {result.name}: {result.detail}")
        if not result.passed:
            all_passed = False

    overall_passed = (exit_code == 0 or args.dry_run) and all_passed

    if not args.dry_run:
        store.save_run(
            job_name=job_name,
            started_at=started_at,
            duration_s=duration_s,
            exit_code=exit_code,
            assertions=assertion_results,
            passed=overall_passed,
        )

    if not overall_passed:
        failures = [a for a in assertion_results if not a["passed"]]
        if exit_code != 0 and not args.dry_run:
            failures.insert(0, {
                "name": "exit_code",
                "type": "process",
                "passed": False,
                "detail": f"Exit code {exit_code}",
            })
        from .alerts import send_alert
        send_alert(alert_cfg, job_name, failures)
        print(f"\n[cronguard] FAILED — {len(failures)} issue(s)")
        return 1

    print(f"\n[cronguard] PASSED")
    return 0


def cmd_status(config: dict, store: Store) -> int:
    jobs = config["jobs"]
    print(f"{'JOB':<30} {'LAST RUN':<22} {'RESULT':<8} {'DURATION':>10}")
    print("-" * 75)
    for job_name in jobs:
        rec = store.last_run(job_name)
        if rec is None:
            print(f"{job_name:<30} {'never':<22} {'—':<8}")
        else:
            result = "PASS" if rec.passed else "FAIL"
            print(f"{job_name:<30} {rec.started_at_iso:<22} {result:<8} {rec.duration_s:>8.1f}s")
    return 0


def cmd_history(args, store: Store) -> int:
    records = store.latest_runs(job_name=getattr(args, "job", None), limit=args.limit)
    if not records:
        print("No runs recorded.")
        return 0

    print(f"{'ID':>5} {'JOB':<28} {'STARTED':<22} {'EXIT':>5} {'RESULT':<6} {'DUR':>8}")
    print("-" * 80)
    for rec in records:
        result = "PASS" if rec.passed else "FAIL"
        print(f"{rec.id:>5} {rec.job_name:<28} {rec.started_at_iso:<22} {rec.exit_code:>5} {result:<6} {rec.duration_s:>6.1f}s")
    return 0


def cmd_check(args, config: dict) -> int:
    job_name = args.job
    jobs = config["jobs"]
    if job_name not in jobs:
        print(f"error: job '{job_name}' not defined", file=sys.stderr)
        return 2

    job = jobs[job_name]
    assertions = job.get("assert", [])
    if not assertions:
        print(f"No assertions defined for '{job_name}'")
        return 0

    all_passed = True
    for assertion in assertions:
        result = evaluate(assertion)
        icon = "✓" if result.passed else "✗"
        print(f"[{icon}] {result.name}: {result.detail}")
        if not result.passed:
            all_passed = False

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
