"""
Sample size for E4 (prereg_DRAFT.md): power of the exact McNemar test on paired
deadlock events, rate p1 (comparator) vs p2 (storage-aware), with within-pair
correlation phi (phi coefficient of the two binary outcomes on the same seed).

  uv run python experiments/E04_deadlock_power/power.py --pilot <D05 episodes.csv>

With --pilot, phi is estimated for each comparator against GreedyHAP-SA from
the pilot episodes pooled over (scenario, condition) cells where either method
deadlocked at least once (cells with no events carry no information on phi),
and n for power 0.8 is reported at the plan's 5 % vs 1 % for phi in
{0, the pilot estimate}. Without --pilot, phi = 0 only.
"""
from __future__ import annotations

import argparse

import numpy as np
from scipy.stats import binomtest


def joint_probs(p1: float, p2: float, phi: float) -> tuple[float, float, float, float]:
    """(p11, p10, p01, p00) of two Bernoulli outcomes with marginals p1, p2 and phi
    correlation; phi is clipped to the feasible range."""
    s = np.sqrt(p1 * (1 - p1) * p2 * (1 - p2))
    p11 = p1 * p2 + phi * s
    p11 = min(max(p11, max(0.0, p1 + p2 - 1)), min(p1, p2))
    return p11, p1 - p11, p2 - p11, 1 - p1 - p2 + p11


def mcnemar_power(p1: float, p2: float, phi: float, n: int, alpha: float = 0.05, reps: int = 4000,
                  seed: int = 0) -> float:
    """Exact two-sided McNemar (binomial on discordant pairs), by simulation."""
    probs = joint_probs(p1, p2, phi)
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(n, probs, size=reps)
    hit = 0
    for _, n10, n01, _ in draws:
        if n10 + n01 and binomtest(int(n10), int(n10 + n01), 0.5).pvalue < alpha:
            hit += 1
    return hit / reps


def n_for_power(p1: float, p2: float, phi: float, target: float = 0.8, lo: int = 50, hi: int = 2000,
                step: int = 25) -> int:
    for n in range(lo, hi + 1, step):
        if mcnemar_power(p1, p2, phi, n) >= target:
            return n
    return -1


def phi_from_pilot(df, a: str, b: str = "GreedyHAP-SA") -> tuple[float, int]:
    """phi of deadlock(a) and deadlock(b) paired on (scenario, condition, seed), over cells where
    either deadlocked at least once; returns (phi, number of pairs used)."""
    key = ["scenario", "condition", "seed"]
    x = df[df.driver == a].set_index(key)["deadlock"]
    y = df[df.driver == b].set_index(key)["deadlock"]
    pairs = x.to_frame("a").join(y.to_frame("b"), how="inner")
    cells = pairs.groupby(level=[0, 1]).filter(lambda g: (g.a.sum() + g.b.sum()) > 0)
    if len(cells) < 2 or cells.a.std() == 0 or cells.b.std() == 0:
        return float("nan"), len(cells)
    return float(np.corrcoef(cells.a, cells.b)[0, 1]), len(cells)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pilot", default=None)
    ap.add_argument("--p1", type=float, default=0.05)
    ap.add_argument("--p2", type=float, default=0.01)
    args = ap.parse_args()
    phis = {"independent": 0.0}
    if args.pilot:
        import pandas as pd

        df = pd.read_csv(args.pilot)
        for comp in ("MaxPressure", "GreedyHAP", "FixedTime", "CABP"):
            phi, n = phi_from_pilot(df, comp)
            print(f"pilot phi({comp}, GreedyHAP-SA) = {phi:.3f} over {n} pairs")
            if np.isfinite(phi):
                phis[f"pilot vs {comp}"] = phi
    for label, phi in phis.items():
        n = n_for_power(args.p1, args.p2, phi)
        print(f"{label:<28} phi={phi:+.3f}  n for power 0.8 at {args.p1:.0%} vs {args.p2:.0%}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
