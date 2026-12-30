"""Side-by-side tracker comparison utility writing JSON & Markdown reports."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def save_report(report: dict[str, Any], out_dir: str | Path, stem: str) -> tuple[Path, Path]:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    json_path = target / f"{stem}_{ts}.json"
    md_path = target / f"{stem}_{ts}.md"

    payload = {"generated_at": ts, **report}
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [f"# {report.get('title', stem)}", "", f"Generated: `{ts}`", ""]
    if report.get("rows"):
        headers = list(report["rows"][0].keys())
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for row in report["rows"]:
            lines.append("| " + " | ".join(str(row.get(h, "")) for h in headers) + " |")
    else:
        lines.append("```json")
        lines.append(json.dumps(payload, indent=2))
        lines.append("```")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path
