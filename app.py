import cv2
import os
import secrets
import threading
import time
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, Response, render_template, request, jsonify, session, redirect, url_for
from ultralytics import YOLO

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# Auth config — set both to enable login protection
AUTH_USERNAME = os.environ.get("DASHBOARD_USERNAME", "")
AUTH_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "")
AUTH_ENABLED = bool(AUTH_USERNAME and AUTH_PASSWORD)


def login_required(f):
    """Decorator that redirects to login page if auth is enabled and user is not logged in."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if AUTH_ENABLED and not session.get("authenticated"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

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


class CameraStream:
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

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)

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

    def get_frame_bytes(self):
        with self.lock:
            if self.frame is None:
                return None
            _, buf = cv2.imencode(".jpg", self.frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            return buf.tobytes()


# Initialize camera streams
streams: dict[str, CameraStream] = {}
for cam_id, cfg in CAMERAS.items():
    streams[cam_id] = CameraStream(cam_id, cfg["name"], cfg["url"])


def generate_mjpeg(cam_id):
    """Generator that yields MJPEG frames."""
    while True:
        stream = streams.get(cam_id)
        if not stream:
            break
        frame_bytes = stream.get_frame_bytes()
        if frame_bytes:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
            )
        else:
            time.sleep(0.1)
        time.sleep(0.033)  # ~30 fps cap


@app.route("/login", methods=["GET", "POST"])
def login():
    if not AUTH_ENABLED:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if username == AUTH_USERNAME and password == AUTH_PASSWORD:
            session["authenticated"] = True
            return redirect(url_for("index"))
        return render_template("login.html", error="Username atau password salah")
    return render_template("login.html", error=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    cam_data = {
        cam_id: {"name": s.name, "url": s.url}
        for cam_id, s in streams.items()
    }
    return render_template("index.html", cameras=cam_data, auth_enabled=AUTH_ENABLED)


@app.route("/video/<cam_id>")
@login_required
def video_feed(cam_id):
    if cam_id not in streams:
        return "Camera not found", 404
    return Response(
        generate_mjpeg(cam_id),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/api/status")
@login_required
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


@app.route("/api/update", methods=["POST"])
@login_required
def update_camera():
    data = request.json
    cam_id = data.get("cam_id")
    new_url = data.get("url", "").strip()
    new_name = data.get("name", "").strip()

    if cam_id not in streams:
        return jsonify({"error": "Camera not found"}), 404
    if not new_url:
        return jsonify({"error": "URL is required"}), 400

    stream = streams[cam_id]
    stream.stop()
    stream.url = new_url
    if new_name:
        stream.name = new_name
    stream.frame = None
    stream.connected = False
    stream.error = None
    stream.start()

    return jsonify({"ok": True})


@app.route("/api/snapshot/<cam_id>")
@login_required
def snapshot(cam_id):
    if cam_id not in streams:
        return "Camera not found", 404
    frame_bytes = streams[cam_id].get_frame_bytes()
    if not frame_bytes:
        return "No frame available", 503
    return Response(frame_bytes, mimetype="image/jpeg")


if __name__ == "__main__":
    for s in streams.values():
        s.start()
    port = int(os.environ.get("PORT", "5555"))
    if AUTH_ENABLED:
        print(f"\n  Auth enabled — login with DASHBOARD_USERNAME / DASHBOARD_PASSWORD")
    print(f"\n  CCTV Dashboard running at: http://localhost:{port}\n")
    app.run(host="0.0.0.0", port=port, threaded=True)
