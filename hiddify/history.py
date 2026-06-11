"""Append-only JSON history of each run's aggregated stats.

Used to draw trend (line) charts across runs.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import config
from hiddify.stats import Report


def _server_dict(server) -> dict:
    return {
        "cpu_percent": round(server.cpu_percent, 2),
        "ram_used_gb": round(server.ram_used_gb, 2),
        "ram_total_gb": round(server.ram_total_gb, 2),
        "disk_used_gb": round(server.disk_used_gb, 2),
        "disk_total_gb": round(server.disk_total_gb, 2),
        "online_now": server.online_now,
        "online_24h": server.online_24h,
    }


def _snapshot(report: Report) -> dict:
    """Flatten a Report into a serialisable, history-friendly record."""
    owner = report.owner_server()
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total_users": report.total_users,
        "active_users": report.active_users,
        "all_total_usage": round(report.all_total_usage, 3),
        "all_total_limit": round(report.all_total_limit, 3),
        "all_total_remaining": round(report.all_total_remaining, 3),
        # Kept for backward compatibility: primary panel's admin server stats.
        "server": _server_dict(owner),
        # Per-panel admin server stats, keyed by panel name.
        "servers": {s.panel: _server_dict(s.server) for s in report.owners()},
        "sellers": {
            s.name: {
                "usage": round(s.total_usage, 3),
                "limit": round(s.total_limit, 3),
                "remaining": round(s.total_remaining, 3),
                "panel_usage": round(s.panel_total_usage, 3),
                "active_users": s.active_users,
            }
            for s in report.sellers
        },
    }


def load_history(path: Path = config.HISTORY_FILE) -> list[dict]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def append_run(report: Report, path: Path = config.HISTORY_FILE) -> dict:
    """Append this run's snapshot and persist. Returns the new record."""
    history = load_history(path)
    record = _snapshot(report)
    history.append(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(history, fh, indent=2)
    return record
