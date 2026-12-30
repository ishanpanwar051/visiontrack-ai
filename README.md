# VisionTrack AI

> **Live Web App (Frontend):** https://visiontrack-ai-lime.vercel.app  
> *Note: Connect the FastAPI + YOLO11 backend by setting `VITE_API_BASE_URL` on Vercel when deploying the GPU/CPU Docker backend (`Dockerfile` / `docker-compose.yml`).*

Real-time object detection, multi-object tracking, and video analytics platform built with **Ultralytics YOLO**, **ByteTrack / BoT-SORT**, **FastAPI + WebSockets**, **SQLAlchemy / Alembic (SQLite dev / PostgreSQL Docker)**, and **React + TypeScript + Vite + Tailwind + Recharts**.

> No fake metrics, hardcoded detections, or simulated AI responses. Evaluation metrics, speed estimates, and crowd analytics explicitly surface when calibration or ground-truth datasets are missing.

## Architecture

```mermaid
flowchart TD
    IN["Video Input (Webcam / USB / RTSP / MP4-AVI-MOV)"] --> CAP["Video Capture & Job Engine"]
    CAP --> PRE["Preprocessing & Optional Haar Face Blur"]
    PRE --> DET["Shared YOLO ObjectDetector (Single Model)"]
    DET --> TRK["Per-Session Tracker (ByteTrack / BoT-SORT)"]
    TRK --> MGR["TrackManager & Bounded Trajectory History"]
    MGR --> CNT["Line Crossing & Object Counting"]
    MGR --> MOV["Movement, Dwell, Stationary & Heatmap"]
    MGR --> SPD["Calibrated Speed Estimator (2-pt / Homography)"]
    MGR --> ZON["Polygon Zones, Intrusion & Wrong-Direction"]
    MGR --> CRD["Crowd Counter & Density Classifier"]
    CNT & MOV & SPD & ZON & CRD --> ALT["Alert Engine (Track-ID Deduplicated)"]
    ALT & DET & TRK --> VIS["OpenCV Visualization Annotator"]
    VIS --> OUT["MJPEG Stream / ffmpeg H.264 Annotated MP4"]
    ALT & MGR --> API["FastAPI REST + WebSocket Service"]
    API --> DB[("SQLAlchemy (SQLite Local / PostgreSQL Docker)")]
    API <--> UI["React + TypeScript + Vite Dashboard"]
```

## Project Structure

- `computer_vision/` — Pure Python CV engine (`detection/`, `tracking/`, `calibration/`, `analytics/`, `video/`, `evaluation/`).
- `backend/` — FastAPI service (`app/api/`, `app/core/`, `app/models/`, `app/schemas/`, `app/services/`, `app/database/`, `app/websocket/`, `migrations/`).
- `frontend/` — React + TypeScript + Vite + Tailwind + Recharts dashboard (13 routes).
- `scripts/` — Setup, dev launcher, inference benchmark, detection/tracking evaluators, and tracker comparison CLI.
- `tests/` & `backend/tests/` — Pytest unit/integration tests and Playwright E2E checks in `frontend/e2e/`.
- `docker/`, `Dockerfile`, `docker-compose.yml` — Container definitions (PostgreSQL + Backend + Nginx Frontend).

## Local Setup (Windows PowerShell, Python 3.12)

Keep caches and virtualenvs on a drive with free space (see `scripts/setup_env.ps1`, which directs `PIP_CACHE_DIR`, `TORCH_HOME`, `YOLO_CONFIG_DIR`, `NPM_CONFIG_CACHE`, and `TEMP`/`TMP` to `.cache/`):

```powershell
# 1. Create .venv (Python 3.12) and install dependencies (add -CpuOnly for CPU-only PyTorch)
.\scripts\setup_env.ps1

# 2. Install frontend packages
$env:NPM_CONFIG_CACHE = "$PWD\.cache\npm"
npm --prefix frontend install

# 3. Copy env template (uses SQLite fallback by default)
Copy-Item .env.example .env

# 4. Run migrations & launch backend (8000) + frontend (5173)
.\scripts\dev.ps1
```

Open `http://localhost:5173`. API docs are served at `http://127.0.0.1:8000/docs`.

## Docker Compose (PostgreSQL + Backend + Frontend)

Requires free space in Docker's disk root:

```bash
cp .env.example .env
# Update POSTGRES_PASSWORD in .env
docker compose up --build
```

Frontend: `http://localhost:8080` | Backend: `http://localhost:8000/api/health`.

## Key API Endpoints

