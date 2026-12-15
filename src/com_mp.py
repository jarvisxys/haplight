"""
Com-MP baseline, adapted (decision 0011).

Source: Zhu and Tan, "Stability-preserving reinforcement learning for
heterogeneity-aware composite max-pressure traffic signal control",
arXiv:2610.31037 (2026). The authors' repository has no licence, so nothing
here is copied from it; it was read only to confirm details of the method.

The method, as published:
  - Two constituent max-pressure controllers each score every phase.
  - A shared actor picks a mixing weight alpha from a fixed set of bins for
    each intersection; the executed phase is
        argmax_p (1 - alpha) * minmax(P_1)(p) + alpha * minmax(P_2)(p)
    with ties to the current phase, then the lowest index. If the raw mix
    (1 - alpha) P_1 + alpha P_2 has no positive entry, the next phase in
    round-robin order is taken.
  - MAPPO: the critic sees the agent's observation plus the mean and the max
    of all agents' observations. Returns are normalised by a running
    statistic, the value loss is smooth-L1, and PPO stops an epoch early
    once the approximate KL passes target_kl.
  - The policy's probability of an outcome is the summed probability of
    every alpha that leads to the same phase (grouped log-probability), and
    decisions where every alpha leads to the same phase carry no actor
    gradient (they still train the critic).
  - Reward: queue reduction over the interval minus 0.1 x the queue level,
    in halting vehicles on the intersection's incoming links.

Adaptation in this study (plan Sec. "Baselines"):
  - P_1 is count max-pressure (MaxPressure's channel), P_2 is HAP
    (GreedyHAP's channel). The original pairs detector-queue MP with
    connected-vehicle travel-time MP.
  - Decisions are made on this study's decision interval under its g_min
    mask, like every other controller.
  - Movement pressure is mu * max(w, 0), as in the published constituents, so
    alpha = 0 / 1 equals count-MP / HAP with clamped weights (not exactly the
    unclamped MaxPressure / GreedyHAP controllers). The constituents' switch
    service factor (lost time) is not carried over.
  - The queue in the reward is `true_queue_total_veh` (unique incoming lanes,
    within the catchment); the observation reads only sensed channels.
  - The observation drops the connected-vehicle penetration ratio, which has
    no counterpart here.
  - Shared PPO settings (learning rate, clip, epochs, minibatch, gamma,
    lambda, entropy, gradient clip) come from cfg["rl"]["ppo"], the same as
    every other learned baseline (equal tuning). Settings specific to the
    method come from cfg["rl_baselines"]["com_mp"].
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical

from src.controllers import Controller, _rho1, hap_pressure_inputs
from src.hap import movement_weight

# Movement slots: approach direction x {left, straight-or-right}. Right turns
# share the straight slot, as in the published observation.
DIRECTIONS = ("N", "E", "S", "W")
SLOTS: tuple[tuple[str, str], ...] = tuple((d, t) for d in DIRECTIONS for t in ("l", "s"))


def com_mp_cfg(cfg: dict) -> dict:
    return cfg["rl_baselines"]["com_mp"]


def obs_size(cfg: dict) -> int:
    k = int(com_mp_cfg(cfg)["phase_slots"])
    n = len(SLOTS)
    return 4 * n + 1 + k * n + k


# -- geometry -----------------------------------------------------------------

def approach_direction(shape: Sequence[tuple[float, float]]) -> str | None:
    """Side of the junction a lane arrives from, from its shape (first to last
    point). A lane heading west arrives from the east."""
    if len(shape) < 2:
        return None
    dx = shape[0][0] - shape[-1][0]
    dy = shape[0][1] - shape[-1][1]
    if abs(dx) >= abs(dy):
        return "E" if dx > 0 else "W"
    return "N" if dy > 0 else "S"


@dataclass
class Geometry:
    """Static per-intersection layout used by the observation."""
    slot_movements: dict[str, dict[tuple[str, str], list[str]]] = field(default_factory=dict)
    lane_share: dict[str, dict[str, float]] = field(default_factory=dict)
    phase_rows: dict[str, np.ndarray] = field(default_factory=dict)
    phase_valid: dict[str, np.ndarray] = field(default_factory=dict)
    needs_mask: dict[str, bool] = field(default_factory=dict)


def build_geometry(env, phase_slots: int) -> Geometry:
    """Needs a running simulation (env.reset() done)."""
    traci = env._traci
    g = Geometry()
    for i in env.intersections:
        slots = {s: [] for s in SLOTS}
        users: dict[str, int] = {}
        for lanes in env._lane_sets[i].values():
            for ln in lanes:
                users[ln] = users.get(ln, 0) + 1
        share = {}
        for mv in env.movements[i]:
            lanes = env._lane_sets[i][mv]
            out_edge = mv.split("->")[1]
            d = approach_direction(traci.lane.getShape(lanes[0]))
            turn = "s"
            for ln in lanes:
                for link in traci.lane.getLinks(ln):
                    if traci.lane.getEdgeID(link[0]) == out_edge and link[6] in ("l", "L"):
                        turn = "l"
            if d is not None:
                slots[(d, turn)].append(mv)
            # a vehicle on a lane used by k movements counts 1/k towards each
            share[mv] = float(np.mean([1.0 / users[ln] for ln in lanes]))
        g.slot_movements[i] = slots
        g.lane_share[i] = share

        n_ph = len(env.phases[i])
        if not 0 < n_ph <= phase_slots:
            raise ValueError(f"{i} has {n_ph} phases; com_mp.phase_slots is {phase_slots}")
        rows = [
            tuple(int(any(mv in env.phases[i][p] for mv in slots[s])) for s in SLOTS)
            for p in range(n_ph)
        ]
        order = sorted(range(n_ph), key=lambda p: rows[p], reverse=True)
        mat = np.zeros((phase_slots, len(SLOTS)), dtype=np.float32)
        mat[:n_ph] = np.asarray([rows[p] for p in order], dtype=np.float32)
        valid = np.zeros(phase_slots, dtype=np.float32)
        valid[:n_ph] = 1.0
        g.phase_rows[i] = mat
        g.phase_valid[i] = valid
        g.needs_mask[i] = n_ph != 4 or any(not slots[s] for s in SLOTS)
    return g


# -- pressures and phase choice ----------------------------------------------

def minmax(values: np.ndarray) -> np.ndarray:
    a = np.asarray(values, dtype=np.float64)
    spread = float(a.max() - a.min()) if a.size else 0.0
    if spread <= 0.0:
        return np.zeros_like(a)
    return (a - a.min()) / spread


def movement_pressures(env, info, i: str) -> tuple[dict[str, float], dict[str, float]]:
    """mu_m * max(w_m, 0) per movement for (count MP, HAP). Clamped at zero as
    in Com-MP's constituent controllers, so a phase's score is >= 0 and the
    round-robin fallback fires only when no movement has positive pressure."""
    mu = env.mu[i]
    mp = {}
    for mv in env.movements[i]:
        w = movement_weight(_rho1(info["counts_hat"][i][mv]),
                            {"agg": _rho1(info["counts_hat_downstream"][i][mv])}, {"agg": 1.0})
        mp[mv] = mu[mv] * max(w, 0.0)
    w_hap, mu_hap = hap_pressure_inputs(env, info, i, storage_aware=False, theta=0.0)
    hap = {mv: mu_hap[mv] * max(w_hap[mv], 0.0) for mv in env.movements[i]}
    return mp, hap


def phase_pressures(env, mp: dict[str, float], hap: dict[str, float], i: str) -> tuple[np.ndarray, np.ndarray]:
    p1 = np.asarray([sum(mp[mv] for mv in movs) for movs in env.phases[i]], dtype=np.float64)
    p2 = np.asarray([sum(hap[mv] for mv in movs) for movs in env.phases[i]], dtype=np.float64)
    return p1, p2


def phase_for_alpha(alpha: float, p1: np.ndarray, p2: np.ndarray,
                    allowed: Sequence[int], current: int) -> int:
    allowed = list(allowed)
    if len(allowed) == 1:
        return allowed[0]
    a1, a2 = p1[allowed], p2[allowed]
    raw = (1.0 - alpha) * a1 + alpha * a2
    if float(np.max(raw)) <= 0.0:
        n = len(p1)
        for k in range(1, n + 1):  # round robin: next allowed phase after current
            q = (current + k) % n
            if q in allowed:
                return q
    comb = (1.0 - alpha) * minmax(a1) + alpha * minmax(a2)
    best = max(range(len(allowed)), key=lambda k: (comb[k], allowed[k] == current, -allowed[k]))
    return allowed[best]


def decide(env, info, i: str, alpha_bins: Sequence[float]) -> tuple[list[int], dict[str, float], dict[str, float]]:
    """Phase each alpha bin would execute at i, plus the movement pressures."""
    mp, hap = movement_pressures(env, info, i)
    p1, p2 = phase_pressures(env, mp, hap, i)
    mask = info["action_masks"][i]
    allowed = [p for p in range(len(mask)) if mask[p]]
    cur = info["current_phase"][i]
    return [phase_for_alpha(float(a), p1, p2, allowed, cur) for a in alpha_bins], mp, hap


# -- observation --------------------------------------------------------------

def observation(env, info, i: str, geo: Geometry, mp: dict[str, float],
                hap: dict[str, float]) -> np.ndarray:
    slots = geo.slot_movements[i]
    avail = np.asarray([bool(slots[s]) for s in SLOTS])

    def slot_norm(per_mv: dict[str, float]) -> np.ndarray:
        raw = np.asarray([sum(per_mv[mv] for mv in slots[s]) for s in SLOTS], dtype=np.float64)
        out = np.zeros(len(SLOTS))
        if avail.any():
            out[avail] = minmax(raw[avail])
        return out

    queue = np.asarray([
        sum(_rho1(info["counts_hat"][i][mv]) * geo.lane_share[i][mv] for mv in slots[s])
        for s in SLOTS
    ])
    served = env.phases[i][info["current_phase"][i]]
    active = np.asarray([float(any(mv in served for mv in slots[s])) for s in SLOTS])
    elapsed = np.asarray([float(info["green_elapsed"][i])])
    obs = np.concatenate((
        slot_norm(mp), slot_norm(hap), queue, active, elapsed,
        geo.phase_rows[i].ravel(), geo.phase_valid[i],
    )).astype(np.float32)
    if geo.needs_mask[i]:
        m = avail.astype(np.float32)
        mask = np.concatenate((m, m, m, m, np.ones(1, dtype=np.float32),
                               np.repeat(geo.phase_valid[i], len(SLOTS)), geo.phase_valid[i]))
        obs = obs * mask
    return obs


def global_context(observations: Sequence[np.ndarray]) -> np.ndarray:
    m = np.asarray(observations, dtype=np.float32)
    return np.concatenate((m.mean(axis=0), m.max(axis=0)))


def interval_reward(q_prev: float, q_now: float, cfg: dict) -> float:
    c = com_mp_cfg(cfg)
    return float(c["queue_reduction_weight"]) * (q_prev - q_now) - float(c["queue_level_weight"]) * q_now


# -- network ------------------------------------------------------------------

def _orthogonal_init(layer, gain=math.sqrt(2.0)):
    if isinstance(layer, nn.Linear):
        nn.init.orthogonal_(layer.weight, gain)
        nn.init.constant_(layer.bias, 0.0)


class ComMPActorCritic(nn.Module):
    def __init__(self, cfg: dict):
        super().__init__()
        c = com_mp_cfg(cfg)
        n_obs, h, n_act = obs_size(cfg), int(c["hidden"]), len(c["alpha_bins"])
        self.actor = nn.Sequential(nn.Linear(n_obs, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(),
                                   nn.Linear(h, n_act))
        self.critic = nn.Sequential(nn.Linear(3 * n_obs, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(),
                                    nn.Linear(h, 1))
        self.apply(_orthogonal_init)
        _orthogonal_init(self.actor[-1], gain=0.01)
        _orthogonal_init(self.critic[-1], gain=1.0)

    def probs(self, obs: torch.Tensor) -> torch.Tensor:
        return Categorical(logits=self.actor(obs)).probs

    def value(self, obs: torch.Tensor, context: torch.Tensor) -> torch.Tensor:
        return self.critic(torch.cat((obs, context), dim=-1)).squeeze(-1)


def group_probs(alpha_probs: torch.Tensor, phase_maps: torch.Tensor) -> torch.Tensor:
    """P(phase) = sum of the probabilities of every alpha that executes it.
    phase_maps[b, k] = phase executed by alpha bin k (< n_bins required)."""
    out = torch.zeros_like(alpha_probs)
    out.scatter_add_(1, phase_maps, alpha_probs)
    return out


def group_log_prob(alpha_probs, phase_maps, actions):
    g = group_probs(alpha_probs, phase_maps)
    chosen = phase_maps.gather(1, actions.unsqueeze(-1)).squeeze(-1)
    return torch.log(g.gather(1, chosen.unsqueeze(-1)).squeeze(-1).clamp_min(1e-8))


def group_entropy(alpha_probs, phase_maps):
    g = group_probs(alpha_probs, phase_maps)
    return -(g * torch.log(g.clamp_min(1e-8))).sum(dim=-1)


def phase_map(phases_by_alpha: Sequence[int]) -> np.ndarray:
    """Relabel executed phases to 0..k-1 by first appearance, so the map
    indexes the alpha axis (phase ids can exceed the number of bins)."""
    label: dict[int, int] = {}
    return np.asarray([label.setdefault(p, len(label)) for p in phases_by_alpha], dtype=np.int64)


class ValueNormalizer:
    """Running mean/variance of returns (MAPPO value normalisation)."""

    def __init__(self, epsilon: float = 1e-4):
        self.mean, self.var, self.count = 0.0, 1.0, float(epsilon)

    def update(self, values) -> None:
        v = np.asarray(values, dtype=np.float64)
        if v.size == 0:
            return
        bm, bv, bc = float(v.mean()), float(v.var()), v.size
        delta, total = bm - self.mean, self.count + bc
        self.mean += delta * bc / total
        self.var = (self.var * self.count + bv * bc + delta**2 * self.count * bc / total) / total
        self.count = total

    def normalize(self, x):
        return (x - self.mean) / math.sqrt(self.var + 1e-8)

    def denormalize(self, x):
        return x * math.sqrt(self.var + 1e-8) + self.mean

    def state_dict(self) -> dict:
        return {"mean": self.mean, "var": self.var, "count": self.count}

    def load_state_dict(self, s: dict) -> None:
        self.mean, self.var, self.count = float(s["mean"]), float(s["var"]), float(s["count"])


# -- rollout sample and update -------------------------------------------------

@dataclass
class Sample:
    obs: np.ndarray
    context: np.ndarray
    phase_map: np.ndarray
    action: int
    log_prob: float
    value: float          # denormalised critic value at decision time
    reward: float
    actor_valid: bool


def compute_gae(samples: list[Sample], bootstrap: float, gamma: float, lam: float):
    """GAE over one intersection's episode; always bootstraps (episodes end by truncation)."""
    n = len(samples)
    adv = [0.0] * n
    values = [s.value for s in samples] + [bootstrap]
    gae = 0.0
    for t in reversed(range(n)):
        delta = samples[t].reward + gamma * values[t + 1] - values[t]
        gae = delta + gamma * lam * gae
        adv[t] = gae
    return adv, [adv[t] + values[t] for t in range(n)]


