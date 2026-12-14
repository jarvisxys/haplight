# 0001 — CAS slack: γ is inert on S1/S2, C is the operative knob; storage-aware θ never engages

Date: 2026-12-15. Status: accepted for the pilot (P01); the E5 grid still decides the final
operating point. Affects plan C3 (CAS), C4 (storage-aware pressure) and E0.

## Evidence

Diagnostic D01 (`scripts/cas_set_size.py`, revision `7c65aae`, college server): S1 and S2,
validation seeds 5000–5009, η ∈ {0, 0.6}, full 3600 s episodes driven by storage-aware greedy
HAP or by a uniform-random policy; 80 episodes. Every decision's allowed-phase pressures were
recorded, so the set size for any (γ, C) was computed afterwards. Outputs:
`D:\haplight-data\runs\server\d01_cas_set_size\` (`summary.csv`, `decisions.parquet`,
`manifest.json`).

1. When the g_min hold leaves a choice (39–50 % of decisions), an intersection always has
   exactly two allowed phases on both networks. CAS membership is therefore binary: the policy
   may or may not take the non-greedy phase.
2. Given P* > 0, the second phase's pressure is ≤ 0 in 77 % (S1 greedy) to 95 % (S1 random) of
   free decisions; P* ≤ 0 in 38–48 % of free decisions. A multiplicative slack
   (threshold (1−γ)P*) can never admit a non-positive phase when P* > 0, and does nothing when
   P* ≤ 0.
3. Consequence, greedy-driven, η = 0.6, share of free decisions where CAS is a single phase:
   γ = 0.9, C = 0 → 84 % (S1), 89 % (S2). With γ = 0 and C equal to the median positive P*
   (S1 24.6, S2 14.5 pressure units): 47 % (S1), 42 % (S2). The S1 smoke test of the provisional
   default (γ = 0.2, C = 0) saw a single phase 90 % of the time, i.e. RL ≈ greedy.
4. Storage-aware pressure: downstream sensed occupancy under greedy control reaches at most
   0.31 (S1) and 0.50 (S2) (seed 5000, η = 0.6); the barrier engages only above 1 − θ = 0.85.
   With `hap.storage_aware_theta = 0.15`, storage-aware greedy HAP and the storage-aware CAS
   are identical to their plain versions on S1/S2 (also seen as identical GreedyHAP and
   GreedyHAP-SA metrics in an evaluation smoke test). The 0.15 value predates the 8× fix
   (changelog P5-2 found the same for the filter's storage trigger).

## Decision

- Use γ = 0 and treat C as the CAS slack. This keeps the whole interior of Λ in the target
  theorem (plan C3: "with γ = 0 and C > 0 the full interior is kept and only the bound
  degrades"), so nothing is lost theoretically. `rl.cas` defaults become γ = 0, C = 25
  (≈ the S1 median positive P*), still provisional.
- The P01 pilot compares C = 6 and C = 25 (≈ 0.25× and 1× the S1 median positive P*) with
  unconstrained RL.
- θ is NOT changed here. Re-validating the storage threshold on corrected measurements is part
  of E0; until then "storage-aware" results must be reported as equal to plain HAP on S1/S2.

## Consequences for the paper (record only, no paper edits now)

- The (γ, C) frontier in E5 should be reported mainly along C; γ needs a network with more than
  two competing phases (e.g. S3) to matter, which is itself worth one sentence.
- C has pressure units, which differ between scenarios (S1 median P* ≈ 1.7× S2). If one C must
  serve several scenarios, consider normalising C by a per-scenario pressure scale calibrated on
  validation seeds (as B was for the filter). Not needed for the S1-only pilot.
