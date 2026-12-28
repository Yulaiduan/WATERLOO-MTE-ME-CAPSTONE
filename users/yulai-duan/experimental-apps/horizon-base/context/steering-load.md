# Which tires reach the friction limit?

Yulai Duan · December 28, 2026 · Offline V4 steering

**The baseline turn stays well inside the friction limit.** The front tires peaked at 69.5% of their modeled capacity and the rear at 59.7% over the scored second. Changing only MuJoCo's tangential impedance ratio from 1 to 4 reduced achieved yaw from 2.05% to 0.53% of the request. The result depends on how the contact solver permits small movements under load. Fitting a friction coefficient to that yaw rate alone would confound contact compliance with available grip.

## Load and torque

The [contact probe](../steering_load.py) samples the [matched turn](steering-isolation.md) at 200 Hz over [1, 2) s. The request is 0.24 m/s with ±0.40 rad/s yaw, gain 12 N·m·s/rad, longitudinal friction 0.70. Means below are for the left turn at 0.5 ms, lateral friction 0.70 and the default impedance ratio of 1. Forces act on each wheel. Positive spin rolls the wheel forward.

| Wheel | Normal force (N) | Forward force (N) | Left force (N) | Contact torque about spin axis (N·m) |
|---|---:|---:|---:|---:|
| Front left | 180.90 | −64.98 | −59.34 | +9.74 |
| Front right | 181.04 | +64.85 | −59.34 | −9.72 |
| Rear left | 213.38 | −65.19 | +59.44 | +9.77 |
| Rear right | 213.52 | +65.06 | +59.44 | −9.75 |

The front and rear carry similar tangential forces. Each front wheel carries about 33 N less normal load, so it reaches the limit sooner as lateral friction falls. The forward forces produce +82.97 N·m of yaw about the chassis origin and the lateral forces produce −82.97 N·m. The signs reverse for right turns. These moments are rounded means through a steady part of the maneuver.

## Separating the contact settings

For each loaded contact, utilization is `hypot(F_forward / μ_forward, F_left / μ_left) / F_normal`. The limit column counts the fraction of the 200 samples at or above 99.9% utilization. The solver setting `impratio` changes tangential impedance relative to normal impedance while holding both friction coefficients fixed.

| Lateral friction | Impedance ratio | Yaw delivered | Mean absolute lateral slip (mm/s) | Front at limit, left / right | Rear at limit, left / right |
|---|---:|---:|---:|---:|---:|
| 0.700 | 1 | 2.05% | 2.87 | 0% / 0% | 0% / 0% |
| 0.700 | 4 | 0.53% | 0.74 | 0% / 0% | 0% / 0% |
| 0.525 | 1 | 3.59% | 5.02 | 0% / 0% | 0% / 0% |
| 0.525 | 4 | 0.94% | 1.31 | 0% / 0% | 0% / 0% |
| 0.350 | 1 | 7.98% | 11.15 | 100% / 97% | 0% / 0% |
| 0.350 | 4 | Support veto | — | — | — |
| 0.070 | 1 | 76.86% | 107.37 | 100% / 100% | 100% / 100% |
| 0.070 | 4 | 76.87% | 107.39 | 100% / 100% | 100% / 100% |

Lowering lateral friction from 0.70 to 0.525 increased the observed lateral-to-longitudinal constraint regularization ratio (`efc_R`) from 1 to 1.78. Both cases stayed below the limit throughout the scored interval. At the deliberately extreme 0.07 coefficient all contacts reached the limit and changing impedance had little effect. No tire measurement supports choosing any of these values for the robot.

**Next measurement.** Record normal load and lateral force against independently tracked lateral velocity at the front and rear loads on the same surface. Include the low-slip region and the transition to sliding. Measure loaded rolling radius, wheel speed and drive torque on the same clock. Use separate mirrored turns to check the fitted response before revisiting drive gain. The simulated loads give comparison points only.

## Checks and limits

Run `python -B steering_load.py` and `python -B -m unittest -v test_steering_load test_steering_isolation` from the [app folder](../README.md). The [tests](../test_steering_load.py) cover sign reversal, load utilization, sensitivity to the contact settings and support vetoes.

The sweep used MuJoCo 3.14.0, NumPy 2.4.6 and seed 7. The initial probe conflicted with the sensor queue, and an early test referenced an obsolete slip field. After separating probe storage and checking the existing slip field, all ten tests passed.

Of 32 trials at 0.5 and 1 ms, 30 finished without a veto. No drive torque clipped. At lateral friction 0.35 and ratio 4, both directions lost support at 0.470 s at 0.5 ms but passed at 1 ms. Treat that combination as unresolved. For pairs that finished at both steps, the change in yaw tracking was under 0.001 percentage points. Each scored tick cross-checks the two yaw moments against the original drive trace and projects the full point force through each spin Jacobian to check the solver's wheel reaction. These checks establish internal consistency only.
