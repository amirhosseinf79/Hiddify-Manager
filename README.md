# Hiddify Manager

Reporting tool for a Hiddify admin panel. Fetches users and per-seller server
status (in parallel), aggregates usage stats, keeps a JSON history of runs, and
produces a PDF report with pie, bar and trend (line) charts.

## Project layout

```
config.py                 Settings + panel/seller loader (reads data/sellers.json)
data/sellers.json          Panel config: panels, each with its own base URL,
                            admin ("owner") key, and sellers — gitignored, contains secrets
data/sellers.example.json  Template for sellers.json
main.py                    CLI entry point
manage.py                  Deprecated shim -> main.py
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
cp data/sellers.example.json data/sellers.json   # then fill in real panels/keys/URLs/limits
```

`data/sellers.json` is a list of independent **panels**. Each panel has its
own `base_url`, an `owner` (the name of the seller in that panel whose key
is the panel's global admin key, used to list all of that panel's users),
and a `sellers` list (each with its own API `key`, optional `usage_limit`
and `users_limit`, both default -1 = unlimited). Seller names must be
unique across all panels. The file is gitignored since it contains secrets.

```json
{
  "panels": [
    {
      "name": "Panel-DE",
      "base_url": "https://panel-a.example.com/PROXY/api/v2/admin",
      "owner": "Owner",
      "sellers": [
        {"name": "Owner", "key": "...", "usage_limit": -1, "users_limit": -1},
        {"name": "Nima-DE", "key": "...", "usage_limit": 1000}
      ]
    },
    {
      "name": "Panel-US",
      "base_url": "https://panel-b.example.com/PROXY/api/v2/admin",
      "owner": "Owner-US",
      "sellers": [
        {"name": "Owner-US", "key": "...", "usage_limit": -1, "users_limit": -1},
        {"name": "Nima-US", "key": "...", "usage_limit": 1000}
      ]
    }
  ]
}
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
- Secrets moved out of source into `data/sellers.json` (gitignored); `config.py`
  loads per-seller keys, panel base URLs, and usage/user limits from it.
- Supports multiple independent panels (different base URLs / hosts), each
  with its own admin key — users and server status are fetched per panel
  and merged into one report.
- Per-seller `server_status` calls now run concurrently (thread pool) instead of
  one-by-one; a failing panel is captured per-seller instead of aborting the run.
- Each run is snapshotted to `data/history.json` for trend analysis.
- Added pie (usage share), bar (usage vs quota) and line charts (aggregate
  usage/remaining, active users, per-seller usage, server CPU/RAM/Disk).
- Added a styled PDF report combining the stats tables and all charts.
- Added a **dedicated detail page per seller**: usage vs cap, traffic
  (today / yesterday / 30-day / all-time), a per-seller usage-trend chart,
  and that seller's active-user table.
