# Object Detection Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add YOLOv8n-based object detection for people and vehicles on each camera stream, with bounding box labels drawn on video and a live count overlay on the dashboard.

**Architecture:** YOLO model loaded once at startup, shared across camera threads. Detection runs every Nth frame inside `CameraStream._capture_loop()`, caching results. Cached boxes are drawn on every frame before JPEG encoding. Detection counts are merged into the existing `/api/status` endpoint and rendered as a badge on each camera card.

**Tech Stack:** ultralytics (YOLOv8n), OpenCV (drawing), Flask (existing)

---

### Task 1: Add ultralytics dependency and detection config

**Files:**
- Modify: `requirements.txt`
- Modify: `.env.example`
- Modify: `.env`

**Step 1: Add ultralytics to requirements.txt**

Add `ultralytics` after the existing dependencies in `requirements.txt`:

```
flask==3.1.0
opencv-python-headless==4.10.0.84
python-dotenv==1.0.1
ultralytics>=8.0.0
```

**Step 2: Add detection env vars to .env.example and .env**

Append to both `.env.example` and `.env`:

```
DETECTION_ENABLED=true
DETECTION_INTERVAL=5
```

**Step 3: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: ultralytics and its dependencies (torch, torchvision) install successfully. YOLOv8n model will auto-download on first use.

**Step 4: Commit**

```bash
git add requirements.txt .env.example
git commit -m "chore: add ultralytics dependency and detection config"
```

---

### Task 2: Load YOLO model and add detection config to app.py

**Files:**
- Modify: `app.py:1-27` (imports and config section)

**Step 1: Add YOLO import and config loading**

Replace the imports and config section of `app.py` (lines 1-27) with:

```python
import cv2
import os
import threading
import time
from dotenv import load_dotenv
from flask import Flask, Response, render_template, request, jsonify
from ultralytics import YOLO

load_dotenv()

app = Flask(__name__)

# Detection config
DETECTION_ENABLED = os.environ.get("DETECTION_ENABLED", "true").lower() == "true"
DETECTION_INTERVAL = int(os.environ.get("DETECTION_INTERVAL", "5"))

# YOLO model (loaded once, shared across threads — thread-safe for inference)
yolo_model = YOLO("yolov8n.pt") if DETECTION_ENABLED else None

# COCO classes to detect: person=0, car=2, motorcycle=3, bus=5, truck=7
DETECT_CLASSES = {0: "person", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def load_cameras_from_env():
    """Build camera config from CAM<N>_NAME / CAM<N>_URL env vars."""
    cameras = {}
    i = 1
    while True:
        name = os.environ.get(f"CAM{i}_NAME")
        url = os.environ.get(f"CAM{i}_URL")
        if not url:
            break
        cameras[f"cam{i}"] = {"name": name or f"Camera {i}", "url": url}
        i += 1
    return cameras


CAMERAS = load_cameras_from_env()
```

**Step 2: Verify model loads**

Run: `python -c "from ultralytics import YOLO; m = YOLO('yolov8n.pt'); print('Model loaded:', m.model_name)"`
Expected: Model downloads (first time) and prints confirmation.

**Step 3: Commit**

```bash
git add app.py
git commit -m "feat: load YOLOv8n model and detection config at startup"
```

---

### Task 3: Add detection logic to CameraStream

**Files:**
- Modify: `app.py` — `CameraStream.__init__` (lines 30-40) and `_capture_loop` (lines 54-92)

**Step 1: Add detection state to __init__**

Replace `CameraStream.__init__` with:

```python
def __init__(self, cam_id, name, url):
    self.cam_id = cam_id
    self.name = name
    self.url = url
    self.frame = None
    self.lock = threading.Lock()
    self.running = False
    self.connected = False
    self.error = None
    self.thread = None
    # Detection state
    self.detections = {}  # {"person": 2, "car": 1}
    self._cached_boxes = []  # [(x1, y1, x2, y2, label, conf), ...]
    self._frame_count = 0
```

**Step 2: Add detection + drawing to _capture_loop**

Replace `_capture_loop` with:

```python
def _capture_loop(self):
    while self.running:
        cap = None
        try:
            cap = cv2.VideoCapture(self.url)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not cap.isOpened():
                self.error = "Cannot connect to camera"
                self.connected = False
                time.sleep(5)
                continue

            self.connected = True
            self.error = None
            consecutive_failures = 0

            while self.running and consecutive_failures < 30:
                ret, frame = cap.read()
                if not ret:
                    consecutive_failures += 1
                    time.sleep(0.1)
                    continue
                consecutive_failures = 0
                self._frame_count += 1

                # Run detection every Nth frame
                if DETECTION_ENABLED and yolo_model and self._frame_count % DETECTION_INTERVAL == 0:
                    self._run_detection(frame)

                # Draw cached boxes on every frame
                if DETECTION_ENABLED and self._cached_boxes:
                    frame = self._draw_boxes(frame)

                with self.lock:
                    self.frame = frame

            if consecutive_failures >= 30:
                self.error = "Stream lost, reconnecting..."
                self.connected = False

        except Exception as e:
            self.error = str(e)
            self.connected = False
        finally:
            if cap:
                cap.release()
            if self.running:
                time.sleep(3)
```

**Step 3: Add _run_detection and _draw_boxes methods**

Add these methods to `CameraStream`, after `_capture_loop` and before `get_frame_bytes`:

