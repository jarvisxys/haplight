"""
Numerical checks of the CAS stability statement on the store-and-forward
simulator (src/sfsim.py; plan experiment T). Short horizons keep this fast;
`scripts/theorem_check.py` runs the full grid.

Run:  pytest tests/test_sfsim.py -v
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.sfsim import (
    Network,
    choose,
    isolated_intersection,
    predicted_bound,
    simulate,
    tandem,
)

T = 8000
STABLE_SLOPE = 0.005    # total-queue growth per slot treated as "bounded"
UNSTABLE_SLOPE = 0.05   # clearly growing


def test_loads_and_scaling():
    net = isolated_intersection(load=0.8)
    assert net.loads()[0] == pytest.approx(0.8)
    assert net.scaled(1.25).loads()[0] == pytest.approx(1.0)
    t = tandem(load=0.9)
    assert t.loads().max() == pytest.approx(0.9)
    # traffic equations: downstream eastbound gets `through` of the upstream one
    a = t.effective_arrivals()
    assert a[2] == pytest.approx(0.7 * a[0])


def test_network_validation():
    with pytest.raises(ValueError):  # phases do not partition the movements
        Network([1, 1], [0, 0], [[[0]]], np.zeros((2, 2)), [0.1, 0.1])
    with pytest.raises(ValueError):  # routing row sum > 1
        Network([1, 1], [0, 0], [[[0], [1]]], np.array([[0, 1.5], [0, 0]]), [0.1, 0.1])


def test_choose_rules():
    rng = np.random.default_rng(0)
    p = np.array([10.0, 9.0, -1.0])
    assert choose(p, "greedy", 0, 0, rng, current=2) == 0
    assert choose(np.array([5.0, 5.0]), "greedy", 0, 0, rng, current=1) == 1  # tie -> current
    assert choose(p, "cas_worst", 0.0, 0.0, rng, 0) == 0                       # CAS(0,0) = argmax
    assert choose(p, "cas_worst", 0.0, 1.5, rng, 0) == 1                       # 9 >= 10 - 1.5
    assert choose(p, "cas_worst", 0.0, 11.0, rng, 0) == 2                      # everything admitted
    assert choose(p, "cas_worst", 0.15, 0.0, rng, 0) == 1                      # 9 >= 0.85 * 10


@pytest.mark.parametrize("policy,C", [("greedy", 0.0), ("cas_worst", 0.0), ("cas_worst", 200.0),
                                      ("cas_random", 200.0)])
def test_inside_capacity_region_bounded_and_below_predicted_bound(policy, C):
    net = isolated_intersection(load=0.8)
    r = simulate(net, policy, 0.0, C, T=T, seed=1)
    assert abs(r["slope"]) < STABLE_SLOPE
    assert r["time_avg_second_half"] < predicted_bound(net, 0.0, C)


@pytest.mark.parametrize("policy,C", [("greedy", 0.0), ("cas_worst", 200.0)])
def test_outside_capacity_region_diverges(policy, C):
    net = isolated_intersection(load=1.1)
    assert simulate(net, policy, 0.0, C, T=T, seed=1)["slope"] > UNSTABLE_SLOPE


def test_queue_bound_grows_linearly_in_C():
    """The adversarial CAS's time-average queue grows linearly in C (the
    theorem's 'bound grows linearly in N C dt'), and stays below the bound."""
    net = isolated_intersection(load=0.8)
    Cs = [0.0, 200.0, 400.0, 800.0]
    avg = np.array([simulate(net, "cas_worst", 0.0, C, T=T, seed=2)["time_avg_second_half"] for C in Cs])
    assert np.all(np.diff(avg) > 0)
    slope, intercept = np.polyfit(Cs, avg, 1)
    resid = avg - (slope * np.array(Cs) + intercept)
    assert np.max(np.abs(resid)) < 0.1 * (avg[-1] - avg[0])
    assert all(a < predicted_bound(net, 0.0, C) for a, C in zip(avg, Cs, strict=True))


def test_gamma_inside_shrunk_region_bounded_and_bound_infinite_outside():
    net = isolated_intersection(load=0.6)
    r = simulate(net, "cas_worst", 0.3, 0.0, T=T, seed=3)
    assert abs(r["slope"]) < STABLE_SLOPE
    assert r["time_avg_second_half"] < predicted_bound(net, 0.3, 0.0)
    assert predicted_bound(net, 0.5, 0.0) == float("inf")  # load 0.6 >= 1 - 0.5


def test_tandem_with_routing():
    """Corridor with routing (no closed-form bound): adversarial CAS bounded
    at load 0.9, divergent at 1.1, like greedy."""
    inside = tandem(load=0.9)
    outside = tandem(load=1.1)
    for policy, C in (("greedy", 0.0), ("cas_worst", 200.0)):
        assert abs(simulate(inside, policy, 0.0, C, T=T, seed=4)["slope"]) < STABLE_SLOPE
        assert simulate(outside, policy, 0.0, C, T=T, seed=4)["slope"] > UNSTABLE_SLOPE
    with pytest.raises(ValueError):
        predicted_bound(inside, 0.0, 0.0)
