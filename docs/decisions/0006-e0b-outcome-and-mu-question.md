# 0006 — E0b outcome, fixed-time Webster fix, and the μ decision (applied)

Date: 2026-12-15. Pre-registration `experiments/E00_revalidation/prereg_E0b.md` (tag
`prereg-E00b`), analysis `experiments/E00_revalidation/analysis.py`. Data:
`D:\haplight-data\runs\server\e0b\` (E0b), `...\e0b_mu\` (variant comparison), `...\d03\`
(in-network discharge, `scripts/movement_discharge.py`).

## E0b rule outcomes (constants of decision 0005)

| Rule | Item | Current | E0b | Verdict |
|---|---|---|---|---|
| R1 | capacity S1 | 4481.8 | 4044.3 ± 71.3 (−9.8 %) | replace (scale_nominal 1.061, surge 1.311) |
| R1 | capacity S2 | 6543.3 | 6328 ± 1408; plateau at one scale | re-verified |
| R2 | ā_m S1 / S2 | installed | 38 % / 30 % of movements meet R1 | replace |
| R4 | filter B | seed 0 | CV 14.8 % (S1), 32 % (S2) | ablation uses the 5-seed mean |
| R5 | max true visible occupancy at v/c 1.05 | — | 1.154, just outside [0.85, 1.15] | κ = P99.9 = 0.947 |
| D01 | median positive P* (greedy, η 0 / 0.6) | 24.6 / 14.5 (old μ) | S1 19.0 / 20.9, S2 11.3 / 11.4 | E5 grid unchanged |

**Applied after the author's μ decision (end of this record).** Each of these depends on μ: capacity, ā_m counts and
occupancy were all measured under GreedyHAP with the 0.2533 μ. They are applied after the μ
question below is settled.

## Applied now: fixed-time uses critical-lane Webster

`fixed_time.webster: lane`. Under the calibrated μ, the v2 Webster (phase ratio = max over
movements of q_m/μ_m) let a single shared turn lane look as critical as a whole approach.
Webster collapsed to minimum greens at most S1 intersections, and FixedTime's median ATT at S1
nominal rose from 235 s to 368 s. Webster's own method uses critical lanes: each lane's flow
over its own saturation flow, with shared lanes carrying both movements. With it, FixedTime is
235.0 s at S1 nominal, back to its old level. This is the textbook computation, it makes the
co-primary baseline stronger rather than weaker, and it is right under either μ.

## Open question for the author: which μ does HAP use?

Same seeds (6000–6004), median ATT in s at v/c 0.85 (gridlocks of 5 in brackets):

| μ model | S1 GreedyHAP | S1 MaxPressure | S1 FixedTime (lane) | S2 GreedyHAP | S2 MaxPressure | S2 FixedTime (lane) |
|---|---|---|---|---|---|---|
| v2: 0.55 per m, clipped at 3.0 | 236.2 | 239.0 | (235.4, v2 Webster) | 213.6 | 216.7 | (229.4, v2 Webster) |
| calibrated 0.2533, full lanes | 265.5 (1) | 254.5 | 235.0 | 215.0 | 215.8 | 236.5 (2) |
| calibrated, shared lanes split | 279.1 | 272.0 | 235.0 | 217.0 | 215.4 | 236.5 (2) |

- The calibrated μ makes a single-lane turn worth 1/3 of a 3-lane through movement. The v2
  clip made it about 2/3.
- **In-network discharge (D03)** was measured in windows with green and a standing queue.
  - S1 turn/through ratios of 0.22–0.29 support the calibrated structure.
  - On S2, 3-lane through movements discharge no faster than single-lane turns (ratio ≈ 1.1).
  - Absolute rates are 25–30 % of the C2 value everywhere.
  - So the realised discharge is limited by blocking, not lane width, and does not settle
    the question.
- With the calibrated μ, GreedyHAP is 13 % slower than FixedTime on S1 at nominal demand. With
  the v2 μ they are level. S2 is essentially unaffected.

E5 and E1 wait for this decision, because μ sets the pressure scale and GreedyHAP's behaviour.

## Author decision and application (2026-12-15)

The author chose to **keep the calibrated μ** (0.2533 per metre, full lane sets). That
fixed-time beats greedy HAP on S1 is reported as a result; the claims rest on S2, robustness,
safety and the certificate (decision 0004). `shared_lanes` stays `full`. Applied:

- `demand.capacity_veh_per_h.s1_arterial` 4044.2667, `scale_nominal.s1_arterial` 1.0610,
  `scale_surge.s1_arterial` 1.3106. `nets/arterial5` rebuilt with `build_nets.py`: same
  topology, new routes and movement demand.
- `nets/{arterial5,grid4x4}/a_bar_per_movement.json`: the E0b 5-seed means.
- `hap.storage_packing: 0.947`, so `env.storage_visible` = storage × visible share × κ.
- Filter B: the filter ablation (E5) calibrates B as the mean over seeds 0–4, not seed 0
  alone. It is implemented when that ablation runs.
- Full laptop suite after these changes: 128 passed, 1 skipped.

E5 runs on this configuration. No result before it (P01, D01, E0, E0b) is compared with
E5 or later results.
