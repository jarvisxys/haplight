"""
Store-and-forward simulator for numerical checks of the CAS stability theorem
(plan C3 and experiment T: "CAS bounded inside (1-gamma)Lambda, divergent
outside; measured vs predicted bound").

Model (discrete time, one slot = one decision interval, weighted HAP units):

    x_m(t+1) = x_m(t) - s_m(t) + sum_{m'} r_{m'm} s_{m'}(t) + A_m(t)
    s_m(t)   = min(x_m(t), mu_m) if m is in the phase active at its intersection, else 0

Exogenous arrivals A_m are batches of vehicles: K ~ Poisson(lambda_count_m)
vehicles per slot, each with a weight drawn from a class mix (heterogeneous
traffic in PCU-like weight units). Phases partition each intersection's
movements. Routing is fluid (fixed fractions r, row sums <= 1, the rest
leaves the network).

Pressure: w_m = x_m - sum_{m'} r_{mm'} x_{m'} (paper Eq. 8) and
P_i(phi) = sum_{m in phi} mu_m w_m (Eq. 9), so greedy = max-pressure in
weighted units, and CAS^{gamma,C} = {phi : P(phi) >= P* - gamma [P*]^+ - C}.

Predicted bound (isolated intersections, no routing; derivation in
`predicted_bound`): with L = 1/2 sum x^2, any policy inside CAS^{gamma,C} has
E[dL] <= B0 + N C - eps sum x, hence time-average E[sum x] <= (B0 + N C)/eps,
where eps is the slack by which (1-gamma) * capacity exceeds the arrival
rates. For networks with routing the module only measures (the network
bound is proof obligation P2 and is not asserted here).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Network:
    """`intersection[m]` is movement m's intersection index; `phases[i]` is a
    list of phases, each a list of movement indices, partitioning the
    movements of intersection i. `R[m, m']` is the fraction of m's served flow
    that joins m' (rows sum to <= 1). `lam_count[m]` is the mean number of
    exogenous vehicles per slot; `weights`/`probs` the vehicle-weight mix."""

    mu: np.ndarray
    intersection: np.ndarray
    phases: list[list[list[int]]]
    R: np.ndarray
    lam_count: np.ndarray
    weights: np.ndarray = field(default_factory=lambda: np.array([1.0]))
    probs: np.ndarray = field(default_factory=lambda: np.array([1.0]))

    def __post_init__(self):
        self.mu = np.asarray(self.mu, float)
        self.intersection = np.asarray(self.intersection, int)
        self.R = np.asarray(self.R, float)
        self.lam_count = np.asarray(self.lam_count, float)
        self.weights = np.asarray(self.weights, float)
        self.probs = np.asarray(self.probs, float)
        n = len(self.mu)
        if self.R.shape != (n, n) or np.any(self.R < 0) or np.any(self.R.sum(axis=1) > 1 + 1e-12):
            raise ValueError("R must be n x n, non-negative, with row sums <= 1")
        for i, ph in enumerate(self.phases):
            members = sorted(m for p in ph for m in p)
            if members != sorted(np.flatnonzero(self.intersection == i).tolist()):
                raise ValueError(f"phases of intersection {i} must partition its movements")
        if not np.isclose(self.probs.sum(), 1.0):
            raise ValueError("probs must sum to 1")

    @property
    def n_intersections(self) -> int:
        return len(self.phases)

    @property
    def mean_weight(self) -> float:
        return float(self.weights @ self.probs)

    def lam(self) -> np.ndarray:
        """Mean exogenous arrivals per slot, in weight units."""
        return self.lam_count * self.mean_weight

    def effective_arrivals(self) -> np.ndarray:
        """a = lam + R^T a (traffic equations)."""
        n = len(self.mu)
        return np.linalg.solve(np.eye(n) - self.R.T, self.lam())

    def loads(self) -> np.ndarray:
        """rho_i = sum_phi max_{m in phi} a_m / mu_m. The demand is in the
        interior of the capacity region iff rho_i < 1 for every i."""
        a = self.effective_arrivals()
        return np.array([sum(max(a[m] / self.mu[m] for m in p) for p in ph) for ph in self.phases])

    def scaled(self, factor: float) -> Network:
        return Network(self.mu, self.intersection, self.phases, self.R, self.lam_count * factor,
                       self.weights, self.probs)


def isolated_intersection(n_phases: int = 2, movements_per_phase: int = 2, mu: float = 4.0,
                          load: float = 0.8, weights=(0.5, 1.0, 3.0), probs=(0.5, 0.35, 0.15),
                          imbalance: float = 0.0) -> Network:
    """One intersection, `n_phases` phases of `movements_per_phase` movements,
    equal saturation flows, no routing, scaled to the given load rho. With
    `imbalance` > 0 the first movement of each phase gets more demand."""
    n = n_phases * movements_per_phase
    phases = [[[p * movements_per_phase + k for k in range(movements_per_phase)] for p in range(n_phases)]]
    base = np.ones(n)
    base[::movements_per_phase] += imbalance
    net = Network(np.full(n, mu), np.zeros(n, int), phases, np.zeros((n, n)), base,
                  np.asarray(weights, float), np.asarray(probs, float))
    return net.scaled(load / net.loads()[0])


def tandem(n_int: int = 3, mu: float = 4.0, load: float = 0.8, through: float = 0.7) -> Network:
    """A corridor of `n_int` two-phase intersections (an S1-like arterial):
    phase 0 serves the eastbound through movement, phase 1 a side street.
    `through` of the eastbound flow continues to the next intersection's
    eastbound movement; the side streets and the last intersection exit.
    Exogenous demand enters at the first eastbound movement and every side
    street; scaled so the most loaded intersection has load `load`."""
    n = 2 * n_int
    inter = np.repeat(np.arange(n_int), 2)
    phases = [[[2 * i], [2 * i + 1]] for i in range(n_int)]
    R = np.zeros((n, n))
    for i in range(n_int - 1):
        R[2 * i, 2 * (i + 1)] = through
    lam = np.zeros(n)
    lam[0] = 1.0
    lam[1::2] = 0.8
    net = Network(np.full(n, mu), inter, phases, R, lam, np.array([0.5, 1.0, 3.0]), np.array([0.5, 0.35, 0.15]))
    return net.scaled(load / net.loads().max())


def phase_pressures(net: Network, x: np.ndarray) -> list[np.ndarray]:
    w = x - net.R @ x
    pw = net.mu * w
    return [np.array([pw[p].sum() for p in ph]) for ph in net.phases]


def choose(pressures: np.ndarray, policy: str, gamma: float, C: float, rng: np.random.Generator,
           current: int) -> int:
    """greedy: argmax (ties to the current phase); cas_worst: the minimum-
    pressure phase inside CAS^{gamma,C} (the adversary the theorem must
    survive); cas_random: uniform inside CAS^{gamma,C}."""
    p_star = pressures.max()
    if policy == "greedy":
        best = np.flatnonzero(pressures >= p_star - 1e-12)
        return current if current in best else int(best[0])
    threshold = p_star - gamma * max(p_star, 0.0) - C
    members = np.flatnonzero(pressures >= threshold - 1e-9 * max(1.0, abs(p_star)))
    if policy == "cas_worst":
        return int(members[np.argmin(pressures[members])])
    if policy == "cas_random":
        return int(rng.choice(members))
    raise ValueError(f"unknown policy {policy!r}")


def simulate(net: Network, policy: str = "greedy", gamma: float = 0.0, C: float = 0.0,
             T: int = 20000, seed: int = 0, record_every: int = 10) -> dict:
    """Runs T slots from empty queues. Returns the total-queue trace (every
    `record_every` slots), its time average over the second half, and the
    least-squares growth slope of the total queue over the second half (per
    slot; about 0 when stable, about the excess load when unstable)."""
    rng = np.random.default_rng(seed)
    n = len(net.mu)
    x = np.zeros(n)
    current = [0] * net.n_intersections
    trace = []
    total = np.empty(T)
    for t in range(T):
        pressures = phase_pressures(net, x)
        active = np.zeros(n, bool)
        for i, ph in enumerate(net.phases):
            current[i] = choose(pressures[i], policy, gamma, C, rng, current[i])
            active[ph[current[i]]] = True
        s = np.where(active, np.minimum(x, net.mu), 0.0)
        counts = rng.poisson(net.lam_count)
        A = np.array([rng.choice(net.weights, size=k, p=net.probs).sum() if k else 0.0 for k in counts])
        x = x - s + net.R.T @ s + A
        total[t] = x.sum()
        if t % record_every == 0:
            trace.append(total[t])
    half = total[T // 2:]
    slope = float(np.polyfit(np.arange(len(half)), half, 1)[0])
    return {"trace": np.array(trace), "time_avg_second_half": float(half.mean()), "slope": slope,
            "final_total": float(total[-1])}


def predicted_bound(net: Network, gamma: float, C: float) -> float:
    """(B0 + N C) / eps for isolated intersections without routing.

    Derivation (L = 1/2 sum_m x_m^2, x_m' = x_m - s_m + A_m, s_m <= x_m):
      x'^2 <= x^2 + s^2 + A^2 + 2 x (A - s), so
      E[dL | x] <= 1/2 sum (mu^2 + E[A^2]) + sum x lam - sum_m x_m s_m.
    With w = x >= 0, sum_m x_m s_m >= P(phi_t) - sum_m mu_m^2 (a short queue
    can only waste mu_m x_m <= mu_m^2), and inside CAS
    P(phi_t) >= (1-gamma) P* - C >= (1-gamma) sum_phi alpha_phi P(phi) - C
    for any phase distribution alpha (P* >= 0 here). Choose
    alpha_phi = max_{m in phi}(lam_m/mu_m) / rho, so (1-gamma) mu_m alphabar_m
    >= lam_m (1-gamma)/rho = lam_m + e_m. With eps = min_{lam_m > 0} e_m > 0
    (i.e. rho < 1-gamma), E[dL] <= B0 + N C - eps sum x, B0 = 1/2 sum
    (mu^2 + E[A^2]) + sum mu^2, and the time-average E[sum x] <= (B0+NC)/eps.
    Returns inf when rho >= 1 - gamma."""
    if np.any(net.R != 0):
        raise ValueError("predicted_bound covers isolated intersections without routing only")
    lam = net.lam()
    rho = net.loads()
    e = np.array([lam[m] * ((1 - gamma) / rho[net.intersection[m]] - 1) for m in range(len(lam))])
    pos = lam > 0
    if np.any(rho >= 1 - gamma) or not pos.any():
        return float("inf")
    eps = float(e[pos].min())
    # E[A^2] for a compound Poisson batch: Var + mean^2 = lam_count E[W^2] + (lam_count E[W])^2
    ew2 = float((net.weights ** 2) @ net.probs)
    ea2 = net.lam_count * ew2 + lam ** 2
    B0 = 0.5 * float(np.sum(net.mu ** 2 + ea2)) + float(np.sum(net.mu ** 2))
    return (B0 + net.n_intersections * C) / eps


def check_grid(net: Network, loads: Sequence[float], Cs: Sequence[float], policies: Sequence[str],
               gamma: float = 0.0, T: int = 20000, seeds: Sequence[int] = (0,)) -> list[dict]:
    """Every (load, C, policy, seed) combination; one row each."""
    rows = []
    for load in loads:
        scaled = net.scaled(load / net.loads().max())
        for C in Cs:
            bound = predicted_bound(scaled, gamma, C) if not np.any(net.R != 0) else float("nan")
            for policy in policies:
                for seed in seeds:
                    r = simulate(scaled, policy, gamma, C, T=T, seed=seed)
                    rows.append({"load": load, "C": C, "gamma": gamma, "policy": policy, "seed": seed,
                                 "time_avg": r["time_avg_second_half"], "slope": r["slope"],
                                 "predicted_bound": bound})
    return rows
