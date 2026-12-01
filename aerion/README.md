# AERION

AERION is a native macOS, computer-vision-focused search-and-rescue portfolio project. Its standalone Python/OpenCV/YOLO pipeline and FastAPI API do not launch ROS 2, PX4, Gazebo, Docker, or a virtual machine. The original SAGE-UAV simulation is not changed.

The default preview is authentic 22-second 4K drone footage of hikers on a wooded trail by ArtHouse Studio, licensed by Pexels. See [footage attribution](media/ATTRIBUTION.md). It contains no rendered boxes. Saved YOLO26n/ByteTrack analysis loads automatically only when the source SHA-256 matches. The independent VisDrone evaluation subset and results remain unchanged.

## Run locally

Requirements: Apple Silicon Mac, Python 3.10+, Node.js 20.9+, and about 2 GB for dependencies/model. Keep total dependencies, footage, and local evaluation data below 4 GB.

```bash
cd aerion/api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

In another terminal:

```bash
cd aerion/web
npm install
npm run dev
```

Open <http://localhost:3000>; API docs are at <http://localhost:8000/docs>. Load clean MP4/MOV aerial footage from the dashboard, or create a default preview using the dataset instructions below. The old SAGE rendered demo is never used as the fallback or as evaluation ground truth.

## Computer-vision pipeline

- **Baseline:** existing YOLO26n weights and COCO person class, full-frame inference.
- **Enhanced:** 896 px overlapping crops passed to YOLO at 640 px in batches of four keep small/distant people larger than full-frame inference while limiting M1 CPU passes; confidence-weighted box merging collapses cross-tile duplicates without adding confidence; ByteTrack Kalman prediction and two-stage association retain IDs through brief occlusions; track-conditioned confidence smoothing suppresses flicker while preserving tentative first sightings.
- **Tracking:** per-ID lifecycle, smoothed detector confidence, hit counts, image history and ground-coordinate trails. Mission reports emit each persistent ID once.
- **Localization:** bottom-center camera ray intersects a flat ground plane using camera intrinsics, nadir mount, drone roll/pitch/heading and altitude. Finite-difference uncertainty propagation includes pixel, altitude, attitude and FOV uncertainty. Current telemetry is explicitly simulated, and coordinates are not GPS.
- **Evaluation:** standard and enhanced modes share the same human-labeled frames. The local CLI reports precision, recall, F1, AP@IoU .50, FP/FN, ID switches, identity stability, IDF1-style score, fragmentation, FPS, latency percentiles and sampled peak RSS.
- **Platform:** PyTorch selects MPS only when the runtime reports a Metal GPU available, then safely falls back to CPU. The sandboxed shell cannot access Metal, but a native host probe succeeded on M1 (`mps.is_available() == True`). Native CPU and MPS benchmarks are both included below. No CUDA/NVIDIA component is installed.

People detections are candidates, not verified survivors. The detector is a generic pretrained COCO person model; no fine-tuning or real-world rescue-accuracy claim is made.

## Real aerial data

See [DATASETS.md](evaluation/DATASETS.md) for source descriptions, licenses, limitations, and citations. The recommended MOT validation archive is read directly; only selected original-resolution frames and a short clean preview are materialized.

```bash
cd aerion/api
.venv/bin/python -m app.prepare_visdrone /path/to/VisDrone2019-MOT-val.zip --frames 160 --videos 4 --preview
.venv/bin/python -m app.evaluation ../evaluation/local/visdrone_mot_subset.json \
  --confidence 0.25 --out ../evaluation/visdrone_mot_val_160.json