| Domain | Endpoints |
| --- | --- |
| System | `GET /api/health`, `WS /ws/alerts`, `WS /ws/live/{camera_id}` |
| Cameras | `GET /api/cameras/probe`, `GET/POST /api/cameras`, `PATCH/DELETE /api/cameras/{id}`, `POST /api/cameras/{id}/start|stop|counters/reset`, `GET /api/cameras/{id}/stream|heatmap|tracks`, `GET/PUT /api/cameras/{id}/calibration` |
| Videos | `POST /api/videos/upload`, `GET /api/videos`, `GET /api/videos/{id}/status|results|download|export/csv`, `DELETE /api/videos/{id}` |
| Detections / Tracking | `GET /api/detections`, `GET /api/detections/{session_id}`, `GET /api/tracking/{session_id}/tracks`, `GET /api/tracking/{session_id}/tracks/{track_id}` |
| Analytics | `GET /api/analytics/overview|objects|traffic|crowd` |
| Zones & Lines | `GET/POST /api/zones`, `PUT/DELETE /api/zones/{id}` |
| Alerts | `GET /api/alerts`, `PATCH /api/alerts/{id}`, `POST /api/alerts/mark-all-read` |
| Models / Eval | `GET /api/models/current|available`, `POST /api/models/switch`, `PATCH /api/models/config`, `GET /api/evaluation/reports`, `POST /api/evaluation/benchmark` |
| Reports / Settings | `GET /api/reports/summary|export/csv|export/pdf`, `GET/PATCH /api/settings`, `POST /api/settings/retention/cleanup` |

## Testing & Verification

```powershell
.\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
.\.venv\Scripts\pytest.exe tests backend/tests -v
.\.venv\Scripts\ruff.exe check computer_vision backend tests scripts
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend exec playwright test
docker compose config -q
```

## Evaluation Scripts (Real Ground Truth Required)

```powershell
# Hardware latency / FPS benchmark
.\.venv\Scripts\python.exe scripts/benchmark_inference.py --weights models/weights/yolo11n.pt --frames 30

# YOLO detection evaluation (mAP@50, mAP@50-95, P, R, F1)
.\.venv\Scripts\python.exe scripts/evaluate_detection.py --data datasets/eval/<name>/data.yaml

# MOT tracking evaluation (MOTA, IDF1, HOTA, ID switches, fragmentation)
.\.venv\Scripts\python.exe scripts/evaluate_tracking.py --video <video.mp4> --gt <gt.txt> --tracker bytetrack
.\.venv\Scripts\python.exe scripts/compare_trackers.py --video <video.mp4> --gt <gt.txt>
```

## Implemented vs. Planned / Known Limitations

- **Implemented**: Single shared YOLO detector (15 COCO classes), decoupled ByteTrack & BoT-SORT, bounded trajectory tracking, line-crossing counting without double counts, polygon restricted-zone & wrong-direction detection, count-based crowd analytics & heatmaps, 2-point & 4-point homography speed calibration, async MP4/AVI/MOV video analysis with `ffmpeg` H.264 output, live MJPEG + WebSocket telemetry/alerts, SQLAlchemy + Alembic (SQLite/PostgreSQL), PDF/CSV reports, optional Haar frontal-face blur, RTSP credential masking, retention cleanup, Docker/Compose & CI.
- **Not claimed / Pre-production gaps**:
  - **Authentication & Authorization**: V1 is a single-tenant local workstation dashboard without login/JWT, RBAC, TLS termination, or rate limiting. Do not expose directly to untrusted networks.
  - **Speed estimation**: Approximate ground-plane displacement only; perspective, tilt, lens distortion, and bbox jitter affect accuracy. Uncalibrated cameras display `"Speed estimation unavailable: Camera calibration required."`.
  - **Crowd density**: Uses person-count thresholds, not CNN density-map regression (e.g., CSRNet). Heavy occlusion may undercount.
  - **Face blurring**: Implemented via OpenCV Haar cascade fallback when available. Note: **OpenCV 5.1.0** (`opencv-python 5.1.0.95`) removed `cv2.CascadeClassifier`, so the toggle safely acts as a no-op until paired with an ONNX-backed detector (`cv2.FaceDetectorYN` is present in 5.1.0) or OpenCV 4.x. No facial identity recognition is ever performed.
  - **ML evaluation scores**: No benchmark dataset is bundled; real mAP/MOTA/IDF1/HOTA require supplying labeled datasets.
  - **Unattended objects / ReID**: BoT-SORT runs with `with_reid=False` and `gmc_method="none"` by default to stay lightweight; unattended-object alerts are not enabled in V1.

## Measured Hardware Benchmark Results

Measured on **Windows (i5-12450H, 7.65 GiB RAM, NVIDIA GeForce RTX 2050 4 GB VRAM)** with `torch 2.11.0+cu128`, `ultralytics 8.4.264`, `cv2 5.1.0`, `yolo11n.pt`, `imgsz=640`:

| Device | Frames | Mean Latency | P50 Latency | P95 Latency | Measured FPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| `cuda:0` (RTX 2050) | 30 | **32.86 ms** | 32.33 ms | 41.46 ms | **30.4 FPS** |
| `cpu` (i5-12450H) | 15 | **57.94 ms** | 55.12 ms | 69.96 ms | **17.25 FPS** |

Note: First CUDA inference frame includes one-time JIT/kernel warmup (~6.5s on cold start); steady-state latency is shown above. Webcam live detection verified on **HP Wide Vision HD Camera** (`640×480`): detected real `person` (`conf=0.64`).
