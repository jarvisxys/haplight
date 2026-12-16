# 0017 — UVH-26: measured confusion kernel and miss rates (RT-DETRv2-X)

Date: 2026-12-16. Status: recorded. Values copied into `configs/default.yaml`
(`sensing.kernel`, `sensing.empirical`) by `scripts/apply_uvh26_kernel.py`; the default
stays `kernel: synthetic`, so no existing run changes.
Method: `experiments/E03_robustness/uvh26_kernel.md` (tag `method-uvh26-kernel`, fixed
before any detector output; two implementation amendments, also before any output).
Data: `D:\haplight-data\runs\E03_uvh26\rtdetrv2_x\` (`raw.npz`, `manifest.json`,
`coco_check.json`, `kernel/kernel.json`, `kernel/kernel.md`).

## Pipeline check (method step 7)

COCO mAP@[.5:.95], mean over the 14 classes, MV labels, validation split: **0.655**. The
paper's Table 7 gives 0.5652 for RT-DETR-X on its non-public 400-image test set. The gap is
0.090, inside the pre-set tolerance of 0.10, so the pipeline (weights, class mapping,
post-processing) is accepted. The higher value on validation is in the direction expected if
the best epoch was chosen on this split (method limitation 3). Nothing was tuned.

Per-class AP ranges from 0.88 (three-wheeler) to 0.32 (mini-bus); "Others" is 0.06, and it
is excluded from the kernel by the method.

## Kernel (confidence 0.5, IoU 0.5; 95 % bootstrap intervals in `kernel.md`)

Rows are true class, columns detected class; q = miss rate. Every row has at least 2,220
matched boxes, so no row falls back to the synthetic kernel.

| true \ detected | 2W | auto | car | truck | bus | miss q | n (GT) |
|---|---|---|---|---|---|---|---|
| 2W | 0.999 | 0.001 | 0.001 | 0.000 | 0.000 | 0.051 | 30,892 |
| auto | 0.003 | 0.974 | 0.007 | 0.015 | 0.001 | 0.038 | 10,467 |
| car | 0.002 | 0.005 | 0.984 | 0.006 | 0.003 | 0.037 | 13,642 |
| truck | 0.000 | 0.028 | 0.014 | 0.936 | 0.022 | 0.069 | 6,087 |
| bus | 0.000 | 0.003 | 0.013 | 0.048 | 0.936 | 0.051 | 2,339 |

The table shows rounded values; the config holds the unrounded values from `kernel.json`.
False positives: 1.9 per image, not modelled (method limitation 2).

Sensitivity:
- Confidence 0.3 / 0.7 moves the diagonal by at most 0.02 and the miss rate from about
  0.01–0.03 to 0.10–0.19.
- The STAPLE (ST) labels give a similar diagonal, with higher miss rates for car and truck
  (0.19).
- Small boxes (lowest area tercile) are worse: truck and bus diagonal 0.87 / 0.85, miss
  rates up to 0.13.

## What it means for the sensing model (for the paper and E3)

At eta = 1 the empirical model is the measured detector. In the synthetic model's units
(misclassification theta_max x eta, dropout q_max x eta), each class corresponds to:

| | 2W | auto | car | truck | bus |
|---|---|---|---|---|---|
| misclassification → synthetic eta | 0.002 | 0.053 | 0.032 | 0.127 | 0.129 |
| miss rate → synthetic eta | 0.147 | 0.108 | 0.107 | 0.197 | 0.145 |

**A current detector on clean CCTV frames sits at about synthetic eta 0.1–0.2, not 0.6.** The
training range (`sensing.train_eta_range` 0–0.6) and E3's grid up to 1.0 cover far worse
sensing than this detector shows. That supports the robustness claim ("trained and tested well
beyond measured detector error"). It also means that results at eta ≥ 0.6 describe degraded
sensing (night, rain, occlusion, cheaper models), not the typical case. Small and occluded
vehicles in queues are the main reason to expect real queue sensing to be worse than this
table (method limitation 1, the tercile table).

Proposed for E3's prereg (open item, for the author): state the measured operating point
(empirical kernel at eta 1, about synthetic eta 0.1–0.2) in the text and figures.

## Second architecture (YOLOv11-X)

Run with the Ultralytics CLI in a separate throwaway environment (`D:\haplight-data\vision\yolo-venv`;
CUDA torch). The first attempt used a `uv run --with ultralytics` overlay, which pulled in a
CPU-only torch and stopped before any inference.

Run settings (amendment 3): `imgsz=640` (the checkpoint's own `train_args.imgsz`), confidence
floor 0.25, class-agnostic NMS, `max_det=300`, 50-image chunks. The checkpoint's class names
match the annotation categories with index = `category_id` − 1 (checked against the file:
0 Hatchback ... 13 Others). 5,279 of 5,297 images have a label file; the other 18 have no
detection above 0.25. Output: `D:\haplight-data\runs\E03_uvh26\yolov11_x\kernel`.

Primary kernel (MV labels, conf 0.5, IoU 0.5), with 95 % bootstrap intervals:

| true \ detected | 2W | auto | car | truck | bus | miss q | n |
|---|---|---|---|---|---|---|---|
| 2W | 0.999 [0.999, 1.000] | 0.000 | 0.000 | 0.000 | 0.000 | 0.288 [0.282, 0.294] | 30,892 |
| auto | 0.002 | 0.982 [0.979, 0.985] | 0.003 | 0.009 | 0.004 | 0.204 [0.196, 0.213] | 10,467 |
| car | 0.002 | 0.002 | 0.988 [0.986, 0.990] | 0.003 | 0.004 | 0.340 [0.332, 0.349] | 13,642 |
| truck | 0.000 | 0.031 | 0.010 | 0.946 [0.939, 0.953] | 0.013 | 0.358 [0.346, 0.370] | 6,087 |
| bus | 0.000 | 0.005 | 0.032 | 0.018 | 0.945 [0.932, 0.957] | 0.334 [0.315, 0.354] | 2,339 |

False positives 1.37 per image. Sensitivity: miss rate 0.13-0.22 at conf 0.3 and 0.31-0.62 at
conf 0.7; ST labels 0.20-0.45; smallest area tercile 0.36-0.69, largest 0.10-0.26. The
diagonal stays 0.90-1.00 in every variant.

**Reading.** The two detectors agree on misclassification (YOLO diagonal 0.945-0.999,
RT-DETR 0.936-0.999) but not on dropout: YOLO misses 20-36 % of vehicles at conf 0.5 against
RT-DETR's 4-7 %. This matches the UVH-26 paper's own gap (test-set mAP 0.36 against 0.57)
and is not a pipeline fault: image size equals training, the class map is verified, and
the RT-DETR pipeline passed its COCO check. In synthetic-η terms (misclassification
(1 − diag)/θ_max, dropout q/q_max):

| | 2W | auto | car | truck | bus |
|---|---|---|---|---|---|
| YOLO misclassification η | 0.001 | 0.036 | 0.024 | 0.108 | 0.110 |
| YOLO dropout η | 0.82 | 0.58 | 0.97 | 1.02 | 0.96 |

So the measured sensing range spans the whole synthetic grid: RT-DETR's dropout sits near
η 0.1-0.2, YOLO's near η 0.6-1.0 (truck just above 1.0). Misclassification is small for both.
The YOLO kernel is not written to the config. Whether E3 uses it as a second measured
condition is left to the author (E3 prereg draft, open item 5).
