# CCTV Dashboard

A Flask-based web dashboard for monitoring RTSP camera streams with live object detection.

## Features

- **Live RTSP Streaming** — View multiple IP cameras in your browser as MJPEG streams (~30 fps)
- **Object Detection** — YOLOv8n detects people and vehicles with bounding boxes and confidence scores
- **Detection Counts** — Live badge showing detected objects per camera (e.g., "2 persons, 1 car")
- **Camera Management** — Add/edit camera URLs and names via web UI, changes persist
- **Connection Status** — Real-time status indicators (green online, red offline, yellow connecting)
- **Responsive Design** — Dark theme UI, works on desktop and mobile
- **Fullscreen View** — Click fullscreen button on any camera to expand

## Quick Start

### 1. Clone and Install

```bash
git clone <repo>
cd cctv-dashboard
pip install -r requirements.txt
```

### 2. Configure Cameras

Copy the example config:
```bash
cp .env.example .env
```

Edit `.env` with your camera details:
```
CAM1_NAME=Front Door
CAM1_URL=rtsp://admin:password@192.168.1.100:554/Streaming/Channels/101

CAM2_NAME=Back Yard
CAM2_URL=rtsp://admin:password@192.168.1.101:554/Streaming/Channels/101
```

Add more cameras by incrementing the number:
```
CAM3_NAME=Side Gate
CAM3_URL=rtsp://admin:password@192.168.1.102:554/Streaming/Channels/101
```

### 3. Run

**Option A: Local only**
```bash
python app.py
```
Open your browser to **http://localhost:5555**

**Option B: With public access (ngrok)**
```bash
./start.sh
```
This starts both the Flask app and ngrok tunnel. You'll get:
- Local URL: `http://localhost:5555`
- Public URL: `https://xxxxx.ngrok.io` (printed in terminal)

To stop both services:
```bash
./stop.sh
# or press Ctrl+C if start.sh is running in foreground
```

**Requirements for ngrok:**
- Install ngrok: https://ngrok.com/download
- Optional: Sign up for free account to get longer tunnel sessions

## Configuration

### Environment Variables

**Camera Setup:**
- `CAM1_NAME`, `CAM1_URL` — First camera name and RTSP URL
- `CAM2_NAME`, `CAM2_URL` — Second camera (repeat for more)
- Add `CAM3_*`, `CAM4_*`, etc. for additional cameras

**Object Detection:**
- `DETECTION_ENABLED=true|false` — Toggle detection on/off (default: true)
- `DETECTION_INTERVAL=5` — Run detection every Nth frame (default: 5). Higher = faster but less responsive.

## Architecture

**Backend:** Single-file Flask app (`app.py`)
- `CameraStream` class handles RTSP capture in background threads
- YOLOv8n model loaded once at startup
- Detection runs every Nth frame, boxes cached and drawn on all frames
- MJPEG generator yields encoded frames in real-time

**Frontend:** Single-page app (`templates/index.html`)
- Polls `/api/status` every 3s for connection status and detection counts
- Displays MJPEG streams as `<img>` elements
- Settings modal for updating camera URLs/names

**API Endpoints:**
- `GET /` — Dashboard page
- `GET /video/<cam_id>` — MJPEG stream for camera
- `GET /api/status` — JSON: camera status + detection counts
- `POST /api/update` — Update camera name/URL (in-memory, resets on restart)
- `GET /api/snapshot/<cam_id>` — Single JPEG frame

## Detection

**Models:** YOLOv8n (nano, ~6MB)
- Auto-downloads on first run
- Runs on CPU (no GPU required)
- Detects: person, car, motorcycle, bus, truck

**Performance:**
- ~30-50ms per inference (every 5 frames = ~6 detections/sec per camera)
- No impact on ~30fps MJPEG streaming
- Light on CPU/memory (nano model, shared across cameras)

**Disable Detection:**
```
DETECTION_ENABLED=false
```

## Troubleshooting

### "Cannot connect to camera"
- Verify RTSP URL is reachable: `ffprobe rtsp://user:pass@ip:port/path`
- Check firewall rules
- Confirm camera is powered on and connected

### Detection not working
- Verify `DETECTION_ENABLED=true` in `.env`
- Check console for model loading errors
- First run auto-downloads model (~6MB) — takes 1-2 minutes

### Changes to camera URL don't persist
- Changes via UI are in-memory only. Edit `.env` for permanent changes.
- Restart app after editing `.env`

## Development

See `CLAUDE.md` for architecture details and development commands.

## License

MIT