class ComMPTrainer:
    def __init__(self, net: ComMPActorCritic, cfg: dict, device: str = "cpu"):
        self.net = net.to(device)
        self.device = device
        p, c = cfg["rl"]["ppo"], com_mp_cfg(cfg)
        self.clip, self.epochs, self.minibatch = float(p["clip"]), int(p["epochs"]), int(p["minibatch"])
        self.gamma, self.lam = float(p["gamma"]), float(p["gae_lambda"])
        self.entropy_coef, self.value_coef = float(p["entropy_coef"]), float(p["value_coef"])
        self.grad_clip, self.base_lr = float(p["grad_clip"]), float(p["lr"])
        self.target_kl = float(c["target_kl"])
        self.normalizer = ValueNormalizer()
        self.opt = torch.optim.Adam(self.net.parameters(), lr=self.base_lr, eps=1e-5)

    def set_lr(self, iteration: int, total: int) -> None:
        frac = max(0.0, 1.0 - iteration / max(1, total))  # same linear decay as every baseline
        for g in self.opt.param_groups:
            g["lr"] = self.base_lr * frac

    def update(self, episodes: list[tuple[list[Sample], float]]) -> dict[str, float]:
        samples, adv, ret = [], [], []
        for traj, boot in episodes:
            a, r = compute_gae(traj, boot, self.gamma, self.lam)
            samples += traj
            adv += a
            ret += r
        n = len(samples)
        if n == 0:
            return {}
        t = lambda x, dt=torch.float32: torch.as_tensor(np.asarray(x), dtype=dt, device=self.device)
        obs = t([s.obs for s in samples])
        ctx = t([s.context for s in samples])
        maps = t([s.phase_map for s in samples], torch.long)
        acts = t([s.action for s in samples], torch.long)
        old_lp = t([s.log_prob for s in samples])
        valid = t([s.actor_valid for s in samples], torch.bool)
        adv_t, ret_t = t(adv), t(ret)
        actor_adv = torch.zeros_like(adv_t)
        if int(valid.sum()) > 1:
            va = adv_t[valid]
            actor_adv[valid] = (va - va.mean()) / (va.std(unbiased=False) + 1e-8)
        self.normalizer.update(ret_t.cpu().numpy())
        ret_n = self.normalizer.normalize(ret_t)

        logs: dict[str, list[float]] = {"policy_loss": [], "value_loss": [], "entropy": [], "approx_kl": []}
        stop = False
        for _ in range(self.epochs):
            perm = torch.randperm(n, device=self.device)
            for start in range(0, n, self.minibatch):
                idx = perm[start:start + self.minibatch]
                probs = self.net.probs(obs[idx])
                new_lp = group_log_prob(probs, maps[idx], acts[idx])
                ratio = torch.exp(new_lp - old_lp[idx])
                v = valid[idx]
                surr = torch.min(ratio * actor_adv[idx],
                                 torch.clamp(ratio, 1 - self.clip, 1 + self.clip) * actor_adv[idx])
                if bool(v.any()):
                    pl = -surr[v].mean()
                    ent = group_entropy(probs, maps[idx])[v].mean()
                    kl = (old_lp[idx][v] - new_lp[v]).mean()
                else:
                    pl = new_lp.sum() * 0.0
                    ent = pl * 0.0
                    kl = pl * 0.0
                vl = nn.functional.smooth_l1_loss(self.net.value(obs[idx], ctx[idx]), ret_n[idx])
                loss = pl + self.value_coef * vl - self.entropy_coef * ent
                self.opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(self.net.parameters(), self.grad_clip)
                self.opt.step()
                for k, x in (("policy_loss", pl), ("value_loss", vl), ("entropy", ent), ("approx_kl", kl)):
                    logs[k].append(float(x.detach()))
                if self.target_kl > 0 and float(kl.detach()) > self.target_kl:
                    stop = True
                    break
            if stop:
                break
        out = {k: float(np.mean(v)) for k, v in logs.items() if v}
        out["samples"] = n
        out["actor_fraction"] = float(valid.float().mean())
        return out


