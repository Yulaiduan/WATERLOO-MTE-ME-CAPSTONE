# D1 · Where the steering request is lost

Yulai Duan · 2026-12-27 · Experimental V4 fixture · Base commit `494d812`

**The loaded tires resist the turn.** During the uninterrupted left turn, longitudinal tire forces produced a mean +80.98 N·m of yaw moment about the chassis origin. Lateral forces opposed it with −80.99 N·m. The opposite turn reversed both signs. The wheel drives retained torque headroom throughout.

## Reproduce

Use the [base setup](../README.md). Run these commands from the app folder.

```sh
python -B drive_probe.py
python -B -m unittest -v test_drive_probe
```

All ten runs and six regression tests completed with Python 3.11, NumPy 2.4.6, MuJoCo 3.14.0 and seed 7. The [probe](../drive_probe.py) writes a summary and ten 200 Hz traces to `results/d1/`. The [tests](../test_drive_probe.py) cross-check the existing [turn exercise](../exercise.py), mirror the request and check alternative drive limits and friction cones. All runs retain the C control loop, the 1 N instantaneous per-wheel support check and the default fallback on invalid output.

## Wheel response

The script requests 0.24 m/s forward and ±0.40 rad/s for 2.08 s, followed by a stop. The table gives mean right-minus-left wheel speed for seconds 1–2 at a 0.5 ms physics step.

| Stage | Left turn (m/s) | Right turn (m/s) |
| --- | ---: | ---: |
| C speed request | +0.25520 | −0.25520 |
| Plant target after slew limiting | +0.25520 | −0.25520 |
| Isolated rotor reference | +0.25435 | −0.25435 |
| Loaded wheel feedback | +0.01721 | −0.01721 |

Straight travel averaged 0.2393 m/s at both integration steps. In the turn, the wheels retained only 6.7% of the requested side-to-side speed difference. The simulated speed regulator uses `torque = 12 × (target speed − measured speed) / 0.15` with speed in m/s. A 0.119 m/s tracking error per side sustained about 9.52 N·m per wheel against the tire forces. The minimum speed-dependent wheel torque ceiling over the window was 35.17 N·m. No wheel torque clipped at any substep. Doubling that ceiling produced the same wheel and heading traces.

The isolated reference integrates four independent fixed-axle rotors using the fixture spin inertia including armature, viscous damping, speed regulator and torque ceiling. Each rotor receives the actual post-slew target every physics substep. It excludes chassis, linkage and ground reactions. This is a calculation for comparison, with no unloaded hardware data.

## Support and contact sensitivity

| Test | Heading at 1 ms | Heading at 0.5 ms |
| --- | ---: | ---: |
| Left turn, default contact | +0.183° after veto | +1.516° |
| Right turn, default contact | −0.183° after veto | −1.516° |
| Left turn, doubled torque ceiling | +0.183° after veto | +1.516° |
| Left turn, elliptic friction cone | +0.979° | +0.979° |

The planned integrated request was ±47.67°. At 1 ms under default contact, both turns lost support at 0.460 s, after ±5.04° of active request. Their summary windows are empty. Switching only the friction cone in a fresh diagnostic instance removed the support interruption at both steps while leaving most of the heading deficit. The original model files remain unchanged.

For each loaded tire the probe resolves horizontal floor forces and contact-point slip into forward and left directions. About the chassis origin the longitudinal contribution is `−y F_forward` and the lateral contribution is `x F_left`, with x forward and y left. Slip is the velocity of the wheel material at the stationary floor, weighted by normal load when multiple points are active. Empty slip fields indicate no loaded contact. The two moment values are separate time averages, so their small difference alone cannot predict the final angle. Observations are from the start of a 5 ms tick. Slew targets and torque fields are from the final substep, while clipping counts cover every wheel and substep.

**Next check** — compare the assumed wheel speed law and tire forces with measured drive response and lateral scrub under known loads when available. Preserve the original turn and support veto as regression cases. The exercise diagnoses the simulated shortfall. Hardware steering remains unverified.
