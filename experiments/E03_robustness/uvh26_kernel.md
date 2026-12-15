# E3 — UVH-26 real-calibrated sensing condition (measurement method)

Status: **fixed 2026-12-16, before any detector output was seen** (tag `method-uvh26-kernel`).
The measured values enter the simulator only through a decision record; E3's `prereg.md`
cites this file. Plan reference: C5 and H3 ("empirical kernel and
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
3. Predictions at confidence ≥ 0.5 (fixed; 0.3 and 0.7 reported as sensitivity). An
   F1-optimal threshold was rejected because it would be chosen on the same split the kernel
   is measured on. One class per detected object: RT-DETRv2 keeps the argmax class of each
   of its 300 queries (the released top-k post-processing can list one box under several
   classes, which a counter cannot); YOLOv11 uses class-agnostic NMS. Class-agnostic
   one-to-one matching per image: Hungarian assignment that first maximises the number of
   pairs with IoU ≥ 0.5, then their IoU.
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
   "Other" (or of a label index the dataset does not use) on a mapped ground truth counts
   as a miss of that class. Label indices: RT-DETRv2 label = COCO `category_id` (released
   config, `remap_mscoco_category: false`); YOLOv11 class index = `category_id` − 1 (released
   config `names`).
5. Kernel K_emp (5 x 5, row-stochastic): row c = distribution of mapped predicted classes over
   matched ground-truth boxes of class c. Miss rate q_c = unmatched ground-truth boxes of class
   c / all ground-truth boxes of class c. False-positive rate per image is reported; the
   sensing model has no false-positive channel, so it is not injected (recorded limitation).
6. Uncertainty: image-level bootstrap (resample images) for every entry of K_emp and q_c,
   `evaluation.bootstrap_resamples` resamples (10,000), seed 0, 95 % percentile intervals.
7. Pipeline check (not a tuning step): COCO mAP@[.5:.95], averaged over the 14 classes, of
   the released top-k post-processing on the MV validation labels. The paper reports its
   numbers on a different, non-public 400-image gold test set (Sharma et al., Sec. 6.1,
   Table 7: RT-DETR-X 0.5652, YOLO11X 0.3600, MV-trained), so only a coarse check is
   possible: a gap larger than 0.10 means the pipeline is wrong (weights, preprocessing or
   labels) and the measurement stops until it is explained. Nothing in steps 3–6 is changed
   to close a gap.
8. Report only: K_emp diagonal and q_c by ground-truth box-area tercile (far, small boxes
   vs near ones), and false positives per image.

## Use in the simulator

- Real-calibrated condition: misclassification C(η) = (1 − η) I + η K_emp and per-class
  dropout q_c(η) = η q_c, so η = 0 is perfect sensing and η = 1 reproduces the measured
  detector. Area noise and catchment bias keep their synthetic schedules, so the
  real-calibrated and synthetic conditions differ only in (C, q) at every η.
- `src/sensing.py` gains an opt-in `sensing.kernel: synthetic | empirical` with the measured
  K_emp and q_c stored in `configs/default.yaml` through a decision record (values never
  hand-typed; copied by script from `kernel.json`).
- If a row of K_emp has fewer than 100 matched boxes, that row is replaced by the synthetic
  kernel's row and the replacement is reported (bus-class rows are the likeliest case).

## Implementation

- `vision/uvh26_infer_rtdetr.py`: forward passes, raw per-query scores and boxes saved once.
  RT-DETR code: lyuwenyu/RT-DETR (Apache-2.0), cloned outside the repository; the released
  weights load with `strict=True` into `rtdetrv2_r101vd_6x_coco.yml` with 16 classes.
- YOLOv11-X: run with the Ultralytics command-line tool in its own throw-away environment;
  this repository only reads its JSON output (no AGPL code is imported here).
- `vision/uvh26_kernel.py`: matching, K_emp, q_c, bootstrap, sensitivity tables
  (tested in `tests/test_uvh26_kernel.py`).
- Environment: `vision/pyproject.toml`, a separate `uv` project (GPU torch, GTX 1650), so the
  simulation lock file does not change. Data, weights, raw outputs: `D:\haplight-data`.

## Remaining limitations (recorded, not open)

1. CCTV frames include moving traffic; the kernel is measured on all boxes, not only queued
   vehicles. The tercile table shows how much box size matters.
2. No false-positive channel in the sensing model (step 5).
3. The paper does not say which split chose its "best epoch" (Table 3). If it was the public
   validation split, the measured kernel is slightly optimistic (a selection effect, not
   training on these images). The paper's own test set is not public, so the validation
   split is the only option.

## Amendment (2026-12-16, 03:20 IST, before any detector output was seen)

Implementation only; the method above is unchanged.

1. The released RT-DETR config says `num_classes: 16`, but the released weights have
   15-way score heads, so the strict load failed on the first smoke test before any
   forward pass. `uvh26_infer_rtdetr.py` now reads the class count from the checkpoint and
   refuses to run unless it is at least the largest category id + 1 (15). With
   `remap_mscoco_category: false` the output index is the category id, as stated above;
   index 0 is unused. The COCO pipeline check (step 7) tests this mapping.
2. YOLOv11-X is read from the Ultralytics CLI's `save_txt`/`save_conf` label files
   (`--yolo-txt`), not JSON. The CLI runs in a separate throwaway environment
   (`D:\haplight-data\vision\yolo-venv`, CUDA torch 2.7.1 + ultralytics; a `uv run --with
   ultralytics` overlay pulled a CPU-only torch and was abandoned before any inference), so
   no AGPL code is imported by this repository.

## Amendment 3 (2026-12-16, 05:05 IST, before any YOLO output was analysed)

Only a 5-image smoke run of YOLO had been seen, as a check that it runs.

- **Confidence floor:** YOLOv11-X is run with a confidence floor of 0.25, not 0.01.
  - Every threshold used in the analysis is at least 0.3.
  - With greedy NMS, a box can only be suppressed by a higher-scoring one, and the 300-box
    cap keeps the top scores. So the set of boxes above any threshold of at least 0.25 is
    the same with either floor.
  - At 0.01, post-processing took about 3 s per image.
- **No COCO check for YOLO:** step 7's check is for RT-DETR's released post-processing; mAP
  would need a floor near 0.001. YOLO's class mapping (index = category id − 1) is checked
  by its kernel diagonal instead: a wrong mapping would put the mass off the diagonal.
- **Chunks:** the CLI runs in chunks of 50 images. On Windows, Ultralytics does not detect
  `yolo.exe` as the CLI, so it keeps every result (and its full image) in memory.
