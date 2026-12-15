# CAS stability: proof draft (plan C3, obligations P2–P4)

Status: **draft for author review, 2026-12-16.** Not in the paper (no `paper/*.tex` edits while
experiments run). Notation and model are those of v2 Appendix A (`paper/HAPLight_journal_v2.tex`,
Theorem 1, Propositions 1–2). Numerical checks: decision 0002 (`src/sfsim.py`).

## Summary

| statement | status |
|---|---|
| Lemma 1: a CAS action's pressure is within γ[P*]⁺ + C of the best | proved (deterministic) |
| Lemma 2: the saturated-service correction does not depend on the policy | proved |
| Theorem A (γ = 0): any CAS-constrained policy is strongly stable on int Λ, bound (K + K′ + NCΔt)/δ | proved, with Λ defined as in v2 but Σα = 1 (see "Inherited step") |
| Corollary A1: with sensing error ε (Prop. 1) the margin becomes δ − c₁Δt ε | proved, same condition |
| Corollary A2: g_min/g_max masks and clearance loss (P3, P4) | reduce to the greedy results: whatever is proved for greedy HAP under the same masks holds for CAS with NCΔt added per slot |
| Prop. C4 (a), (b) | proved; (b) holds for CAS only when P* > C (caveat) |
| γ > 0 (P2, positive part) | proved only when every intersection's randomised-rule pressure is ≥ 0; general case **open**; numerics (0002) found no instability at γ = 0.3 |

Recommendation: the paper states the theorem for γ = 0, which is the operating point (E5 fixes
γ = 0 and varies C), and gives γ > 0 as a remark with the numerical evidence. The plan's target
statement ("λ/(1 − γ) ∈ int Λ") is then claimed only for γ = 0, where it is exactly int Λ.

## Model (v2 Appendix A)

Slots of length Δt; weighted queues x_m; dynamics
x_m(t+1) = [x_m(t) − y_m(t)]⁺ + a_m(t) + Σ_{m′} r_{m′m} y_{m′}(t),
service y_m(t) = min{x_m(t), μ_m Δt S_m(t)} with S_m ∈ {0, 1} the green indicator of the chosen
phase (A5 makes μ_m constant). Weights w_m = x_m − Σ_{m′} r_{mm′} x_{m′}; phase pressure
P_i(φ) = Σ_{m∈φ} μ_m w_m; P_i* = max_{φ∈M_i} P_i(φ), the maximum over the phases the
environment allows (the g_min/g_max mask M_i). N = number of intersections. With
V = ½ Σ_m x_m², v2 eq. (drift0) gives, for **any** policy,

    E[ΔV | X] ≤ K + Δt Σ_m x_m λ_m − E[ Σ_m y_m w_m | X ].                    (1)

## Lemma 1 (the CAS inequality; P2's deterministic part)

For φ ∈ A_i^{γ,C} = {φ ∈ M_i : P_i(φ) ≥ P_i* − γ[P_i*]⁺ − C}:

    P_i(φ) ≥ (1 − γ) P_i* − C   if P_i* ≥ 0,
    P_i(φ) ≥ P_i* − C           if P_i* < 0.

*Proof.* Substitute [P*]⁺ = P* or 0. ∎

So for γ = 0 the CAS gives P_i(φ) ≥ P_i* − C in every state, and the positive part never matters.

## Lemma 2 (saturated service, policy-independent)

For any phase choice, Σ_m y_m w_m ≥ Δt Σ_m μ_m S_m w_m − K′ with K′ = Σ_m (μ_m Δt)².

*Proof.* Per movement with S_m = 1: if w_m < 0, then y_m ≤ μ_mΔt gives y_m w_m ≥ μ_mΔt w_m. If
w_m ≥ 0 and x_m ≥ μ_mΔt, the two sides are equal. If w_m ≥ 0 and x_m < μ_mΔt, then y_m = x_m and
the shortfall (μ_mΔt − x_m) w_m ≤ μ_mΔt · x_m ≤ (μ_mΔt)², using w_m ≤ x_m. With S_m = 0, both
sides are 0. ∎

Hence (1) becomes, for any policy,

    E[ΔV | X] ≤ K + K′ + Δt Σ_m x_m λ_m − Δt Σ_i E[ P_i(φ_i) | X ].           (2)

