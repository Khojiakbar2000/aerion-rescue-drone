"""Reproducible labelled-frame detection and tracking evaluation."""
from __future__ import annotations

import argparse
import gc
import json
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .pipeline import ByteTrack, RescuePipeline, TemporalConfidence, box_iou


class _RSSMonitor:
    def __init__(self, interval_s: float = 0.05):
        import psutil
        self.process = psutil.Process()
        self.interval_s = interval_s
        self.stop_event = threading.Event()
        self.peak_bytes = self.process.memory_info().rss
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        while not self.stop_event.wait(self.interval_s):
            self.peak_bytes = max(self.peak_bytes, self.process.memory_info().rss)

    def start(self):
        self.thread.start()

    def stop(self) -> float:
        self.peak_bytes = max(self.peak_bytes, self.process.memory_info().rss)
        self.stop_event.set()
        self.thread.join()
        return round(self.peak_bytes / (1024 * 1024), 1)


def _frame_match(predictions: list[dict[str, Any]], truths: list[dict[str, Any]], threshold: float = 0.5):
    candidates = sorted(
        ((box_iou(pred["bbox"], truth["bbox"]), pi, gi)
         for pi, pred in enumerate(predictions) for gi, truth in enumerate(truths)), reverse=True)
    used_p, used_g, matched = set(), set(), []
    for score, pi, gi in candidates:
        if score >= threshold and pi not in used_p and gi not in used_g:
            used_p.add(pi); used_g.add(gi); matched.append((pi, gi, score))
    return matched, used_p, used_g


def _detection_metrics(rows: list[dict[str, Any]], confidence: float, iou_threshold: float = 0.5):
    tp = fp = fn = 0
    ranked = []
    positive_count = 0
    for row in rows:
        truths = row["ground_truth"]
        positive_count += len(truths)
        preds = sorted((p for p in row["predictions"] if p["confidence"] >= confidence),
                       key=lambda p: p["confidence"], reverse=True)
        matches, used_p, used_g = _frame_match(preds, truths, iou_threshold)
        tp += len(matches); fp += len(preds) - len(used_p); fn += len(truths) - len(used_g)
        # Per-frame greedy matching gives one-to-one labels for the confidence-ranked AP curve.
        all_preds = sorted(row["predictions"], key=lambda p: p["confidence"], reverse=True)
        claimed = set()
        for pred in all_preds:
            overlaps = [(box_iou(pred["bbox"], gt["bbox"]), gi) for gi, gt in enumerate(truths) if gi not in claimed]
            best_iou, best_g = max(overlaps, default=(0.0, None))
            is_tp = best_g is not None and best_iou >= iou_threshold
            if is_tp:
                claimed.add(best_g)
            ranked.append((pred["confidence"], int(is_tp)))
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    ranked.sort(key=lambda item: item[0], reverse=True)
    tp_curve = fp_curve = 0
    recalls, precisions = [], []
    for _, is_tp in ranked:
        tp_curve += is_tp
        fp_curve += 1 - is_tp
        recalls.append(tp_curve / max(positive_count, 1))
        precisions.append(tp_curve / max(tp_curve + fp_curve, 1))
    # VOC all-points interpolation, AP at IoU .50.
    ap = 0.0
    for recall_level in np.linspace(0, 1, 101):
        ap += max((p for r, p in zip(recalls, precisions) if r >= recall_level), default=0.0) / 101
    return {"confidence_threshold": confidence, "iou_threshold": iou_threshold,
            "true_positives": tp, "false_positives": fp, "false_negatives": fn,
            "precision": precision, "recall": recall,
            "f1": 2 * precision * recall / max(precision + recall, 1e-12), "map50": ap}


