# E10 — Deployability: pre-registration

Fixed 2026-12-16, before the final measurement (a dry run with random weights on S1 was used
only to test the scripts). Plan reference: E10 ("ONNX CPU latency, parameter count, sensing
bytes per Δt"); excluded-alternatives note ("the 23.6k-parameter shared policy is a selling
point; keep it and report edge latency via ONNX on CPU").

## What is measured

Per scenario S1–S3, one episode of HAPLight-RL with the Certified Action Set at E1's
operating point (E1 checkpoint, training seed 0; η = 0.6; test seed 2000; 300 decisions):

1. **Parameter count** of the shared policy; must equal `rl.net.expected_param_count`.
2. **In-situ latency** (`scripts/deployability.py`, torch eager, CPU, one thread): per
   intersection policy forward pass (median, p90, p99) and the CAS mask per decision.
3. **ONNX** (`vision/onnx_check.py`): the actor exported per (movements, phases) shape,
   ONNX Runtime CPU, one intra-op and one inter-op thread; median and p99 over 2,000 runs on a
   recorded observation; graph size in bytes.
4. **Sensing payload per decision and intersection:** 3 float32 weight estimates per
   movement (queued, approaching, downstream) plus one float32 aggregate pressure per
   neighbour message (`rl.obs.n_neighbours`). Fixed in the script before measuring.

## Acceptance (pass/fail, not hypotheses)

- Parameter count equals `rl.net.expected_param_count` (23,650).
- ONNX Runtime reproduces the recorded torch logits on 50 decisions × all intersections per
  scenario: max absolute difference on unmasked phases ≤ 1e-4 and argmax agreement 100 %.
- Real-time margin: CAS mask plus ONNX forward pass, p99 per intersection, below 1 % of the
  decision interval Δt (`signal.decision_interval_s`, 5 s → 50 ms).

A failure is reported as such; the export is not altered to pass.

## Reporting

One table: parameters, ONNX graph size, latency (torch eager and ONNX Runtime, median and p99),
CAS time, payload bytes per Δt, per scenario. Hardware stated (the laptop CPU, one thread).
No embedded board is available; the text says so and does not claim a specific edge device.

## Conditions

Run with no other job on the machine (timings are wall-clock). Same machine, same session for
all three scenarios.