The policy enters only through Σ_i P_i(φ_i). This is the whole proof idea.

## Theorem A (γ = 0)

Under A1–A5, exact sensing and no masks (M_i = Φ_i), every policy (stochastic,
history-dependent, e.g. a neural network) that chooses φ_i(t) ∈ A_i^{0,C}(t) for all i, t is
strongly stable for every λ ∈ int Λ, with

    limsup_T (1/T) Σ_t E[Σ_m x_m(t)] ≤ (K + K′ + N C Δt) / δ.

*Proof.* By Lemma 1, Σ_i P_i(φ_i) ≥ Σ_i P_i* − N C pointwise, so by (2)

    E[ΔV | X] ≤ (K + K′ + N C Δt) + Δt [Σ_m x_m λ_m − Σ_i P_i*].

The bracket is exactly the bracket of v2 eq. (drift1) for greedy HAP, which Theorem 1's
comparison step bounds by −(δ/Δt) Σ_m x_m (v2's δ absorbs Δt). Foster–Lyapunov gives the bound. ∎

The bound is linear in NCΔt, as the plan's target statement says. Numerically (0002), the
measured time-average queue grows with slope ≈ 1/μ in C, far below the bound's 1/δ.

## Corollary A1 (sensing error; composes as in Prop. 1)

Let the CAS be computed from sensed pressures P̂, with x̂_m = (1 + ε_m) x_m, |ε_m| ≤ ε. Per
intersection, |P̂_i(φ) − P_i(φ)| ≤ E_i := μ_max ε Σ_{m∈i} (x_m + Σ_{m′} r_{mm′} x_{m′}), and
Σ_i E_i ≤ ½ c₁ ε ‖X‖₁ (Prop. 1's computation). Then for the chosen φ_i,

    P_i(φ_i) ≥ P̂_i(φ_i) − E_i ≥ P̂_i* − C − E_i ≥ P_i* − C − 2E_i,

so Σ_i P_i(φ_i) ≥ Σ_i P_i* − NC − c₁ ε ‖X‖₁ and the margin becomes δ − c₁Δt ε, the same as
Prop. 1 for greedy HAP. An A5 violation modelled as μ̂_m = (1 + ν_m) μ_m, |ν_m| ≤ ν, adds the same
form of error (μ_max ν (1 + K_r) ‖X‖₁ per side), giving margin δ − c₁Δt (ε + ν + εν).

Note: the simulator's sensing (dropout, misclassification, area noise) is random and not of
the bounded-multiplicative form; the corollary covers the bias mechanism (per-movement
catchment bias, bounded by `bias_max`·η) exactly and the rest only through its realised
bound.

## Corollary A2 (masks, overrides, clearance: P3 and P4)

The CAS is computed over the allowed phases (P_i* = max over M_i), so Lemma 1 holds against the
masked maximum. Every v2 result about greedy HAP under masks (Prop. 2: the g_max override; the
frame argument for switching and clearance loss, obligation P1) is proved from a per-slot or
per-frame drift bound in which the policy enters only through Σ_i P_i(φ_i) and in which greedy
attains Σ_i P_i*. Replacing that equality with Lemma 1's inequality adds N C Δt per slot (N C Δt T
per T-slot frame) and changes nothing else, because the masks and the switching-count bound
(≤ T/g_min switches per frame, from the g_min mask) do not depend on which allowed phase is
chosen. So: **whatever is proved for greedy HAP under the masks holds for CAS-constrained
policies with the constant increased by N C Δt.** P3 and P4 thereby reduce to P1 and Prop. 2,
which are greedy-HAP statements.

## γ > 0 (P2, the positive part): what is and is not proved

Let α be the stationary randomised rule from interiority and Q_i = Σ_φ α_{iφ} P_i(φ). Lemma 1 and
"max ≥ average" give

    P_i(φ_i) ≥ (1 − γ) Q_i − C − γ [Q_i]⁻,     [q]⁻ = max(−q, 0).

If Q_i ≥ 0 at every intersection, the term vanishes and the theorem holds for λ/(1 − γ) ∈ int Λ
with margin (1 − γ)δ′. When Q_i < 0 (every phase at i is, on average, discharging into fuller
downstream queues), the residual γ[Q_i]⁻ grows linearly in ‖X‖ and the argument does not close.
I found no way around it without an extra assumption (e.g. Q_i ≥ −κ‖X‖ with γκ < δ). This is the
open part of P2. Decision 0002's sfsim runs found no instability at γ = 0.3 even outside
(1 − γ)Λ, so the obstruction may be in the proof, not the policy.

## Inherited step: the comparison with a randomised rule (checked)

Theorem A uses v2's comparison step: Δt (Σ_m x_m λ_m − Σ_i P_i*) ≤ −δ ‖X‖₁. Under v2's own
definition of Λ (eq. capregion: λ ≺ f(α), with f(α) the **net** service vector
(I − Rᵀ)(μ ∘ s̄(α)), s̄_m = Σ_{φ∋m} α_{iφ}) the step holds, and the signed weights cause no
trouble, because the inequality is multiplied by x ≥ 0, not by w:

    Σ_m x_m λ_m ≤ Σ_m x_m [(I − Rᵀ)(μ ∘ s̄)]_m − δ′ ‖X‖₁ = Σ_m w_m μ_m s̄_m − δ′ ‖X‖₁
               = Σ_i Σ_φ α_{iφ} P_i(φ) − δ′ ‖X‖₁ ≤ Σ_i P_i* − δ′ ‖X‖₁,

using x^T (I − Rᵀ) v = ((I − R) x)^T v = w^T v. Two points for the paper:

1. The last inequality ("max ≥ average") needs Σ_φ α_{iφ} = 1. v2 writes ≤ 1; with a sum below 1
   and every phase pressure negative, the average can exceed the maximum. The definition should
   say = 1 (the signal always shows some phase; clearance is handled by the frame argument).
   Increasing α to reach 1 is not free under the net definition (more service on m adds inflow
   downstream), so this is a definitional change, not a WLOG.
2. The net-service region can be smaller than the natural one ("total flow
   (I − Rᵀ)⁻¹λ ≤ μ ∘ s̄"), because (I − Rᵀ) is not monotone. Stability on int Λ is proved as
   stated; calling greedy HAP *throughput-optimal* additionally needs Λ to equal the
   stabilisable region, which this definition does not show. Varaiya (2013) works with the
   natural region; the paper should either adopt his argument for that region or say
   "stable on Λ" rather than "throughput-optimal". To check against the published proof.


## Proposition C4 (storage-aware pressure, the "easy part")

Storage-aware pressure uses μ_m^eff = μ_m φ(h_{d(m)}), φ(h) = min(1, h/θ), with h the
downstream headroom fraction (`hap.storage_aware_theta`, `src/hap.py: storage_aware_mu`).

(a) If h_{d(m)} ≥ θ for every movement at i, then φ = 1, μ^eff = μ, and the storage-aware
pressure equals the HAP pressure for every phase; greedy choices, CAS sets and every result
above are unchanged. *Proof:* direct substitution. ∎

(b) If every movement of phase φ discharges into a full link (h = 0), then P_i^SA(φ) = 0, so
greedy storage-aware HAP never prefers φ over a phase with positive storage-aware pressure
(and with ties resolved to the current phase it chooses φ over a positive-pressure phase in no
state). *Proof:* μ^eff = 0 on every movement of φ. ∎

**Caveat for CAS (not in the plan's statement).** Under CAS with γ = 0 and C > 0, such a phase
is in A_i^{0,C} whenever P_i* ≤ C: in low-pressure states the learned policy *may* choose a
phase that can only discharge into full links. (b) therefore holds for greedy HAP-SA and for
CAS-constrained policies only in states with P_i* > C. This is one route by which a CAS policy
can be less deadlock-safe than greedy HAP-SA, which E4 measures (H4/H6). The CAS could exclude
zero-headroom phases explicitly; that would be a design change and needs a decision record.

## Storage-aware pressure in the theorems

The deployed CAS uses storage-aware pressure (μ_eff = μ·min(1, h/θ)). In the infinite-buffer
model above, h ≥ θ always, storage-aware equals plain HAP (plan Prop. C4(a)), and Theorem A
applies unchanged. A finite-buffer statement is the separate C4 theorem target.
