"""
AeroPlan-Agent :: Camera Stream & Monitoring Service

Manages the lifecycle of live CCTV, webcam, RTSP, and video file streams:
- Thread-safe background frame ingestion workers.
- Bounded deques (maxlen=2) to prevent memory growth and lag.
- Configurable sampling intervals and heartbeat tracking.
- Automatic reconnect with exponential backoff.
- Synthetic frame generation fallback for headless/CI test environments.
- Clean start / stop / restart lifecycle transitions.
"""
import time
import datetime as dt
import logging
import threading
from collections import deque
from typing import Dict, Any, Optional, Tuple, List
import cv2
import numpy as np

from backend.core.database import get_db_session
from backend.models.db_models import Camera

logger = logging.getLogger("aeroplan.camera")


class CameraWorker(threading.Thread):
    """
    Background worker thread reading frames from a single camera source.
    Stores the most recent frame in a bounded deque (maxlen=2).
    """

    def __init__(
        self,
        camera_id: str,
        name: str,
        stream_type: str,
        stream_url: str,
        fps: float = 1.0,
        frame_interval_sec: float = 2.0,
        latitude: float = 12.9716,
        longitude: float = 77.5946,
        auto_detect_hazards: bool = True,
    ):
        super().__init__(name=f"CameraWorker-{camera_id}", daemon=True)
        self.camera_id = camera_id
        self.camera_name = name
        self.stream_type = stream_type.lower()
        self.stream_url = stream_url or "0"
        self.fps = max(0.1, float(fps))
        self.frame_interval_sec = max(0.5, float(frame_interval_sec))
        self.latitude = float(latitude)
        self.longitude = float(longitude)
        self.auto_detect_hazards = bool(auto_detect_hazards)

        self._running = False
        self._stop_event = threading.Event()
        self._buffer: deque = deque(maxlen=2)
        self.status = "idle"  # idle, running, error, stopped, reconnecting
        self.error_message: Optional[str] = None
        self.last_heartbeat: Optional[dt.datetime] = None
        self.total_frames_captured: int = 0
        self.cap: Optional[cv2.VideoCapture] = None
        self._last_scan_ts: float = 0.0
        self.last_detections: List[Dict[str, Any]] = []
        self.last_person_count: int = 0
        self.last_hazard_cues: List[str] = []
        self.last_escalation: Optional[Dict[str, Any]] = None

    def start_worker(self):
        if self._running:
            return
        self._running = True
        self._stop_event.clear()
        self.status = "starting"
        self.start()

    def stop_worker(self, timeout: float = 3.0):
        self._running = False
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=timeout)
        self._release_capture()
        self.status = "stopped"

    def _release_capture(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception as e:
                logger.debug(f"Error releasing capture for {self.camera_id}: {e}")
            self.cap = None

    def _generate_synthetic_frame(self, text_extra: str = "") -> np.ndarray:
        """Generates a synthetic surveillance test frame for CI/headless runs."""
        h, w = 480, 640
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        # Gradient background
        for y in range(h):
            frame[y, :, 0] = int(18 + 20 * (y / h))
            frame[y, :, 1] = int(24 + 30 * (y / h))
            frame[y, :, 2] = int(36 + 45 * (y / h))

        # Grid lines
        for x in range(0, w, 40):
            cv2.line(frame, (x, 0), (x, h), (40, 50, 70), 1)
        for y in range(0, h, 40):
            cv2.line(frame, (0, y), (w, y), (40, 50, 70), 1)

        # Reticle and metadata overlay
        ts = dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        cv2.putText(frame, f"AEROPLAN-AI CCTV FEED: {self.camera_name}", (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 220, 255), 2)
        cv2.putText(frame, f"ID: {self.camera_id} | TYPE: {self.stream_type.upper()}", (20, 65),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 200, 220), 1)
        cv2.putText(frame, f"TIMESTAMP: {ts}", (20, 90),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (100, 255, 120), 1)
        cv2.putText(frame, f"FRAMES CAPTURED: {self.total_frames_captured}", (20, 115),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
        if text_extra:
            cv2.putText(frame, text_extra, (20, 145),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1)

        # Crosshairs in center
        cx, cy = w // 2, h // 2
        cv2.drawMarker(frame, (cx, cy), (0, 255, 180), markerType=cv2.MARKER_CROSS, markerSize=30, thickness=1)
        return frame

    def _open_capture(self) -> bool:
        self._release_capture()
        if self.stream_type == "synthetic":
            return True

        src = self.stream_url
        if self.stream_type == "webcam":
            try:
                src = int(self.stream_url)
            except ValueError:
                src = 0

        try:
            self.cap = cv2.VideoCapture(src)
            if self.cap.isOpened():
                return True
            else:
                logger.warning(f"VideoCapture failed to open source: {src}")
                return False
        except Exception as e:
            logger.warning(f"Error opening VideoCapture for {self.camera_id}: {e}")
            return False

    def run(self):
        logger.info(f"Started CameraWorker for {self.camera_id} ({self.camera_name})")
        backoff_sec = 1.0

        while self._running and not self._stop_event.is_set():
            # Connect or reconnect
            if self.stream_type != "synthetic" and (self.cap is None or not self.cap.isOpened()):
                self.status = "reconnecting"
                ok = self._open_capture()
                if not ok:
                    self.error_message = f"Unable to open stream at {self.stream_url}"
                    self.status = "error"
                    # Put a synthetic diagnostic frame so consumer has visual status
                    err_frame = self._generate_synthetic_frame("STATUS: CONNECTION FAILED (RETRYING)")
                    self._buffer.append((err_frame, dt.datetime.utcnow()))
                    self._stop_event.wait(timeout=backoff_sec)
                    backoff_sec = min(15.0, backoff_sec * 2.0)
                    continue
                else:
                    backoff_sec = 1.0
                    self.error_message = None

            self.status = "running"
            frame = None

            if self.stream_type == "synthetic":
                frame = self._generate_synthetic_frame()
                self.total_frames_captured += 1
                self.last_heartbeat = dt.datetime.utcnow()
                self._buffer.append((frame, self.last_heartbeat))
            else:
                try:
                    ret, raw_frame = self.cap.read()
                    if ret and raw_frame is not None:
                        self.total_frames_captured += 1
                        self.last_heartbeat = dt.datetime.utcnow()
                        self.error_message = None
                        self._buffer.append((raw_frame, self.last_heartbeat))
                        self._maybe_scan_frame(raw_frame)
                    else:
                        # Stream dropped or ended (e.g. video file reached EOF)
                        if self.stream_type == "file":
                            # Loop video file
                            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        else:
                            self.status = "error"
                            self.error_message = "Stream interrupted / dropped frame"
                            self._release_capture()
                except Exception as e:
                    self.status = "error"
                    self.error_message = str(e)
                    self._release_capture()

            self._stop_event.wait(timeout=self.frame_interval_sec)

        self._release_capture()
        logger.info(f"Stopped CameraWorker for {self.camera_id}")

    def _maybe_scan_frame(self, frame: np.ndarray) -> None:
        """Periodically runs vision detection on live frames and auto-escalates hazards."""
        if not self.auto_detect_hazards or self.stream_type == "synthetic":
            return
        now = time.monotonic()
        scan_interval = max(2.0, self.frame_interval_sec)
        if (now - self._last_scan_ts) < scan_interval:
            return
        self._last_scan_ts = now

        try:
            from backend.ml import detector
            from backend.ml.labels import EMERGENCY_CLASSES, PERSON_CLASSES, normalize_label
            from backend.models.schemas import DetectionOut

            raw_dets = detector.detect(frame) or []
            normalized_dets: List[DetectionOut] = []
            person_count = 0
            hazard_set = set()
            serializable_dets: List[Dict[str, Any]] = []

            for d in raw_dets:
                bbox = d.get("bbox")
                if not bbox or len(bbox) < 4:
                    continue
                lbl = normalize_label(str(d.get("label", "object")))
                conf = round(float(d.get("confidence", 0.0)), 2)
                if lbl in PERSON_CLASSES or lbl == "pedestrian":
                    person_count += 1
                if lbl in EMERGENCY_CLASSES:
                    hazard_set.add(lbl)
                coords = [float(v) for v in bbox[:4]]
                normalized_dets.append(DetectionOut(label=lbl, confidence=conf, bbox=coords))
                serializable_dets.append({"label": lbl, "confidence": conf, "bbox": coords})

            self.last_detections = serializable_dets
            self.last_person_count = person_count
            self.last_hazard_cues = sorted(hazard_set)

            if hazard_set:
                from backend.api.routes_emergency import _build_live_camera_escalation

                with get_db_session() as db:
                    esc = _build_live_camera_escalation(
                        hazard_set=hazard_set,
                        normalized_dets=normalized_dets,
                        person_count=person_count,
                        latitude=self.latitude,
                        longitude=self.longitude,
                        alert_phone=None,
                        db=db,
                        trapped_no_exit=False,
                        raw_dets=raw_dets,
                        frame=frame,
                    )
                    self.last_escalation = {
                        "incident_id": esc.get("incident_id"),
                        "assistance_request_id": esc.get("assistance_request_id"),
                        "hazard_type": esc.get("hazard_type"),
                        "triggered": esc.get("triggered"),
                        "cooldown_active": esc.get("cooldown_active"),
                        "target_phone": esc.get("target_phone"),
                        "escalated_at": esc.get("escalated_at"),
                    }
        except Exception as exc:
            logger.debug(f"CameraWorker hazard scan skipped for {self.camera_id}: {exc}")

    def get_latest_frame(self) -> Tuple[bool, Optional[np.ndarray], Optional[dt.datetime], Optional[str]]:
        if not self._buffer:
            if self.status == "error":
                return False, None, None, self.error_message or "Stream error"
            return False, None, None, "No frames captured yet"
        frame, ts = self._buffer[-1]
        return True, frame, ts, None


class CameraService:
    """
    Central manager for all registered surveillance cameras and video streams.
    """

    _instance: Optional["CameraService"] = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(CameraService, cls).__new__(cls)
                cls._instance._workers: Dict[str, CameraWorker] = {}
                cls._instance._initialized = False
            return cls._instance

    def initialize(self):
        with self._lock:
            if self._initialized:
                return
            self._ensure_seed_cameras()
            self._initialized = True

    def _ensure_seed_cameras(self):
        """Seeds default reference CCTV cameras if database is empty."""
        try:
            with get_db_session() as db:
                count = db.query(Camera).count()
                if count == 0:
                    seed_cams = [
                        Camera(
                            id="cam-blr-mgroad-01",
                            name="Bangalore MG Road Junction - Cam 01",
                            stream_type="synthetic",
                            stream_url="synthetic://feed-01",
                            latitude=12.9716,
                            longitude=77.5946,
                            fps=1.0,
                            frame_interval_sec=2.0,
                            is_enabled=True,
                            status="idle",
                        ),
                        Camera(
                            id="cam-blr-koramangala-02",
                            name="Koramangala 80ft Road - Cam 02",
                            stream_type="synthetic",
                            stream_url="synthetic://feed-02",
                            latitude=12.9352,
                            longitude=77.6245,
                            fps=1.0,
                            frame_interval_sec=2.0,
                            is_enabled=True,
                            status="idle",
                        ),
                        Camera(
                            id="cam-blr-indiranagar-03",
                            name="Indiranagar 100ft Road - Cam 03",
                            stream_type="synthetic",
                            stream_url="synthetic://feed-03",
                            latitude=12.9784,
                            longitude=77.6408,
                            fps=1.0,
                            frame_interval_sec=2.0,
                            is_enabled=True,
                            status="idle",
                        ),
                    ]
                    db.add_all(seed_cams)
                    db.commit()
                    logger.info(f"Seeded {len(seed_cams)} reference CCTV camera records.")
        except Exception as e:
            logger.warning(f"Could not seed cameras: {e}")

    def _serialize_camera(self, c: Camera) -> Dict[str, Any]:
        w = self._workers.get(c.id)
        status = w.status if w else c.status
        heartbeat = (w.last_heartbeat if w and w.last_heartbeat else c.last_heartbeat)
        err = w.error_message if w else c.error_message
        return {
            "id": c.id,
            "name": c.name,
            "stream_type": c.stream_type,
            "stream_url": c.stream_url,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "fps": c.fps,
            "frame_interval_sec": c.frame_interval_sec,
            "is_enabled": c.is_enabled,
            "status": status,
            "last_heartbeat": heartbeat.isoformat() if heartbeat else None,
            "error_message": err,
            "person_count": w.last_person_count if w else 0,
            "hazard_cues": w.last_hazard_cues if w else [],
            "detected_objects": w.last_detections if w else [],
            "last_escalation": w.last_escalation if w else None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }

    def list_cameras(self) -> List[Dict[str, Any]]:
        self.initialize()
        results = []
        try:
            with get_db_session() as db:
                cams = db.query(Camera).all()
                for c in cams:
                    results.append(self._serialize_camera(c))
        except Exception as e:
            logger.error(f"Error listing cameras: {e}")
        return results

    def get_camera(self, camera_id: str) -> Optional[Dict[str, Any]]:
        self.initialize()
        try:
            with get_db_session() as db:
                c = db.query(Camera).filter(Camera.id == camera_id).first()
                if not c:
                    return None
                return self._serialize_camera(c)
        except Exception as e:
            logger.error(f"Error getting camera {camera_id}: {e}")
            return None

    def register_camera(self, data: Dict[str, Any]) -> Dict[str, Any]:
        self.initialize()
        with get_db_session() as db:
            cam = Camera(
                name=data["name"],
                stream_type=data.get("stream_type", "webcam"),
                stream_url=data.get("stream_url", "0"),
                latitude=float(data["latitude"]),
                longitude=float(data["longitude"]),
                fps=float(data.get("fps", 1.0)),
                frame_interval_sec=float(data.get("frame_interval_sec", 2.0)),
                is_enabled=bool(data.get("is_enabled", True)),
                status="idle",
            )
            db.add(cam)
            db.commit()
            db.refresh(cam)
            res = self.get_camera(cam.id)
            return res

    def start_camera(self, camera_id: str) -> bool:
        self.initialize()
        cam_info = self.get_camera(camera_id)
        if not cam_info:
            return False

        with self._lock:
            existing = self._workers.get(camera_id)
            if existing and existing._running:
                return True

            worker = CameraWorker(
                camera_id=camera_id,
                name=cam_info["name"],
                stream_type=cam_info["stream_type"],
                stream_url=cam_info["stream_url"],
                fps=cam_info["fps"],
                frame_interval_sec=cam_info["frame_interval_sec"],
                latitude=cam_info["latitude"],
                longitude=cam_info["longitude"],
            )
            self._workers[camera_id] = worker
            worker.start_worker()

            # Update DB status
            try:
                with get_db_session() as db:
                    c = db.query(Camera).filter(Camera.id == camera_id).first()
                    if c:
                        c.status = "running"
                        db.commit()
            except Exception as e:
                logger.debug(f"Failed to update camera status in DB: {e}")

            return True

    def stop_camera(self, camera_id: str) -> bool:
        with self._lock:
            worker = self._workers.get(camera_id)
            if worker:
                worker.stop_worker()
                del self._workers[camera_id]

            try:
                with get_db_session() as db:
                    c = db.query(Camera).filter(Camera.id == camera_id).first()
                    if c:
                        c.status = "stopped"
                        db.commit()
            except Exception as e:
                logger.debug(f"Failed to update camera status in DB: {e}")

            return True

    def restart_camera(self, camera_id: str) -> bool:
        self.stop_camera(camera_id)
        time.sleep(0.5)
        return self.start_camera(camera_id)

    def get_latest_frame(self, camera_id: str) -> Tuple[bool, Optional[np.ndarray], Optional[dt.datetime], Optional[str]]:
        worker = self._workers.get(camera_id)
        if not worker or not worker._running:
            # Auto-start if registered
            ok = self.start_camera(camera_id)
            if ok:
                worker = self._workers.get(camera_id)
                # Give worker a moment to capture first frame
                time.sleep(0.2)

        if not worker:
            return False, None, None, f"Camera {camera_id} is not running"

        return worker.get_latest_frame()

    def shutdown_all(self):
        with self._lock:
            for cid, w in list(self._workers.items()):
                w.stop_worker()
            self._workers.clear()


# Global singleton instance
camera_service = CameraService()

