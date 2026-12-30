"""Daily, weekly, and monthly report generation from real database records (CSV & PDF)."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.entities import Alert, AnalyticsRecord, Camera, VideoSession
from computer_vision.detection.constants import VEHICLE_CLASSES


def _period_start(period: str) -> datetime:
    now = datetime.now(UTC)
    if period == "weekly":
        return now - timedelta(days=7)
    if period == "monthly":
        return now - timedelta(days=30)
    return now - timedelta(days=1)


def build_report_summary(db: Session, period: str = "daily") -> dict[str, Any]:
    p = period if period in ("daily", "weekly", "monthly") else "daily"
    since = _period_start(p)
    now = datetime.now(UTC)

    # Latest analytics totals per (session, class) within the period to avoid double-counting snapshots
    sessions = db.scalars(select(VideoSession).where(VideoSession.start_time >= since)).all()
    session_ids = [s.id for s in sessions]

    by_class: dict[str, dict[str, int]] = {}
    if session_ids:
        sub = (
            select(
                AnalyticsRecord.session_id,
                AnalyticsRecord.object_class,
                func.max(AnalyticsRecord.total_count).label("max_total"),
                func.max(AnalyticsRecord.entry_count).label("max_entry"),
                func.max(AnalyticsRecord.exit_count).label("max_exit"),
            )
            .where(AnalyticsRecord.session_id.in_(session_ids))
            .group_by(AnalyticsRecord.session_id, AnalyticsRecord.object_class)
            .subquery()
        )
        rows = db.execute(
            select(
                sub.c.object_class,
                func.sum(sub.c.max_total),
                func.sum(sub.c.max_entry),
                func.sum(sub.c.max_exit),
            ).group_by(sub.c.object_class)
        ).all()
        for cname, tot, ent, ext in rows:
            by_class[cname] = {
                "total": int(tot or 0),
                "entry": int(ent or 0),
                "exit": int(ext or 0),
            }

    total_objects = sum(v["total"] for v in by_class.values())
    total_people = by_class.get("person", {}).get("total", 0)
    total_vehicles = sum(v["total"] for k, v in by_class.items() if k in VEHICLE_CLASSES)
    total_entry = sum(v["entry"] for v in by_class.values())
    total_exit = sum(v["exit"] for v in by_class.values())

    alert_rows = db.execute(
        select(Alert.alert_type, func.count(Alert.id))
        .where(Alert.created_at >= since)
        .group_by(Alert.alert_type)
    ).all()
    alerts_by_type = {atype: int(cnt) for atype, cnt in alert_rows}

    crowd_rows = db.execute(
        select(AnalyticsRecord.crowd_level, func.count(AnalyticsRecord.id))
        .where(
            AnalyticsRecord.timestamp >= since,
            AnalyticsRecord.crowd_level.is_not(None),
        )
        .group_by(AnalyticsRecord.crowd_level)
    ).all()
    crowd_breakdown = {lvl: int(cnt) for lvl, cnt in crowd_rows if lvl}

    cameras = db.scalars(select(Camera)).all()
    running_cams = sum(1 for c in cameras if c.status == "running")

    # Best-effort camera session duration within period
    total_session_seconds = 0.0
    for s in sessions:
        if s.source_type == "live":
            st = s.start_time if s.start_time.tzinfo else s.start_time.replace(tzinfo=UTC)
            et = (s.end_time or now)
            et = et if et.tzinfo else et.replace(tzinfo=UTC)
            total_session_seconds += max(0.0, (et - st).total_seconds())

    return {
        "period": p,
        "from_timestamp": since.isoformat(),
        "to_timestamp": now.isoformat(),
        "sessions_count": len(sessions),
        "total_objects": total_objects,
        "total_people": total_people,
        "total_vehicles": total_vehicles,
        "total_entry": total_entry,
        "total_exit": total_exit,
        "by_class": by_class,
        "total_alerts": sum(alerts_by_type.values()),
        "alerts_by_type": alerts_by_type,
        "crowd_samples": crowd_breakdown,
        "cameras_total": len(cameras),
        "cameras_running": running_cams,
        "live_session_uptime_hours": round(total_session_seconds / 3600.0, 2),
        "note": "Generated strictly from persisted database records. Uptime reflects recorded live session durations.",
    }


def render_report_csv(summary: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Section", "Metric", "Value", "Entry", "Exit"])
    writer.writerow(["Summary", "Period", summary["period"], "", ""])
    writer.writerow(["Summary", "From", summary["from_timestamp"], "", ""])
    writer.writerow(["Summary", "To", summary["to_timestamp"], "", ""])
    writer.writerow(["Summary", "Sessions", summary["sessions_count"], "", ""])
    writer.writerow(["Summary", "Total Objects", summary["total_objects"], summary["total_entry"], summary["total_exit"]])
    writer.writerow(["Summary", "Total People", summary["total_people"], "", ""])
    writer.writerow(["Summary", "Total Vehicles", summary["total_vehicles"], "", ""])
    writer.writerow(["Summary", "Total Alerts", summary["total_alerts"], "", ""])
    writer.writerow(["Summary", "Live Session Hours", summary["live_session_uptime_hours"], "", ""])
    for cname, vals in sorted(summary["by_class"].items()):
        writer.writerow(["Objects", cname, vals["total"], vals["entry"], vals["exit"]])
    for atype, cnt in sorted(summary["alerts_by_type"].items()):
        writer.writerow(["Alerts", atype, cnt, "", ""])
    for lvl, cnt in sorted(summary["crowd_samples"].items()):
        writer.writerow(["Crowd Samples", lvl, cnt, "", ""])
    return buf.getvalue()


def render_report_pdf(summary: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"VisionTrack AI Report ({summary['period']})")
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"VisionTrack AI — {summary['period'].title()} Analytics Report", styles["Title"]),
        Paragraph(f"Window: {summary['from_timestamp']} to {summary['to_timestamp']}", styles["Normal"]),
        Spacer(1, 12),
    ]

    overview_data = [
        ["Metric", "Value"],
        ["Sessions Analyzed", str(summary["sessions_count"])],
        ["Total Objects", str(summary["total_objects"])],
        ["People", str(summary["total_people"])],
        ["Vehicles", str(summary["total_vehicles"])],
        ["Entries / Exits", f"{summary['total_entry']} / {summary['total_exit']}"],
        ["Total Alerts", str(summary["total_alerts"])],
        ["Cameras (Running / Total)", f"{summary['cameras_running']} / {summary['cameras_total']}"],
        ["Recorded Live Session Hours", str(summary["live_session_uptime_hours"])],
    ]
    tbl = Table(overview_data, colWidths=[240, 220])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 16))

    if summary["by_class"]:
        story.append(Paragraph("Object Distribution", styles["Heading2"]))
        obj_data = [["Class", "Total", "Entry", "Exit"]]
        for cname, vals in sorted(summary["by_class"].items()):
            obj_data.append([cname, str(vals["total"]), str(vals["entry"]), str(vals["exit"])])
        ot = Table(obj_data, colWidths=[180, 90, 90, 90])
        ot.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ]
            )
        )
        story.append(ot)
        story.append(Spacer(1, 14))

    if summary["alerts_by_type"]:
        story.append(Paragraph("Alerts Breakdown", styles["Heading2"]))
        al_data = [["Alert Type", "Count"]]
        for atype, cnt in sorted(summary["alerts_by_type"].items()):
            al_data.append([atype, str(cnt)])
        at = Table(al_data, colWidths=[280, 170])
        at.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ]
            )
        )
        story.append(at)
        story.append(Spacer(1, 14))

    story.append(Paragraph(summary["note"], styles["Italic"]))
    doc.build(story)
    return buf.getvalue()