# -- acting -------------------------------------------------------------------

class ComMPAgent:
    """Rollout/evaluation helper: holds the geometry and the network, and
    turns (env, info) into actions plus the training samples' fields."""

    def __init__(self, env, cfg: dict, net: ComMPActorCritic, normalizer: ValueNormalizer | None = None):
        self.env, self.cfg, self.net = env, cfg, net
        c = com_mp_cfg(cfg)
        self.alpha_bins = [float(a) for a in c["alpha_bins"]]
        self.phase_slots = int(c["phase_slots"])
        self.normalizer = normalizer or ValueNormalizer()
        self.geo: Geometry | None = None

    def step_inputs(self, info) -> dict[str, tuple]:
        if self.geo is None:
            self.geo = build_geometry(self.env, self.phase_slots)
        out = {}
        for i in self.env.intersections:
            phases, mp, hap = decide(self.env, info, i, self.alpha_bins)
            out[i] = (observation(self.env, info, i, self.geo, mp, hap), phases)
        return out

    def act(self, info, deterministic: bool = False):
        """Returns (actions, per-intersection (obs, context, map, a, logp, value, valid))."""
        inputs = self.step_inputs(info)
        ids = list(self.env.intersections)
        obs = np.stack([inputs[i][0] for i in ids])
        ctx = global_context(obs)
        maps = np.stack([phase_map(inputs[i][1]) for i in ids])
        with torch.no_grad():
            o = torch.as_tensor(obs)
            probs = self.net.probs(o)
            m = torch.as_tensor(maps)
            if deterministic:
                g = group_probs(probs, m)
                best_group = torch.argmax(g, dim=-1, keepdim=True)
                acts = torch.argmax(probs.masked_fill(m != best_group, -1.0), dim=-1)
            else:
                acts = Categorical(probs=probs).sample()
            lp = group_log_prob(probs, m, acts)
            c = torch.as_tensor(np.repeat(ctx[None], len(ids), axis=0))
            vals = self.normalizer.denormalize(self.net.value(o, c))
        actions, meta = {}, {}
        for k, i in enumerate(ids):
            a = int(acts[k])
            actions[i] = inputs[i][1][a]
            meta[i] = (obs[k], ctx, maps[k], a, float(lp[k]), float(vals[k]),
                       len(set(inputs[i][1])) > 1)
        return actions, meta


class ComMPController(Controller):
    """Evaluation wrapper: deterministic (most probable phase group)."""

    def __init__(self, env, cfg: dict, state: dict):
        net = ComMPActorCritic(cfg)
        net.load_state_dict(state["net"])
        net.eval()
        norm = ValueNormalizer()
        norm.load_state_dict(state["normalizer"])
        self.agent = ComMPAgent(env, cfg, net, norm)

    def act(self, obs, info) -> dict[str, int]:
        actions, _ = self.agent.act(info, deterministic=True)
        return actions
