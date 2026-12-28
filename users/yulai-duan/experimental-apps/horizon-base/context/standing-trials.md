# Supported standing with delay and preload error

Yulai Duan with Codex · December 27, 2026 · Offline V4 experiment based on `65873b4`

**Keep the bounded C LQR for the next comparison.** With 2 ms of command delay and a 150 N disturbance, the model recovered absolute height and tilt 550 ms after the upward-step pulse and 590 ms after the downward-step pulse. Adding 10 ms of actuator lag extended the first recovery to 740 ms. Measure the loaded drive response and the starting height before tuning gains.

## What changed

The [standing trials](../standing_trials.py) reuse the [height and leveling sequence](combined-control.md) and [C guards](../base.c). Each run starts on level ground with zero speed and yaw. The goals are 0, +4, 0, −4 and 0 mm for 1.2 s each. Downward pulses act at the front-left and rear-right hip pivots for the first 150 ms of the two nonzero holds. Contact forces still supply the original 5 ms simulation support check. The controller never receives world height.

- The simulated servo receives the slewed target through a fixed delay queue at the physics step. The optional first-order motor lag acts separately. The 2 ms delay is a sensitivity input. No CAN timing or drive response was measured.
- A fixed torque bias shifts spring assistance at each hip while preserving its local slope. This represents a possible preload error near ride. It differs from scaling the full spring curve in the [previous comparison](combined-control.md).
- The experimental MPC uses the same 40 predictions at 5 ms spacing and ±4° target limit. Each prediction also requires `|torque| / stall + |hip rate| / free speed ≤ 1`. The first step uses the validated hip measurements. Later steps reconstruct hip angles and rates from the six-state [rolling model](../sim/controllers.py). The assumed torque is the proportional and damping request before slew or lag. The optimization knows the selected torque scale, with no preview of the pulse or compensation for transport, preload error, lag or contact dynamics.
- An active-set solver enforces the four signed inequalities per hip and interval. Solver failure vetoes the request without substituting LQR. The nonlinear [plant](../sim/plant.py) independently enforces its own motor limits between control ticks.

## Matched results

Recovery requires tilt within 0.5° and world height within 0.5 mm of the reset datum (446.30 mm) plus the command, continuously through the final sample with at least 200 ms of confirmation. Times below are milliseconds after pulse removal for **raise / lower**. Each row uses 2 ms transport except the first. Other assumptions are nominal unless shown. The last column counts time when any requested servo torque exceeded its modeled speed-dependent limit before lag, once per integration step across the whole sequence.

| Case at 1 ms integration | C LQR recovery | MPC recovery | Peak tilt, C / MPC (°) | Time above limit, C / MPC (ms) |
|---|---:|---:|---:|---:|
| Zero delay | 555 / 590 | 555 / 590 | 1.512 / 1.477 | 0 / 0 |
| Transport only | 550 / 590 | 550 / 585 | 1.530 / 1.493 | 0 / 0 |
| 10 ms actuator lag | 740 / 560 | 735 / 555 | 1.656 / 1.608 | 0 / 0 |
| 4 N·m less assist per hip | Neither | Neither | 1.580 / 1.537 | 0 / 0 |
| 4 N·m more assist per hip | Neither | Neither | 1.481 / 1.450 | 0 / 0 |
| 50% hip torque | 570 / 610 | 560 / 600 | 1.695 / 1.615 | 315 / 157 |
| 50% hip torque and 10 ms lag | 765 / 760 | 755 / 575 | 1.865 / 1.771 | 353 / 173 |

Repeating all nine profiles with 0.5 ms integration changed the reported recovery times by at most 5 ms. With transport only, C LQR reached +3.98 and −4.06 mm relative to the first loaded neutral. The two neutral returns met the absolute criterion 410 and 210 ms after the zero commands at 1 ms integration. With 4 N·m less assistance, initial height shifted −4.58 mm. A subsequent rise of 4.02 mm still left the chassis 4.56 mm below target. Both preload offsets missed the absolute criterion on all five holds.

At half torque, the MPC constraint reduced saturation time by roughly half. The remaining saturation reflects the difference between the prediction and the delayed, rate-limited plant. The apparent 185 ms advantage on the downward step with lag depends on the chosen tolerance. LQR first entered the band at 585 ms but rebounded to 0.522 mm error. MPC reached the band at 575 ms and rebounded to 0.493 mm. That 0.029 mm difference calls for a gauge uncertainty check before ranking controllers.

## Interrupted runs and timing

Of 36 trials, 28 completed. Eight ended without **any** recovery scores.

- With a 400 N pulse, the C loop vetoed support at 1.325 s. MPC reached the solver iteration limit at 1.340 s. Both resolutions gave these outcomes. This does not show that the optimization problem was infeasible or establish a safe load.
- With a missing feedback sample 150 ms into the lowering step, the existing C IMU validity check stopped both laws at 3.750 s. No subsequent request was evaluated.

Host timing includes the C bridge and, for MPC, the Python solve. With transport only and 1 ms integration, the 99th percentile was 2.4 µs for C LQR and 370 µs for the MPC path on one macOS arm64 run. During the 400 N overload, 10 of 221 MPC calls exceeded the 5 ms period, with a peak of 15.16 ms. Host times vary with machine load. Timing is recorded separately and does not advance the simulated clock. These are offline comparisons only. An embedded implementation, actual support sensing and physical stopping remain open.

## Reproduce

From the [app folder](../README.md), use Python 3.11, NumPy 2.4.6, MuJoCo 3.14.0 and the C11 host compiler. The script writes per-tick CSV files and `summary.json` to `results/standing/` with seed 7. All 14 tests passed. The [new tests](../test_standing_trials.py) check delay, reference equivalence, the torque and speed inequalities by forward rollout, preload bias, both integration steps and vetoes.

```sh
python -B standing_trials.py
python -B -m unittest test_standing_trials test_combined_control
```
