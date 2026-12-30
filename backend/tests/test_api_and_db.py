"""Integration tests for FastAPI endpoints, SQLite DB persistence, RTSP masking, validation, and reports."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database import session as db_session


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_vt.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("REPORTS_DIR", str(tmp_path / "reports"))
    get_settings.cache_clear()
    db_session.reconfigure_database(db_url)

    # Verify Alembic migrations run cleanly up on fresh DB
    cfg = Config("backend/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    from backend.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c

    db_session.Base.metadata.drop_all(bind=db_session.engine)
    db_session.engine.dispose()
    get_settings.cache_clear()


def test_health_and_empty_analytics(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["database"] == "sqlite"

    ov = client.get("/api/analytics/overview")
    assert ov.status_code == 200
    body = ov.json()
    assert body["total_objects_detected"] == 0
    assert body["object_distribution"] == []


def test_camera_crud_and_rtsp_credential_masking(client: TestClient) -> None:
    # Bad webcam source rejected
    bad = client.post("/api/cameras", json={"name": "Bad", "source": "abc", "camera_type": "webcam"})
    assert bad.status_code == 400

    # Valid RTSP camera credentials MUST be redacted from API response
    created = client.post(
        "/api/cameras",
        json={
            "name": "Gate RTSP",
            "source": "rtsp://admin:SuperSecret123@192.168.1.10:554/stream1",
            "camera_type": "rtsp",
        },
    )
    assert created.status_code == 201
    cam = created.json()
    assert "SuperSecret123" not in cam["source"]
    assert "admin" not in cam["source"]
    assert "***:***" in cam["source"]

    # Uncalibrated speed status message returned accurately
    cal = client.get(f"/api/cameras/{cam['id']}/calibration")
    assert cal.status_code == 200
    assert cal.json()["is_calibrated"] is False
    assert "calibration required" in cal.json()["message"].lower()

    # Save 2-point calibration
    cal_put = client.put(
        f"/api/cameras/{cam['id']}/calibration",
        json={
            "mode": "reference_line",
            "reference_points": [[0, 0], [100, 0]],
            "distance_meters": 10.0,
            "speed_limit_kmh": 50.0,
        },
    )
    assert cal_put.status_code == 200
    assert cal_put.json()["is_calibrated"] is True
    assert cal_put.json()["meters_per_pixel"] == pytest.approx(0.1)

    # Delete camera
    assert client.delete(f"/api/cameras/{cam['id']}").status_code == 204
    assert client.get(f"/api/cameras/{cam['id']}").status_code == 404


def test_zone_validation_and_crud(client: TestClient) -> None:
    # Counting line with 3 points rejected
    bad_line = client.post(
        "/api/zones",
        json={
            "zone_name": "Bad Line",
            "zone_type": "counting_line",
            "polygon_coordinates": [[0, 0], [1, 0], [1, 1]],
        },
    )
    assert bad_line.status_code == 422

    ok_zone = client.post(
        "/api/zones",
        json={
            "zone_name": "Restricted Bay",
            "zone_type": "restricted",
            "polygon_coordinates": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5]],
            "config": {"monitored_classes": ["person"]},
        },
    )
    assert ok_zone.status_code == 201
    zid = ok_zone.json()["id"]
    assert client.put(f"/api/zones/{zid}", json={"zone_name": "Updated Bay"}).json()["zone_name"] == "Updated Bay"
    assert client.delete(f"/api/zones/{zid}").status_code == 204


def test_video_upload_validation(client: TestClient) -> None:
    # Unsupported extension rejected
    r_ext = client.post(
        "/api/videos/upload",
        files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert r_ext.status_code == 400

    # Corrupt MP4 rejected by OpenCV validation
    r_bad = client.post(
        "/api/videos/upload",
        files={"file": ("corrupt.mp4", io.BytesIO(b"not really an mp4"), "video/mp4")},
    )
    assert r_bad.status_code == 400

    # Empty MP4 rejected
    r_empty = client.post(
        "/api/videos/upload",
        files={"file": ("empty.mp4", io.BytesIO(b""), "video/mp4")},
    )
    assert r_empty.status_code == 400


def test_reports_csv_and_pdf_and_settings(client: TestClient) -> None:
    s_put = client.patch("/api/settings", json={"privacy_blur_faces": True, "crowd_low_max": 3})
    assert s_put.status_code == 200
    assert s_put.json()["privacy_blur_faces"] is True
    assert s_put.json()["crowd_low_max"] == 3

    r_sum = client.get("/api/reports/summary?period=daily")
    assert r_sum.status_code == 200

    r_csv = client.get("/api/reports/export/csv?period=weekly")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]

    r_pdf = client.get("/api/reports/export/pdf?period=monthly")
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF")
