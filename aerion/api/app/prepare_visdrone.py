"""Create a compact, local VisDrone-MOT benchmark subset from an official archive.

The archive is read in place; only selected original-resolution frames and
their human labels are materialized. No source archive or labels are committed.
"""
from __future__ import annotations

import argparse
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = ROOT / "aerion" / "evaluation" / "local" / "visdrone_mot_subset.json"
PREVIEW = ROOT / "aerion" / "media" / "search.mp4"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="VisDrone2019-MOT-val.zip from the official Google Drive link")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--frames", type=int, default=160, help="total frames, minimum 100")
    parser.add_argument("--videos", type=int, default=4, help="independent sequences, minimum 2")
    parser.add_argument("--preview", action="store_true", help="write a clean preview clip to aerion/media/search.mp4")
    args = parser.parse_args()
    if args.frames < 100 or args.videos < 2:
        parser.error("need at least 100 frames across 2 or more videos")

    archive_path = args.archive.expanduser().resolve()
    out_path = args.out.expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frame_dir = out_path.parent / "frames"
    frame_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        annots = sorted(n for n in names if "/annotations/" in n and n.lower().endswith(".txt"))
        if not annots:
            raise SystemExit("Could not find VisDrone MOT annotations/ in the zip archive")
        sequences = {}
        for annot in annots:
            sequence = Path(annot).stem
            prefix = annot.split("/annotations/")[0] + "/sequences/" + sequence + "/"
            image_keys = {int(match.group(1)): key for key in names
                          if key.startswith(prefix) and (match := re.search(r"/(\d+)\.(?:jpg|jpeg|png)$", key, re.I))}
            if not image_keys:
                continue
            rows = defaultdict(list)
            for line in archive.read(annot).decode("utf-8").splitlines():
                values = [float(v) for v in line.split(",")]
                if len(values) < 8:
                    continue
                frame_id, target_id, x, y, w, h, score, category = values[:8]
                truncation = values[8] if len(values) > 8 else 0
                occlusion = values[9] if len(values) > 9 else 0
                # VisDrone categories 1/2 are pedestrian/person. Ignore region,
                # other, and non-person instances are intentionally excluded.
                if int(category) not in {1, 2} or score <= 0 or w <= 0 or h <= 0:
                    continue
                rows[int(frame_id)].append({"bbox": [x, y, w, h], "track_id": int(target_id),
                                            "category_id": int(category),
                                            "truncation": int(truncation), "occlusion": int(occlusion)})
            valid = sorted(frame_id for frame_id in rows if frame_id in image_keys)
            if len(valid) >= 30:
                sequences[sequence] = (annot, image_keys, rows, valid)
        if len(sequences) < 2:
            raise SystemExit("Archive did not include at least two labeled sequences with person tracks")

        per_video = args.frames // min(args.videos, len(sequences))
        selections = []
        # Select high-annotation continuous windows; each selected sample remains
        # consecutive so the ByteTrack identity metrics measure actual motion.
        ranked = sorted(sequences.items(), key=lambda pair: sum(len(pair[1][2][f]) for f in pair[1][3]), reverse=True)
        for sequence, (_, image_keys, annotations, valid) in ranked[:args.videos]:
            start = max(0, (len(valid) - per_video) // 2)
            best = valid[start:start + per_video]
            if len(best) < per_video:
                best = valid[-per_video:]
            selections.append((sequence, image_keys, annotations, best))

        manifest_frames = []
        preview_frames = []
        for sequence, image_keys, annotations, selected in selections:
            for frame_id in selected:
                key = image_keys[frame_id]
                suffix = Path(key).suffix.lower() or ".jpg"
                local = frame_dir / f"{sequence}-{frame_id:07d}{suffix}"
                if not local.exists():
                    local.write_bytes(archive.read(key))
                manifest_frames.append({"video": sequence, "frame_index": frame_id,
                                        "image": str(local), "bbox_format": "xywh",
                                        "boxes": annotations[frame_id]})
                if sequence == selections[0][0]:
                    preview_frames.append(cv2.imdecode(np.frombuffer(archive.read(key), np.uint8), cv2.IMREAD_COLOR))

    manifest = {
        "dataset": "VisDrone2019-MOT-val",
        "source_url": "https://github.com/VisDrone/VisDrone-Dataset",
        "source_archive": archive_path.name,
        "license": "Official repository README does not state a license. Community dataset cards report CC BY-NC-SA 3.0; use for non-commercial research only, cite VisDrone, and verify the current terms with authors before redistribution or commercial use.",
        "ground_truth_source": "human annotations from official VisDrone MOT validation split",
        "bbox_format": "xywh", "fps": 30, "sample_stride": 1,
        "frames": manifest_frames,
        "limitations": ["Urban/country drone scenes, not dedicated SAR footage.",
                        "Pedestrian categories include upright and occluded people; labels do not specify prone casualties.",
                        "This generated local manifest and frames are not committed or redistributed."]
    }
    out_path.write_text(json.dumps(manifest, indent=2))
    if args.preview:
        h, w = preview_frames[0].shape[:2]
        writer = cv2.VideoWriter(str(PREVIEW), cv2.VideoWriter_fourcc(*"mp4v"), 15, (w, h))
        for frame in preview_frames:
            if frame.shape[:2] == (h, w):
                writer.write(frame)
        writer.release()
        (ROOT / "aerion" / "media" / "footage-source.json").write_text(json.dumps({
            "dataset": "VisDrone2019-MOT-val", "sequence": selections[0][0],
            "source_url": "https://github.com/VisDrone/VisDrone-Dataset",
            "license_note": "Original dataset terms apply; see aerion/evaluation/DATASETS.md",
            "encoding": "Clean original-resolution JPEG frames re-encoded into MP4; no model boxes or HUD overlays",
            "telemetry_source": "simulated"
        }, indent=2))
        print(f"Clean preview: {PREVIEW} ({w}x{h}, {len(preview_frames)} frames)")
    print(f"Manifest: {out_path}\nFrames: {len(manifest_frames)} across {len(selections)} sequences")


if __name__ == "__main__":
    main()