```python
def _run_detection(self, frame):
    """Run YOLOv8 inference and cache results."""
    results = yolo_model(frame, verbose=False)[0]
    boxes = []
    counts = {}
    for box in results.boxes:
        cls_id = int(box.cls[0])
        if cls_id not in DETECT_CLASSES:
            continue
        label = DETECT_CLASSES[cls_id]
        conf = float(box.conf[0])
        x1, y1, x2, y2 = map(int, box.xyxy[0])
        boxes.append((x1, y1, x2, y2, label, conf))
        counts[label] = counts.get(label, 0) + 1
    self._cached_boxes = boxes
    self.detections = counts

def _draw_boxes(self, frame):
    """Draw cached bounding boxes and labels on the frame."""
    annotated = frame.copy()
    for x1, y1, x2, y2, label, conf in self._cached_boxes:
        color = (0, 255, 0) if label == "person" else (255, 165, 0)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        text = f"{label} {conf:.0%}"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1)
        cv2.rectangle(annotated, (x1, y1 - th - 8), (x1 + tw + 4, y1), color, -1)
        cv2.putText(annotated, text, (x1 + 2, y1 - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
    return annotated
```

**Step 4: Verify app starts without errors**

Run: `python -c "import app; print('Streams:', list(app.streams.keys()))"`
Expected: Prints camera stream IDs without errors.

**Step 5: Commit**

```bash
git add app.py
git commit -m "feat: add YOLOv8 detection and box drawing to camera streams"
```

---

### Task 4: Add detection counts to /api/status

**Files:**
- Modify: `app.py` — `status()` route (lines 144-153)

**Step 1: Merge detections into status response**

Replace the `status()` function with:

```python
@app.route("/api/status")
def status():
    result = {}
    for cam_id, s in streams.items():
        result[cam_id] = {
            "name": s.name,
            "connected": s.connected,
            "error": s.error,
            "detections": s.detections,
        }
    return jsonify(result)
```

**Step 2: Commit**

```bash
git add app.py
git commit -m "feat: include detection counts in /api/status response"
```

---

### Task 5: Add detection count badge to frontend

**Files:**
- Modify: `templates/index.html` — camera card HTML (line 251) and pollStatus handler (lines 269-310)

**Step 1: Add detection badge element to camera card template**

In `templates/index.html`, find the camera card innerHTML (around line 246-264). Add a `<span>` for the detection count after the status span. The card innerHTML becomes:

```javascript
card.innerHTML = `
  <div class="cam-header">
    <div class="left">
      <span class="status-dot connecting" id="dot-${id}"></span>
      <span class="cam-name" id="name-${id}">${id}</span>
      <span class="cam-status" id="status-${id}">Connecting...</span>
      <span class="cam-detections" id="detections-${id}"></span>
    </div>
    <button onclick="openModal('${id}')">Settings</button>
  </div>
  <div class="cam-body" id="body-${id}">
    <div class="placeholder" id="placeholder-${id}">
      <svg width="48" height="48" fill="none" stroke="#444" stroke-width="1.5" viewBox="0 0 24 24">
        <path d="M15.75 10.5l4.72-4.72a.75.75 0 011.28.53v11.38a.75.75 0 01-1.28.53l-4.72-4.72M4.5 18.75h9a2.25 2.25 0 002.25-2.25v-9A2.25 2.25 0 0013.5 5.25h-9A2.25 2.25 0 002.25 7.5v9a2.25 2.25 0 002.25 2.25z"/>
      </svg>
      <p>Connecting to camera...</p>
    </div>
    <button class="fullscreen-btn" onclick="goFullscreen('body-${id}')" title="Fullscreen">&#x26F6;</button>
  </div>
`;
```

**Step 2: Add CSS for the detection badge**

Add this CSS rule in the `<style>` block (after `.cam-header .cam-status` rule, around line 81):

```css
.cam-detections {
  font-size: 11px;
  color: #00e676;
  background: rgba(0, 230, 118, 0.1);
  padding: 2px 8px;
  border-radius: 4px;
}

.cam-detections:empty { display: none; }
```

**Step 3: Update pollStatus to render detection counts**

In the `pollStatus` function, after `nameEl.textContent = info.name;` (around line 280), add:

```javascript
// Update detection counts
const detectEl = document.getElementById(`detections-${id}`);
if (info.detections && Object.keys(info.detections).length > 0) {
  detectEl.textContent = Object.entries(info.detections)
    .map(([label, count]) => `${count} ${label}${count > 1 ? 's' : ''}`)
    .join(', ');
} else {
  detectEl.textContent = '';
}
```

**Step 4: Verify the dashboard renders correctly**

Run: `python app.py`
Open: `http://localhost:5555`
Expected: Dashboard loads, camera cards show detection badge (empty when no detections, shows counts like "2 persons, 1 car" when objects are detected).

**Step 5: Commit**

```bash
git add templates/index.html
git commit -m "feat: add detection count badge to camera cards"
```

---

### Task 6: Final integration test and cleanup

**Step 1: Run the full app with detection enabled**

Ensure `.env` has `DETECTION_ENABLED=true` and `DETECTION_INTERVAL=5`.

Run: `python app.py`
Expected:
- Console shows "CCTV Dashboard running at: http://localhost:5555"
- Dashboard loads at localhost:5555
- Connected cameras show bounding boxes on detected people/vehicles
- Camera card headers show live counts (e.g., "2 persons, 1 car")
- Counts update every 3s with status poll

**Step 2: Test with detection disabled**

Set `DETECTION_ENABLED=false` in `.env`, restart app.
Expected: Streams show normally without any boxes or detection badges.

**Step 3: Update CLAUDE.md**

Add detection info to the Architecture and Configuration sections of `CLAUDE.md`.

**Step 4: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md with detection feature"
```
