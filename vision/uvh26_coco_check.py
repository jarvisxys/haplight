"""Pipeline check (method step 7): COCO mAP of the released top-k post-processing.

Rebuilds the RT-DETR focal-loss post-processing (top 300 over queries x classes) from the
saved raw scores and evaluates it against the MV validation labels with pycocotools.
Runs in the vision environment. The result is compared with the paper's Table 7 only
coarsely (different, non-public test set); nothing is tuned on it.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


def topk_dets(scores: np.ndarray, boxes_cxcywh: np.ndarray, wh: np.ndarray, k: int = 300):
    """RTDETRPostProcessor (use_focal_loss) on one image: (labels, scores, xywh pixels)."""
    nq, nc = scores.shape
    flat = scores.reshape(-1).astype(np.float32)
    idx = np.argpartition(-flat, k - 1)[:k]
    idx = idx[np.argsort(-flat[idx])]
    q, lab = idx // nc, idx % nc
    cx, cy, w, h = boxes_cxcywh[q].T
    W, H = float(wh[0]), float(wh[1])
    xywh = np.stack([(cx - w / 2) * W, (cy - h / 2) * H, w * W, h * H], -1)
    return lab, flat[idx], xywh


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="dir with raw.npz")
    ap.add_argument("--gt", type=Path, required=True)
    args = ap.parse_args()

    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval

    gt = COCO(str(args.gt))
    name_to_id = {im["file_name"]: im["id"] for im in gt.dataset["images"]}
    z = np.load(args.run / "raw.npz")
    res = []
    for i, n in enumerate(z["names"]):
        lab, sc, xywh = topk_dets(z["scores"][i], z["boxes_cxcywh"][i], z["sizes_wh"][i])
        for l, s, b in zip(lab, sc, xywh):
            if 1 <= l <= 14:  # label = category_id; indices 0 and 15 are unused
                res.append({"image_id": name_to_id[str(n)], "category_id": int(l),
                            "bbox": [float(x) for x in b], "score": float(s)})
    ev = COCOeval(gt, gt.loadRes(res), "bbox")
    ev.params.imgIds = [name_to_id[str(n)] for n in z["names"]]
    ev.evaluate(); ev.accumulate(); ev.summarize()
    # Per-class AP averaged over classes (the paper's Table 7 definition).
    prec = ev.eval["precision"][:, :, :, 0, -1]  # T x R x K, area all, maxDets 100
    per_class = {}
    for j, cid in enumerate(ev.params.catIds):
        p = prec[:, :, j]
        per_class[gt.cats[cid]["name"]] = float(p[p > -1].mean()) if (p > -1).any() else None
    out = {"mAP_50_95_cocoeval": float(ev.stats[0]), "mAP_50": float(ev.stats[1]),
           "per_class_AP_50_95": per_class,
           "mean_per_class": float(np.mean([v for v in per_class.values() if v is not None])),
           "paper_table7_RT-DETR-X": 0.5652, "tolerance": 0.10}
    (args.run / "coco_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
