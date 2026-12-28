# Steering from wheel request to chassis heading

Yulai Duan · 2026-12-27 · V4 simulation at `f9b7f4e`

**The fixture delivered 6.74% of the requested wheel speed difference.** Chassis yaw then reached 45.33% of the yaw inferred from those wheel speeds. Together these give **3.06% of the commanded yaw rate** over seconds 1–2. These ratios describe successive observations. The tire forces and wheel speed error interact, so the two losses cannot be assigned to independent causes.

| Measured over the same second | Left | Right | Straight |
|---|---:|---:|---:|
| Requested yaw (rad/s) | +0.40000 | −0.40000 | 0 |
| Requested right minus left wheel speed (m/s) | +0.25520 | −0.25520 | 0 |
| Delivered right minus left wheel speed (m/s) | +0.01721 | −0.01721 | ≈0 |
| Delivered difference divided by track (rad/s) | +0.02698 | −0.02698 | ≈0 |
| Independent heading change per second (rad/s) | +0.01223 | −0.01223 | ≈0 |

At 0.5 ms integration, the speed difference deficit accounts for 0.37302 rad/s of the left turn shortfall. The remaining difference between wheel-inferred and actual yaw is 0.01475 rad/s. Both reverse sign on the right turn. The 1 ms turns lost simulated support at 0.460 s and received no score. Straight travel had negligible yaw at both steps. Zero requests have no completion percentage.

## Why lateral motion matters

The reset wheel centres give a 0.638 m track and 0.6985 m wheelbase. For rigid parallel wheels, front and rear lateral velocities differ by yaw rate times wheelbase. At 0.4 rad/s that difference is 0.2794 m/s. Even if the chassis slides sideways to split the difference evenly, at least one axle must accommodate **0.1397 m/s** laterally, through tire deformation or sliding. At the achieved rate the corresponding value is 0.00427 m/s. The simulated mean absolute lateral contact velocity was also 0.00427 m/s. This agreement is specific to this steady turn. The [force probe](drivetrain.md) found opposing yaw moments and no clipping at the wheel drives.

## Measurements to separate the effects

1. Use the [first corner calibration](corner-fit.md) to verify wheel rotation against an independent rim mark while accounting for hip motion. Measure loaded rolling distance per revolution on straight travel and record each corner's load and tire condition.
2. During approved rolling trials, time-align the requested speeds, drive feedback, rim marks and an independent overhead view with two chassis markers. Record straight, mirrored turns and repeated runs on the same surface. Use one uninterrupted interval after the speed ramp, with heading at both endpoints. Exclude interrupted trials from percentages.
3. Compare encoder-derived speed to the wheel marks first. If they disagree, check gearing, sign, timing and loaded radius. If both show a small speed difference, compare drive current and response unloaded and loaded. If the wheel difference tracks but yaw stays low, use the chassis heading and corner paths to measure lateral and longitudinal slip. Preserve straight as a check on radius mismatch and heading drift.

Run `python -B steering_budget.py` and `python -B test_steering_budget.py` in the [app folder](../README.md). The [diagnostic](../steering_budget.py) uses six fresh [drive traces](../drive_probe.py), 200 samples on [1, 2) s and unwrapped heading at exactly 1 and 2 s. It prints JSON. The [tests](../test_steering_budget.py) cover reversal, zero denominators, wraparound, endpoints, missing samples and the support veto. Speed-to-yaw conversion assumes pure longitudinal rolling at the nominal track. No wheel model or controller settings changed.
