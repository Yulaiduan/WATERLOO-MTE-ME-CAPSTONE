# C1 · Matched standing control

Yulai Duan with Codex · 2026-12-27 · Offline V4 experiment based on `7f2a00e`

**Keep the bounded [C LQR](../base.c) as the reference.** In six paired tests the model predictive controller (MPC) reached the recovery threshold on the same tick as LQR. Its nominal peak tilt was 0.0027° lower. Halving the integration step changed each controller's peak by about 0.0051°. The difference between controllers is too small here to justify the extra computation.

## What changed in the simulation

Each run started from the same [V4 pose](../sim/model/fixture.json) on level ground. The neutral goal opened at 0.200 s. From 0.240 s, the controller held zero speed, yaw rate and height offset with 25 Hz renewals. A world-frame pitch and roll moment acted from 0.500 to 0.650 s. Only the listed condition changed from the nominal 85 and 55 N·m pulse with 1 ms integration, zero delay and zero actuator lag.

| Condition | LQR peak | MPC peak | Recovery, both | Hip limit ticks, both |
| --- | ---: | ---: | ---: | ---: |
| Nominal | 3.2282° | 3.2255° | 395 ms | 45 |
| 30 and 20 N·m | 0.7249° | 0.7249° | 160 ms | 0 |
| −85 and −55 N·m | 3.2251° | 3.2239° | 395 ms | 45 |
| 0.5 ms integration | 3.2333° | 3.2306° | 395 ms | 45 |
| 5 ms command delay | 3.3264° | 3.3236° | 395 ms | 45 |
| 10 ms actuator lag | 3.5438° | 3.5389° | 390 ms | 48 |

Peak tilt is the largest angle between chassis up and vertical sampled every 5 ms over 3 s. Recovery starts at pulse removal and ends when tilt stays within 0.5° through the end, with at least 200 ms left to confirm it. A hip limit tick means at least one requested hip reached ±4° about 150°. Each trial had 552 active ticks. No actuator torque limit was reached. The 10 ms lag raised peak tilt despite crossing the recovery threshold one tick earlier.

## Why the comparison is matched

1. The [comparison](../compare_controls.py) recorded 600 sensor frames and goals from each C run. A fresh C loop reproduced every decision byte for byte. MPC used the same six validated state values on the 552 active frames. In the nominal replay, a single hip target differed by as much as 0.5134°. With the small pulse the largest difference was 0.000014°.
2. The [standalone MPC](../sim/controllers.py) predicts ten 20 ms intervals. C1 uses its box-constrained solver with forty 5 ms intervals to keep the same 200 ms lookahead. It uses the LQR state and input weights, the LQR terminal cost and the same 5 ms dynamics. Without active bounds, the first optimal move agrees with LQR. At the limits, MPC can adjust other hips as it plans ahead. Neither controller sees future disturbances.
3. The two independent [closed loops](../sim/plant.py) used the same seed, ideal synchronous feedback and instantaneous support check. Both used the C validity checks. MPC replaced only the four active hip targets, rounded to the same float precision. Each controller then saw the motion its own commands produced. A veto after enable or a failed solve ends the trial without a recovery score. No veto or failed solve occurred in these runs.

## Timing and reproduction

Host wall time covered the C call, Python bridge and hip conversion. The MPC path also ran the Python solver after the C validation and reference calculation. Setup, sensor acquisition, plant stepping and logging were excluded. The nominal 99th percentile was 6.7 µs for C LQR and 326.9 µs for the combined MPC path on one macOS arm64 run. No call out of 3,312 active calls per path reached the 5 ms release deadline or exceeded 2 ms, the [IMU age limit](supervisor.md) assuming a brand-new sample. The constrained solves took up to 34 iterations. These times vary by host and load. Timing was counted separately and never changed simulated recovery.

From the [app environment](../README.md), run the following commands.

```sh
python -B design.py --check
python -B test_compare_controls.py
python -B compare_controls.py
```

Seven [tests](../test_compare_controls.py) passed with Python 3.11.16, NumPy 2.4.6, MuJoCo 3.14.0 and seed 7. Ignored `results/c1/` contains twelve tick traces and `summary.json`. The [calibration](../sim/calibration.json) is provisional. No board timing, physical support detection, loaded actuator response or hardware operation was tested. Measure loaded lag and end-to-end delay before revisiting the choice. Each delay changed peak tilt more than switching controllers did.
