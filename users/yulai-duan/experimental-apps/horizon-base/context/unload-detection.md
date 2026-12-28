# E3 · Can an IMU warning detect loss of tire load?

Yulai Duan · December 27, 2026 · Offline V4 experiment based on `f9b7f4e`

**Reserve an independent tire load reference for the first corner rig.** During a slow simulated load transfer the front-left tire stayed unloaded for 51 consecutive control samples, about 255 ms. Neither the acceleration warning nor the [static hip estimate](load-probe.md) identified the loss. Keep unknown support inhibited. The experiment supplies no controller inputs or physical outputs.

## A sustained loss and three short interruptions

After one second at neutral, the [simulation](../unload_detection.py) applied a separate upward force at the front-left wheel centre. Within the next second it waited 100 ms, increased the force to 200 N over 300 ms, held it for 100 ms and removed it over 300 ms. This is a synthetic change of support path. It represents a wheel carried by another support while its tire leaves the ground. The force is an experiment input only.

With both 1 and 0.5 ms integration the tire load first fell to 1 N or less at 375 ms. The other three tires remained loaded. The static estimate stayed above 137 N because the hip still reacted against the external support. The first acceleration warning came 255 or 260 ms after loss began, at or just after recontact. Slow redistribution can leave little sudden change in the chassis acceleration.

For comparison, replaying the original [control exercises](../exercise.py) reproduced all three support vetoes. Forces in the table are at adjacent **physics** samples. The gap is the minimum tire distance to the modeled floor or strip at the veto.

| Case | Step | Wheel and tick | Before → at → after (N) | Gap (µm) |
|---|---:|---|---:|---:|
| Turn | 1 ms | FR 92 | 162.74 → 0 → 185.82 | 5.87 |
| Strip | 1 ms | FL 273 | 183.57 → 0 → 217.54 | 1.26 |
| Strip | 0.5 ms | FL 289 | 167.59 → 0 → 182.70 | 1.34 |

Each gap occupied one sample in its 20 ms window. Replay used the original commands including the simulator's neutral response to a veto. It evaluated a copy of the state before each torque refresh and checked the 5 ms loads against the original trace. The turn completed at 0.5 ms without a veto. These model-sensitive interruptions give no measured tire separation or required sensor rate for the physical robot.

## Screening the warning

For each pair of consecutive 200 Hz accelerometer samples, flag the whole body when the magnitude of the change in specific force reaches the threshold. Only the three acceleration axes enter the warning. A coincident flag cannot identify which tire unloaded or predict the next sample. Contact labels come from MuJoCo for scoring. The simulated IMU has ideal timing and bandwidth unless disturbed as indicated. Actual access to synchronized accelerometer data is unconfirmed.

| Diagnostic | Missed ticks out of 3 | False warning ticks out of 2,566 loaded |
|---|---:|---:|
| Static estimate ≤1 N at any wheel | 3 | 0 |
| Change ≥0.25 m/s² | 0 | 12 |
| Change ≥0.50 m/s² | 2 | 10 |
| Change ≥1.00 m/s² | 3 | 6 |
| 0.25 m/s² with 0.05 m/s² RMS Gaussian noise per axis | 1 | 23 |
| 0.25 m/s² delayed 5 ms | 3 | 12 |

The eight runs use the [original scoring windows](load-probe.md) for stand, pulse, turn and strip at both resolutions. The 12 false flags occurred during pulse (4) and strip (8). The slow transfer is a separate challenge. Thresholds are exploratory and the noise uses seed 7 per trace. Counts from these short, related simulations do not establish field performance.

## What to measure before assembly

Keep access for a synchronized load measurement **under the tire**, plus a separate axle displacement reference, encoder, torque and IMU recordings. Compare gradual support transfers with faster disturbances and loaded controls. Measure channel delay, bandwidth, noise near zero, timestamps and recontact before deciding whether the robot needs permanent load sensing. An axle force measurement alone can include other support paths.

A hypothetical channel samples the normal force with a 10 N comparison threshold, 1 ms transport delay and either instantaneous response or a first-order 1 ms time constant. All integer physics-step sampling phases are evaluated. With a 1 ms response none of the three brief gaps registered. Even instantaneous sensing delivered no indication strictly before recovery. A separate 180 → 0 → 180 N synthetic trace held zero for 20 ms on a 0.5 ms grid. With 1 ms response the first low readings arrived **4–8.5 ms** after onset at 200 Hz and **4–4.5 ms** at 1 kHz across the sampled phases. Controller polling and decision time would add delay. These are illustrative models with no instrument calibration.

Run `python -B unload_detection.py` for JSON and `python -B test_unload_detection.py` for [six checks](../test_unload_detection.py). Both ran successfully with Python 3.11, NumPy 2.4.6 and MuJoCo 3.14.0. No device or CAD update is needed.
