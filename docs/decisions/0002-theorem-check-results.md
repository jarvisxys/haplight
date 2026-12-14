# 0002 — Numerical check of the CAS stability statement (experiment T)

Date: 2026-12-15. Status: evidence recorded; supports plan C3. No paper edits made.

## Run

`scripts/theorem_check.py --T 100000` (commit `3f411cf`, laptop), store-and-forward simulator
`src/sfsim.py`. Two topologies: an isolated two-phase intersection (two movements per phase,
no routing) and a three-intersection corridor with 70 % through routing (S1-like). Loads
0.5–1.1 (max over intersections), C ∈ {0, 100, 200, 400, 800}, γ ∈ {0, 0.3}, policies greedy
max-pressure, adversarial CAS (minimum-pressure phase inside the CAS) and random CAS, seeds 0–4;
1,470 runs. Heterogeneous arrivals (vehicle weights 0.5/1/3 with probabilities 0.5/0.35/0.15).
Outputs: `D:\haplight-data\runs\results\theory\T_20261215\` (`grid.csv`, `manifest.json`,
`theorem_check.png`).

## Results

- **Stable inside, divergent outside.** Every run with load < 1 had a total-queue growth slope
  of at most 0.0033 per slot over the second half; every run with load > 1 grew (min slope
  0.049 at load 1.02, about 0.8 at 1.1 isolated). Identical for greedy, adversarial CAS and
  random CAS, with and without routing.
- **Measured vs predicted bound** (isolated, adversarial CAS, γ = 0): all below
  (B0 + N C)/ε; the largest ratio is 0.22 (load 0.5, C = 800). Example, load 0.8: measured
  16 / 37 / 62 / 111 / 211 for C = 0 / 100 / 200 / 400 / 800, bound 267 / 517 / 767 / 1267 / 2267.
- **Cost of C.** The measured time-average queue grows linearly in C with slope ≈ 0.25 ≈ 1/μ
  (μ = 4) at every load from 0.5 to 0.95, while the bound's slope is 1/ε, which grows as the
  load approaches 1 (from 1.0 at load 0.5 to 10 at 0.95). The adversary can hold a queue gap of
  about C/μ before the CAS forces service, which explains the measured slope.
- **γ.** With γ = 0.3, adversarial CAS stayed stable at loads 0.8–0.95, i.e. outside
  (1 − γ)Λ. (1 − γ)Λ is sufficient but was not shown to be tight in these instances.

## Implications (for the paper, to be written later)

- The appendix figure for experiment T can come from `theorem_check.png` (regenerate from
  `grid.csv` with `report.py` when it exists).
- The theorem's bound is conservative by 4–45× here; the empirical C-cost ≈ C/μ_min is a
  useful, honest companion statement ("the guarantee costs little in practice").
- Not covered: the routing case has no closed-form bound check (proof obligation P2), g_min
  holds (P3) and clearance loss (P4) are not modelled in sfsim.
