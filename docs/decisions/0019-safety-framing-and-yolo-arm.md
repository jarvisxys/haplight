# 0019 — Safety framing after D05/D06; YOLOv11-X as a second measured arm in E3

Date: 2026-12-16. Status: decided by the author (2026-12-16, morning: "go with the
recommended safety framing and add YOLO to E3"). Context: decisions 0016, 0017, 0018.

## 1. Safety framing (option A, with C as a secondary E4 metric)

D05 and D06 found no deadlock in 810 stress episodes for any method on the protected nets
(0018). The paper's safety pillar is therefore framed as:

- **the certified guarantee** (theory, `docs/theory/cas_stability.md`), as the main safety
  claim;
- **"no deadlock observed"** in every E4 cell, reported with Wilson 95 % upper bounds per
  cell and pooled; H6 and the stress half of H4 are reported as not testable as
  deadlock-rate comparisons on these nets (pilot rules, 0016/0018);
- **a graded spillback metric** as a pre-registered secondary E4 outcome (below), so that
  storage awareness and the CAS can still be compared on how close each method brings
  the network to blocking;
- entry backlog (unserved demand), AQL and the storage barrier's activation rate, as
  already planned.

Paper text follows after the experiments (no `paper/*.tex` edits while runs are open).

### Spillback share (definition, fixed before any comparison between methods)

After each decision interval, each lane of every signal-to-signal link (an edge that is
both an incoming and an outgoing edge of controlled intersections) is checked. It counts
as **spilled back** when a halted vehicle (speed < `evaluation.spillback_halt_speed_mps`
= 0.1 m/s, SUMO's halting threshold) has its front within `evaluation.spillback_dist_m`
= 10 m of the lane's upstream end, so the queue reaches the upstream junction and the
next vehicle cannot enter. The incident car is excluded. Per episode, the spillback share
is the fraction of (lane x decision) samples that are spilled back.

- Code: `HAPLightEnv(measure_spillback=True)`, `spillback_share()`,
  `spillback_counts()`; off by default, so no existing run changes. Tests:
  `tests/test_spillback.py` (lane set = signal-to-signal lanes; a vehicle stopped at the
  upstream end is counted at every decision it is there; off gives NaN).
- `scripts/deadlock_pilot.py` now records `spillback_share` per episode.
- The 10 m threshold: a car's front at 10 m leaves at most 5 m behind it, less than a car
  plus its minimum gap (7.5 m), so the next car cannot enter that lane.
- A smoke run on pilot seeds (D07, seed 7000, v/c 0.95 and 1.20, all methods, 30
  episodes, `D:\haplight-data\runs\D07_spillback_smoke`) checks that the metric is not
  degenerate and measures its cost. It is not used for any test.

**D07 outcome (2026-12-16).** Measuring changes nothing else: all 30 ATTs equal D05's for
the same (scenario, level, seed, method), and the run took no longer (about 120 s per
episode per worker). But the metric is close to degenerate on these nets:

| scenario, v/c | CABP | FixedTime | GreedyHAP | GreedyHAP-SA | MaxPressure |
|---|---|---|---|---|---|
| S1 0.95 | 0 | 0 | 0.0001 | 0.0001 | 0 |
| S1 1.20 | 0 | 0 | 0 | 0 | 0 |
| S2 0.95 | 0 | 0.0007 | 0 | 0 | 0 |
| S2 1.20 | 0.0002 | 0.0011 | 0.0001 | 0.0001 | 0.0001 |
| S3 0.95 | 0 | 0 | 0 | 0 | 0 |
| S3 1.20 | 0 | 0.0163 | 0 | 0 | 0 |

Queues almost never reach the upstream junction on the internal links (271-1,325 m); only
FixedTime on S3 at v/c 1.20 shows any. This agrees with D05/D06: the stress backs up at the
network's entries, not inside it.

**Consequence (agent decision, for the author to confirm or reverse before the E4 tag).** A
signed-rank test between the adaptive methods on an outcome that is zero in nearly every
episode has no power, and a threshold-free substitute (how far queues reach up a link)
would duplicate AQL. So E4 **reports** the spillback share per cell and method, with the
paired mean difference and its 95 % bootstrap interval (`evaluation.bootstrap_resamples`)
for GreedyHAP-SA vs MaxPressure and vs GreedyHAP and for the CAS policy vs the
unconstrained one if it joins, but runs **no hypothesis test** on it. In the paper it
supports "no blocking observed" beside the deadlock upper bounds. The definition and the
thresholds above are unchanged.

## 2. E3: YOLOv11-X as a second measured arm (options a + d)

E3 keeps the RT-DETRv2-X arm (`sensing.kernel: empirical`) as pre-drafted and adds the
YOLOv11-X kernel as a **secondary** measured arm (`sensing.kernel: empirical_yolov11x`).
The two detectors have similar misclassification but very different miss rates (RT-DETR
3.7-6.9 %, YOLO 20-36 %, synthetic η about 0.1-0.2 and 0.6-1.0), so the measured arms
cover the synthetic grid without a constructed stress. The confidence threshold (0.5)
is part of the condition. The small-box tercile kernel stays a report-only sensitivity.

- Values: `sensing.empirical_yolov11x` in `configs/default.yaml`, copied by
  `scripts/apply_uvh26_kernel.py --key empirical_yolov11x` from
  `D:\haplight-data\runs\E03_uvh26\yolov11_x\kernel\kernel.json` (sha256 in the config),
  no fallback rows. The default stays `kernel: synthetic`.
- `src/sensing.py` selects `empirical_<name>` blocks by key
  (`tests/test_sensing_kernel.py::test_named_empirical_kernel`).
