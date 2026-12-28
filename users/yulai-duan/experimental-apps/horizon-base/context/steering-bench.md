# Separate wheel tracking from lateral contact response

December 28, 2026 · Offline V4 dry run

**Rim speed alone could not distinguish the two changes.** The same turn command produced a smaller left-to-right speed difference with either higher contact impedance or lower motor gain. Independent force and torque measurements separated them in the simulation. No measured tire traces were available in the local base, controls or Capstone result folders.

## Result from seven simulated turns

The [analysis](../steering_bench.py) uses the [wheel load probe](steering-load.md) and the existing C controller, with seed 7, a 0.5 ms simulation step and 200 observations per wheel from 1 to 2 s. The diagnostic scales the right-minus-left speed request before the slew limiter, keeping mean speed fixed at 0.24 m/s. Only the three left turns at 25%, 50% and 100% of the original differential enter the fit. Four right turns check the predictions.

| Right-turn trial | Front / rear rim speed difference magnitude (mm/s) | Front / rear lateral force MAE (N) | Front / rear drive torque MAE (N·m) |
|---|---:|---:|---:|
| 100%, mirrored | 11.92 / 11.14 | 0.0039 / 0.0041 | <0.00005 / <0.00005 |
| 75%, intermediate request | 8.94 / 8.35 | 0.0028 / 0.0029 | <0.00005 / <0.00005 |
| 75%, contact impedance ratio 1 → 4 | 2.32 / 2.16 | 34.57 / 34.59 | <0.00005 / <0.00005 |
| 75%, drive gain 12 → 8 N·m·s/rad | 6.05 / 5.65 | 0.0022 / 0.0023 | 2.47 / 2.48 |

MAE is the mean absolute prediction error across both tires on an axle and all samples. At 75% demand the target speed difference was 191.4 mm/s. All seven runs retained support without torque clipping. For simulation only, torque and post-slew target come from the last integration step before the current observation. The full-turn mirror checks symmetry. The intermediate command checks a demand excluded from the fit.

Each axle has two independent, through-origin fits. The drive fit predicts applied wheel torque from target angular speed minus measured spin. The contact fit predicts leftward force from negative lateral slip velocity. Both use least squares with equal weight per run. The fit recovers the simulated gain of 12 N·m·s/rad on both axles. Lateral slopes were 19.53 and 22.03 N per mm/s at mean wheel loads of 180.96 and 213.47 N. A 0.1 mm/s slip error would therefore change the model's predictions by 1.95 and 2.20 N. Check instrument resolution, zero offsets and clock alignment before interpreting a residual.

The slopes describe local response on this simulated surface. Axle and load vary together. A same-wheel load sweep is needed to isolate the effect of load. Neither estimate identifies a friction limit or physical controller gain. At higher slip, compare separate force curves and check for saturation before using a linear approximation.

## Collect or import measurements

Follow the [assembly test plan](bring-up.md) before any rolling test. The reader has no device access. Run from the [app folder](../README.md) and keep local records under the ignored results directory.

```sh
mkdir -p results
python -B steering_bench.py --template results/steering.csv
python -B steering_bench.py --csv results/steering.csv
```

The first command that writes a CSV creates only the header and refuses to overwrite an existing file. Populate it before running the reader. Use one steady, supported plateau per run. Exclude transients, actuator clipping, invalid feedback and unloaded wheels. Keep the independent heading trace for subsequent turn validation. These regressions assess forces and torque conditional on measured velocities. They do not predict yaw.

| CSV column | Meaning |
|---|---|
| `source`, `setup` | Use `measured` or `simulated`. One source and setup per file. Identify tire, surface, load configuration, calibration and drive settings in the setup record. |
| `run`, `split` | Unique acquisition ID. Collect at least two distinct left-turn levels for `fit`. Reserve a mirrored right turn and preferably an intermediate level for `check`. Keep repeats separate. |
| `time_us`, `wheel` | Common integer timestamp for FL, FR, RL and RR. Each run needs all four wheels at every evenly spaced time. Document any alignment or resampling. |
| `normal_N`, `left_N` | Positive support load and signed leftward force **on the tire**. Reverse the sign of a force recorded on the ground plate. |
| `lateral_m_s` | Independently measured contact velocity relative to the ground, positive left in the vehicle's horizontal frame. Avoid deriving it from the same force model. |
| `radius_m`, `spin_rad_s` | Loaded rolling radius and wheel spin relative to the chassis, positive for forward travel. Rim speed equals their product. |
| `target_m_s`, `drive_Nm` | Post-slew wheel velocity reference and actual wheel-side drive torque in the forward-positive convention. Keep motor-side values separate until the conversion is verified. |

Inspect the signed differential and per-run errors at comparable loads and slip. A large torque error prompts a check of drive response, gear conversion and sensor timing. A large lateral error prompts a check of force sign, surface, slip measurement and contact behavior. Real measurements can have both errors simultaneously. No controller setting changes automatically.

Each axle requires distinct mean commanded speed differences among fit runs. Each check must exercise both lateral slip and wheel speed error on each axle. A zero or roundoff-only predictor can otherwise give zero prediction error without testing the slope. This numerical check does not resolve instrument noise. Compare actual signal levels with the measured sensor resolution.

The per-axle `target_coverage` compares the absolute mean target difference with the fitted range. It reports a matched magnitude, interpolation or extrapolation. The separate `command_mirrors` list names fit runs whose four mean wheel targets match after swapping left and right on both axles, within a relative tolerance of 10⁻⁶ and an absolute tolerance of 10⁻¹² m/s. An empty list means no verified command mirror. In the dry run only the 100% right turn matched a mirror. The three 75% checks were interpolations. These labels describe commands only. Loading, actual response and slip can differ.

## Reproduce

```sh
python -B steering_bench.py --example
python -B -m unittest test_steering_bench test_steering_load test_steering_isolation
```

All 19 checks passed, including [nine bench tests](../test_steering_bench.py) for CSV integrity, sign, excitation, separation of training and check runs, command coverage and simulated changes. A separate command-line round trip recovered the two synthetic reference slopes and verified overwrite protection.