def _tracking_metrics(rows: list[dict[str, Any]], iou_threshold: float = 0.5):
    if not any(gt.get("track_id") is not None
               for row in rows for gt in row["ground_truth"]):
        return {"identity_metrics_available": False, "identity_switches": None,
                "tracking_stability_pct": None, "matched_gt_frame_recall_pct": None,
                "track_fragmentations": None, "idf1": None,
                "reason": "The selected dataset annotations do not contain object identities."}
    id_switches = 0
    previous: dict[tuple[str, int], int] = {}
    matched_total = gt_total = 0
    stable_transitions = transitions = 0
    fragments = 0
    last_seen: dict[tuple[str, int], int] = {}
    video_frames: dict[str, int] = defaultdict(int)
    pair_counts: dict[tuple[str, int, int], int] = defaultdict(int)
    gt_count: dict[tuple[str, int], int] = defaultdict(int)
    pred_count: dict[tuple[str, int], int] = defaultdict(int)
    for row in rows:
        video = str(row["video"])
        frame_number = video_frames[video]
        video_frames[video] += 1
        truths = row["ground_truth"]
        predictions = [p for p in row["predictions"] if p.get("track_id") is not None]
        matches, _, _ = _frame_match(predictions, truths, iou_threshold)
        gt_total += len(truths)
        matched_total += len(matches)
        for pred in predictions:
            pred_count[(video, int(pred["track_id"]))] += 1
        for truth in truths:
            if truth.get("track_id") is not None:
                gt_count[(video, int(truth["track_id"]))] += 1
        for pi, gi, _ in matches:
            gt_id, pred_id = truths[gi].get("track_id"), predictions[pi].get("track_id")
            if gt_id is None or pred_id is None:
                continue
            gt_key = (video, int(gt_id))
            pred_id = int(pred_id)
            pair_counts[(video, int(gt_id), pred_id)] += 1
            if gt_key in previous:
                transitions += 1
                if previous[gt_key] != pred_id:
                    id_switches += 1
                else:
                    stable_transitions += 1
            if gt_key in last_seen and last_seen[gt_key] < frame_number - 1:
                fragments += 1
            previous[gt_key] = pred_id
            last_seen[gt_key] = frame_number
    # IDF1-style identity assignment by globally maximum overlap counts.
    pairs = sorted(((count, video, gid, pid) for (video, gid, pid), count in pair_counts.items()), reverse=True)
    used_gt, used_pred, idtp = set(), set(), 0
    for count, video, gid, pid in pairs:
        gt_key, pred_key = (video, gid), (video, pid)
        if gt_key not in used_gt and pred_key not in used_pred:
            used_gt.add(gt_key); used_pred.add(pred_key); idtp += count
    idfp = sum(pred_count.values()) - idtp
    idfn = sum(gt_count.values()) - idtp
    return {"identity_switches": id_switches,
            "tracking_stability_pct": 100 * stable_transitions / max(transitions, 1),
            "matched_gt_frame_recall_pct": 100 * matched_total / max(gt_total, 1),
            "track_fragmentations": fragments,
            "idf1": 2 * idtp / max(2 * idtp + idfp + idfn, 1),
            "gt_instances": gt_total, "matched_instances": matched_total}


def _prediction_dict(detection):
    return {"bbox": [detection.x1, detection.y1, detection.x2, detection.y2],
            "confidence": detection.confidence, "track_id": detection.track_id}


