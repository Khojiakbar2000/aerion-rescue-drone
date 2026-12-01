from __future__ import annotations

import json
import math
import os
import time
import uuid
from functools import lru_cache, wraps
from threading import RLock
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MEDIA = ROOT / "aerion" / "media"
ARTIFACTS = ROOT / "aerion" / "artifacts"
MEDIA.mkdir(parents=True, exist_ok=True)
ARTIFACTS.mkdir(parents=True, exist_ok=True)
DEFAULT_VIDEO = MEDIA / "search.mp4"
# This legacy clip is retained for backwards compatibility only. It contains
# rendered boxes and must never be used for accuracy evaluation.
SOURCE_VIDEO = ROOT / "demo" / "sage_uav_camera_view.mp4"
MODEL_PATH = ROOT / "models" / "yolo" / "yolo26n.pt"
STANDARD_IMGSZ = 640
ENHANCED_TILE_SIZE = 896
ENHANCED_IMGSZ = 640
INFERENCE_LOCK = RLock()


def serialized_inference(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with INFERENCE_LOCK:
            return function(*args, **kwargs)
    return wrapped


@lru_cache(maxsize=1)
def get_pipeline():
    return RescuePipeline()


@dataclass
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    track_id: int | None = None
    north_m: float | None = None
    east_m: float | None = None
    uncertainty_m: float | None = None
    track_confidence: float | None = None
    track_state: str = "candidate"
    hits: int = 0
    history: list[list[float]] = field(default_factory=list)
    image_history: list[list[float]] = field(default_factory=list)


def box_iou(a: Any, b: Any) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    x1, y1 = np.maximum(a[:2], b[:2])
    x2, y2 = np.minimum(a[2:], b[2:])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(area_a + area_b - inter, 1e-9)


class ByteTrack:
    """Ultralytics ByteTrack with per-frame lifecycle and bounded image trails."""

    def __init__(self, high_threshold: float = 0.25, low_threshold: float = 0.08,
                 new_threshold: float = 0.28, buffer: int = 18, trail: int = 24):
        from ultralytics.trackers.byte_tracker import BYTETracker
        from ultralytics.utils import IterableSimpleNamespace, YAML
        from ultralytics.utils.checks import check_yaml

        args = YAML.load(check_yaml("bytetrack.yaml"))
        args.update(track_high_thresh=high_threshold, track_low_thresh=low_threshold,
                    new_track_thresh=new_threshold, track_buffer=buffer,
                    match_thresh=0.8, fuse_score=True)
        self.tracker = BYTETracker(IterableSimpleNamespace(**args))
        self.trail_size = trail
        self.history: dict[int, deque[list[float]]] = defaultdict(lambda: deque(maxlen=trail))
        self.ground_history: dict[int, deque[list[float]]] = defaultdict(lambda: deque(maxlen=trail))
        self.hits: dict[int, int] = defaultdict(int)
        self.confidence: dict[int, float] = {}
        self.lifecycle: dict[int, str] = {}

    def update(self, detections: list[Detection], frame_shape: tuple[int, int]) -> None:
        import torch
        from ultralytics.engine.results import Boxes

        rows = [[d.x1, d.y1, d.x2, d.y2, d.confidence, 0.0] for d in detections]
        raw = np.asarray(rows, dtype=np.float32).reshape((-1, 6))
        boxes = Boxes(torch.from_numpy(raw), orig_shape=frame_shape)
        output = self.tracker.update(boxes)
        by_index = {int(row[7]): row for row in output if len(row) >= 8}
        for index, detection in enumerate(detections):
            row = by_index.get(index)
            if row is None:
                continue
            track_id = int(row[4])
            detection.track_id = track_id
            detection.track_confidence = float(row[5])
            detection.track_state = "tracked"
            self.confidence[track_id] = float(row[5])
            self.hits[track_id] += 1
            point = [(detection.x1 + detection.x2) / 2, detection.y2]
            self.history[track_id].append(point)
            detection.image_history = list(self.history[track_id])
            detection.hits = self.hits[track_id]
            self.lifecycle[track_id] = "tracked"
        active = {int(track.track_id) for track in self.tracker.tracked_stracks}
        lost = {int(track.track_id) for track in self.tracker.lost_stracks}
        removed = {int(track.track_id) for track in self.tracker.removed_stracks}
        for track_id in active:
            self.lifecycle[track_id] = "tracked"
        for track_id in lost:
            self.lifecycle[track_id] = "lost"
        for track_id in removed:
            self.lifecycle[track_id] = "removed"


class TemporalConfidence:
    """Track-conditioned confidence smoothing; first detections remain tentative."""

    def __init__(self, history: int = 4, alpha: float = 0.55, minimum_first_hit: float = 0.55):
        self.history = history
        self.alpha = alpha
        self.minimum_first_hit = minimum_first_hit
        self.scores: dict[int, deque[float]] = defaultdict(lambda: deque(maxlen=history))

    def apply(self, detections: list[Detection]) -> list[Detection]:
        kept = []
        for detection in detections:
            key = detection.track_id
            if key is None:
                continue
            scores = self.scores[key]
            scores.append(detection.confidence)
            if len(scores) == 1:
                smoothed = detection.confidence * 0.92
                detection.track_state = "tentative"
            else:
                smoothed = self.alpha * detection.confidence + (1 - self.alpha) * float(np.mean(list(scores)[:-1]))
                detection.track_state = "confirmed" if len(scores) >= 2 else "tentative"
            detection.confidence = float(smoothed)
            kept.append(detection)
        return kept


def _model_device() -> str:
    """Prefer MPS only when PyTorch can actually access a Metal device."""
    try:
        import torch
        return "mps" if torch.backends.mps.is_available() else "cpu"
    except Exception:
        return "cpu"


class RescuePipeline:
    def __init__(self, device: str | None = None):
        from ultralytics import YOLO
        if not MODEL_PATH.exists():
            raise FileNotFoundError(f"YOLO weights missing: {MODEL_PATH}")
        self.model = YOLO(str(MODEL_PATH))
        self.device = device or _model_device()

    def _predict(self, frame: np.ndarray, confidence: float, imgsz: int) -> list[Detection]:
        result = self.model.predict(frame, conf=confidence, imgsz=imgsz, classes=[0],
                                    device=self.device, verbose=False)[0]
        if result.boxes is None:
            return []
        return [Detection(*map(float, box.xyxy[0].tolist()), float(box.conf[0])) for box in result.boxes]

    @serialized_inference
    def detect(self, frame: np.ndarray, mode: str = "enhanced", confidence: float = 0.25,
               telemetry: dict[str, Any] | None = None, tracker: ByteTrack | None = None,
               temporal: TemporalConfidence | None = None, tile_size: int = ENHANCED_TILE_SIZE,
               overlap: float = 0.25, inference_size: int = ENHANCED_IMGSZ) -> tuple[list[Detection], float]:
        started = time.perf_counter()
        if not 0.001 <= confidence <= 0.95:
            raise ValueError("confidence must be between 0.001 and 0.95")
        if mode == "standard":
            detections = self._predict(frame, confidence, STANDARD_IMGSZ)
        elif mode == "enhanced":
            detections = self._tiled_predict(frame, confidence, tile_size, overlap, inference_size)
        else:
            raise ValueError("mode must be 'standard' or 'enhanced'")
        if tracker:
            tracker.update(detections, frame.shape[:2])
        if temporal and mode == "enhanced":
            detections = temporal.apply(detections)
        if telemetry:
            for item in detections:
                position = localize_pixel((item.x1 + item.x2) / 2, item.y2,
                                          frame.shape[1], frame.shape[0], telemetry)
                if position:
                    item.north_m, item.east_m = position["north_m"], position["east_m"]
                    item.uncertainty_m = position["uncertainty_m"]
                    if item.track_id is not None:
                        tracker.ground_history[item.track_id].append([item.north_m, item.east_m]) if tracker else None
                        item.history = list(tracker.ground_history[item.track_id]) if tracker else []
        return detections, (time.perf_counter() - started) * 1000

    def _tiled_predict(self, frame: np.ndarray, confidence: float,
                       tile_size: int, overlap: float, inference_size: int = STANDARD_IMGSZ) -> list[Detection]:
        if not 0 <= overlap < 0.5:
            raise ValueError("tile overlap must be in [0, 0.5)")
        height, width = frame.shape[:2]
        tile_w, tile_h = min(tile_size, width), min(tile_size, height)
        step_x = max(1, int(tile_w * (1 - overlap)))
        step_y = max(1, int(tile_h * (1 - overlap)))
        xs = sorted(set(list(range(0, max(width - tile_w, 0) + 1, step_x)) + [max(width - tile_w, 0)]))
        ys = sorted(set(list(range(0, max(height - tile_h, 0) + 1, step_y)) + [max(height - tile_h, 0)]))
        tiles: list[tuple[int, int, np.ndarray]] = []
        for y in ys:
            for x in xs:
                tiles.append((x, y, frame[y:y + tile_h, x:x + tile_w]))
        candidates = []
        batch_size = min(4, len(tiles))
        for start in range(0, len(tiles), batch_size):
            chunk = tiles[start:start + batch_size]
            results = self.model.predict([tile for _, _, tile in chunk], conf=confidence * 0.8,
                                         imgsz=inference_size, classes=[0], max_det=300,
                                         batch=len(chunk), device=self.device, verbose=False)
            for (x, y, _), result in zip(chunk, results):
                if result.boxes is None:
                    continue
                for box in result.boxes:
                    item = Detection(*map(float, box.xyxy[0].tolist()), float(box.conf[0]))
                    item.x1 += x; item.x2 += x; item.y1 += y; item.y2 += y
                    candidates.append(item)
        return self._weighted_box_merge(candidates, 0.5)

    @staticmethod
    def _weighted_box_merge(items: list[Detection], threshold: float = 0.5) -> list[Detection]:
        """Confidence-weight overlapping tile boxes without inflating scores."""
        pending = sorted(items, key=lambda item: item.confidence, reverse=True)
        merged: list[Detection] = []
        while pending:
            seed = pending.pop(0)
            cluster = [seed]
            rest = []
            seed_box = [seed.x1, seed.y1, seed.x2, seed.y2]
            for candidate in pending:
                if box_iou(seed_box, [candidate.x1, candidate.y1, candidate.x2, candidate.y2]) >= threshold:
                    cluster.append(candidate)
                else:
                    rest.append(candidate)
            pending = rest
            weights = np.asarray([max(d.confidence, 1e-6) for d in cluster], dtype=float)
            coords = np.average(np.asarray([[d.x1, d.y1, d.x2, d.y2] for d in cluster]), axis=0, weights=weights)
            merged.append(Detection(*map(float, coords), max(d.confidence for d in cluster)))
        return merged


def telemetry_at(seconds: float, duration: float) -> dict[str, Any]:
    """Deterministic *simulated* serpentine telemetry, never GPS measurements."""
    progress = (seconds / max(duration, 1e-3)) % 1.0
    row = int(progress * 6)
    fraction = (progress * 6) % 1
    east = (-1 if row % 2 else 1) * (-35 + 70 * fraction)
    north = -28 + row * 11.2
    return {"north_m": north, "east_m": east,
            "altitude_m": 28.0 + 1.5 * math.sin(seconds / 14),
            "heading_deg": 90 if row % 2 == 0 else 270,
            "speed_mps": 3.2 + 0.2 * math.sin(seconds), "telemetry_source": "simulated",
            "roll_deg": 0.0, "pitch_deg": 0.0,
            "altitude_std_m": 0.7, "attitude_std_deg": 1.5}


def _rotation_x(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def _rotation_y(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=float)


def _rotation_z(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def _ground_point(px: float, py: float, width: int, height: int,
                  telemetry: dict[str, Any], fov_deg: float) -> tuple[float, float] | None:
    altitude = float(telemetry.get("altitude_m", 0))
    if altitude <= 0 or width <= 0 or height <= 0 or not 1 < fov_deg < 179:
        return None
    fx = width / (2 * math.tan(math.radians(fov_deg) / 2))
    fy = fx  # square pixels, horizontal FOV calibrated on sensor width
    ray_camera = np.array([(px - width / 2) / fx, (py - height / 2) / fy, 1.0])
    # Nadir mount: camera right -> body right, camera down -> body aft,
    # optical axis -> body down. Optional camera pitch/roll are mount offsets.
    nadir_mount = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
    camera_to_body = (_rotation_y(math.radians(float(telemetry.get("camera_pitch_deg", 0))))
                      @ _rotation_x(math.radians(float(telemetry.get("camera_roll_deg", 0))))
                      @ nadir_mount)
    # The mount basis maps image +x to body +right, image +y to body aft,
    # and the optical axis to body down.
    body_to_ned = (_rotation_z(math.radians(float(telemetry.get("heading_deg", 0))))
                   @ _rotation_y(math.radians(float(telemetry.get("pitch_deg", 0))))
                   @ _rotation_x(math.radians(float(telemetry.get("roll_deg", 0)))))
    ray_ned = body_to_ned @ camera_to_body @ ray_camera
    if ray_ned[2] <= 1e-6:  # ray is at/above horizon; no ground intersection
        return None
    scale = altitude / ray_ned[2]
    return (float(telemetry.get("north_m", 0)) + float(ray_ned[0] * scale),
            float(telemetry.get("east_m", 0)) + float(ray_ned[1] * scale))


def localize_pixel(px: float, py: float, width: int, height: int,
                   telemetry: dict[str, Any], fov_deg: float = 78.0,
                   pixel_std_px: float = 2.5, fov_std_deg: float = 2.0) -> dict[str, Any] | None:
    """Intersect a nadir-camera pixel ray with a flat ground plane and estimate 1σ error."""
    point = _ground_point(px, py, width, height, telemetry, fov_deg)
    if point is None:
        return None
    sigmas = []
    params = [
        ("px", pixel_std_px), ("py", pixel_std_px),
        ("altitude_m", float(telemetry.get("altitude_std_m", 0.7))),
        ("heading_deg", float(telemetry.get("heading_std_deg", 2.0))),
        ("roll_deg", float(telemetry.get("attitude_std_deg", 1.5))),
        ("pitch_deg", float(telemetry.get("attitude_std_deg", 1.5))),
        ("fov_deg", fov_std_deg),
    ]
    for name, sigma in params:
        eps = 1e-3
        args_plus, args_minus = dict(telemetry), dict(telemetry)
        ppx, ppy, pp_fov = px, py, fov_deg
        pmx, pmy, pm_fov = px, py, fov_deg
        if name == "px": ppx += eps; pmx -= eps
        elif name == "py": ppy += eps; pmy -= eps
        elif name == "fov_deg": pp_fov += eps; pm_fov -= eps
        else: args_plus[name] = float(telemetry.get(name, 0)) + eps; args_minus[name] = float(telemetry.get(name, 0)) - eps
        plus = _ground_point(ppx, ppy, width, height, args_plus, pp_fov)
        minus = _ground_point(pmx, pmy, width, height, args_minus, pm_fov)
        if plus is None or minus is None:
            return None
        sigmas.append(((np.asarray(plus) - np.asarray(minus)) / (2 * eps)) * sigma)
    sigma_xy = np.sqrt(np.sum(np.square(np.asarray(sigmas)), axis=0))
    return {"north_m": point[0], "east_m": point[1],
            "uncertainty_m": float(math.sqrt(float(np.sum(sigma_xy ** 2)))),
            "north_std_m": float(sigma_xy[0]), "east_std_m": float(sigma_xy[1]),
            "telemetry_source": telemetry.get("telemetry_source", "simulated")}


def image_to_ground(px: float, py: float, width: int, height: int,
                    telemetry: dict[str, Any], fov_deg: float = 78.0) -> tuple[float, float]:
    result = localize_pixel(px, py, width, height, telemetry, fov_deg)
    if result is None:
        raise ValueError("Camera ray does not intersect ground; check altitude and camera attitude")
    return result["north_m"], result["east_m"]


def _video_path() -> Path:
    if DEFAULT_VIDEO.exists():
        return DEFAULT_VIDEO
    raise FileNotFoundError("Add clean, unannotated aerial footage at aerion/media/search.mp4")


def _video_provenance(path: Path) -> dict[str, str]:
    source_file = MEDIA / "footage-source.json"
    if path.resolve() == DEFAULT_VIDEO.resolve() and source_file.exists():
        try:
            return json.loads(source_file.read_text())
        except (OSError, ValueError):
            pass
    return {"dataset": "uploaded_or_local", "telemetry_source": "simulated"}


def process_video(mode: str = "enhanced", stride: int = 3, confidence: float = 0.25) -> dict[str, Any]:
    with INFERENCE_LOCK:
        pipeline = get_pipeline()
    path = _video_path()
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise RuntimeError(f"Could not open footage: {path}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total / fps if total else 60.0
    track = ByteTrack(buffer=max(6, round(1.5 * fps / max(stride, 1))))
    temporal = TemporalConfidence() if mode == "enhanced" else None
    frames, all_dets, times, stable = [], [], [], defaultdict(list)
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if index % max(1, stride) == 0:
            seconds = index / fps
            telemetry = telemetry_at(seconds, duration)
            dets, elapsed = pipeline.detect(frame, mode, confidence, telemetry, track, temporal)
            times.append(elapsed)
            for detection in dets:
                stable[detection.track_id].append(seconds)
                # Detection coordinates are ground-intersection results. Keep telemetry
                # fields that do not collide, but never replace survivor north/east.
                all_dets.append(serialize_detection(detection, seconds, telemetry))
            frames.append({"frame_index": index, "timestamp_s": round(seconds, 3),
                           "detections": [asdict(detection) for detection in dets], "telemetry": telemetry})
        index += 1
    capture.release()
    run_id = str(uuid.uuid4())[:8]
    metrics = summarize_metrics(all_dets, times, stable)
    result = {"run_id": run_id, "mode": mode, "device": pipeline.device,
              "video": path.name, "footage_source": _video_provenance(path).get("dataset", "uploaded_or_local"),
              "telemetry_source": "simulated", "duration_s": round(duration, 1),
              "sampled_frames": len(frames), "frames": frames, "detections": all_dets, "metrics": metrics}
    (ARTIFACTS / f"run-{run_id}.json").write_text(json.dumps(result, indent=2))
    return result


def serialize_detection(detection: Detection, seconds: float,
                        telemetry: dict[str, Any]) -> dict[str, Any]:
    """Combine detection geometry and drone state without clobbering ground coordinates."""
    return {**telemetry, **asdict(detection), "timestamp_s": round(seconds, 3)}


def summarize_metrics(detections: list[dict[str, Any]], times: list[float],
                      tracks: dict[int | None, list[float]]) -> dict[str, Any]:
    valid_tracks = {key: value for key, value in tracks.items() if key is not None}
    counts = np.asarray(times, dtype=float)
    return {"detections": len(detections), "unique_tracks": len(valid_tracks),
            "track_stability_pct": round(100 * sum(len(v) >= 2 for v in valid_tracks.values()) / max(len(valid_tracks), 1), 1),
            "mean_inference_ms": round(float(counts.mean()), 2) if len(counts) else 0,
            "p95_inference_ms": round(float(np.percentile(counts, 95)), 2) if len(counts) else 0,
            "inference_fps": round(1000 / max(float(counts.mean()), 1e-3), 2) if len(counts) else 0,
            "peak_process_rss_mb": _peak_rss_mb(),
            "accuracy_note": "Detection accuracy requires independently annotated footage; the legacy rendered demo is excluded."}


def _peak_rss_mb() -> float:
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes; Linux reports KiB.
    return round(value / (1024 * 1024) if os.uname().sysname == "Darwin" else value / 1024, 1)


def evaluate_pair(stride: int = 12, confidence: float = 0.25) -> dict[str, Any]:
    standard = process_video("standard", stride, confidence)
    enhanced = process_video("enhanced", stride, confidence)
    return {"standard": standard["metrics"], "enhanced": enhanced["metrics"],
            "standard_run_id": standard["run_id"], "enhanced_run_id": enhanced["run_id"],
            "same_video_and_sampled_frames": True, "ground_truth_required_for_accuracy": True}


def save_detection_screenshot(run_id: str, timestamp_s: float) -> str:
    run_file = ARTIFACTS / f"run-{run_id}.json"
    if not run_file.exists():
        raise FileNotFoundError("Run not found")
    result = json.loads(run_file.read_text())
    capture = cv2.VideoCapture(str(_video_path()))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    capture.set(cv2.CAP_PROP_POS_FRAMES, int(timestamp_s * fps))
    ok, frame = capture.read(); capture.release()
    if not ok:
        raise ValueError("Could not seek to requested timestamp")
    nearest_frame = min(result["frames"], key=lambda item: abs(item["timestamp_s"] - timestamp_s), default=None)
    if nearest_frame:
        for detection in nearest_frame["detections"]:
            cv2.rectangle(frame, (int(detection["x1"]), int(detection["y1"])),
                          (int(detection["x2"]), int(detection["y2"])), (20, 120, 240), 2)
            label = f"PERSON {detection['confidence']:.2f} / T-{detection.get('track_id') or '?'}"
            cv2.putText(frame, label, (int(detection["x1"]), max(22, int(detection["y1"]) - 7)),
                        cv2.FONT_HERSHEY_SIMPLEX, .55, (20, 120, 240), 2)
    cv2.putText(frame, f"AERION SIMULATED TELEMETRY / T+{timestamp_s:.2f}s",
                (16, frame.shape[0] - 18), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 2)
    filename = f"evidence-{run_id}-{timestamp_s:.1f}s.jpg"
    cv2.imwrite(str(ARTIFACTS / filename), frame)
    return filename


def mission_report(run_id: str) -> dict[str, Any]:
    path = ARTIFACTS / f"run-{run_id}.json"
    if not path.exists():
        raise FileNotFoundError("Run not found")
    data = json.loads(path.read_text())
    by_track: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for item in data["detections"]:
        if item.get("track_id") is not None:
            by_track[item["track_id"]].append(item)
    survivors = []
    for track_id, points in by_track.items():
        if len(points) < 2:
            continue
        best = max(points, key=lambda detection: detection["confidence"])
        evidence = save_detection_screenshot(run_id, best["timestamp_s"])
        survivors.append({"id": f"S-{track_id:02d}", "confidence": round(best["confidence"], 3),
                          "timestamp_s": best["timestamp_s"], "north_m": round(best["north_m"], 1),
                          "east_m": round(best["east_m"], 1),
                          "uncertainty_m": round(best.get("uncertainty_m") or 0, 1),
                          "coordinate_source": "simulated telemetry projection",
                          "evidence": f"/api/artifacts/{evidence}"})
    return {"mission_id": f"AER-{run_id.upper()}",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source_video": data["video"], "telemetry_source": data.get("telemetry_source", "simulated"),
            "detections": len(data["detections"]), "survivor_candidates": survivors,
            "metrics": data["metrics"],
            "evaluation": data.get("evaluation", "Not scored: independently verified labels were not provided."),
            "localization": "Nadir-camera ray/ground-plane intersection with first-order uncertainty propagation; coordinates use simulated telemetry and are not GPS measurements."}
