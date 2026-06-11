"""Build a PDF report (full stats tables + embedded charts) with reportlab."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak,
)

from hiddify.stats import Report

_PRIMARY = colors.HexColor("#2f6fed")
_LIGHT = colors.HexColor("#eaf0fd")


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("H1c", parent=styles["Title"], textColor=_PRIMARY))
    styles.add(ParagraphStyle("Sub", parent=styles["Normal"],
                              textColor=colors.grey, fontSize=9))
    styles.add(ParagraphStyle("Sec", parent=styles["Heading2"],
                              textColor=_PRIMARY, spaceBefore=14))
    return styles


def _fmt(v: float) -> str:
    if v == math.inf:
        return "inf"
    return f"{v:,.2f}"


def _kv_table(rows, col_widths=(7 * cm, 8 * cm)) -> Table:
    t = Table(rows, colWidths=col_widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#333333")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, _LIGHT]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _sellers_table(report: Report) -> Table:
    header = ["Seller", "Users", "Panel usage", "Seller cap",
              "Users usage", "Quota", "Remaining", "Status"]
    data = [header]
    for s in report.sellers:
        status = "LIMIT REACHED" if s.limit_reached else ("ERR" if s.error else "OK")
        data.append([
            s.name,
            str(s.active_users),
            _fmt(s.panel_total_usage),
            _fmt(s.usage_limit_display),
            _fmt(s.total_usage),
            _fmt(s.total_limit),
            _fmt(s.total_remaining),
            status,
        ])
    data.append(["TOTAL", str(report.active_users), "", "",
                 _fmt(report.all_total_usage), _fmt(report.all_total_limit),
                 _fmt(report.all_total_remaining), ""])

    t = Table(data, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), _PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, _LIGHT]),
        ("LINEABOVE", (0, -1), (-1, -1), 1, _PRIMARY),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]
    for i, s in enumerate(report.sellers, start=1):
        if s.limit_reached:
            style.append(("TEXTCOLOR", (-1, i), (-1, i), colors.red))
        elif s.error:
            style.append(("TEXTCOLOR", (-1, i), (-1, i), colors.orange))
    t.setStyle(TableStyle(style))
    return t


def _img(path: Path, width=16 * cm) -> Image:
    from reportlab.lib.utils import ImageReader
    w, h = ImageReader(str(path)).getSize()
    return Image(str(path), width=width, height=width * h / w)


def _users_table(users) -> Table:
    top = sorted(users, key=lambda u: u.usage, reverse=True)[:25]
    rows = [["User", "Usage (GB)", "Limit (GB)", "Remaining", "Used %"]]
    for u in top:
        rows.append([
            u.name, f"{u.usage:.2f}", f"{u.limit:.2f}", f"{u.remaining:.2f}",
            f"{u.usage_pct:.0f}%" if u.limit > 0 else "-",
        ])
    t = Table(rows, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _seller_page(seller, styles, chart_path) -> list:
    """Flowables for one seller's dedicated detail page."""
    flow = [PageBreak()]
    status = ("LIMIT REACHED" if seller.limit_reached
              else ("UNREACHABLE" if seller.error else "OK"))
    flow.append(Paragraph(f"Seller - {seller.name}", styles["H1c"]))
    flow.append(Paragraph(f"Status: {status}", styles["Sub"]))
    flow.append(Spacer(1, 0.3 * cm))

    if seller.error:
        flow.append(Paragraph(
            f"Server status could not be fetched: {seller.error}", styles["Sub"]))

    sv = seller.server
    usage_pct = (seller.panel_total_usage / seller.usage_limit * 100
                 if seller.usage_limit and seller.usage_limit > 0 else 0)
    overview = [
        ("Active users", str(seller.active_users)),
        ("Panel usage (GB)", _fmt(seller.panel_total_usage)),
        ("Seller cap (GB)", _fmt(seller.usage_limit_display)),
        ("Cap utilisation", f"{usage_pct:.1f}%" if usage_pct else "-"),
        ("Users usage (GB)", _fmt(seller.total_usage)),
        ("Users quota (GB)", _fmt(seller.total_limit)),
        ("Users remaining (GB)", _fmt(seller.total_remaining)),
    ]
    flow.append(Paragraph("Usage", styles["Sec"]))
    flow.append(_kv_table(overview))

    traffic = [
        ("Online now / 24h", f"{sv.online_now} / {sv.online_24h}"),
        ("Today (GB)", _fmt(sv.today_usage_gb)),
        ("Yesterday (GB)", _fmt(sv.yesterday_usage_gb)),
        ("Last 30 days (GB)", _fmt(sv.monthly_usage_gb)),
        ("All-time (GB)", _fmt(sv.total_usage_gb)),
    ]
    flow.append(Paragraph("Traffic", styles["Sec"]))
    flow.append(_kv_table(traffic))

    if chart_path is not None:
        flow.append(Paragraph("Usage Trend", styles["Sec"]))
        flow.append(_img(chart_path, width=15 * cm))

    if seller.users:
        flow.append(Paragraph(f"Active Users ({len(seller.users)})", styles["Sec"]))
        flow.append(_users_table(seller.users))
        if len(seller.users) > 25:
            flow.append(Paragraph(
                f"... and {len(seller.users) - 25} more", styles["Sub"]))
    return flow


