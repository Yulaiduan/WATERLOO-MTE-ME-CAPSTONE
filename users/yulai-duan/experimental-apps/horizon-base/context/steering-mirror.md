# Separating shaft response from turn resistance

December 29, 2026 · V127 Dynamic fixture · Simulation only

The weaker drive and higher lateral resistance produced yaw rates within 1% of each other. The [paired check](../steering_mirror.py) separated those cases using the signed change in torque for a given change in shaft speed error. The lateral response fell by 32% with higher resistance. As the [balance study](f03-balance.md) showed, contact compliance can also change this response. It cannot identify tire friction by itself.

| Simulated pair | Paired yaw (rad/s) | Shaft slope (N·m·s/rad) | Range across all four slope bounds | Yaw per moment (µrad/s per N·m) |
|---|---:|---:|---:|---:|
| Reference | 0.007991 | 1.333 | 1.282–1.386 | 96.26 |
| Reference with offsets | 0.007991 | 1.333 | 1.282–1.386 | 96.26 |
| Weaker drive with offsets | 0.005407 | 0.889 | 0.842–0.937 | 96.26 |
| Higher resistance with offsets | 0.005455 | 1.333 | 1.282–1.385 | 65.28 |
| Both changes with offsets | 0.003683 | 0.889 | 0.842–0.937 | 65.28 |

At 0.24 m/s and ±0.40 rad/s command, the example adds +0.02 rad/s and +0.10 N·m to both left shaft readouts and +0.002 rad/s drift to heading after simulation. The reference left turn alone then reads 0.009991 rad/s, 25% high. Half the left-minus-right difference recovers 0.007991 rad/s. The half-sum still reports +0.002 rad/s. Fixed offsets cancel in the difference, but real asymmetry can produce a similar half-sum. All four offset pairs flagged individual slip mismatches. Investigate those before interpreting physical runs.

For each shaft let E and T be the half-differences of mean target-minus-speed and signed torque. The local slope is T/E. With exact targets and absolute mean errors bounded by e and t on each turn, its limits are (|T| − t)/(|E| + e) and (|T| + t)/(|E| − e). These are sensitivity bounds on the slope only. The example uses e = 0.02 rad/s and t = 0.10 N·m. Zero-crossing intervals and reversed slopes block the fit. Two points cannot establish linearity or distinguish a sensor offset from drivetrain losses.

## Lower turn rate

With the same 0.24 m/s forward command and 60% of the post-mixer speed difference, the target yaw becomes ±0.24 rad/s. Five new pairs used the same error assumptions and the same fixture. The weaker drive produced 0.003244 rad/s with a slope band of 0.811–0.969 N·m·s/rad. The higher-resistance case produced 0.003273 rad/s with a band of 1.248–1.421 N·m·s/rad. Even with less excitation these bands stayed separate. This exercise changes the command level within one model. Independent tire and shaft measurements are still needed to calibrate the physical robot.

## Reproduce

Run from the [app folder](../README.md). All 26 tests passed including [ten new tests](../test_steering_mirror.py) with synthetic inertials. The V127 replay used ten pairs at a 1 ms physics step. The largest paired contact velocity residual expressed as yaw was 0.0000147 rad/s. Both axle totals matched between turns to within 0.001 N.

```sh
python -B -m unittest -v test_steering_mirror test_f03_balance test_f03_steering
python -B steering_mirror.py --example DYNAMIC.zip
python -B steering_mirror.py --example DYNAMIC.zip --scale .6
python -B steering_mirror.py --header
python -B steering_mirror.py --csv pair.csv --bounds "$SPEED_RAD_S" "$TORQUE_NM" "$SLIP_RAD_S" "$AXLE_N"
```

## Existing recordings

Use one source (`measured` or `simulated`) and one setup ID per file. Use the exact header printed above. Supply 200 synchronized frames per direction (`left`, `right`) spaced 5000 µs apart. The heading estimate spans 199 intervals. Select steady plateaus independently, verify timestamps and signs upstream, and exclude braking or transients. Each frame requires valid = 1, clipped = saturated = 0, and positive support at every wheel. Unknown saturation is unresolved.

- Provide independent heading in radians, positive left. Measure track, wheelbase and a fixed loaded radius per wheel in metres. Confirm the signed −3 shaft/wheel ratio and zero carrier term first.
- Record post-slew target and actual input rates in rad/s, signed input torque in N·m, normal load in N and independent contact-point velocity relative to the ground in m/s, positive forward and left. The four rim targets must swap sides on each axle. Reconstructing slip solely from these same encoders and heading would invalidate the independent check.
- Supply the two mean error bounds and tolerances for paired slip residuals and axle load changes from calibration and repeatability. The example uses 0.0001 rad/s and 1 N for the latter two. These are fixture checks only.
- JSON reports longitudinal residuals by front/rear axle and lateral residuals by left/right side, left turn first. A paired mismatch or axle total change above tolerance withholds slopes and response coefficients and exits nonzero. A single-turn mismatch remains visible even if pairing cancels it.

No physical records or controller changes were used. Repeat on an independent pair at a second command level and check both raw turns before using a fitted slope.
