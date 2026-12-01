from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import pipeline
from .images import router as image_router

app = FastAPI(title="AERION Mission API", version="0.1.0")
app.include_router(image_router)
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
                   allow_methods=["*"], allow_headers=["*"])
class RunRequest(BaseModel):
    mode: str = Field("enhanced", pattern="^(standard|enhanced)$")
    stride: int = Field(30, ge=1, le=300)
    confidence: float = Field(0.25, ge=0.05, le=0.95)


class CompareRequest(BaseModel):
    stride: int = Field(60, ge=1, le=300)
    confidence: float = Field(0.25, ge=0.05, le=0.95)


@app.get("/api/health")
def health() -> dict[str, Any]:
    video = pipeline.DEFAULT_VIDEO
    return {"status": "ready", "model": pipeline.MODEL_PATH.exists(), "video": video.exists(),
            "video_name": video.name if video.exists() else None,
            "footage_source": pipeline._video_provenance(video).get("dataset", "missing"),
            "legacy_demo_eligible_for_evaluation": False,
            "device": pipeline._model_device(), "backend": "FastAPI + OpenCV + Ultralytics"}


@app.get("/api/video")
def video() -> FileResponse:
    try:
        path = pipeline._video_path()
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(path, media_type="video/mp4", filename=path.name,
                        headers={"Accept-Ranges": "bytes"})


@app.post("/api/video/upload")
async def upload_video(file: UploadFile = File(...)) -> dict[str, str]:
    if not file.filename or Path(file.filename).suffix.lower() not in {".mp4", ".mov", ".m4v"}:
        raise HTTPException(400, "Upload an MP4 or MOV aerial clip")
    target = pipeline.MEDIA / "search.mp4"
    (pipeline.MEDIA / "footage-source.json").unlink(missing_ok=True)
    size = 0
    with target.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > 500 * 1024 * 1024:
                target.unlink(missing_ok=True)
                raise HTTPException(413, "Video must be smaller than 500 MB")
            out.write(chunk)
    return {"filename": target.name, "size_bytes": size}


@app.post("/api/run")
async def run_mission(request: RunRequest) -> dict[str, Any]:
    try:
        return await run_in_threadpool(pipeline.process_video, request.mode,
                                       request.stride, request.confidence)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/api/compare")
async def compare(request: CompareRequest) -> dict[str, Any]:
    try:
        result = await run_in_threadpool(pipeline.evaluate_pair, request.stride, request.confidence)
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/api/evaluate/{run_id}")
async def evaluate(run_id: str, labels: UploadFile = File(...)) -> dict[str, Any]:
    """Score a run against a JSON array: [{frame, boxes:[[x1,y1,x2,y2], ...]}]."""
    try:
        ground_truth = json.loads((await labels.read()).decode("utf-8"))
    except ValueError as exc:
        raise HTTPException(400, "Provide valid labels JSON") from exc
    return score_run(run_id, ground_truth)


def score_run(run_id: str, ground_truth: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        result = json.loads((pipeline.ARTIFACTS / f"run-{run_id}.json").read_text())
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, "Run not found") from exc
    by_time = {round(frame["timestamp_s"], 1): frame["detections"] for frame in result["frames"]}
    tp = fp = fn = 0
    for sample in ground_truth:
        preds = by_time.get(round(float(sample["timestamp_s"]), 1), [])
        truths = sample["boxes"]
        candidates = []
        for pi, pred in enumerate(preds):
            for gi, gt in enumerate(truths):
                candidates.append((pipeline.box_iou(
                    np.array([pred["x1"], pred["y1"], pred["x2"], pred["y2"]]),
                    np.array(gt)), pi, gi))
        used_p, used_g = set(), set()
        for score, pi, gi in sorted(candidates, reverse=True):
            if score >= 0.5 and pi not in used_p and gi not in used_g:
                tp += 1; used_p.add(pi); used_g.add(gi)
        fp += len(preds) - len(used_p); fn += len(truths) - len(used_g)
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    scored = {"labeled_frames": len(ground_truth), "iou_threshold": 0.5, "true_positives": tp,
              "false_positives": fp, "false_negatives": fn, "precision_pct": round(100 * precision, 1),
              "recall_pct": round(100 * recall, 1),
              "f1_pct": round(100 * 2 * precision * recall / max(precision + recall, 1e-9), 1),
              "mean_inference_ms": result["metrics"]["mean_inference_ms"],
              "tracking_stability_pct": result["metrics"]["track_stability_pct"]}
    result["evaluation"] = scored
    (pipeline.ARTIFACTS / f"run-{run_id}.json").write_text(json.dumps(result, indent=2))
    return scored


@app.post("/api/evaluate-demo/{run_id}")
def evaluate_demo(run_id: str) -> dict[str, Any]:
    raise HTTPException(410, "Retired: the rendered demo includes prior detection overlays. Use independent labels with POST /api/evaluate/{run_id} or the multi-video benchmark CLI.")


@app.get("/api/runs")
def runs() -> list[dict[str, Any]]:
    values = []
    for path in sorted(pipeline.ARTIFACTS.glob("run-*.json"), reverse=True):
        try:
            row = json.loads(path.read_text())
            values.append({k: row[k] for k in ("run_id", "mode", "device", "video", "metrics")})
        except (ValueError, KeyError):
            continue
    return values[:20]


@app.post("/api/runs/{run_id}/screenshot")
def screenshot(run_id: str, timestamp_s: float = 0.0) -> dict[str, str]:
    try:
        name = pipeline.save_detection_screenshot(run_id, timestamp_s)
        return {"filename": name, "url": f"/api/artifacts/{name}"}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/artifacts/{filename}")
def artifact(filename: str) -> FileResponse:
    path = (pipeline.ARTIFACTS / Path(filename).name)
    if not path.exists():
        raise HTTPException(404, "Artifact not found")
    return FileResponse(path)


@app.get("/api/runs/{run_id}/report")
def report(run_id: str) -> dict[str, Any]:
    try:
        return pipeline.mission_report(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
