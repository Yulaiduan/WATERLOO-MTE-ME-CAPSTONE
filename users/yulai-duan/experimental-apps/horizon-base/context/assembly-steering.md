# Can the rolling test distinguish the two V126 couplings?

**The intermediate shaft changes direction while the simulated vehicle turns almost identically.** The retained V4 servo applies torque directly at each wheel. Both [coupling hypotheses](assembly-coupling.md) can therefore produce nearly the same yaw even though they imply different input speeds. The useful next observation is signed motion of the input, intermediate shaft and wheel relative to their parent links during the same hip hold. A heading trace alone cannot select the transmission for this model.

## Matched trials

The [rolling check](../cad/assembly_steering.py) uses the [four-corner build](../cad/assembly_trials.py) with the V4 hip mass allowance retained, no force pulse and no extra support adjustment. Mass is 83.521 kg for the tested V126 export. The [V4 contact probe](steering-load.md) retains gain 12 N·m·s/rad, elliptic friction 0.70 in both directions and impedance ratio 1. The C controller requests 0.24 m/s with left, right or zero yaw. Each trial lasts three seconds with 200 Hz observations. The table averages all four wheels from 1 to 2 s at a 0.5 ms physics step.

| Mode | Request (rad/s) | Body yaw rate (rad/s) | Rim speed (m/s) | Mean absolute wheel torque (N·m) | Input joint (rad/s) | Intermediate joint (rad/s) |
|---|---:|---:|---:|---:|---:|---:|
| CAD | ±0.40 | ±0.008173 | 0.239348 | 9.7491 | −1.1969 | +2.3937 |
| Belt | ±0.40 | ±0.008173 | 0.239351 | 9.7491 | −4.7870 | −2.3934 |
| CAD | 0 | 0 | 0.239318 | 0.0573 | −1.1967 | +2.3935 |
| Belt | 0 | 0 | 0.239321 | 0.0572 | −4.7864 | −2.3931 |

Both turns delivered 0.01147 m/s of the requested 0.2552 m/s side-to-side speed difference. Dividing that difference by the 0.638 m track gives 0.01798 rad/s, a kinematic reference. The body achieved 45.45% of this rate, or **2.043% of requested yaw**. In the CAD left turn, longitudinal contact forces supplied +82.99 N·m of yaw moment while lateral forces opposed them with −82.99 N·m. Near-target mean speed hides this speed difference shortfall.

The shaft columns use signed relative joint rates along the exported axes. For V4 hip and relative spin rates `h` and `s`, CAD predicts `−0.75s` and `1.5s`. Belt predicts `3(h−s)` and `2h−1.5s`. The near-fourfold input difference applies to these matched turns at nearly stationary hips. Neither the torque column nor these joint rates establish available motor torque, reduction efficiency or physical steering performance. Loaded rim speed, drive torque and tire forces still need [independent measurements](steering-bench.md).

## Reproduce

Run from the [app directory](../README.md) with a trusted six-link V126-format ZIP. JSON includes the archive digest. Positive turn direction means left.

```sh
python -B -m cad.assembly_steering CORNER.zip
python -B -m unittest test_assembly_steering
```

All 12 trials at 0.5 and 1 ms completed without vetoes or wheel torque clipping. Straight yaw stayed below 10⁻⁶ rad/s. The peak sampled shaft-rate discrepancy was below 2.2 × 10⁻⁸ rad/s. After accounting for the gear constraints, contact torque agreed with the generalized spin reaction within 10⁻⁷ N·m. A controller veto anywhere from tick 48 through the last tick suppresses the entire score and returns a nonzero exit status. Unsupported geometry, incomplete records, reversed turns, torque clipping and inconsistent reactions also fail the check. All five [synthetic tests](../test_assembly_steering.py) passed.
