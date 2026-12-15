# 0009 — G01 reward gate outcome: keep `total_queue`; AQL and ATT disagree on S1

Date: 2026-12-15. Pre-registration `experiments/G01_reward_gate/prereg.md` (tag
`prereg-G01`); run at revision `018c7a5` (after the chunking fix, decision 0008) on the
laptop, 180 episodes, all exit 0. Data and `g01_report.json`:
`D:\haplight-data\runs\results\G01\`.

## Outcome: rule 2, keep `total_queue`, E5 stands

Spearman ρ between a form's mean return and −mean AQL (corrected, decision 0007), over the
9 controllers, per cell:

| Form | S1 η 0 | S1 η 0.6 | S2 η 0 | S2 η 0.6 | Passes (≥ 0.9 everywhere) |
|---|---|---|---|---|---|
| `total_queue` (current) | 1.000 | 0.983 | 0.967 | 1.000 | **yes** |
| `total_queue_unique` | 1.000 | 1.000 | 0.917 | 0.983 | yes |
| `served_pressure` | 0.513 | 0.513 | 0.717 | 0.714 | no |
| `pressure_raw` | 0.563 | 0.613 | 0.983 | 0.966 | no |
| `pressure_all` | −0.613 | −0.731 | −0.367 | 0.025 | no |

The per-movement sum is 1.75–1.77 times the unique queue in every cell, but it does not
reorder controllers. So the double count in the reward (decision 0007) is harmless for
training, and `rl.reward.form` stays `total_queue`. P01 and E5 trained on a valid reward.

### Against the plan's wording (AQL in vehicles)

The plan's reward gate v2 (Sec. "Fidelity gate", item 2) states the criterion against −AQL
in **vehicle units**; G01's pre-registration used weight units. Both are in the report.
In vehicles, ρ for `total_queue` is 1.000 / 1.000 / 0.933 / 1.000 (min 0.933, passes), so the
outcome is the same under either wording. (`total_queue_unique` would fail in vehicles on
S2 η 0, ρ = 0.883.) G01 met the plan's size requirement (9 ≥ 7 controllers, 5 ≥ 3 seeds).

### Consequence for the learned baselines (plan rule, declared a priori)

The plan says each learned baseline trains with its published reward if that reward passes
the gate, otherwise with `total_queue`. Every pressure form failed (min ρ ≤ 0.56 in either
unit). So MPLight, PressLight and Advanced-MPLight, whose configs use `pressure_raw`, train
with `total_queue` in E1, and each `rl_baselines.<name>.reward_form` must be changed to
`total_queue` before E1 (applied in `configs/default.yaml` the same day). CoLight already
uses `total_queue`. IPPO uses the HAPLight reward.

## Side finding 1: AQL and ATT rank controllers differently

ρ(−AQL, −ATT) over the 9 controllers is 0.513 (S1, both η), 0.533 (S2 η 0) and
0.748 (S2 η 0.6). Every queue-based reward inherits this: ρ against −ATT is 0.48–0.78. On S1
the main cause is FixedTime. It has the lowest ATT (208.6 s against 229.6 s for
MaxPressure and 232.3 s for GreedyHAP) but the second-highest AQL (72.4 against 55.2 and
57.2). A likely reason, not yet checked: lane Webster gives the dominant arterial through
movements long greens, and through trips are the majority and the longest, so ATT falls
while queues on the minor approaches grow.
`served_pressure` tracks ATT perfectly on S1 (ρ = 1.000) but not AQL.

HAPLight-RL therefore optimises queue length, while E5's selection rule and the main table
use ATT. This does not invalidate anything pre-registered, but the paper should not
present ATT as the quantity the policy optimises. It fits the author's framing
(robustness, gridlock, certificate; decision 0004).

**Author decision (2026-12-15):** E1 reports AQL beside ATT as a primary metric. The E1
pre-registration names both as primary, AQL in weight units and in vehicles (corrected,
decision 0007), each its own (scenario, metric) Holm family as the plan's statistics section
specifies, with gridlock counts beside every ATT column.

## Side finding 2: ATT is censored in gridlocked episodes

ATT counts only finished trips, from their actual insertion. Checked on S1, seeds
7000–7002, η 0:

- Episodes without gridlock: mean insertion delay 0.5 s (95th percentile 0.9 s) for every
  controller, at equal throughput. FixedTime's lower ATT there (207–215 s against
  230–237 s for GreedyHAP) is real, so decision 0006's S1 comparison stands.
- FixedTime seed 7000 gridlocked. At the end 938 vehicles were still in the network and 63
  not yet inserted; 2455 trips finished against about 3345 for the other controllers. Its
  ATT of 207.6 s describes only the vehicles that got through.

Gridlock is reported separately everywhere and E5's eligibility rule counts gridlocks, so no
pre-registered rule depends on the censored ATT. For E1 and E4 tables, ATT should be shown
with the gridlock count and medians (as the plan's statistics section already requires), not
as a mean over gridlocked episodes.
