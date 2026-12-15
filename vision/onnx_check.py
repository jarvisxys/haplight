"""E10: export the HAPLight actor to ONNX and time it with ONNX Runtime on CPU (one thread).

Reads the observations, phase memberships, CAS masks and torch logits recorded in situ by
scripts/deployability.py, exports one ONNX graph per (movements, phases) shape, and checks
that ONNX Runtime reproduces the recorded logits (max abs difference on unmasked phases, and
the argmax). Runs in the vision environment (onnx, onnxruntime), so the simulation lock file
does not change:

    UV_PROJECT_ENVIRONMENT=D:/haplight-data/vision/.venv uv run --project vision python \
        vision/onnx_check.py --run D:/haplight-data/runs/E10 [--checkpoint <ckpt.pt>]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.policy import HAPLightPolicy  # noqa: E402  (imports only torch and numpy)


class DeployActor(nn.Module):
    """The actor path of HAPLightPolicy.forward with fixed shapes and no Python loops."""

    def __init__(self, p: HAPLightPolicy):
        super().__init__()
        self.p = p

    def forward(self, movement_feats, neighbour_feats, membership, mask):
        p = self.p
        m_emb = p.movement_encoder(movement_feats)                      # (M, mh)
        ctx = p.neighbour_encoder(neighbour_feats)                      # (nh,)
        phase_reps = p.phase_mlp(membership @ m_emb)                    # (P, ph)
        n = phase_reps.shape[0]
        pc = p.phase_context(torch.cat([phase_reps, ctx.unsqueeze(0).expand(n, -1)], -1))
        a = pc.unsqueeze(1).expand(n, n, -1)
        b = pc.unsqueeze(0).expand(n, n, -1)
        pair = p.competition_head(torch.cat([a, b], -1)).squeeze(-1)    # (P, P)
        pair = pair * (1.0 - torch.eye(n, dtype=pair.dtype))
        logits = pair.sum(1)
        return torch.where(mask, logits, torch.full_like(logits, -1e9))


def split(obs, phases, n_nb, in_dim):
    obs = np.asarray(obs, np.float32)
    n_mov = (len(obs) - n_nb) // in_dim
    mf = obs[: n_mov * in_dim].reshape(n_mov, in_dim)
    nb = obs[n_mov * in_dim:]
    mem = np.zeros((len(phases), n_mov), np.float32)
    for k, movs in enumerate(phases):
        mem[k, movs] = 1.0
    return mf, nb, mem


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="output dir of scripts/deployability.py")
    ap.add_argument("--checkpoint", type=Path, help="the same checkpoint the run used")
    ap.add_argument("--config", type=Path, default=ROOT / "configs/default.yaml")
    ap.add_argument("--repeats", type=int, default=2000)
    args = ap.parse_args()

    import onnxruntime as ort

    summary = json.loads((args.run / "latency.json").read_text(encoding="utf-8"))
    if (args.checkpoint is None) != bool(summary["random_init"]):
        raise SystemExit("pass --checkpoint exactly when the run used one")
    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    torch.manual_seed(0)  # same initialisation as deployability.py --random-init
    policy = HAPLightPolicy(cfg)
    if args.checkpoint:
        policy.load_state_dict(torch.load(args.checkpoint, map_location="cpu", weights_only=False)["policy"])
    policy.eval()
    actor = DeployActor(policy).eval()
    n_nb = int(cfg["rl"]["obs"]["n_neighbours"])
    in_dim = int(cfg["rl"]["net"]["movement_in_dim"])

    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    out = {"onnxruntime": ort.__version__, "torch": torch.__version__, "threads": 1, "scenarios": {}}
    for scn in summary["scenarios"]:
        samples = json.loads((args.run / f"samples_{scn}.json").read_text(encoding="utf-8"))
        sessions, max_diff, agree, n = {}, 0.0, 0, 0
        times = {}
        for s in samples:
            mf, nb, mem = split(s["obs"], s["phases"], n_nb, in_dim)
            mask = np.asarray(s["mask"], bool)
            key = (mf.shape[0], mem.shape[0])
            if key not in sessions:
                path = args.run / f"actor_{scn}_{key[0]}m_{key[1]}p.onnx"
                with torch.no_grad():
                    torch.onnx.export(actor, (torch.from_numpy(mf), torch.from_numpy(nb),
                                              torch.from_numpy(mem), torch.from_numpy(mask)),
                                      str(path), input_names=["movement_feats", "neighbour_feats",
                                                              "membership", "mask"],
                                      output_names=["logits"], opset_version=17, dynamo=False)
                sessions[key] = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
            feeds = {"movement_feats": mf, "neighbour_feats": nb, "membership": mem, "mask": mask}
            got = sessions[key].run(None, feeds)[0]
            ref = np.asarray(s["logits"], np.float32)
            if mask.any():
                max_diff = max(max_diff, float(np.abs(got[mask] - ref[mask]).max()))
            agree += int(np.argmax(got) == np.argmax(ref))
            n += 1
            if key not in times:  # time each shape once, on a recorded input
                sess = sessions[key]
                for _ in range(100):
                    sess.run(None, feeds)
                t = []
                for _ in range(args.repeats):
                    t0 = time.perf_counter()
                    sess.run(None, feeds)
                    t.append(time.perf_counter() - t0)
                t = np.asarray(t) * 1e3
                times[key] = {"median_ms": float(np.median(t)), "p99_ms": float(np.percentile(t, 99)),
                              "onnx_bytes": (args.run / f"actor_{scn}_{key[0]}m_{key[1]}p.onnx").stat().st_size}
        out["scenarios"][scn] = {"n_checked": n, "max_abs_logit_diff": max_diff,
                                 "argmax_agreement": agree / max(n, 1),
                                 "latency_by_shape": {f"{k[0]}m_{k[1]}p": v for k, v in times.items()}}
    (args.run / "onnx_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
