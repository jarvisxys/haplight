"""Measure the empirical sensing kernel K_emp and per-class miss rates q_c on UVH-26.

Method: experiments/E03_robustness/uvh26_kernel.md (fixed before any detector output was
seen). Inputs are a detector's predictions on the UVH-26 validation split and the consensus
ground truth (MV primary, ST sensitivity). Needs only numpy and scipy, so the matching and
counting logic is tested in the main environment (tests/test_uvh26_kernel.py).

    uv run python vision/uvh26_kernel.py --dets <run dir or dets.json> \
        --gt D:/.../UVH-26-MV-Val.json --gt-st D:/.../UVH-26-ST-Val.json --out <dir>

A run directory from uvh26_infer_rtdetr.py (raw.npz) is converted to one class per query
(argmax of the per-class scores). YOLOv11 output is read from the Ultralytics command-line
tool's label files (--yolo-txt). Any other detector is given as dets.json:
{file_name: [[category_id, score, x, y, w, h], ...]} with one class per box.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

# Study classes, in the order of sensing.size_order in configs/default.yaml.
STUDY_CLASSES = ["twowheeler", "auto", "car", "truck", "bus"]
# Fixed in the method file before any detector output was seen. "Others" is excluded.
UVH_TO_STUDY = {
    "Two-wheeler": "twowheeler", "Bicycle": "twowheeler",
    "Three-wheeler": "auto",
    "Hatchback": "car", "Sedan": "car", "SUV": "car", "MUV": "car", "Van": "car",
    "Truck": "truck", "LCV": "truck",
    "Bus": "bus", "Mini-bus": "bus", "Tempo-traveller": "bus",
}
EXCLUDED = {"Others"}
NC = len(STUDY_CLASSES)


def category_map(categories: list[dict]) -> dict[int, int]:
    """category_id -> study class index, or -1 for excluded / unknown labels."""
    names = {c["name"] for c in categories}
    unknown = names - set(UVH_TO_STUDY) - EXCLUDED
    if unknown:
        raise ValueError(f"unmapped UVH-26 categories: {sorted(unknown)}")
    return {c["id"]: (STUDY_CLASSES.index(UVH_TO_STUDY[c["name"]])
                      if c["name"] in UVH_TO_STUDY else -1) for c in categories}


def iou_xywh(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pairwise IoU of boxes given as [x, y, w, h]; shape (len(a), len(b))."""
    a = np.asarray(a, float).reshape(-1, 4)
    b = np.asarray(b, float).reshape(-1, 4)
    ax2, ay2 = a[:, 0] + a[:, 2], a[:, 1] + a[:, 3]
    bx2, by2 = b[:, 0] + b[:, 2], b[:, 1] + b[:, 3]
    iw = np.clip(np.minimum(ax2[:, None], bx2[None]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    ih = np.clip(np.minimum(ay2[:, None], by2[None]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = iw * ih
    union = (a[:, 2] * a[:, 3])[:, None] + (b[:, 2] * b[:, 3])[None] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)


def match(gt_boxes: np.ndarray, pred_boxes: np.ndarray, iou_thr: float) -> list[tuple[int, int]]:
    """Class-agnostic one-to-one matching: most pairs with IoU >= iou_thr, then highest IoU."""
    if len(gt_boxes) == 0 or len(pred_boxes) == 0:
        return []
    iou = iou_xywh(gt_boxes, pred_boxes)
    cost = np.where(iou >= iou_thr, 1.0 - iou, 1e3)  # cardinality first, then IoU
    rows, cols = linear_sum_assignment(cost)
    return [(int(r), int(c)) for r, c in zip(rows, cols) if iou[r, c] >= iou_thr]


def image_records(gt_cls, gt_boxes, pred_cls, pred_scores, pred_boxes, conf, iou_thr):
    """One image. gt_cls / pred_cls are study indices (-1 = excluded class).

    Returns (records, fp): records is a list of (gt class, predicted class or -1 for a miss,
    gt box area) for every mapped ground-truth box; fp counts kept predictions left unmatched.
    A prediction matched to an excluded ground-truth box is neither a hit nor a false positive.
    """
    keep = np.asarray(pred_scores) >= conf
    pc = np.asarray(pred_cls)[keep]
    pb = np.asarray(pred_boxes, float).reshape(-1, 4)[keep]
    gb = np.asarray(gt_boxes, float).reshape(-1, 4)
    pairs = dict(match(gb, pb, iou_thr))
    records = []
    for g, c in enumerate(gt_cls):
        if c < 0:
            continue
        k = int(pc[pairs[g]]) if g in pairs else -1  # an excluded predicted class is a miss
        records.append((int(c), k, float(gb[g, 2] * gb[g, 3])))
    fp = int(len(pb) - len(pairs))
    return records, fp


def counts_from_records(records) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(confusion over matched-and-mapped boxes NC x NC, misses NC, ground-truth totals NC)."""
    conf = np.zeros((NC, NC), np.int64)
    miss = np.zeros(NC, np.int64)
    n = np.zeros(NC, np.int64)
    for c, k, _ in records:
        n[c] += 1
        if k < 0:
            miss[c] += 1
        else:
            conf[c, k] += 1
    return conf, miss, n


def kernel(conf: np.ndarray, miss: np.ndarray, n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Row-stochastic K (rows with no matches become NaN) and miss rates q."""
    conf = np.asarray(conf, float)
    rs = conf.sum(-1, keepdims=True)
    K = np.divide(conf, rs, out=np.full_like(conf, np.nan), where=rs > 0)
    q = np.divide(np.asarray(miss, float), n, out=np.full(np.shape(miss), np.nan), where=np.asarray(n) > 0)
    return K, q


def bootstrap(per_img_conf, per_img_miss, per_img_n, B: int, seed: int, batch: int = 250):
    """Image-level bootstrap: 2.5 / 97.5 percentiles of every entry of K and q."""
    rng = np.random.default_rng(seed)
    N = per_img_conf.shape[0]
    Ks, qs = [], []
    for start in range(0, B, batch):
        b = min(batch, B - start)
        idx = rng.integers(0, N, size=(b, N))
        w = np.zeros((b, N))
        np.add.at(w, (np.repeat(np.arange(b), N), idx.ravel()), 1.0)  # resample weights
        conf = np.einsum("bn,nij->bij", w, per_img_conf)
        miss = w @ per_img_miss
        n = w @ per_img_n
        K, q = kernel(conf, miss, n)
        Ks.append(K)
        qs.append(q)
    Ks, qs = np.concatenate(Ks), np.concatenate(qs)
    return (np.nanpercentile(Ks, 2.5, 0), np.nanpercentile(Ks, 97.5, 0),
            np.nanpercentile(qs, 2.5, 0), np.nanpercentile(qs, 97.5, 0))


# ---------------------------------------------------------------- loading


def load_gt(path: Path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    cmap = category_map(d["categories"])
    by_img = {im["id"]: (im["file_name"], []) for im in d["images"]}
    for a in d["annotations"]:
        by_img[a["image_id"]][1].append((cmap[a["category_id"]], a["bbox"]))
    gt = {}
    for name, anns in by_img.values():
        gt[name] = (np.array([c for c, _ in anns], int), np.array([b for _, b in anns], float).reshape(-1, 4))
    return gt, cmap


def dets_from_raw(run_dir: Path, cmap: dict[int, int]):
    """RT-DETR raw scores -> one class per query (argmax), boxes to pixel xywh."""
    z = np.load(Path(run_dir) / "raw.npz")
    scores = z["scores"].astype(np.float32)
    label = scores.argmax(-1)
    score = scores.max(-1)
    cx, cy, w, h = np.moveaxis(z["boxes_cxcywh"], -1, 0)
    W = z["sizes_wh"][:, 0:1].astype(float)
    H = z["sizes_wh"][:, 1:2].astype(float)
    xywh = np.stack([(cx - w / 2) * W, (cy - h / 2) * H, w * W, h * H], -1)
    to_study = np.vectorize(lambda l: cmap.get(int(l), -1))
    return {str(n): (to_study(label[i]), score[i], xywh[i]) for i, n in enumerate(z["names"])}


def dets_from_json(path: Path, cmap: dict[int, int]):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for name, rows in d.items():
        r = np.array(rows, float).reshape(-1, 6)
        out[name] = (np.array([cmap.get(int(c), -1) for c in r[:, 0]], int), r[:, 1], r[:, 2:])
    return out


def dets_from_yolo_txt(labels_dir: Path, gt_json: Path, cmap: dict[int, int]):
    """Ultralytics `save_txt save_conf` output: one `<stem>.txt` per image, rows
    `cls cx cy w h conf` normalised to the image; cls = category_id - 1 (released config).
    An image with no detections has no file."""
    d = json.loads(Path(gt_json).read_text(encoding="utf-8"))
    out = {}
    for im in d["images"]:
        f = Path(labels_dir) / (Path(im["file_name"]).stem + ".txt")
        r = np.loadtxt(f, ndmin=2) if f.exists() and f.stat().st_size else np.zeros((0, 6))
        W, H = float(im["width"]), float(im["height"])
        cx, cy, w, h = r[:, 1] * W, r[:, 2] * H, r[:, 3] * W, r[:, 4] * H
        xywh = np.stack([cx - w / 2, cy - h / 2, w, h], -1).reshape(-1, 4)
        out[im["file_name"]] = (np.array([cmap.get(int(c) + 1, -1) for c in r[:, 0]], int), r[:, 5], xywh)
    return out


def measure(gt, dets, conf, iou_thr):
    names = sorted(gt)
    missing = [n for n in names if n not in dets]
    if missing:
        raise SystemExit(f"{len(missing)} images have no detections entry, e.g. {missing[:3]}")
    recs, fps = [], []
    for n in names:
        r, fp = image_records(*gt[n], *dets[n], conf=conf, iou_thr=iou_thr)
        recs.append(r)
        fps.append(fp)
    return names, recs, np.array(fps)


def summarise(recs, fps, B, seed, with_ci=True):
    per = [counts_from_records(r) for r in recs]
    pc = np.stack([p[0] for p in per]).astype(float)
    pm = np.stack([p[1] for p in per]).astype(float)
    pn = np.stack([p[2] for p in per]).astype(float)
    conf, miss, n = pc.sum(0), pm.sum(0), pn.sum(0)
    K, q = kernel(conf, miss, n)
    out = {"K": K.tolist(), "q": q.tolist(), "n_gt": n.astype(int).tolist(),
           "n_matched": conf.sum(1).astype(int).tolist(),
           "fp_per_image": float(fps.mean()), "n_images": len(recs)}
    if with_ci:
        klo, khi, qlo, qhi = bootstrap(pc, pm, pn, B, seed)
        out.update(K_lo=klo.tolist(), K_hi=khi.tolist(), q_lo=qlo.tolist(), q_hi=qhi.tolist())
    return out


def by_area_tercile(recs):
    flat = [x for r in recs for x in r]
    areas = np.array([a for _, _, a in flat])
    cuts = np.quantile(areas, [1 / 3, 2 / 3])
    out = {"cuts_px2": cuts.tolist()}
    for t, (lo, hi) in enumerate([(-np.inf, cuts[0]), (cuts[0], cuts[1]), (cuts[1], np.inf)]):
        sel = [x for x in flat if lo < x[2] <= hi]
        K, q = kernel(*counts_from_records(sel))
        out[f"tercile_{t + 1}"] = {"K_diag": np.diag(K).tolist(), "q": q.tolist(),
                                   "n_gt": counts_from_records(sel)[2].tolist()}
    return out


def fmt_table(K, q, n, klo=None, khi=None) -> str:
    head = "| true \\ detected | " + " | ".join(STUDY_CLASSES) + " | miss q | n |\n"
    head += "|---" * (NC + 3) + "|\n"
    rows = []
    for c in range(NC):
        cells = []
        for k in range(NC):
            s = f"{K[c][k]:.3f}"
            if klo is not None and c == k:
                s += f" [{klo[c][k]:.3f}, {khi[c][k]:.3f}]"
            cells.append(s)
        rows.append(f"| {STUDY_CLASSES[c]} | " + " | ".join(cells) + f" | {q[c]:.3f} | {n[c]} |")
    return head + "\n".join(rows) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dets", type=Path, required=True,
                    help="run dir with raw.npz, a YOLO labels dir (--yolo-txt), or dets.json")
    ap.add_argument("--yolo-txt", action="store_true", help="--dets is an Ultralytics labels dir")
    ap.add_argument("--gt", type=Path, required=True, help="UVH-26-MV-Val.json (primary)")
    ap.add_argument("--gt-st", type=Path, help="UVH-26-ST-Val.json (sensitivity)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--conf", type=float, default=0.5)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--conf-sensitivity", type=float, nargs="*", default=[0.3, 0.7])
    ap.add_argument("--resamples", type=int, default=10000, help="evaluation.bootstrap_resamples")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    gt, cmap = load_gt(args.gt)
    if args.yolo_txt:
        dets = dets_from_yolo_txt(args.dets, args.gt, cmap)
    elif args.dets.is_dir():
        dets = dets_from_raw(args.dets, cmap)
    else:
        dets = dets_from_json(args.dets, cmap)
    _, recs, fps = measure(gt, dets, args.conf, args.iou)
    res = {"classes": STUDY_CLASSES, "mapping": UVH_TO_STUDY, "conf": args.conf, "iou": args.iou,
           "resamples": args.resamples, "seed": args.seed, "gt": str(args.gt), "dets": str(args.dets),
           "primary": summarise(recs, fps, args.resamples, args.seed),
           "by_area_tercile": by_area_tercile(recs), "conf_sensitivity": {}}
    for c in args.conf_sensitivity:
        _, r2, f2 = measure(gt, dets, c, args.iou)
        res["conf_sensitivity"][str(c)] = summarise(r2, f2, 0, 0, with_ci=False)
    if args.gt_st:
        gst, _ = load_gt(args.gt_st)
        _, r3, f3 = measure(gst, dets, args.conf, args.iou)
        res["st_labels"] = summarise(r3, f3, 0, 0, with_ci=False)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "kernel.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    p = res["primary"]
    md = [f"# UVH-26 sensing kernel ({args.dets.name}, conf {args.conf}, IoU {args.iou})\n",
          f"Images {p['n_images']}; false positives per image {p['fp_per_image']:.2f}.\n",
          fmt_table(p["K"], p["q"], p["n_gt"], p["K_lo"], p["K_hi"]),
          "\nMiss-rate 95 % intervals: " + ", ".join(
              f"{c} [{lo:.3f}, {hi:.3f}]" for c, lo, hi in zip(STUDY_CLASSES, p["q_lo"], p["q_hi"])) + "\n"]
    for c, s in res["conf_sensitivity"].items():
        md += [f"\n## conf {c}\n", fmt_table(s["K"], s["q"], s["n_gt"])]
    if "st_labels" in res:
        s = res["st_labels"]
        md += ["\n## ST labels\n", fmt_table(s["K"], s["q"], s["n_gt"])]
    t = res["by_area_tercile"]
    md += ["\n## By ground-truth box area tercile (report only)\n",
           f"cuts (px^2): {t['cuts_px2'][0]:.0f}, {t['cuts_px2'][1]:.0f}\n"]
    for k in ("tercile_1", "tercile_2", "tercile_3"):
        md.append(f"- {k}: diag " + ", ".join(f"{x:.3f}" for x in t[k]["K_diag"])
                  + "; q " + ", ".join(f"{x:.3f}" for x in t[k]["q"]) + "\n")
    (args.out / "kernel.md").write_text("".join(md), encoding="utf-8")
    print("".join(md))


if __name__ == "__main__":
    main()