def evaluate_manifest(manifest_path: str | Path, confidence: float = 0.25,
                      device: str | None = None, modes: tuple[str, ...] = ("standard", "enhanced")) -> dict[str, Any]:
    manifest_path = Path(manifest_path).expanduser().resolve()
    manifest = json.loads(manifest_path.read_text())
    frames = sorted(manifest.get("frames", []), key=lambda row: (str(row["video"]), int(row.get("frame_index", 0))))
    videos = sorted({str(frame["video"]) for frame in frames})
    if len(frames) < 100 or len(videos) < 2:
        raise ValueError("Benchmark manifest must contain >=100 annotated frames from >=2 videos")
    if manifest.get("ground_truth_source") in {"yolo", "model_generated", "predictions"}:
        raise ValueError("Model-generated boxes cannot be used as ground truth")
    images = []
    annotation_profile = {"person_instances": 0, "small_under_32px": 0,
                         "tiny_under_16px": 0, "occluded_instances": 0,
                         "truncated_instances": 0}
    for row in frames:
        image_path = Path(row["image"])
        if not image_path.is_absolute():
            image_path = manifest_path.parent / image_path
        truths = []
        for box in row["boxes"]:
            if isinstance(box, dict):
                bbox = box.get("bbox", box.get("xyxy"))
                track_id = box.get("track_id")
                category = int(box.get("category_id", 1))
                if category not in {1, 2}:
                    continue
            else:
                bbox, track_id = box, None
            if bbox and len(bbox) == 4:
                x, y, w, h = map(float, bbox)
                # Manifest permits either xyxy (bbox_format=xyxy) or MOT xywh.
                box_format = row.get("bbox_format", "xywh")
                xyxy = [x, y, w, h] if box_format == "xyxy" else [x, y, x + w, y + h]
                truths.append({"bbox": xyxy, "track_id": track_id,
                               "occlusion": int(box.get("occlusion", 0)) if isinstance(box, dict) else 0,
                               "truncation": int(box.get("truncation", 0)) if isinstance(box, dict) else 0})
                bw, bh = xyxy[2] - xyxy[0], xyxy[3] - xyxy[1]
                annotation_profile["person_instances"] += 1
                annotation_profile["small_under_32px"] += int(min(bw, bh) < 32)
                annotation_profile["tiny_under_16px"] += int(min(bw, bh) < 16)
                annotation_profile["occluded_instances"] += int(isinstance(box, dict) and box.get("occlusion", 0) > 0)
                annotation_profile["truncated_instances"] += int(isinstance(box, dict) and box.get("truncation", 0) > 0)
        images.append((row, image_path, truths))

    result: dict[str, Any] = {"dataset": manifest.get("dataset", "unattributed"),
                              "dataset_source": manifest.get("source_url"),
                              "license": manifest.get("license", "not stated"),
                              "frame_count": len(frames), "video_count": len(videos),
                              "ground_truth_source": manifest.get("ground_truth_source", "human annotations"),
                              "annotation_profile": annotation_profile,
                              "confidence_threshold": confidence, "iou_threshold": 0.5,
                              "original_resolution_preserved": True, "modes": {}}
    actual_devices = []
    for mode in modes:
        pipeline = RescuePipeline(device=device)
        actual_devices.append(pipeline.device)
        memory = _RSSMonitor()
        memory.start()
        per_video_tracker: dict[str, ByteTrack] = {}
        per_video_filter: dict[str, TemporalConfidence] = {}
        rows, inference_ms = [], []
        for row, image_path, truths in images:
            video = str(row["video"])
            if video not in per_video_tracker:
                fps = float(manifest.get("fps", 30))
                stride = float(manifest.get("sample_stride", 1))
                per_video_tracker[video] = ByteTrack(buffer=max(6, round(1.5 * fps / stride)))
                per_video_filter[video] = TemporalConfidence()
            frame = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
            if frame is None:
                memory.stop()
                raise FileNotFoundError(f"Cannot read original-resolution image {image_path}")
            predictions, elapsed = pipeline.detect(
                frame, mode, 0.001, tracker=per_video_tracker[video],
                temporal=per_video_filter[video] if mode == "enhanced" else None)
            inference_ms.append(elapsed)
            rows.append({"video": video, "frame_index": row.get("frame_index", len(rows)),
                         "predictions": [_prediction_dict(d) for d in predictions], "ground_truth": truths})
        selected = _detection_metrics(rows, confidence)
        tracking = _tracking_metrics(rows)
        timing = np.asarray(inference_ms, dtype=float)
        peak_rss = memory.stop()
        result["modes"][mode] = {**selected, **tracking,
                                  "mean_inference_ms": float(timing.mean()),
                                  "p50_inference_ms": float(np.percentile(timing, 50)),
                                  "p95_inference_ms": float(np.percentile(timing, 95)),
                                  "fps": 1000 / max(float(timing.mean()), 1e-9),
                                  "peak_process_rss_mb": peak_rss,
                                  "frames": len(rows)}
        del pipeline
        gc.collect()
    try:
        import torch
        mps_probe = {"built": bool(torch.backends.mps.is_built()),
                     "available": bool(torch.backends.mps.is_available()),
                     "reason": None if torch.backends.mps.is_available() else "PyTorch exposes no supported Metal GPU in this runtime."}
    except Exception as exc:
        mps_probe = {"built": False, "available": False, "reason": str(exc)}
    result["runtime"] = {"device": ",".join(sorted(set(actual_devices))),
                         "mps_probe": mps_probe, "model": "YOLO26n / existing weights", "fine_tuning": False}
    return result


def main():
    parser = argparse.ArgumentParser(description="Evaluate standard YOLO and the enhanced pipeline on human-labeled frames")
    parser.add_argument("manifest", type=Path, help="JSON manifest generated from licensed dataset frames and human labels")
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--device", choices=("cpu", "mps"), default=None)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = evaluate_manifest(args.manifest, args.confidence, args.device)
    serialized = json.dumps(result, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(serialized)
    print(serialized)


if __name__ == "__main__":
    main()
