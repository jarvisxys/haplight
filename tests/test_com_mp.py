"""Com-MP baseline (src/com_mp.py, decision 0011)."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import com_mp

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
NET_DIRS = {"s1": ROOT / "nets" / "arterial5", "s2": ROOT / "nets" / "grid4x4", "s3": ROOT / "nets" / "omr4"}


def test_alpha_extremes_are_the_constituent_argmax():
    rng = np.random.default_rng(0)
    for _ in range(200):
        n = int(rng.integers(2, 6))
        p1, p2 = rng.normal(size=n) + 1.0, rng.normal(size=n) + 1.0
        p1[0] = abs(p1[0]) + 0.1  # at least one positive raw score
        p2[0] = abs(p2[0]) + 0.1
        allowed = list(range(n))
        cur = int(rng.integers(n))
        assert com_mp.phase_for_alpha(0.0, p1, p2, allowed, cur) == int(np.argmax(p1))
        assert com_mp.phase_for_alpha(1.0, p1, p2, allowed, cur) == int(np.argmax(p2))


def test_mix_uses_minmax_normalised_scores_and_prefers_current_on_ties():
    p1 = np.array([3.0, 1.0, 0.0, 2.0])
    p2 = np.array([0.0, 1.0, 5.0, 2.0])
    # 0.5*[1, 1/3, 0, 2/3] + 0.5*[0, .2, 1, .4] = [.5, .267, .5, .533]
    assert com_mp.phase_for_alpha(0.5, p1, p2, [0, 1, 2, 3], 0) == 3
    # tie between 0 and 2 once phase 3 is masked: current wins, else lowest index
    assert com_mp.phase_for_alpha(0.5, p1, p2, [0, 1, 2], 2) == 2
    assert com_mp.phase_for_alpha(0.5, p1, p2, [0, 1, 2], 1) == 0


def test_no_positive_pressure_falls_back_to_round_robin():
    p = -np.ones(4)
    assert com_mp.phase_for_alpha(0.5, p, p, [0, 1, 2, 3], 1) == 2
    assert com_mp.phase_for_alpha(0.5, p, p, [0, 1, 3], 1) == 3
    assert com_mp.phase_for_alpha(0.5, p, p, [0, 1, 2, 3], 3) == 0
    # inside g_min only the current phase is allowed: always kept
    assert com_mp.phase_for_alpha(0.5, p, p, [1], 1) == 1


def test_grouped_probability_sums_alphas_with_the_same_phase():
    probs = torch.tensor([[0.1, 0.2, 0.3, 0.25, 0.15]])
    pmap = torch.as_tensor(com_mp.phase_map([7, 7, 2, 2, 2]))[None]
    assert pmap.tolist() == [[0, 0, 1, 1, 1]]
    lp = com_mp.group_log_prob(probs, pmap, torch.tensor([1]))
    assert float(lp.exp()) == pytest.approx(0.3)
    lp = com_mp.group_log_prob(probs, pmap, torch.tensor([4]))
    assert float(lp.exp()) == pytest.approx(0.7)
    ent = com_mp.group_entropy(probs, pmap)
    assert float(ent) == pytest.approx(-(0.3 * np.log(0.3) + 0.7 * np.log(0.7)), abs=1e-6)


def test_reward_is_reduction_minus_level():
    assert com_mp.interval_reward(20.0, 15.0, CFG) == pytest.approx(5.0 - 1.5)
    assert com_mp.interval_reward(10.0, 12.0, CFG) == pytest.approx(-2.0 - 1.2)


def test_approach_direction():
    assert com_mp.approach_direction([(100, 0), (10, 0)]) == "E"   # heading west
    assert com_mp.approach_direction([(0, 0), (90, 5)]) == "W"
    assert com_mp.approach_direction([(0, 100), (3, 10)]) == "N"
    assert com_mp.approach_direction([(0, 0), (3, 80)]) == "S"


def test_update_runs_and_masks_invalid_actor_steps():
    torch.manual_seed(0)
    cfg = copy.deepcopy(CFG)
    cfg["rl"]["ppo"]["minibatch"] = 16
    net = com_mp.ComMPActorCritic(cfg)
    trainer = com_mp.ComMPTrainer(net, cfg)
    n_obs = com_mp.obs_size(cfg)
    rng = np.random.default_rng(1)

    def traj(valid):
        out = []
        for _ in range(20):
            o = rng.normal(size=n_obs).astype(np.float32)
            out.append(com_mp.Sample(o, np.concatenate([o, o]), com_mp.phase_map([0, 0, 1, 1, 2]),
                                     int(rng.integers(5)), float(np.log(0.2)), 0.0,
                                     float(rng.normal()), valid))
        return out

    actor_before = [p.detach().clone() for p in net.actor.parameters()]
    stats = trainer.update([(traj(False), 0.0)])
    assert stats["actor_fraction"] == 0.0
    for a, b in zip(actor_before, net.actor.parameters()):
        assert torch.equal(a, b), "actor moved on steps where every alpha gives one phase"
    stats = trainer.update([(traj(True), 0.0)])
    assert stats["actor_fraction"] == 1.0
    assert any(not torch.equal(a, b) for a, b in zip(actor_before, net.actor.parameters()))


@pytest.mark.parametrize("scenario", ["s1", "s2", "s3"])
def test_geometry_and_observation_on_networks(scenario):
    if not NET_DIRS[scenario].exists():
        pytest.skip("run scripts/build_nets.py first")
    from src.env import HAPLightEnv
    from src.hap import Fleet
    from src.hap import greedy_phase
    cfg = copy.deepcopy(CFG)
    cfg["demand"]["episode_length_s"] = 300.0
    env = HAPLightEnv(str(NET_DIRS[scenario]), cfg, Fleet.from_config(cfg), seed=0, eta=0.3)
    try:
        env.reset()
        info = env.info
        agent = com_mp.ComMPAgent(env, cfg, com_mp.ComMPActorCritic(cfg))
        compared = 0
        for _ in range(50):
            actions, meta = agent.act(info)
            for i in env.intersections:
                obs = meta[i][0]
                assert obs.shape == (com_mp.obs_size(cfg),) and np.isfinite(obs).all()
                assert info["action_masks"][i][actions[i]]
                # alpha = 0 / 1 is the greedy argmax of clamped count-MP / HAP
                # weights (independently recomputed), whenever the raw score has a
                # positive entry; otherwise the next allowed phase (round robin)
                phases, _, _ = com_mp.decide(env, info, i, agent.alpha_bins)
                allowed = [p for p, ok in enumerate(info["action_masks"][i]) if ok]
                if len(allowed) < 2:
                    continue
                cur = info["current_phase"][i]
                ph = {str(p): env.phases[i][p] for p in allowed}
                w_mp = {mv: max(0.0, sum(info["counts_hat"][i][mv].values())
                                - sum(info["counts_hat_downstream"][i][mv].values()))
                        for mv in env.movements[i]}
                w_hap = {mv: max(0.0, info["w_hat"][i][mv]) for mv in env.movements[i]}
                for k, w in ((0, w_mp), (-1, w_hap)):
                    vals = [sum(env.mu[i][mv] * w[mv] for mv in env.phases[i][p]) for p in allowed]
                    if max(vals) > 0:
                        want = int(greedy_phase(ph, env.mu[i], w, current=str(cur) if cur in allowed else None))
                        assert phases[k] == want, (i, k, phases, want)
                        compared += 1
                    else:
                        nxt = next((cur + d) % len(env.phases[i]) for d in range(1, len(env.phases[i]) + 1)
                                   if (cur + d) % len(env.phases[i]) in allowed)
                        assert phases[k] == nxt
            _, _, done, info = env.step(actions)
            if done:
                break
        geo = agent.geo
        for i in env.intersections:
            placed = [mv for s in com_mp.SLOTS for mv in geo.slot_movements[i][s]]
            assert sorted(placed) == sorted(env.movements[i]), "every movement in exactly one slot"
        assert compared >= 20, "vacuous: too few free decisions compared"
    finally:
        env.close()
