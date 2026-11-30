# AERION Rescue Drone

Native macOS search-and-rescue vision demo built from the SAGE-UAV repository. AERION uses Python, YOLO26n, OpenCV, ByteTrack, FastAPI, and Next.js to detect and track people in clean aerial footage, estimate image-to-ground positions from simulated telemetry, save evidence, and produce mission reports. It does not require ROS 2, PX4, Gazebo, Docker, a VM, or NVIDIA hardware. Original SAGE-UAV simulation files are preserved.

## Run

See [AERION setup and CV documentation](aerion/README.md). Run the API from `aerion/api` and the web app from `aerion/web`.

## Data and evaluation

The default demonstration is a licensed 22-second, 4K aerial clip of hikers on a wooded trail. See [footage attribution](aerion/media/ATTRIBUTION.md). It includes real YOLO26n and ByteTrack analysis; localization is explicitly simulated. Human-annotated evaluation images remain local and are not bundled.

On the separate 160-frame / four-sequence VisDrone benchmark at confidence 0.25, standard YOLO achieved 79.2% precision, 19.0% recall, 30.6% F1 and 39.5% AP@50; enhanced inference achieved 67.6% precision, 43.6% recall, 53.0% F1 and 36.9% AP@50. Native M1 CPU throughput was 10.94 FPS standard and 0.44 FPS enhanced. Enhanced mode is offline deep search. See the [full benchmark documentation](aerion/README.md) and [dataset terms and limitations](aerion/evaluation/DATASETS.md). These are dataset measurements, not real-world rescue reliability claims.

## GitHub workflow

Work on `develop`, commit and push it first, then switch to `master`, merge `develop`, and push `master`. Start the next task on `develop`. The original project remote is kept as `upstream`; AERION's repository is [Khojiakbar2000/aerion-rescue-drone](https://github.com/Khojiakbar2000/aerion-rescue-drone).

## Repository

- [Standalone app](aerion/)
- [CV pipeline](aerion/api/app/pipeline.py)
- [Benchmark system](aerion/api/app/evaluation.py)
- [Dataset manifest preparation](aerion/api/app/prepare_visdrone.py)
- [Original SAGE-UAV project](SAGE-UAV.md)
