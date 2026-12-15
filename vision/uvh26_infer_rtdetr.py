"""Run the released UVH-26 RT-DETRv2-X weights on the UVH-26 validation split.

Stores, per image, the raw per-query class scores (sigmoid, 300 x num_classes, float16) and boxes
(300 x 4, normalised cxcywh), so every later choice (one class per query for the sensing
kernel, the standard top-k post-processing for a COCO mAP check) is made offline from the
same forward passes. Nothing here is tuned: preprocessing is the released usage script's
(resize to 640 x 640, to-tensor, no normalisation).

Runs in the separate vision environment (vision/pyproject.toml), e.g.

    UV_PROJECT_ENVIRONMENT=D:/haplight-data/vision/.venv uv run --project vision python -I \
        vision/uvh26_infer_rtdetr.py --rtdetr-root D:/haplight-data/vision/RT-DETR/rtdetrv2_pytorch \
        --weights D:/.../UVH-26-MV-RT-DETRv2-X.pth --ann D:/.../UVH-26-MV-Val.json \
        --images D:/.../UVH-26-Val/data --out D:/haplight-data/runs/E03_uvh26/rtdetrv2_x
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np


def sha256(path: Path, chunk: int = 1 << 24) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def find_images(images_root: Path, names: list[str]) -> dict[str, Path]:
    """Map each annotated file name to its path (the split is sharded into sub-folders)."""
    index = {p.name: p for p in images_root.rglob("*.png")}
    missing = [n for n in names if n not in index]
    if missing:
        raise SystemExit(f"{len(missing)} annotated images not found, e.g. {missing[:3]}")
    return {n: index[n] for n in names}


def build_model(rtdetr_root: Path, weights: Path, max_category_id: int):
    """Class count is read from the checkpoint's score head (the released config's 16
    does not match the released weights, which have 15). With remap_mscoco_category
    false, label = category_id needs at least max_category_id + 1 outputs."""
    import torch

    sys.path.insert(0, str(rtdetr_root))
    from src.core import YAMLConfig  # RT-DETR (Apache-2.0), cloned outside this repository

    ckpt = torch.load(weights, map_location="cpu", weights_only=True)
    state = ckpt["ema"]["module"] if "ema" in ckpt else ckpt["model"]
    num_classes = int(state["decoder.enc_score_head.bias"].shape[0])
    if num_classes < max_category_id + 1:
        raise SystemExit(f"checkpoint has {num_classes} classes; label = category_id needs "
                         f">= {max_category_id + 1}")
    cfg = YAMLConfig(
        str(rtdetr_root / "configs/rtdetrv2/rtdetrv2_r101vd_6x_coco.yml"),
        num_classes=num_classes,
        remap_mscoco_category=False,
        PResNet={"pretrained": False},
    )
    cfg.model.load_state_dict(state, strict=True)  # fails loudly on any architecture mismatch
    return cfg.model.deploy(), num_classes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rtdetr-root", type=Path, required=True)
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--ann", type=Path, required=True, help="UVH-26-MV-Val.json")
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit", type=int, default=0, help="first N images only (smoke test)")
    args = ap.parse_args()

    import torch
    import torchvision.transforms as T
    from PIL import Image

    ann = json.loads(args.ann.read_text(encoding="utf-8"))
    names = sorted(im["file_name"] for im in ann["images"])
    if args.limit:
        names = names[: args.limit]
    paths = find_images(args.images, names)

    args.out.mkdir(parents=True, exist_ok=False)  # never overwrite a run
    max_cat = max(c["id"] for c in ann["categories"])
    model, num_classes = build_model(args.rtdetr_root, args.weights, max_cat)
    model = model.to(args.device).eval()
    tf = T.Compose([T.Resize((640, 640)), T.ToTensor()])

    scores_all = np.zeros((len(names), 300, num_classes), dtype=np.float16)
    boxes_all = np.zeros((len(names), 300, 4), dtype=np.float32)
    sizes = np.zeros((len(names), 2), dtype=np.int32)
    t0 = time.time()
    with torch.no_grad():
        for i, n in enumerate(names):
            im = Image.open(paths[n]).convert("RGB")
            sizes[i] = im.size  # (w, h)
            out = model(tf(im)[None].to(args.device))
            scores_all[i] = torch.sigmoid(out["pred_logits"][0]).cpu().numpy().astype(np.float16)
            boxes_all[i] = out["pred_boxes"][0].cpu().numpy()
            if (i + 1) % 250 == 0:
                print(f"{i + 1}/{len(names)}  {(time.time() - t0) / (i + 1):.3f} s/img", flush=True)

    np.savez_compressed(args.out / "raw.npz", names=np.array(names), scores=scores_all,
                        boxes_cxcywh=boxes_all, sizes_wh=sizes)
    commit = subprocess.run(["git", "-C", str(args.rtdetr_root), "rev-parse", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    manifest = {
        "detector": "RT-DETRv2-X (PResNet-101vd), UVH-26 MV weights v1.0",
        "weights": str(args.weights), "weights_sha256": sha256(args.weights),
        "rtdetr_commit": commit, "ann": str(args.ann), "n_images": len(names),
        "num_classes": num_classes, "label_is_category_id": True,
        "preprocess": "Resize(640,640) + ToTensor, as the released usage script",
        "torch": torch.__version__, "device": args.device,
        "gpu": torch.cuda.get_device_name(0) if args.device.startswith("cuda") else None,
        "seconds": round(time.time() - t0, 1),
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("done", manifest["seconds"], "s")


if __name__ == "__main__":
    main()
