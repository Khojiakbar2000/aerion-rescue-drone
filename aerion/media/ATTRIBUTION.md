# Woodland-trail aerial search example

“A Couple Hiking” by **ArtHouse Studio**, Pexels video 4590596.
Source: https://www.pexels.com/video/a-couple-hiking-4590596/
License: https://www.pexels.com/license/ (verified 2026-12-01).

The Pexels License permits free use and modification in an application; attribution is appreciated rather than required. Do not imply endorsement, portray identifiable people offensively, sell unaltered copies, or redistribute as a stock-media service. This asset is included solely as AERION's integrated example, not under the project's software license.

The original clean H.264 clip is 3840×2160, 23.976 fps, 21.855 seconds. No image edits, generated frames, speed changes, overlays or confidence adjustments were applied. Source hash is recorded in footage-source.json. These are recreational hikers on a wooded trail, not verified survivors or an actual rescue incident. The application uses the scene as a search demonstration. Camera angle is oblique; the configured nadir projection is illustrative, and telemetry/localization remain simulated.

YOLO26n and ByteTrack results are computed from this actual video at confidence 0.25. The saved preview uses every sixth source frame. It is invalidated by a source SHA-256 mismatch; new uploads require fresh analysis. The existing 160-frame VisDrone metrics do not measure this clip. No ground-truth accuracy is claimed for these hikers.

Selection trials rejected: raw Cyprus SAR exercise (Zenodo 5500655, CC BY-SA 4.0), sampled high-altitude passes yielded zero people; AIR forest video by Pasi Pyrrö/Ari Nissinen (Zenodo 5662512, demo videos CC BY 4.0 per Accenture/AIR README), 0/10/20 second frames yielded zero people in both modes. Those sources are not bundled. The Pexels clip yielded two enhanced detections at all four trial timestamps (0/5/10/20 s) without changing the existing threshold.

Full-clip smoke test: 88 analyzed frames per mode at stride 6, confidence 0.25. Standard emitted 73 frame detections; enhanced emitted 165. These are repeated observations, not person counts. ByteTrack IDs fragment during occlusion and tile duplicates sometimes produce additional tracks; ten enhanced IDs do not imply ten people. Human review remains necessary. See ../evaluation/woodland_smoke_test.json.
