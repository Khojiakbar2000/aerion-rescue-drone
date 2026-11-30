# AERION footage and evaluation data

## Primary current benchmark: VisDrone2019-MOT validation

The official [VisDrone dataset repository](https://github.com/VisDrone/VisDrone-Dataset) publishes clean, unannotated drone-camera sequence frames plus separate human MOT labels. The validation archive is listed at 1.48 GB and provides pedestrian/person boxes, identities, and occlusion/visibility context across several sequences. It covers urban and country scenes, not dedicated rescue operations. Labels do not identify casualty posture; use the supplementary sources below when prone or tiny targets matter.

The official repository README does not state a dataset license. Community dataset cards report CC BY-NC-SA 3.0 for VisDrone. AERION treats the data as non-commercial research material, keeps source images and labels outside git, and includes no dataset frames in the repository. Confirm terms with the dataset authors before redistribution, commercial use, or a public demo that embeds source frames. Cite Zhu et al., “Detection and Tracking Meet Drones Challenge,” TPAMI 2021.

One public archive mirror was used after the official Google Drive link returned “quota exceeded.” The mirror's own repository license does not replace the original VisDrone terms. Only the source archive's validation sequence frames and human annotation records are used.

To make a 160-frame, four-sequence local benchmark and clean preview without extracting the complete archive:

```bash
cd aerion/api
.venv/bin/python -m app.prepare_visdrone /path/to/VisDrone2019-MOT-val.zip --frames 160 --videos 4 --preview
.venv/bin/python -m app.evaluation ../evaluation/local/visdrone_mot_subset.json \
  --confidence 0.25 --out ../evaluation/visdrone_mot_val_160.json
```

The preparation tool copies only selected JPEGs at their source dimensions, pairs them with the original human MOT IDs, and builds `aerion/media/search.mp4` from one contiguous clean sequence. Evaluation runs standard and enhanced inference over the exact same original-resolution frames. The temporary archive can then be deleted. The ignored `aerion/evaluation/local/` directory contains local data and must not be committed.

## SAR-specific tiny targets and rescue contexts

- [SAR-Tiny](https://mingshuoxu.github.io/SAR-Tiny-HomePage/) contributes researcher-created, quality-reviewed tiny-target boxes for 4K maritime and urban UAV sequences. Its annotations are CC BY-NC-SA 4.0. Raw footage is not included with those labels and remains governed by the upstream source license. Its maritime swimmer examples naturally include horizontal/prone water poses, but they do not represent injured people in wilderness disaster scenes. SAR-Tiny labels are detection boxes; they do not provide the identity ground truth needed for an ID-switch metric.
- [SeaDronesSee](https://seadronessee.cs.uni-tuebingen.de/dataset) provides maritime search footage and person/boat tracking labels. The source dataset is reported as CC0 1.0; its full MOT mirror is roughly 29 GB, far above AERION's 4 GB working-storage budget, so the full collection is intentionally not downloaded.
- [UAVid](https://uavid.nl/) provides 4K urban video and human semantic labels under CC BY-NC-SA 4.0. It has no instance IDs, so it can support segmentation-derived detection tests but cannot establish ID switches.
- [UAV-Human](https://sutdcv.github.io/uav-human-web/) provides aerial human actions/poses under non-commercial scientific-research terms. Its conditions prohibit redistributing or editing the source videos; it is not used for the AERION benchmark or bundled media.

The current quantitative tracking run uses VisDrone-MOT because it includes frame-level identities. The SAR-Tiny and SeaDronesSee sources are better next-stage rescue-domain tests, subject to their separate imagery access and license terms.

## Evaluation protocol

- Labels are supplied by the dataset's human annotation process, never by AERION/YOLO.
- Evaluation requires at least 100 frames and two video sequences, and refuses manifests that mark labels as model-generated.
- Precision, recall, F1, and AP at IoU 0.50 are calculated from person-category boxes. The confidence operating point is explicit; AP50 uses the score-ranked predictions from the same run.
- Tracking metrics match boxes at IoU 0.50 and use source identities to count identity switches, fragmentation, matched-ground-truth recall, and IDF1-style identity assignment. MOT identity metrics are omitted when IDs are absent.
- Standard and enhanced pipelines use the same frame list and model weights. Enhanced mode uses overlapping 896-pixel crops, batches four crops through 640-pixel YOLO inference, confidence-weighted duplicate-box merging, ByteTrack association, and track-conditioned temporal confidence smoothing.
- FPS/latency include detector calls and tile overhead. RSS is sampled during each mode run. CPU and MPS numbers describe this sample on the native M1 host; they are not real-world rescue accuracy claims.
- No model fine-tuning is performed. Aerial tiny-target validation is used to decide whether it should be considered.

## Prior demonstration score retired

`sage_uav_camera_view.mp4` was a rendered simulator composite with prior YOLO boxes in the image. `sage_demo_labels.json` and the old three-frame benchmark are retained only as historical files; the API rejects that score path and they are excluded from all current metrics. AERION no longer falls back to this footage when its clean default clip is missing.
