"""Hiddify Manager — CLI entry point.

Fetches users + per-seller server status (in parallel), aggregates stats,
appends a snapshot to JSON history, prints a console summary, and optionally
renders charts and a PDF report (including one dedicated page per seller).

Examples:
    python main.py                 # full run: console + history + charts + PDF
    python main.py --no-pdf        # skip the PDF, still print + save history
    python main.py --no-charts     # skip charts (implies --no-pdf)
    python main.py --history-only  # rebuild charts/PDF from saved history,
                                   # no API calls
    python main.py --quiet         # suppress console breakdown
"""
from __future__ import annotations

import argparse
import math
import sys
from datetime import datetime

import config
from hiddify import charts as charts_mod
from hiddify import history as history_mod
from hiddify import report as report_mod
from hiddify.api import HiddifyClient
from hiddify.stats import build_report, Report


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Hiddify Manager reporting tool")
    p.add_argument("--no-pdf", action="store_true", help="don't generate the PDF")
    p.add_argument("--no-charts", action="store_true",
                   help="don't render charts (implies --no-pdf)")
    p.add_argument("--no-history", action="store_true",
                   help="don't append this run to history.json")
    p.add_argument("--history-only", action="store_true",
                   help="skip API calls; build charts/PDF from saved history")
    p.add_argument("--quiet", action="store_true",
                   help="suppress the console breakdown")
    p.add_argument("--pdf-path", default=None, help="override output PDF path")
    p.add_argument("--workers", type=int, default=8,
                   help="parallel workers for server_status calls")
    return p.parse_args(argv)


def fetch_report(workers: int) -> Report:
    panels = config.load_panels()
    sellers = config.all_sellers(panels)
    with HiddifyClient(max_workers=workers) as client:
        users: list[dict] = []
        for panel in panels:
            users.extend(client.get_users(panel.owner.key, panel.base_url))
        status_by_seller = client.get_all_server_status(sellers)
    return build_report(users, sellers, status_by_seller)


def print_summary(report: Report) -> None:
    for u in report.underused_users:
        print(f"{u.name}, {u.usage:.2f}/{u.limit:.2f} GB")

    print("\n-----------------------")
    print(f"Total users: {report.total_users}")
    print(f"Active users: {report.active_users}")
    print("-----------------------\n")

    for s in report.sellers:
        flag = " [LIMIT REACHED]" if s.limit_reached else (
            f" [ERROR: {s.error}]" if s.error else "")
        cap = s.usage_limit_display
        cap_str = "inf" if cap == math.inf else f"{cap:.2f}"
        panel_tag = f" [{s.panel}]" if s.panel else ""
        print(f"Seller: {s.name}{panel_tag} | ({s.active_users} users){flag}")
        print(f"Seller Usage: {s.panel_total_usage:.2f} / {cap_str} GB")
        print(f"Users usage: {s.total_usage:.2f} / {cap_str} GB "
              f"| ({s.total_remaining:.2f} GB left)")
        if s.is_owner and not s.error:
            sv = s.server
            print()
            print(f"Online now/24h: {sv.online_now} / {sv.online_24h}")
            print(f"CPU: {sv.cpu_percent:.2f}%")
            print(f"RAM: {sv.ram_used_gb:.2f} / {sv.ram_total_gb:.2f} GB")
            print(f"Disk: {sv.disk_used_gb:.2f} / {sv.disk_total_gb:.2f} GB")
            print(f"Connections / unique IPs: "
                  f"{sv.total_connections} / {sv.total_unique_ips}")
        print("------------------------\n")

    print()
    print(f"All Total usage: {report.all_total_usage:.2f} GB")
    print(f"All Total quota: {report.all_total_limit:.2f} GB")
    print(f"All total Remaining quota: {report.all_total_remaining:.2f} GB")


def main(argv=None) -> int:
    args = parse_args(argv)

    if args.history_only:
        history = history_mod.load_history()
        if not history:
            print("No history found — run once without --history-only first.",
                  file=sys.stderr)
            return 1
        report = _report_from_snapshot(history[-1])
    else:
        try:
            report = fetch_report(args.workers)
        except Exception as exc:  # noqa: BLE001 - surface any fetch failure
            print(f"Failed to fetch data: {exc}", file=sys.stderr)
            return 1
        if not args.no_history:
            history_mod.append_run(report)
        history = history_mod.load_history()

    if not args.quiet and not args.history_only:
        print_summary(report)

    want_charts = not args.no_charts
    want_pdf = want_charts and not args.no_pdf

    charts: dict = {}
    seller_charts: dict = {}
    panel_charts: dict = {}
    if want_charts:
        charts = charts_mod.render_all(report, history, config.OUTPUT_DIR)
        seller_charts = charts_mod.render_per_seller(
            report, history, config.OUTPUT_DIR)
        panel_charts = charts_mod.render_per_panel_server(
            report, history, config.OUTPUT_DIR)
        print(f"\nRendered {len(charts) + len(seller_charts) + len(panel_charts)} "
              f"chart(s) to {config.OUTPUT_DIR}")

    if want_pdf:
        pdf_path = (config.OUTPUT_DIR /
                    f"hiddify_report_{datetime.now():%Y%m%d_%H%M%S}.pdf")
        if args.pdf_path:
            from pathlib import Path
            pdf_path = Path(args.pdf_path)
        report_mod.build_pdf(report, charts, pdf_path,
                             history_len=len(history),
                             seller_charts=seller_charts,
                             panel_charts=panel_charts)
        print(f"PDF written to {pdf_path}")

    return 0


def _report_from_snapshot(rec: dict) -> Report:
    """Minimal Report reconstruction from a history record (for --history-only)."""
    from hiddify.stats import SellerStats, ServerStats

    # Map each owner seller name -> its panel name, in panel order.
    owner_to_panel: dict[str, str] = {}
    try:
        for o in config.all_owners(config.load_panels()):
            owner_to_panel[o.name] = o.panel
    except RuntimeError:
        pass

    if not owner_to_panel:
        # No (or invalid) panel config — fall back to legacy single-owner
        # behaviour: treat a seller literally named "Owner" as the admin.
        if "Owner" in rec.get("sellers", {}):
            owner_to_panel["Owner"] = ""

    primary_owner_name = next(iter(owner_to_panel), None)
    servers = rec.get("servers", {})
    legacy_server = rec.get("server", {})

    sellers = []
    for name, sd in rec.get("sellers", {}).items():
        panel = owner_to_panel.get(name)
        is_owner = panel is not None
        ss = SellerStats(name=name, usage_limit=config.UNLIMITED,
                         is_owner=is_owner, panel=panel or "")
        ss.active_users = sd.get("active_users", 0)
        ss.total_usage = sd.get("usage", 0)
        ss.total_limit = sd.get("limit", 0)
        if is_owner:
            srv = servers.get(panel)
            if srv is None and name == primary_owner_name:
                srv = legacy_server
            srv = srv or {}
            ss.server = ServerStats(
                cpu_percent=srv.get("cpu_percent", 0),
                ram_used_gb=srv.get("ram_used_gb", 0),
                ram_total_gb=srv.get("ram_total_gb", 0),
                disk_used_gb=srv.get("disk_used_gb", 0),
                disk_total_gb=srv.get("disk_total_gb", 0),
                online_now=srv.get("online_now", 0),
                online_24h=srv.get("online_24h", 0),
            )
        sellers.append(ss)
    return Report(sellers=sellers,
                  total_users=rec.get("total_users", 0),
                  active_users=rec.get("active_users", 0),
                  underused_users=[])


if __name__ == "__main__":
    raise SystemExit(main())
