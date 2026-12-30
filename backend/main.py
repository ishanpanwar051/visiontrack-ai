"""VisionTrack AI FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.analytics import router as analytics_router
from backend.app.api.cameras import router as cameras_router
from backend.app.api.videos import router as videos_router
from backend.app.core.config import get_settings
from backend.app.core.security import CredentialMaskingFilter
from backend.app.database import session as db_session
from backend.app.models import entities  # noqa: F401
from backend.app.services.camera_manager import camera_manager
from backend.app.services.detector_registry import detector_registry
from backend.app.websocket.manager import ws_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
for handler in logging.getLogger().handlers:
    handler.addFilter(CredentialMaskingFilter())

logger = logging.getLogger("visiontrack")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.ensure_dirs()
    # Ensure schema exists for quick local SQLite runs even if Alembic wasn't invoked first
    db_session.Base.metadata.create_all(bind=db_session.engine)
    # Reset stale "running" flags left behind after an unclean shutdown or restart
    with db_session.SessionLocal() as db:
        from sqlalchemy import update
        from backend.app.models.entities import Camera, VideoSession, utcnow

        db.execute(update(Camera).where(Camera.status == "running").values(status="stopped"))
        db.execute(
            update(VideoSession)
            .where(VideoSession.status == "running")
            .values(status="stopped", end_time=utcnow())
        )
        db.commit()
    ws_manager.bind_loop(asyncio.get_running_loop())
    logger.info("VisionTrack AI started (db=%s).", "sqlite" if settings.is_sqlite else "postgresql")
    yield
    camera_manager.stop_all()
    logger.info("VisionTrack AI shutdown complete.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="VisionTrack AI API",
        version="1.0.0",
        description="Real-time object detection, multi-object tracking, and video analytics API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API error: %s", exc)
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    app.include_router(cameras_router, prefix="/api")
    app.include_router(videos_router, prefix="/api")
    app.include_router(analytics_router, prefix="/api")

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, Any]:
        det = detector_registry.get_detector(auto_load=False)
        return {
            "status": "ok",
            "database": "sqlite" if settings.is_sqlite else "postgresql",
            "device": det.device,
            "model_loaded": det.loaded,
            "model_name": det.weights_path.name,
            "model_error": det.load_error,
        }

    @app.websocket("/ws/alerts")
    async def ws_alerts(websocket: WebSocket) -> None:
        await ws_manager.connect("alerts", websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect("alerts", websocket)

    @app.websocket("/ws/live/{camera_id}")
    async def ws_live(websocket: WebSocket, camera_id: int) -> None:
        channel = f"live:{camera_id}"
        await ws_manager.connect(channel, websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(channel, websocket)

    # Optional single-process serving: serve built React bundle when present (low-RAM friendly)
    dist_dir = Path("frontend/dist").resolve()
    assets_dir = dist_dir / "assets"
    if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith(("api/", "ws/")):
                return JSONResponse(status_code=404, content={"detail": "Not found."})
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir)):
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
