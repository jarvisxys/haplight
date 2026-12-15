"""Copy the measured UVH-26 kernel (vision/uvh26_kernel.py's kernel.json, primary detector)
into configs/default.yaml as sensing.kernel / sensing.empirical, so no value is hand-typed
(experiments/E03_robustness/uvh26_kernel.md, step 9). The default stays synthetic.

Rows with fewer than `--min-matched` matched boxes are replaced by the synthetic kernel's
row and reported (method note). Also prints the synthetic eta each row corresponds to:
misclassification 1 - K_cc = theta_max * eta, dropout q_c = q_max * eta.

  uv run python scripts/apply_uvh26_kernel.py --kernel <run>/kernel/kernel.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.sensing import build_confusion_kernel  # noqa: E402

ANCHOR = "  eval_eta_grid:"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kernel", type=Path, required=True)
    ap.add_argument("--config", type=Path, default=ROOT / "configs" / "default.yaml")
    ap.add_argument("--min-matched", type=int, default=100)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    kj = json.loads(args.kernel.read_text(encoding="utf-8"))
    text = args.config.read_text(encoding="utf-8")
    cfg = yaml.safe_load(text)
    s = cfg["sensing"]
    if "kernel" in s or "empirical" in s:
        raise SystemExit("sensing.kernel/empirical already present; refusing to overwrite")
    if kj["classes"] != s["size_order"]:
        raise SystemExit(f"class order {kj['classes']} != sensing.size_order {s['size_order']}")

    K = np.array(kj["primary"]["K"], dtype=float)
    q = np.array(kj["primary"]["q"], dtype=float)
    U = build_confusion_kernel(s["size_order"])
    fallback = []
    for c, n in enumerate(kj["primary"]["n_matched"]):
        if n < args.min_matched or not np.isfinite(K[c]).all():
            K[c] = U[c]
            fallback.append(s["size_order"][c])
    if not np.allclose(K.sum(1), 1.0, atol=1e-9):
        raise SystemExit("K rows do not sum to 1")

    for c, name in enumerate(s["size_order"]):
        print(f"{name:10s} misclass {1 - K[c, c]:.4f} (synthetic eta {(1 - K[c, c]) / s['theta_max']:.3f})  "
              f"dropout {q[c]:.4f} (synthetic eta {q[c] / s['q_max']:.3f})")
    print("fallback rows:", fallback or "none")

    sha = hashlib.sha256(args.kernel.read_bytes()).hexdigest()
    rows = "\n".join(f"      - [{', '.join(repr(float(x)) for x in r)}]" for r in K)
    block = (
        "  # Decision 0017: measured confusion kernel and per-class miss rate of RT-DETRv2-X\n"
        "  # (UVH-26 MV weights) on the UVH-26 validation split; copied by\n"
        "  # scripts/apply_uvh26_kernel.py, never hand-typed. Opt-in: kernel: empirical gives\n"
        "  # C = (1 - eta) I + eta K, dropout eta q_c (src/sensing.py).\n"
        "  kernel: synthetic\n"
        "  empirical:\n"
        f"    source: {json.dumps(str(args.kernel))}\n"
        f"    source_sha256: {sha}\n"
        f"    fallback_rows: {json.dumps(fallback)}\n"
        "    K:\n" + rows + "\n"
        f"    q: [{', '.join(repr(float(x)) for x in q)}]\n"
    )
    if text.count(ANCHOR) != 1:
        raise SystemExit("anchor line not found exactly once")
    i = text.index(ANCHOR)
    j = text.index("\n", i) + 1
    new = text[:j] + block + text[j:]
    check = yaml.safe_load(new)["sensing"]
    assert np.allclose(np.array(check["empirical"]["K"]), K) and np.allclose(check["empirical"]["q"], q)
    if args.dry_run:
        print(block)
        return 0
    args.config.write_text(new, encoding="utf-8", newline="\n")
    print(f"written to {args.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