def build_pdf(report: Report, charts, out_path: Path,
              history_len: int = 0, seller_charts=None, panel_charts=None) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=1.8 * cm, rightMargin=1.8 * cm,
        topMargin=1.5 * cm, bottomMargin=1.5 * cm,
        title="Hiddify Manager Report",
    )
    story = []

    # --- Header / summary --------------------------------------------------
    story.append(Paragraph("Hiddify Manager Report", styles["H1c"]))
    story.append(Paragraph(
        datetime.now().strftime("Generated %Y-%m-%d %H:%M") +
        f"  -  {history_len} run(s) in history", styles["Sub"]))
    story.append(Spacer(1, 0.4 * cm))

    summary = [
        ("Total users", str(report.total_users)),
        ("Active users", str(report.active_users)),
        ("All total usage (GB)", _fmt(report.all_total_usage)),
        ("All total quota (GB)", _fmt(report.all_total_limit)),
        ("All total remaining (GB)", _fmt(report.all_total_remaining)),
    ]
    story.append(Paragraph("Summary", styles["Sec"]))
    story.append(_kv_table(summary))

    # --- Per-panel server status --------------------------------------------
    panel_charts = panel_charts or {}
    for owner in report.owners():
        sv = owner.server
        rows = [
            ("Admin (owner)", owner.name),
            ("Online now / 24h", f"{sv.online_now} / {sv.online_24h}"),
            ("CPU", f"{sv.cpu_percent:.1f}%"),
            ("RAM (used/total GB)", f"{sv.ram_used_gb:.1f} / {sv.ram_total_gb:.1f}"),
            ("Disk (used/total GB)", f"{sv.disk_used_gb:.1f} / {sv.disk_total_gb:.1f}"),
            ("Connections / unique IPs",
             f"{sv.total_connections} / {sv.total_unique_ips}"),
        ]
        if owner.error:
            rows.append(("Error", owner.error))
        story.append(Paragraph(f"Panel Status - {owner.panel}", styles["Sec"]))
        story.append(_kv_table(rows))
        chart = panel_charts.get(owner.panel)
        if chart is not None:
            story.append(Spacer(1, 0.2 * cm))
            story.append(_img(chart, width=15 * cm))

    # --- Per-seller table --------------------------------------------------
    story.append(Paragraph("Per-Seller Breakdown", styles["Sec"]))
    story.append(_sellers_table(report))

    # --- Under-used users --------------------------------------------------
    if report.underused_users:
        story.append(Paragraph("Under-utilised Users (&gt;500 GB headroom)",
                               styles["Sec"]))
        rows = [["User", "Usage (GB)", "Limit (GB)"]]
        for u in report.underused_users:
            rows.append([u.name, f"{u.usage:.2f}", f"{u.limit:.2f}"])
        ut = Table(rows, repeatRows=1, hAlign="LEFT")
        ut.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), _PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT]),
        ]))
        story.append(ut)

    # --- Charts ------------------------------------------------------------
    current = [("pie_usage_share", "Usage Share by Seller"),
               ("bar_usage_vs_limit", "Usage vs Quota by Seller")]
    trend = [("line_totals", "Aggregate Trends"),
             ("line_active_users", "User Counts Trend"),
             ("line_seller_usage", "Per-Seller Usage Trend")]

    if any(k in charts for k, _ in current):
        story.append(PageBreak())
        story.append(Paragraph("Current Run Charts", styles["Sec"]))
        for key, label in current:
            if key in charts:
                story.append(Paragraph(label, styles["Normal"]))
                story.append(_img(charts[key]))
                story.append(Spacer(1, 0.3 * cm))

    if any(k in charts for k, _ in trend):
        story.append(PageBreak())
        story.append(Paragraph("Trends Over Time", styles["Sec"]))
        for key, label in trend:
            if key in charts:
                story.append(Paragraph(label, styles["Normal"]))
                story.append(_img(charts[key]))
                story.append(Spacer(1, 0.3 * cm))

    # --- One dedicated page per seller -------------------------------------
    seller_charts = seller_charts or {}
    for seller in report.sellers:
        story.extend(_seller_page(seller, styles, seller_charts.get(seller.name)))

    doc.build(story)
    return out_path