```

The optional VisDrone preparation command overwrites the default clip at `aerion/media/search.mp4`; its source sequence and attribution are recorded in ignored `aerion/media/footage-source.json`. The evaluation frames, manifest and generated clip are local data and should not be committed. No full dataset archive is included.

## Measured benchmark

Ran on 160 human-labeled frames from four VisDrone MOT validation sequences, preserving 1344×756 to 2720×1530 source images. The sample contains 4,966 person instances, including 2,013 with a box's shorter side under 32 px and 3,184 labeled as occluded. Both modes use YOLO26n and confidence threshold 0.25; the enhanced mode batches overlapping crops.

| Metric | Standard YOLO | Enhanced |
|---|---:|---:|
| Precision | 79.2% | 67.6% |
| Recall | 19.0% | 43.6% |
| F1 | 30.6% | 53.0% |
| AP@IoU 0.50 (one person class) | 39.5% | 36.9% |
| False positives / false negatives | 247 / 4,024 | 1,038 / 2,803 |
| Identity switches | 20 | 73 |
| Track identity stability | 97.4% | 96.6% |
| IDF1-style score | 24.1% | 43.6% |

Both backends produced the same detections at this threshold (minor floating-point AP rounding aside). Native same-host timing:

| Mode | Backend | Mean latency | P50 / P95 latency | Throughput | Peak process RSS |
|---|---|---:|---:|---:|---:|
| Standard | CPU | 91.4 ms | 57.6 / 230.8 ms | 10.94 fps | 328 MB |
| Standard | MPS | 144.0 ms | 78.9 / 151.2 ms | 6.94 fps | 364 MB |
| Enhanced | CPU | 2,261.8 ms | 986.2 / 5,799.4 ms | 0.44 fps | 375 MB |
| Enhanced | MPS | 2,059.9 ms | 986.1 / 6,356.8 ms | 0.49 fps | 322 MB |

Tiling substantially improved recall and F1 at this operating threshold, but increased false positives and identity switches, and did not improve AP@0.50. MPS was slower in standard mode; in enhanced mode its mean latency was about 9% lower, while median latency was effectively tied and P95 was worse. There is no consistent MPS advantage for this YOLO26n workload. Enhanced full-resolution inference is not real-time on either backend. These are benchmark results on surveillance-style aerial people, not real-world rescue accuracy. See [CPU results](evaluation/visdrone_mot_val_160.json), [MPS results](evaluation/visdrone_mot_val_160_mps.json), and [DATASETS.md](evaluation/DATASETS.md).

The sandbox reports MPS unavailable because it exposes no Metal device; the native host has Xcode command-line tools and successfully allocated an MPS tensor. No reinstall was necessary. `--device cpu` and `--device mps` select a benchmark backend explicitly.

The evidence supports testing fine-tuning next: the enhanced model still misses 56.4% of labeled people and its AP@0.50 is below standard YOLO. Fine-tune only with a legally usable, domain-matched SAR subset and compare against this frozen validation protocol.

## API

- `GET /api/health`, `GET /api/video`
- `POST /api/video/upload`
- `POST /api/run` with `{ "mode": "standard|enhanced", "stride": 30, "confidence": 0.25 }`
- `POST /api/compare` with the same confidence and frame stride for both modes
- `POST /api/evaluate/{run_id}` for supplied human labels; retired rendered-demo scoring returns HTTP 410
- `POST /api/runs/{run_id}/screenshot?timestamp_s=12`
- `GET /api/runs/{run_id}/report`

## Tests

```bash
cd aerion/api
.venv/bin/python -m unittest discover -s tests -v
```

The dashboard design remains unchanged during this CV phase. Mission simulation, camera overlays, interactive search map, upload, evidence screenshots, reports, and standard/enhanced comparison remain available.

## Command center interface

The redesigned Next.js workspace includes mission control, actual detection/tracking overlays, an interactive simulated local-coordinate search grid, paired standard/enhanced playback with comparison reveal and unmatched-box highlighting, evidence review, and mission JSON/print export. Saved accuracy values are loaded from the existing evaluation JSON through the Next.js `/api/benchmark` route; changing the inference threshold does not change those frozen evaluation values. Review decisions persist in this browser's local storage and are included in report exports. They are not a shared backend review database.

Comparison runs are explicit and process both modes on the same source with stride 3. Frame stepping is 1/15 second for the supplied 15 fps preview; detections correspond to the nearest analyzed frame. The map shows simulated route progress, not verified geographic coverage. The local preview was converted to H.264, preserving 1344×756 and 15 fps for browser playback. Original evaluation JPEGs and benchmark reports are unchanged.

To regenerate both actual inference previews after changing the default source: `cd aerion/api && .venv/bin/python -m app.prepare_preview`. Source changes invalidate the saved preview; run files remain required for evidence capture.

## Conceptual 3D drone

Platform Overview includes a lazy-loaded Three.js / React Three Fiber viewer with drag rotation, zoom, camera reset, animation controls and selectable camera/positioning parts. Mission Control's compact view follows the analysis request lifecycle: takeoff while a request runs, landing after completion or failure, and a grounded state for saved results. It does not mirror physical flight or recorded camera motion.

The CC0 Innerscene GLB is 274 KB; attribution and modifications are documented in `web/public/models/ATTRIBUTION.md`. The adapted scene renders about 6,760 triangles and 62 draw calls. It uses local materials, no large textures, no postprocessing, pixel ratio capped at 1.5, demand rendering while paused/grounded, and no rendering when the canvas is offscreen or the document is hidden. Reduced-motion mode disables automatic motion. WebGL failures show a static SVG fallback. Hardware ratings are intentionally unspecified; the sensor and camera are illustrative and do not supply telemetry or video to the CV pipeline.

### Scroll flight presentation

Platform Overview now uses six scroll chapters and a single persistent transparent Fiber canvas. A reversible Catmull–Rom flight path, chapter holds, smoothly interpolated orientation and a short neutral trail drive the conceptual aircraft between the text sections. Camera/sensor inspection changes the same model's pose without remounting it. Native passive scrolling feeds the existing render loop; no animation dependency was added. The canvas ignores pointer input and is confined to Platform Overview, so operational video, map and evidence controls remain unobstructed. On narrow screens the aircraft uses an upper lane and text has an opaque surface for readability. Reduced-motion and unavailable WebGL produce a static six-chapter presentation. Hidden tabs and out-of-view presentations stop drawing. This cinematic path does not depict a real aircraft or mission telemetry.

### Mission activity calendar

The Platform Overview activity calendar reads only local `aerion/artifacts/run-*.json` records via the read-only Next.js `/api/activity` route. No GitHub account/API or synthesized activity is involved. It shows a rolling 365-day UTC window, mission-run totals, candidate-track totals and consecutive active-day streaks. Each completed standard/enhanced run counts once by its stored run ID. Track totals are not unique survivor counts across missions. Missing calendar days remain empty. Dates prefer a saved mission timestamp and otherwise use the record file's creation date, explicitly disclosed in the interface; copied historical files can therefore have approximate activity dates. Unreadable/unsupported records are excluded and counted. Refresh reads newly saved runs. Five aggregation tests can be run with Node 22.6+ using `node --experimental-strip-types --test tests/activity.test.mjs` from `aerion/web`.

An optional “Preview full calendar” toggle shows a clearly labeled, nearly full sample color pattern for visual review. It never creates mission records or changes totals, streaks or selected-day details. The illustrative activity preview is the default presentation; “Show real history” restores recorded daily activity.

## Vercel publication

Deploy the `aerion/web` directory. The hosted application is explicitly a read-only replay of the licensed footage and actual saved inference results. It serves video, overlays, comparison, prepared evidence, reports, activity and the 3D presentation without connecting to a visitor's localhost. Fresh uploads and YOLO inference remain in the native FastAPI app; the hosted controls are disabled when no inference backend is configured. `NEXT_PUBLIC_API_URL` can point to a separately hosted HTTPS FastAPI backend, which must allow the site's origin through CORS.

Prepare the replay using `aerion/api/.venv/bin/python aerion/web/scripts/prepare_replay.py` from the repo root. This copies only licensed footage, saved results, actual-record activity metadata and evidence screenshots; it does not run inference. The frontend prebuild checks that the video hash matches the saved analysis. Vercel bundles `web/data` via Next.js output tracing. Local development continues to use the existing FastAPI endpoints and current local records. The deployed activity history is a publication snapshot, not a synchronized mission database.

## Camera and single-image analysis

Open **Camera & images** in the workspace, or visit `/camera`. There is no native iOS or Android app in this repository. This responsive feature is the mobile implementation; a future native camera can send its JPEG/PNG/WebP capture to the same FastAPI contract.

Camera permission is requested only after **Open camera** or **Use camera**. Desktop webcams and mobile browser cameras are supported through `getUserMedia`; switching is available when the browser exposes multiple video devices. Tracks stop after capture, when closing the camera, hiding the page, or navigating away. Use HTTPS on phones (localhost is allowed on the desktop). Gallery upload remains available if camera access is denied, unsupported, or busy.

Run both local servers above. The web server proxies `/api/vision/*` to FastAPI at `http://127.0.0.1:8000`. For a remote backend, set server-side `AERION_API_URL=https://your-fastapi-host` before starting Next.js. `NEXT_PUBLIC_API_URL` is also accepted when it is an absolute backend URL. Published replay hosting alone cannot perform new inference; the camera page reports an actionable backend error. Host FastAPI with persistent writable `aerion/artifacts/` storage. As with the existing mission API, this is a single-operator application; add access control before exposing private mission evidence publicly.

### Shared web / native API contract

All coordinates use `xyxy` pixels in the **orientation-corrected original**, with `(0,0)` at the top left, x increasing rightward and y increasing downward. Confidence is a number from 0 to 1. Results contain no invented location, simulated telemetry, temporal confirmation, or survivor status.

- `POST /api/images/analyze`: multipart `file` (JPG/JPEG, PNG, WebP), `mode` (`standard` default or `enhanced`), `confidence` (0.05–0.95, default 0.25).
- Response: `schema_version`, `image_id`, `filename`, `created_at` (UTC ISO timestamp), `mode`, `device`, `width`, `height`, `inference_width`, `inference_height`, `inference_ms`, `person_count`, `detections: [{id, label: "person", x1, y1, x2, y2, confidence}]`, `original_url`, `annotated_url`, `saved_to_mission`, `geolocation: null`, and `notice`.
- `GET /api/images/{image_id}/original` and `/annotated`: orientation-corrected JPEG evidence. The browser supports toggling between these and downloading both.
- `POST /api/images/{image_id}/save`: idempotently adds an analysis to mission history.
- `GET /api/images`: saved image analyses, newest first. `/camera` provides reopenable image history. Saved photos also contribute to the existing local Platform Overview activity calendar, where image detections are distinguished from video tracks.
- Errors use `{ "detail": "human-readable message" }`: 400 corrupt/empty image, 413 size limit, 415 unsupported format/animation, 422 invalid settings, 404 missing record, 503 unavailable backend/model, 500 inference/storage failure.

Uploads are limited to 20 MiB and 24 million decoded pixels. EXIF orientation is applied before analysis and stripped from saved JPEGs. Transparent areas are composited onto a light background. Animated files are rejected. Original pixel dimensions are retained for evidence; an inference copy is limited to a 3072 px long edge and boxes are scaled back to the original. Smaller images are not resized before the existing model's preprocessing. Camera captures use JPEG quality 0.95. The app does not silently recompress uploaded files in the browser; oversized files receive a clear error to protect memory and distant-person detail. Pillow was already an Ultralytics dependency and is now explicit; no additional inference framework is introduced.

Image and video analysis share one lazily cached YOLO model per backend process. Inference is serialized to prevent concurrent GPU/model use and duplicate model loads. Run one FastAPI worker on an 8 GB M1. Enhanced images reuse overlapping tiles and duplicate merging; temporal tracking is reserved for video. Source JPEGs, annotated JPEGs, and draft analysis JSON are stored in the existing ignored artifacts directory; **Save to mission history** marks the JSON as saved. Draft artifacts remain on disk for retry/review and can be removed manually when no longer needed. They are not committed.

### Verification

```bash
cd aerion/api
.venv/bin/python -m unittest discover -s tests -v
cd ../web
npm run build
# Node 22+ supports the existing TypeScript activity tests directly:
node --test tests/activity.test.mjs
```

Browser verification uses Playwright with installed Chrome and a simulated camera, plus real FastAPI inference on a clean source frame. It covers permission-on-demand, capture, track release, gallery preview, results, box toggling, mission save/reopen, and a 390 px viewport. Physical camera selection and OS permission dialogs still need a manual check on the target phone/webcam. Bounding-box transformation is regression-tested; this is not a new benchmark or a claim of rescue accuracy.

To repeat the browser check with Playwright available (it is test tooling, not a runtime dependency):

```bash
cd aerion/web
AERION_TEST_IMAGE=/absolute/path/to/clean-photo-with-people.jpg \
  node scripts/verify-camera.cjs
```

Optional variables: `PLAYWRIGHT_MODULE` points to an external Playwright installation; `CHROME_PATH` selects Chrome; `AERION_TEST_URL` selects the running web server; `AERION_SCREENSHOT_DIR` saves a mobile screenshot. Set `AERION_TEST_ARTIFACTS` to this checkout's absolute `aerion/artifacts` path to remove only the image generated by the test after it finishes. Without it the test analysis remains in local history. The test intentionally uses a simulated camera and requires real inference to detect at least one person in the supplied image.
