"""
Certified Action Set (v3 plan, contribution C3).

For slack parameters gamma in [0, 1) and C >= 0, the certified action set at
intersection i is

    A_i(t) = { phi in M_i(t) : P_i(phi) >= P*_i - gamma * [P*_i]^+ - C },
    P*_i   = max_{phi in M_i(t)} P_i(phi),

where P_i(phi) is the (optionally storage-aware) HAP pressure computed from
SENSED queues (x_hat, never true_queues; changelog P1-1) and M_i(t) is the
environment's g_min mask (info["action_masks"]). The RL policy's logits are
masked to A_i(t), so every executed action is the policy's own and lies within
a bounded multiplicative/additive gap of the max-weight action.

P* is taken over M_i rather than over all phases. That keeps the set
non-empty (the greedy action over M_i is always in it) and is exactly what
GreedyHAP maximises over. The g_min hold's effect on the stability bound is
proof obligation P3 of the plan.

With gamma = C = 0 the set is the set of argmax phases (ties included), so a
CAS-constrained policy is greedy HAP up to tie-breaking.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from src.controllers import hap_pressure_inputs
from src.hap import phase_pressure

# Absolute floor of the comparison tolerance. greedy_phase accepts values
# within 1e-12 of the running best (twice, through the tie-to-current rule),
# so the greedy action can sit up to ~2e-12 below the true maximum; the
# tolerance must exceed that. It is scaled with |P*| for large pressures.
_TOL = 1e-9


def certified_mask(
    pressures: Sequence[float],
    allowed: Sequence[bool],
    gamma: float,
    C: float,
) -> np.ndarray:
    """Boolean mask of A^{gamma,C} intersected with `allowed`.

    `pressures[k]` is phase k's pressure; `allowed[k]` is the environment
    mask M_i. Raises if gamma is outside [0, 1), C < 0, the shapes differ, or
    no phase is allowed (the environment always allows the current phase, so
    an empty M_i is a bug upstream)."""
    if not 0.0 <= gamma < 1.0:
        raise ValueError(f"gamma must be in [0, 1), got {gamma}")
    if C < 0.0:
        raise ValueError(f"C must be >= 0, got {C}")
    p = np.asarray(pressures, dtype=float)
    m = np.asarray(allowed, dtype=bool)
    if p.shape != m.shape or p.ndim != 1:
        raise ValueError(f"pressures {p.shape} and allowed {m.shape} must be equal 1-D shapes")
    if not m.any():
        raise ValueError("no allowed phase: M_i is empty")
    if not np.all(np.isfinite(p[m])):
        raise ValueError("non-finite pressure on an allowed phase")
    p_star = float(p[m].max())
    threshold = p_star - gamma * max(p_star, 0.0) - C
    tol = _TOL * max(1.0, abs(p_star))
    return m & (p >= threshold - tol)


def certified_set_size(pressures_desc: Sequence[float], gamma: float, C: float) -> int:
    """|A^{gamma,C}| from the allowed phases' pressures sorted in descending
    order; same rule and tolerance as `certified_mask` (used by the
    scripts/cas_set_size.py diagnostic, which stores sorted pressures)."""
    p = np.asarray(pressures_desc, dtype=float)
    p_star = float(p[0])
    threshold = p_star - gamma * max(p_star, 0.0) - C
    tol = _TOL * max(1.0, abs(p_star))
    return int(np.sum(p >= threshold - tol))


class CertifiedActionSet:
    """Computes A_i^{gamma,C}(t) for every intersection of an env from the
    same sensed pressures GreedyHAP uses (src.controllers.hap_pressure_inputs).

    Stateless: the set depends only on the current `info`, so one instance can
    serve a whole episode, and there is no hysteresis or dwell to chatter."""

    def __init__(
        self, env, gamma: float, C: float,
        storage_aware: bool = False, theta: float | None = None,
    ):
        certified_mask([0.0], [True], gamma, C)  # validate gamma and C once, early
        self.env = env
        self.gamma = float(gamma)
        self.C = float(C)
        self.storage_aware = storage_aware
        self.theta = theta if theta is not None else env.cfg["hap"].get("storage_aware_theta", 0.15)

    @classmethod
    def from_config(cls, env, cfg: Mapping) -> CertifiedActionSet:
        c = cfg["rl"]["cas"]
        return cls(env, gamma=c["gamma"], C=c["C"], storage_aware=c["storage_aware"])

    def pressures(self, info: dict) -> dict[str, np.ndarray]:
        """Pressure of every phase (allowed or not), indexed like env.phases[i]."""
        out = {}
        for i in self.env.intersections:
            w, mu_i = hap_pressure_inputs(self.env, info, i, self.storage_aware, self.theta)
            out[i] = np.array([phase_pressure(movs, mu_i, w) for movs in self.env.phases[i]])
        return out

    def masks(self, info: dict) -> dict[str, np.ndarray]:
        """A_i^{gamma,C}(t) intersected with info["action_masks"][i], per intersection."""
        p = self.pressures(info)
        return {
            i: certified_mask(p[i], info["action_masks"][i], self.gamma, self.C)
            for i in self.env.intersections
        }
