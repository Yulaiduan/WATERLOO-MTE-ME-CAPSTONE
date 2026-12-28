# Steering under controlled lateral resistance

Yulai Duan · December 28, 2026 · Offline V4 fixture based on `0ddd6f6`

**Measure loaded wheel response and lateral tire forces before changing the speed loop.** At the same longitudinal friction, raising the wheel velocity gain from 12 to 16 N·m·s/rad increased mean torque by 31% and yaw from 2.05% to 2.70% of the request. Holding the original gain and changing lateral friction from 0.70 to 0.525 increased yaw to 3.59%. The larger response at 0.07 is a deliberately extreme diagnostic. No tire data were fitted.

## Matched experiment

The [probe](../steering_isolation.py) reuses the [D1 command and support checks](drivetrain.md) with the same C loop, 0.24 m/s forward and ±0.40 rad/s yaw request from 0.24 to 2.32 s, then zero through 3 s. Straight runs use zero yaw. The reference turn integrates to 47.67°. The speed difference requested between sides is 0.2552 m/s. Gain acts on the wheel angular speed error inside the simulated drive. Slew limits, speed-dependent torque limits, vertical contact parameters and longitudinal friction (0.70) stay fixed.

The [original V4 comparison](steering-budget.md) uses a pyramidal friction cone. It reaches 3.06% of yaw demand at 0.5 ms and loses support at 1 ms. Here every run uses an **elliptic** cone to keep the isotropic control independent of tangent orientation. Its matched baseline reaches 2.05% at both steps. Use that baseline for the differences below.

| Lateral friction | Drive gain (N·m·s/rad) | Wheel difference delivered | Yaw delivered | Mean absolute wheel torque (N·m) | Mean lateral slip speed (mm/s) | Final heading magnitude (°) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.700 | 12 | 4.52% | 2.05% | 9.75 | 2.87 | 0.979 |
| 0.700 | 16 | 5.93% | 2.70% | 12.80 | 3.77 | 1.316 |
| 0.525 | 12 | 6.02% | 3.59% | 9.59 | 5.02 | 1.714 |
| 0.525 | 16 | Veto | — | — | — | — |
| 0.350 | 12 | 10.38% | 7.98% | 9.15 | 11.15 | 4.051 |
| 0.350 | 16 | Veto | — | — | — | — |
| 0.070 | 12 | 77.83% | 76.86% | 2.26 | 107.37 | 36.412 |
| 0.070 | 16 | 83.36% | 82.33% | 2.27 | 115.01 | 39.078 |

Table values use 0.5 ms physics. Tracking and mean magnitudes use the same 200 samples over [1, 2) s. Yaw uses unwrapped heading at the endpoints. The final heading is the last tick observation at 2.995 s. Mirrored requests reverse the turn. No wheel torque clipped. Both intermediate friction settings triggered the support veto at gain 16 in both directions at both steps. Eight interrupted runs receive no score. For matched runs that finished, halving the physics step from 1 to 0.5 ms changed the final heading by at most 0.0027°. The 16 straight runs averaged 0.23930–0.23945 m/s with negligible yaw.

## Why tracking and slip move together

At gain 12, reducing lateral friction from 0.70 to 0.07 reduced the opposing lateral moment from 82.97 to 19.17 N·m. The contact points slid farther sideways while mean absolute longitudinal slip fell from 3.14 to about 1.18 mm/s. The isolated wheel reference was unchanged. Lower resisting torque let the loaded wheels follow the same speed command more closely. This explains how the tire model can cause a large wheel speed deficit even when the motors have torque headroom. Changing lateral friction also changes the contact solver's tangential compliance. These runs cannot identify the real tire or assign independent shares of the shortfall.

**Next comparison.** Use the [first corner](corner-fit.md) to check signs and loaded rolling radius. Compare commanded speed, actual rim speed and drive torque at several measured loads. In reviewed straight and mirrored rolling tests, record an independent chassis heading and wheel paths on the same surface. Fit the drive response first, then compare measured lateral scrub and yaw against a separate run. Keep the existing controller until these inputs are available.

## Reproduce

From the [app folder](../README.md), run `python -B steering_isolation.py` for 48 JSON records and `python -B -m unittest -v test_steering_isolation test_drive_probe test_steering_budget` for 15 checks. Python 3.11, NumPy 2.4.6, MuJoCo 3.14.0, seed 7. No file or device output is required.

The diagnostic aligns floor tangents with horizontal forward and left at every substep. After adjusting the lateral coefficient, it rebuilds constraints, island data and projection before the velocity solve. Omitting the island rebuild in an exploratory run produced forces outside the intended ellipse. The script now checks the force ellipse at each solve, including the 200 Hz support observations. [Tests](../test_steering_isolation.py) compare the isotropic limit against the untouched elliptic drive probe, check the force response, straight and mirrored runs and the loss-of-support veto. The custom solve is confined to this flat, zero-delay experiment.
