# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A Flask-based CCTV dashboard that displays live RTSP camera streams via MJPEG in a web browser. It connects to IP cameras using OpenCV, re-encodes frames as JPEG, and serves them as multipart MJPEG streams.

## Running the App

**Setup:**
```bash
cp .env.example .env   # then edit .env with real RTSP URLs
pip install -r requirements.txt
```

**Option 1: Local only**
```bash
python app.py          # Serves at http://localhost:5555
```

**Option 2: With public access (ngrok tunnel)**
```bash
./start.sh             # Starts Flask + ngrok, displays both URLs
./stop.sh              # Stop both services (or Ctrl+C)
```

**Logs and debugging:**
- Flask log: `.run/flask.log`
- Ngrok log: `.run/ngrok.log`
- Tail logs: `tail -f .run/flask.log`

No build step. No tests. No linter configured.

## Configuration

Camera config lives in `.env` using sequential env vars:
```
CAM1_NAME=Camera Depan
CAM1_URL=rtsp://admin:password@192.168.1.100:554/Streaming/Channels/101
CAM2_NAME=Camera Ruang Tengah
CAM2_URL=rtsp://admin:password@192.168.1.101:554/Streaming/Channels/101
```
Add more cameras by incrementing the number (`CAM3_*`, `CAM4_*`, etc.). The app stops reading when a `CAM<N>_URL` is missing. Runtime changes via the Settings UI are in-memory only and reset on restart.

Detection settings:
```
DETECTION_ENABLED=true
DETECTION_INTERVAL=5
```
`DETECTION_ENABLED` toggles YOLOv8 object detection on/off. `DETECTION_INTERVAL` sets how many frames to skip between detections (default 5).

## Architecture

**Single-file Flask app** (`app.py`) with one Jinja2 template (`templates/index.html`).

- `CameraStream` class: Each camera runs a background thread that connects to an RTSP URL via `cv2.VideoCapture`, reads frames in a loop, and stores the latest frame. Auto-reconnects on failure (3s delay) and detects stream loss after 30 consecutive read failures.
- YOLOv8n model loaded once at startup (shared across threads). Runs inference every Nth frame per camera, caches bounding boxes. Boxes drawn server-side on every frame before JPEG encoding. Detects: person, car, motorcycle, bus, truck.
- MJPEG endpoint (`/video/<cam_id>`): Generator yields JPEG-encoded frames as multipart responses at ~30fps cap.
- Camera config is loaded from `.env` at startup via `load_cameras_from_env()`.

**API routes:**
- `GET /` — Dashboard page
- `GET /video/<cam_id>` — MJPEG stream
- `GET /api/status` — JSON status of all cameras (connected/error)
- `POST /api/update` — Update camera name/URL in memory, restarts stream
- `GET /api/snapshot/<cam_id>` — Single JPEG frame

**Frontend** (`templates/index.html`): Single-page with inline CSS/JS. Dynamically builds camera cards from Jinja2-injected data. Polls `/api/status` every 3s to update connection indicators. Settings modal allows changing camera name/URL at runtime.

## Key Files

- `app.py` — Main Flask application (single file, ~300 lines)
- `templates/index.html` — Frontend dashboard (single-page app with inline CSS/JS)
- `.env` — Camera configuration (RTSP URLs with credentials, names). Not committed.
- `.env.example` — Template for `.env` with placeholder values
- `start.sh` — Startup script that runs Flask + ngrok together
- `stop.sh` — Script to stop both services
- `.run/` — Runtime directory for PID files and logs (auto-created, gitignored)
- `yolov8n.pt` — YOLOv8 nano model weights (~6MB, auto-downloaded on first run)
- `snapshot.json` — TinyTuya device discovery results (not used by the app)

## Dependencies

**Python (in requirements.txt):**
- Flask 3.1.0 — Web framework
- opencv-python-headless 4.10.0 — RTSP capture and JPEG encoding (headless = no GUI dependencies)
- python-dotenv 1.0.1 — Loads `.env` into environment variables
- ultralytics — YOLOv8 object detection (auto-downloads yolov8n.pt model on first run)

**External (optional):**
- ngrok — For public URL tunneling (required only if using `start.sh`)

## Startup Scripts

**`start.sh`** — Combined launcher for Flask + ngrok:
- Creates `.run/` directory for PIDs and logs
- Checks prerequisites (.env file, ngrok installation)
- Starts Flask app in background (port 5555)
- Starts ngrok tunnel pointing to Flask
- Queries ngrok API to display public URL
- Traps Ctrl+C to cleanly stop both processes
- Outputs: local URL, public ngrok URL, log file paths

**`stop.sh`** — Graceful shutdown:
- Reads PID files from `.run/`
- Sends kill signals to Flask and ngrok
- Cleans up PID files
- Safe to run even if processes aren't running

**Process management:**
- PIDs stored in `.run/flask.pid` and `.run/ngrok.pid`
- Both scripts are executable (`chmod +x` already applied)
- Use `./start.sh` for single-command startup
- Use `./stop.sh` from another terminal if needed
