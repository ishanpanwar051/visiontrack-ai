"""Configurable video retention cleanup service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.entities import VideoSession


def cleanup_expired_videos(db: Session, retention_days: int) -> dict[str, Any]:
    cutoff = datetime.now(UTC) - timedelta(days=max(1, int(retention_days)))
    sessions = db.scalars(
        select(VideoSession).where(
            VideoSession.source_type == "upload",
            VideoSession.start_time < cutoff,
        )
    ).all()

    files_removed = 0
    bytes_freed = 0
    for s in sessions:
        for attr in ("file_path", "annotated_path"):
            pstr = getattr(s, attr)
            if pstr:
                p = Path(pstr)
                if p.is_file():
                    bytes_freed += p.stat().st_size
                    p.unlink(missing_ok=True)
                    files_removed += 1
                setattr(s, attr, None)
    db.commit()
    return {
        "retention_days": retention_days,
        "sessions_checked": len(sessions),
        "files_removed": files_removed,
        "mb_freed": round(bytes_freed / (1024 * 1024), 2),
    }
