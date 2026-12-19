# 0023 — G02 fidelity gate outcome

Date: 2026-12-19. Pre-registration `experiments/G02_fidelity_gate/prereg.md` (tag
`prereg-G02`), snapshot d213e71, server. Training finished after two interruptions (run log in
the prereg). Both evaluation jobs exited 0 at 05:13 and 05:24 IST. Data pulled to
`D:\haplight-data\runs\server\G02`. Gate tables are in `G02/gate` (`gate.md`, `gate.csv`),
from `analysis.py <root>/manifest.json --out <root>/gate`.

## Result under the pre-registered rule

r = median over 20 held-out files of delay(method) / delay(MaxPressure). The method passes if
r ≤ r_pub + 0.15. A file counts as r = +∞ when the method deadlocks, completes fewer than 95 %
of MaxPressure's trips (stranded), or leaves demand unserved where MaxPressure serves all of it.

| method | grid4x4 r | arterial4x4 r | arterial stranded files | gate |
|---|---|---|---|---|
| MPLight | 0.75 | 0.86 | 0 | **pass** |
| Com-MP (exempt from the learning check, actor fraction 4.6 % / 3.6 %) | 0.92 | 0.86 | 0 | **pass** |
| PressLight | 0.75 | +∞ | 20 (1 deadlock) | fail (arterial) |
| CoLight-variant | 0.76 | +∞ | 20 | fail (arterial) |
| Advanced-MPLight | 0.61 | +∞ | 14 (3 deadlocks) | fail (arterial) |
| IPPO | +∞ (20 stranded) | +∞ (20, 5 deadlocks) | 20 | fail (both) |
| HAPLight-RL (ours, same rule) | 0.42 | +∞ | 20 | fail (arterial) |

Every method passes the learning check (rule 1).

## Diagnosis (rule 4)

Medians over the 20 files. "Backlog" means vehicles still waiting to enter the network at the
end. Each file has 2,484 vehicles on arterial4x4 and 1,520 on grid4x4.

| arterial4x4 | trips done | in network | backlog |
|---|---|---|---|
| MaxPressure | 1,796 | 242 | 449 |
| Com-MP | 1,912 | 165 | 408 |
| MPLight | 1,827 | 179 | 482 |
| CABP | 1,738 | 257 | 492 |
| Advanced-MPLight | 1,690 | 187 | 608 |
| HAPLight-RL | 1,583 | 294 | 614 |
| PressLight | 1,534 | 239 | 716 |
| GreedyHAP | 1,456 | 319 | 713 |
| CoLight-variant | 1,070 | 354 | 1,062 |
| FixedTime | 706 | 470 | 1,306 |
| IPPO | 666 | 298 | 1,492 |

1. **PressLight, Advanced-MPLight and CoLight on arterial4x4: a reward loophole under
   oversaturation, not a port bug.**
   - These three hold vehicles at the network boundary. Advanced-MPLight and PressLight keep
     as few vehicles inside the network as MaxPressure or fewer (187 and 239 against 242),
     but leave 160-270 more vehicles waiting to enter.
   - The study's reward for every learner is `total_queue` (decision 0009). It counts queues
     inside the network and not the insertion backlog, so starving the boundary entries
     raises the return. Advanced-MPLight has the best final training return on the map
     (−234 against MPLight's −284) and still fails on throughput.
   - The same three methods beat MaxPressure clearly on grid4x4, which is not oversaturated
     (r 0.61-0.76, no backlog). So the ports work.
2. **IPPO: a real failure on both maps.**
   - On grid4x4, which has no backlog, it ends with 832 vehicles inside the network against
     MaxPressure's 14 and completes 690 of 1,520 trips. That is a gridlock that the
     deadlock detector does not flag.
   - Its training return barely moves (−55 to −46 against about −28 for the others).
   - **Diagnosis (laptop, from the logs and the code):** IPPO barely learned. Its mean policy
     entropy after 42 iterations is 1.72, close to the uniform value ln 8 = 2.08. MPLight on
     the same map ends at 0.62.
   - The cause is in the design, not a code fault. IPPO trains 16 independent policies
     (`scripts/train_baseline.py main_ippo`), one per intersection, with no parameter
     sharing. Each policy therefore gets 1/16 of the samples a shared policy gets: 8 episodes
     of one intersection per iteration against 8 x 16.
   - At the shared budget of 42 iterations each policy has seen the equivalent of under 3
     shared iterations. Evaluated deterministically (argmax), such a near-uniform policy
     fixes on arbitrary phases and jams the grid.
   - A fix would need about 16 times the budget for IPPO alone, which breaks the equal-budget
     rule (decision 0020). In the code IPPO is described as a parameter-sharing ablation, not
     a literature baseline.
3. **HAPLight-RL on arterial4x4: inherited from the HAP pressure term.**
   - It loses capacity inside the network (294 in network against 242), as GreedyHAP does
     (319, with 1,456 trips). It is not a boundary hold.
   - HAPLight-RL improves on GreedyHAP on trips completed, vehicles in network and backlog.
   - With one vehicle type, HAP differs from MaxPressure only through the area estimator and
     μ (prereg, pre-launch checks).
   - On grid4x4 it is the best controller (r 0.42).

## Open: needs the author (blocks E1's baseline list)

Rule 4 says to fix the port and re-run the gate, or drop the method. For three of the five
failures there is no port to fix: the loophole is in the study's shared reward. The options
and the consequences are stated to the author; the choice will be recorded here.

## Not changed

No config, rule or code has changed. `gate.json` and the prereg stand as tagged.
