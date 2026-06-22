# cronguard

Validate cron job business outcomes beyond exit codes.

Your backup script exits 0. But did it actually write a file? Did the sync job insert any rows? Did the cleanup leave anything behind? `cronguard` wraps any shell command and evaluates configurable assertions against live system state after each run — and alerts you when a job "succeeds" but produces nothing useful.

## Why

Cron monitoring tools watch heartbeats. They tell you the job ran and exited cleanly. What they don't tell you: the ETL wrote zero rows because the source API was down. The backup skipped because a lock file was stuck. The cleanup script matched nothing because the path drifted.

`cronguard` runs your job, then interrogates your system directly:

- **SQL assertions** — query your database, check row counts, verify the data actually landed
- **HTTP assertions** — hit an endpoint, check status, optionally inspect a JSON field
- **File freshness** — confirm a file exists and was written within N seconds
- **Command assertions** — run any shell check, match stdout against a pattern

All results are logged to SQLite. Failures alert via Telegram, Slack, or any HTTP webhook.

## Install

```bash
pip install cronguard
# For PostgreSQL support:
pip install "cronguard[postgres]"
```

## Setup

Create a `cronguard.yaml` in your project:

```yaml
jobs:
  nightly-backup:
    command: "./scripts/backup.sh"
    timeout: 300
    assert:
      - name: backup-file-written
        type: file_newer_than
        path: /var/backups/app/latest.tar.gz
        max_age_seconds: 3600

      - name: backup-logged
        type: sql
        dsn: "sqlite:///app.db"
        query: "SELECT COUNT(*) FROM backup_runs WHERE created_at > datetime('now', '-1 hour')"
        min: 1

  sync-orders:
    command: "python sync/pull_orders.py"
    assert:
      - name: orders-landed
        type: sql
        dsn: "postgresql://app:pass@localhost/mydb"
        query: "SELECT COUNT(*) FROM orders WHERE synced_at > NOW() - INTERVAL '10 minutes'"
        min: 1

      - name: api-healthy
        type: http
        url: "https://api.example.com/health"
        status: 200

alerts:
  channels:
    - type: telegram
      token: "${TELEGRAM_BOT_TOKEN}"
      chat_id: "${TELEGRAM_CHAT_ID}"
```

## Usage

```bash
# Run a job and validate its assertions
cronguard run nightly-backup

# Check current status of all jobs (last run result)
cronguard status

# View run history
cronguard history
cronguard history nightly-backup -n 50

# Evaluate assertions without running the job
cronguard check sync-orders

# Use a non-default config
cronguard -c /etc/myapp/cronguard.yaml run nightly-backup
```

**Exit codes:** `0` = job + all assertions passed. `1` = job failed or at least one assertion failed. `2` = config/usage error.

## Assertion types

### `sql`
```yaml
- type: sql
  name: rows-written
  dsn: "sqlite:///app.db"       # or postgresql://...
  query: "SELECT COUNT(*) FROM synced_rows WHERE created_at > datetime('now', '-5 minutes')"
  min: 1        # at least N
  max: 10000    # at most N
  equals: 42    # exactly N
  gt: 0         # strictly greater than
  lt: 1000      # strictly less than
```

### `http`
```yaml
- type: http
  name: api-ok
  url: "https://example.com/health"
  status: 200
  json_path: "data.count"   # optional: traverse response JSON
  min: 1                    # then check numeric value
```

### `file_newer_than`
```yaml
- type: file_newer_than
  name: backup-written
  path: /var/backups/app/latest.tar.gz
  max_age_seconds: 3600
```

### `command`
```yaml
- type: command
  name: no-stale-locks
  command: "find /tmp -name '*.lock' -mmin +60 | wc -l"
  stdout_matches: "^0$"
  expect_exit_code: 0
```

## Replacing crontab entries

```
# Before
0 2 * * * /opt/app/scripts/backup.sh

# After
0 2 * * * cronguard run nightly-backup
```

## How it works

1. Executes your job command via the shell, capturing stdout, stderr, exit code, and duration.
2. Evaluates each assertion by connecting directly to the relevant system (database, HTTP endpoint, filesystem, shell).
3. Records the complete run — job result + all assertion outcomes — to a local SQLite database.
4. If any assertion fails (or the job itself fails), dispatches alerts to configured channels.

## License

MIT
