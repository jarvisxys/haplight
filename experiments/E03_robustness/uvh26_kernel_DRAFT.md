# E3 — UVH-26 real-calibrated sensing condition (method DRAFT)

Status: **draft**, written before any detector output was seen. It becomes part of E3's
`prereg.md` after the open items are closed. Plan reference: C5 and H3 ("empirical kernel and
per-class miss rates measured from the released UVH-26 detectors on the UVH-26 validation
split; keep the single scalar η by interpolating between identity and the empirical kernel").

## Source (checked 2026-12-15)

- Paper: Sharma et al., "The Urban Vision Hackathon Dataset and Models: Towards Image
  Annotations and Accurate Vision Models for Indian Traffic", arXiv:2511.02563 v1 (IISc,
  AIM@IISc), UVH-26-v1.0.
- Dataset: Hugging Face `iisc-aim/UVH-26` (dataset, revision `v1.0`), **CC BY 4.0**: 26,646
  Bengaluru CCTV frames (1920 x 1080), 14 classes, COCO JSON; consensus labels MV (majority
  vote) and ST (STAPLE). Validation split: 5,297 images, 16.6 GiB, `UVH-26-MV-Val.json` and
  `UVH-26-ST-Val.json`.
- Models: Hugging Face `iisc-aim/UVH-26` (model, `v1.0`), card licence Apache-2.0; the YOLO
  weights derive from Ultralytics (AGPL-3.0, per the card and paper). Six MV-trained weights
  (YOLOv11-S/X, RT-DETRv2-S/X, DAMO-YOLO-T/L); ST weights not yet released.
- **The paper publishes no per-class confusion matrix or recall** (per-class AP only), so the
  kernel must be measured here. No data or weights enter this repository: they live in
  `D:\haplight-data\datasets\uvh26` (validation split, RT-DETRv2-X, YOLOv11-X), used for
  inference only. Cite the paper and the dataset (CC BY requires attribution).

## Measurement

1. Detector: **RT-DETRv2-X** (primary; the paper's best model and Apache-licensed code);
   **YOLOv11-X** as the second architecture, reported to show how much the kernel depends on
   the detector.
2. Ground truth: MV labels on the validation split (the split the weights were not trained on).
   ST labels as a sensitivity check.
3. Predictions at confidence ≥ 0.5 ⟨or the detector's F1-optimal threshold: open item⟩.
   Class-agnostic one-to-one matching per image (Hungarian on 1 − IoU, IoU ≥ 0.5).
4. Class mapping, UVH-26 → study classes (fixed now, before any output is seen):

   | study class | UVH-26 classes |
   |---|---|
   | twowheeler | Two-wheeler, Bicycle |
   | auto | Three-wheeler |
   | car | Hatchback, Sedan, SUV, MUV, Van |
   | truck | Truck, LCV |
   | bus | Bus, Mini-bus, Tempo-traveller |
   | (excluded) | Other |

   Boxes whose ground truth is "Other" are dropped with their matches; a prediction of
   "Other" on a mapped ground truth counts as a miss of that class.
5. Kernel K_emp (5 x 5, row-stochastic): row c = distribution of mapped predicted classes over
   matched ground-truth boxes of class c. Miss rate q_c = unmatched ground-truth boxes of class
   c / all ground-truth boxes of class c. False-positive rate per image is reported; the
   sensing model has no false-positive channel, so it is not injected (recorded limitation).
6. Uncertainty: image-level bootstrap (resample images) for every entry of K_emp and q_c,
   `evaluation.bootstrap_resamples` resamples, 95 % percentile intervals.

## Use in the simulator

- Real-calibrated condition: misclassification C(η) = (1 − η) I + η K_emp and per-class
  dropout q_c(η) = η q_c, so η = 0 is perfect sensing and η = 1 reproduces the measured
  detector. Area noise and catchment bias keep their synthetic schedules ⟨open item: or are
  switched off in this condition, so the condition isolates the detector⟩.
- `src/sensing.py` gains an opt-in `sensing.kernel: synthetic | empirical` with the measured
  K_emp and q_c stored in `configs/default.yaml` through a decision record (values never
  hand-typed; written by the measurement script's `--write-config`).

## Open items

1. Confidence threshold: fixed 0.5 vs per-detector F1-optimal on the validation split.
2. Area noise and bias in the real-calibrated condition: synthetic schedule or off.
3. CCTV views include moving traffic; the kernel is measured on all boxes, not only on queued
   vehicles. Report whether small (far) boxes differ, by box-area tercile.
4. Inference environment: GPU (GTX 1650, 4 GB) in a separate `uv` environment for the vision
   scripts (`vision/`), so the simulation lock file does not change.
