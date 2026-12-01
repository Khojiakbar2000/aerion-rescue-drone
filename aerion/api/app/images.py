"""Single-frame analysis. Coordinates refer to the orientation-corrected original."""
from __future__ import annotations

import io
import json
import re
import uuid
import warnings
from datetime import datetime, timezone

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.JpegImagePlugin import JpegImageFile
from PIL.PngImagePlugin import PngImageFile
from PIL.WebPImagePlugin import WebPImageFile
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from . import pipeline

router = APIRouter(prefix="/api/images", tags=["images"])
MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 24_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def record_path(image_id: str):
    if not re.fullmatch(r"[a-f0-9]{32}", image_id):
        raise HTTPException(404, "Image analysis not found")
    return pipeline.ARTIFACTS / f"image-{image_id}.json"


def read_record(image_id: str):
    try:
        return json.loads(record_path(image_id).read_text())
    except FileNotFoundError as exc:
        raise HTTPException(404, "Image analysis not found") from exc


@pipeline.serialized_inference
def analyze_image(data: bytes, filename: str, mode: str, confidence: float):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            # Explicit codecs avoid Ultralytics' global Image.open HEIF fallback,
            # which otherwise tries to install an optional plugin on corrupt input.
            codec = (JpegImageFile if data.startswith(b"\xff\xd8") else
                     PngImageFile if data.startswith(b"\x89PNG\r\n\x1a\n") else
                     WebPImageFile if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None)
            if codec is None:
                raise HTTPException(400, "Image is damaged or cannot be decoded as JPG, PNG, or WebP")
            with codec(io.BytesIO(data)) as source:
                if source.format not in {"JPEG", "PNG", "WEBP"}:
                    raise HTTPException(415, "Use a JPG, PNG, or WebP image")
                if source.width * source.height > MAX_PIXELS:
                    raise HTTPException(413, "Image must contain at most 24 million pixels")
                if getattr(source, "is_animated", False):
                    raise HTTPException(415, "Use a still image, not an animation")
                corrected = ImageOps.exif_transpose(source).convert("RGBA")
                background = Image.new("RGBA", corrected.size, (248, 250, 253, 255))
                image = Image.alpha_composite(background, corrected).convert("RGB")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HTTPException(413, "Image must contain at most 24 million pixels") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError) as exc:
        raise HTTPException(400, "Image is damaged or cannot be decoded") from exc
    width, height = image.size
    # Preserve full source detail, but bound the inference working frame on 8 GB machines.
    working = image.copy()
    working.thumbnail((3072, 3072), Image.Resampling.LANCZOS)
    frame = cv2.cvtColor(np.asarray(working), cv2.COLOR_RGB2BGR)
    with pipeline.INFERENCE_LOCK:
        detector = pipeline.get_pipeline()
        detections, elapsed = detector.detect(frame, mode, confidence)
    sx, sy = width / working.width, height / working.height
    boxes = []
    annotated = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    thickness = max(2, round(max(width, height) / 700))
    for index, d in enumerate(detections, 1):
        x1, y1 = max(0., min(width, d.x1 * sx)), max(0., min(height, d.y1 * sy))
        x2, y2 = max(x1, min(width, d.x2 * sx)), max(y1, min(height, d.y2 * sy))
        boxes.append({"id": index, "label": "person", "x1": round(x1, 2), "y1": round(y1, 2),
                      "x2": round(x2, 2), "y2": round(y2, 2), "confidence": d.confidence})
        cv2.rectangle(annotated, (round(x1), round(y1)), (round(x2), round(y2)), (255, 195, 100), thickness)
        label = f"Person {index}: {d.confidence:.0%}"
        scale = max(.5, thickness / 3)
        (text_width, text_height), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
        tx = max(0, min(round(x1), width - text_width - 10))
        ty = max(text_height + 8, round(y1) - 8)
        cv2.rectangle(annotated, (tx, ty - text_height - 6),
                      (tx + text_width + 8, ty + baseline + 3), (61, 33, 20), -1)
        cv2.putText(annotated, label, (tx + 4, ty), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, (253, 250, 248), thickness, cv2.LINE_AA)
    image_id = uuid.uuid4().hex
    original_name, annotated_name = f"image-{image_id}-original.jpg", f"image-{image_id}-annotated.jpg"
    image.save(pipeline.ARTIFACTS / original_name, quality=95)
    if not cv2.imwrite(str(pipeline.ARTIFACTS / annotated_name), annotated, [cv2.IMWRITE_JPEG_QUALITY, 95]):
        raise RuntimeError("Could not save annotated image")
    result = {"schema_version": 1, "image_id": image_id, "kind": "image", "filename": filename,
              "mode": mode, "device": detector.device, "created_at": datetime.now(timezone.utc).isoformat(),
              "width": width, "height": height, "coordinate_space": "orientation-corrected original pixels, xyxy",
              "inference_width": working.width, "inference_height": working.height,
              "confidence_threshold": confidence, "inference_ms": round(elapsed, 1), "detections": boxes,
              "person_count": len(boxes), "original_url": f"/api/images/{image_id}/original",
              "annotated_url": f"/api/images/{image_id}/annotated", "saved_to_mission": False,
              "geolocation": None, "notice": "AI estimates may include false positives or missed people. Human review required. No photo geolocation is inferred."}
    record_path(image_id).write_text(json.dumps(result, indent=2))
    return result


@router.post("/analyze")
async def analyze(file: UploadFile = File(...), mode: str = Form("standard"), confidence: float = Form(.25)):
    if mode not in {"standard", "enhanced"} or not .05 <= confidence <= .95:
        raise HTTPException(422, "Use standard or enhanced mode and confidence between 0.05 and 0.95")
    if not file.filename or not file.filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        raise HTTPException(415, "Use a JPG, PNG, or WebP image")
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Image must be 20 MB or smaller")
    if not data:
        raise HTTPException(400, "Image is empty")
    try:
        return await run_in_threadpool(analyze_image, data, file.filename, mode, confidence)
    except FileNotFoundError as exc:
        raise HTTPException(503, "YOLO model unavailable. Restore the configured YOLO weights.") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, "Image analysis failed. Check the backend and try again.") from exc


@router.get("")
def history():
    records = []
    for path in pipeline.ARTIFACTS.glob("image-*.json"):
        try:
            row = json.loads(path.read_text())
            if row.get("saved_to_mission"):
                records.append(row)
        except (ValueError, OSError):
            continue
    return sorted(records, key=lambda row: row["created_at"], reverse=True)


@router.post("/{image_id}/save")
def save(image_id: str):
    with pipeline.INFERENCE_LOCK:
        result = read_record(image_id)
        result["saved_to_mission"] = True
        path = record_path(image_id)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(result, indent=2))
        temporary.replace(path)
    return result


@router.get("/{image_id}/{variant}")
def image_file(image_id: str, variant: str):
    from fastapi.responses import FileResponse
    read_record(image_id)
    if variant not in {"original", "annotated"}:
        raise HTTPException(404, "Image variant not found")
    return FileResponse(pipeline.ARTIFACTS / f"image-{image_id}-{variant}.jpg", media_type="image/jpeg",
                        filename=f"aerion-{image_id}-{variant}.jpg", content_disposition_type="inline")
