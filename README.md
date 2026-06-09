# Hiddify Manager

Reporting tool for a Hiddify admin panel. Fetches users and per-seller server
status (in parallel), aggregates usage stats, keeps a JSON history of runs, and
produces a PDF report with pie, bar and trend (line) charts.

## Project layout

```
config.py            Settings + seller metadata; loads secrets from .env
.env / .env.example  Secrets (base URL + per-seller API keys) — .env is gitignored
main.py              CLI entry point
manage.py            Deprecated shim -> main.py
hiddify/
  api.py             HiddifyClient: HTTP access, parallel server_status fetch
  stats.py           Pure aggregation (users + status -> Report dataclasses)
  history.py         Append-only JSON history (data/history.json)
  charts.py          matplotlib pie / bar / line charts
  report.py          reportlab PDF builder
data/history.json    Per-run snapshots (created on first run)
output/              Generated charts (.png) and reports (.pdf)
```

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in HIDDIFY_BASE_URL and SELLER_KEY_* values
```

## Usage

```bash
python main.py                 # fetch, print summary, save history, charts + PDF
python main.py --no-pdf        # everything except the PDF
python main.py --no-charts     # console + history only (implies --no-pdf)
python main.py --history-only  # rebuild charts/PDF from saved history, no API
python main.py --quiet         # suppress the console breakdown
python main.py --workers 16    # parallelism for server_status calls
python main.py --pdf-path out.pdf
```

## What changed from the original script

- Split the single `manage.py` into a testable package; no logic in import side-effects.
- Secrets moved out of source into `.env` (`config.py` injects per-seller keys).
- Per-seller `server_status` calls now run concurrently (thread pool) instead of
  one-by-one; a failing panel is captured per-seller instead of aborting the run.
- Each run is snapshotted to `data/history.json` for trend analysis.
- Added pie (usage share), bar (usage vs quota) and line charts (aggregate
  usage/remaining, active users, per-seller usage, server CPU/RAM/Disk).
- Added a styled PDF report combining the stats tables and all charts.
- Added a **dedicated detail page per seller**: usage vs cap, traffic
  (today / yesterday / 30-day / all-time), a per-seller usage-trend chart,
  and that seller's active-user table.
