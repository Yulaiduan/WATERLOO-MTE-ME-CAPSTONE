# D2 · Wheel speed control under tire load

Yulai Duan · 2026-12-27 · Offline V4 experiment based on `f1760fb`

**Keep the [D1 baseline](drivetrain.md).** The best nominal result here was 1.95° of the requested 47.67°. The higher wheel-speed difference came with greater tire slip and torque. All 52 turn trials failed at least one check. All 24 straight trials passed the provisional checks.

## Results

The C loop requests 0.24 m/s forward and either zero or ±0.40 rad/s from 0.24 to 2.32 s, then zero through 3 s. Headings below are absolute values for mirrored turns. The other columns use 0.5 ms integration. Wheel speed difference, per-wheel torque magnitude and contact slip magnitude are means from 1 to 2 s.

| Drive | Heading at 1 ms | Heading at 0.5 ms | Speed difference, m/s | Mean / peak torque, N·m | Longitudinal / lateral slip, mm/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original P | Veto at 0.460 s | 1.516° | 0.0172 | 9.52 / 13.39 | 4.70 / 4.27 |
| Ramp only | 1.386° | 1.386° | 0.0172 | 9.52 / 13.13 | 4.70 / 4.27 |
| Ramp and outer PI | 1.946° | 1.951° | 0.0244 | 10.03 / 13.62 | 6.68 / 6.07 |
| Ramp and torque PI | Veto at 0.615 s | 1.934° | 0.0244 | 10.03 / 13.12 | 6.68 / 6.07 |

The request was 0.2552 m/s right minus left for a left turn. Outer PI delivered 9.6% of that gap, up from 6.7%. Peak wheel speed excess above the slower wheel's command was 0.118 m/s versus 0.121 m/s originally. Heading never overshot the goal. Simulated chassis displacement after commanding zero grew from 29.5 to 30.3 mm, with an additional 0.106° of turn. A normal command to stop does not test a physical emergency stop. On the straight profile the same correction increased mean speed from 0.2393 to 0.2439 m/s against 0.2400 m/s requested.

All controllers kept the original instantaneous support check. Every lower-friction turn (0.5 versus 0.7) triggered a support veto. With 10 ms actuator lag, outer PI lost support at 0.635 s for the 1 ms step but completed at 0.5 ms. Both adjacent correction caps (0.005 and 0.020 m/s) caused vetoes at both steps in extra left-turn trials. The selected cap is exploratory and sensitive to contact modelling.

## What changed

- **Ramp only** limits the external reference to 1 m/s² during motion. A zero request immediately clears the external reference. The original 2 m/s² plant slew and torque-speed limits remain in force for all cases.
- **Outer PI** adjusts the ramped speed every 5 ms using wheel feedback, with proportional gain 0.02 and integral gain 1/s. The integral and correction are bounded by ±0.010 m/s and remaining headroom inside ±0.55 m/s. A veto or zero request clears the accumulated error.
- **Torque PI** is a separate drive-model hypothesis. It adds an integral term of 12 N·m/rad to the existing proportional speed regulator with 12 N·m·s/rad gain. It integrates at the physics step, limits integral torque to ±0.8 N·m and available torque headroom, and resets on zero or veto. Zero integral gain reproduced the original positions and torques exactly on test traces with and without lag. Actual motor firmware capabilities and sampling rate are unknown.

The [script](../wheel_control.py) flags any veto and omits interrupted tracking and stop metrics. Other provisional software failures are final heading error above the larger of 2° or 10% of demand, mean absolute wheel error above 0.02 m/s over seconds 1–2, peak wheel speed excess above 0.03 m/s while moving, or any wheel or horizontal chassis speed above 0.02 m/s from 0.5 s after the stop command. These are comparison thresholds only. Thirty trials ended in a veto and 22 completed turns missed heading, wheel-error and excess-speed thresholds.

## Reproduce and confirm

From the [app environment](../README.md), run `python -B wheel_control.py` and `python -B -m unittest -v test_wheel_control`. Verified 76 simulations and seven [tests](../test_wheel_control.py) with seed 7, Python 3.11, NumPy 2.4.6 and MuJoCo 3.14.0. The 72 combinations cover four drive laws, three commands, two steps and three profiles with four additional cap checks. Ignored `results/d2/` contains CSV traces and `summary.json`. Sensor values correspond to tick start, applied torque and slew to the final substep, and peak torque spans the entire trial.

**Inputs needed from Andy** — confirm installed tire OD and loaded rolling radius, track, gearing, rotor-to-wheel signs and whether wheels share a drive. The [V4 fixture](../sim/plant.py) uses 150 mm radius (300 mm OD). Confirm velocity or torque mode, onboard gains, current limits, feedback period and bus delay before selecting a control law. Obtain loaded speed, lateral scrub and support measurements to check the tire and drive models. No physical control was attempted.
