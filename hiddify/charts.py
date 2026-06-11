"""Chart rendering with matplotlib. Each function writes a PNG and returns
its path so the PDF builder can embed it.

Charts produced:
  * pie  — usage share per seller (current run)
  * bar  — usage vs limit per seller (current run)
  * line — trends across runs from history.json:
             total usage / remaining, active users,
             per-seller usage, server CPU/RAM/Disk
  * per-seller — one usage trend per seller (see render_per_seller)
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # headless backend
import matplotlib.pyplot as plt
from matplotlib.dates import DateFormatter, AutoDateLocator

from hiddify.stats import Report

_DPI = 130
plt.rcParams.update({"figure.autolayout": True, "axes.grid": True,
                     "grid.alpha": 0.3, "font.size": 9})


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=_DPI, bbox_inches="tight")
    plt.close(fig)
    return path


def _parse_times(history: list[dict]) -> list[datetime]:
    out = []
    for rec in history:
        try:
            out.append(datetime.fromisoformat(rec["timestamp"]))
        except (KeyError, ValueError):
            out.append(datetime.min)
    return out


def _fmt_time_axis(ax) -> None:
    ax.xaxis.set_major_locator(AutoDateLocator())
    ax.xaxis.set_major_formatter(DateFormatter("%m-%d %H:%M"))
    for label in ax.get_xticklabels():
        label.set_rotation(30)
        label.set_horizontalalignment("right")


# --------------------------------------------------------------------------
# Current-run charts
# --------------------------------------------------------------------------

def pie_usage_share(report: Report, out_dir: Path) -> Path | None:
    data = [(s.name, s.total_usage) for s in report.sellers if s.total_usage > 0]
    if not data:
        return None
    names, values = zip(*sorted(data, key=lambda x: x[1], reverse=True))
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.pie(values, labels=names, autopct="%1.1f%%", startangle=140,
           pctdistance=0.8, wedgeprops={"linewidth": 0.5, "edgecolor": "white"})
    ax.set_title("Usage Share by Seller (GB)")
    ax.axis("equal")
    return _save(fig, out_dir / "pie_usage_share.png")


def bar_usage_vs_limit(report: Report, out_dir: Path) -> Path | None:
    rows = [s for s in report.sellers if s.total_limit > 0 or s.total_usage > 0]
    if not rows:
        return None
    names = [s.name for s in rows]
    usage = [s.total_usage for s in rows]
    limit = [s.total_limit for s in rows]
    x = range(len(names))
    width = 0.4
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([i - width / 2 for i in x], usage, width, label="Usage", color="#2f6fed")
    ax.bar([i + width / 2 for i in x], limit, width, label="Quota", color="#9bb8f5")
    ax.set_xticks(list(x))
    ax.set_xticklabels(names, rotation=20, ha="right")
    ax.set_ylabel("GB")
    ax.set_title("Usage vs Quota by Seller")
    ax.legend()
    return _save(fig, out_dir / "bar_usage_vs_limit.png")


# --------------------------------------------------------------------------
# Trend (line) charts from history
# --------------------------------------------------------------------------

def line_totals(history: list[dict], out_dir: Path) -> Path | None:
    if len(history) < 1:
        return None
    t = _parse_times(history)
    usage = [r.get("all_total_usage", 0) for r in history]
    remaining = [r.get("all_total_remaining", 0) for r in history]
    limit = [r.get("all_total_limit", 0) for r in history]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(t, usage, marker="o", label="Total usage", color="#2f6fed")
    ax.plot(t, remaining, marker="s", label="Total remaining", color="#e0892e")
    ax.plot(t, limit, marker="^", label="Total quota", color="#54a24b")
    ax.set_ylabel("GB")
    ax.set_title("Aggregate Usage / Remaining / Quota Over Time")
    ax.legend()
    _fmt_time_axis(ax)
    return _save(fig, out_dir / "line_totals.png")


def line_active_users(history: list[dict], out_dir: Path) -> Path | None:
    if len(history) < 1:
        return None
    t = _parse_times(history)
    active = [r.get("active_users", 0) for r in history]
    total = [r.get("total_users", 0) for r in history]
    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.plot(t, active, marker="o", label="Active users", color="#2f6fed")
    ax.plot(t, total, marker="s", label="Total users", color="#9bb8f5")
    ax.set_ylabel("Users")
    ax.set_title("User Counts Over Time")
    ax.legend()
    _fmt_time_axis(ax)
    return _save(fig, out_dir / "line_active_users.png")


def line_seller_usage(history: list[dict], out_dir: Path) -> Path | None:
    if len(history) < 1:
        return None
    t = _parse_times(history)
    names: list[str] = []
    for r in history:
        for n in r.get("sellers", {}):
            if n not in names:
                names.append(n)
    if not names:
        return None
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for n in names:
        series = [r.get("sellers", {}).get(n, {}).get("usage", 0) for r in history]
        ax.plot(t, series, marker="o", markersize=3, label=n)
    ax.set_ylabel("GB")
    ax.set_title("Per-Seller Usage Over Time")
    ax.legend(ncol=2, fontsize=7)
    _fmt_time_axis(ax)
    return _save(fig, out_dir / "line_seller_usage.png")


def line_server_resources(history: list[dict], out_dir: Path,
                          panel: str | None = None) -> Path | None:
    """Server CPU/RAM/Disk trend.

    If ``panel`` is given, reads that panel's stats from the per-run
    ``"servers"`` mapping (falling back to the legacy single ``"server"``
    key for older history records). With no ``panel``, uses the legacy
    ``"server"`` key (the primary panel's admin).
    """
    if len(history) < 1:
        return None

    def srv(rec: dict) -> dict:
        if panel:
            s = rec.get("servers", {}).get(panel)
            if s is not None:
                return s
        return rec.get("server", {})

    t = _parse_times(history)
    cpu = [srv(r).get("cpu_percent", 0) for r in history]
    ram_used = [srv(r).get("ram_used_gb", 0) for r in history]
    ram_total = [srv(r).get("ram_total_gb", 0) for r in history]
    disk_used = [srv(r).get("disk_used_gb", 0) for r in history]
    disk_total = [srv(r).get("disk_total_gb", 0) for r in history]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    ax1.plot(t, cpu, marker="o", color="#d1453b", label="CPU %")
    ax1.set_ylabel("CPU %")
    title = "Server Resources Over Time"
    if panel:
        title += f" - {panel}"
    ax1.set_title(title)
    ax1.legend(loc="upper left")

    ax2.plot(t, ram_used, marker="o", color="#2f6fed", label="RAM used")
    ax2.plot(t, ram_total, linestyle="--", color="#9bb8f5", label="RAM total")
    ax2.plot(t, disk_used, marker="s", color="#54a24b", label="Disk used")
    ax2.plot(t, disk_total, linestyle="--", color="#a9d6a0", label="Disk total")
    ax2.set_ylabel("GB")
    ax2.legend(ncol=2, fontsize=7)
    _fmt_time_axis(ax2)
    fname = (f"line_server_resources_{_safe_name(panel)}.png" if panel
             else "line_server_resources.png")
    return _save(fig, out_dir / fname)


# --------------------------------------------------------------------------
# Per-seller trend charts
# --------------------------------------------------------------------------

def _safe_name(name: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in name).lower()


def line_one_seller(seller_name: str, history: list[dict],
                    out_dir: Path, cap: float | None = None) -> Path | None:
    """Usage / remaining trend for a single seller, from history.

    ``cap`` is the seller's panel usage limit; when positive it is drawn as a
    horizontal reference line."""
    points = [(r, r.get("sellers", {}).get(seller_name)) for r in history]
    points = [(r, sd) for r, sd in points if sd is not None]
    if not points:
        return None
    t = _parse_times([r for r, _ in points])
    usage = [sd.get("usage", 0) for _, sd in points]
    remaining = [sd.get("remaining", 0) for _, sd in points]
    limit = [sd.get("limit", 0) for _, sd in points]
    panel = [sd.get("panel_usage", 0) for _, sd in points]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    ax.plot(t, usage, marker="o", label="Users usage", color="#2f6fed")
    if any(panel):
        ax.plot(t, panel, marker="D", markersize=4, label="Panel usage",
                color="#7e3ff2")
    ax.plot(t, remaining, marker="s", label="Remaining", color="#e0892e")
    ax.plot(t, limit, marker="^", linestyle="--", label="Quota", color="#54a24b")
    if cap and cap > 0:
        ax.axhline(cap, linestyle=":", linewidth=1.6, color="#d1453b",
                   label=f"Seller cap ({cap:g} GB)")
    ax.set_ylabel("GB")
    ax.set_title(f"{seller_name} - Usage Trend")
    ax.legend(fontsize=7)
    _fmt_time_axis(ax)
    return _save(fig, out_dir / f"line_seller_{_safe_name(seller_name)}.png")


def render_per_seller(report: Report, history: list[dict],
                      out_dir: Path) -> dict[str, Path]:
    """One trend chart per seller. Mapping seller name -> chart path."""
    out: dict[str, Path] = {}
    for s in report.sellers:
        path = line_one_seller(s.name, history, out_dir, s.usage_limit)
        if path is not None:
            out[s.name] = path
    return out


def render_per_panel_server(report: Report, history: list[dict],
                            out_dir: Path) -> dict[str, Path]:
    """One server-resources trend chart per panel. Mapping panel name -> path."""
    out: dict[str, Path] = {}
    for s in report.owners():
        path = line_server_resources(history, out_dir, panel=s.panel)
        if path is not None:
            out[s.panel] = path
    return out


def render_all(report: Report, history: list[dict], out_dir: Path) -> dict[str, Path]:
    """Render every shared chart; returns mapping of logical name -> file path
    (skipping any that had no data)."""
    builders = {
        "pie_usage_share": lambda: pie_usage_share(report, out_dir),
        "bar_usage_vs_limit": lambda: bar_usage_vs_limit(report, out_dir),
        "line_totals": lambda: line_totals(history, out_dir),
        "line_active_users": lambda: line_active_users(history, out_dir),
        "line_seller_usage": lambda: line_seller_usage(history, out_dir),
    }
    out: dict[str, Path] = {}
    for name, fn in builders.items():
        path = fn()
        if path is not None:
            out[name] = path
    return out
