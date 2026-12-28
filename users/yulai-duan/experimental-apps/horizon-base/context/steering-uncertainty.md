# Can measurement errors hide the steering fault?

December 28, 2026 · Offline V4 instrument study

**The two simulated changes remain distinguishable at ±0.10 mm/s lateral speed error and ±0.010 rad/s spin error**, assuming ±1 N lateral force, ±0.10 N·m wheel torque and ±0.5 mm loaded radius errors. Doubling the two speed errors makes both comparisons inconclusive under conservative bounds. These are illustrative total error budgets. No actual instrument performance or robot parameter has been measured.

## What the bench must resolve

The [seven simulated turns](steering-bench.md) fit the three left turns separately for each axle. The checks use the full mirrored right turn, an intermediate right turn, and repeats of the intermediate demand with either contact impedance ratio raised from 1 to 4 or wheel gain reduced from 12 to 8 N·m·s/rad. All seven runs retained support without clipping. Each comparison uses the change that should increase its error against **all three** other checks, including the other disturbance.

| Signal and axle | Minimum error with that change | Maximum error in other checks | Remaining separation |
|---|---:|---:|---:|
| Lateral force, front | 29.37 N | 13.20 N | 16.17 N |
| Lateral force, rear | 28.83 N | 14.72 N | 14.11 N |
| Drive torque, front | 1.569 N·m | 1.214 N·m | 0.355 N·m |
| Drive torque, rear | 1.575 N·m | 1.214 N·m | 0.361 N·m |

Entries are bounds on **mean absolute prediction error** for the assumed instrument errors above. The full-turn mirror tests a matched command. The other three checks lie between the fitted levels. A positive gap separates these particular changes from the controls in the fixture. Smaller changes, other tire loads or different combinations of faults can give different results.

At the stated force, torque and radius bounds the [calculation](../steering_uncertainty.py) loses strict separation on at least one axle near **0.171 mm/s** lateral speed error and **0.0132 rad/s** wheel speed error. These approximate crossings describe the calculation. They are neither guaranteed hardware limits nor proof of ambiguity beyond the crossing. At ±0.20 mm/s and ±0.020 rad/s the force intervals overlap by up to 6.49 N and the torque intervals by up to 0.756 N·m.

## Applying the result

1. Record sensor zero before and after the run, loaded rolling radius, torque conversion and the speed estimator's averaging window. Combine the maximum absolute offset, drift, half a rounding step and remaining bounded errors in the same units. For example, a 0.10 mm/s rounding step and a 0.05 mm/s offset already use the entire 0.10 mm/s example budget. Include any additional error before comparing.
2. Keep measured support load and surface conditions matched across repeats. Enter measured **absolute error bounds**, including uncertainty in calibration. The script applies them to the V4 dry run. Use [the bench reader](steering-bench.md) for measured CSVs. An unresolved result means the force or drive comparison needs better measurements or a more informative test.
3. Check timing separately on a known changing signal. Pairing force and torque one 5 ms sample early or late, refitting and scoring the common 198 samples per wheel changed steady prediction errors by at most 0.00016 N and 0.00054 N·m. These plateaus barely respond to timing shifts. They cannot validate clock alignment during acceleration.

## Calculation and checks

For signed predictors x and responses y the slope is the sum of run means of x·y divided by the sum of run means of x². The program bounds each product using both ends of each error interval, including zero for x² if the interval crosses zero. It propagates the resulting slope interval through every held-out prediction before averaging absolute error. Treating numerator and denominator extremes independently widens the interval. No cancellation from repeated samples or zero-mean noise is assumed.

For a known target speed v, loaded radius r and absolute radius error d smaller than r, the angular error contribution is bounded by |v|d/[r(r−d)]. The program adds that to the spin error bound. Targets and timing are treated as exact in this calculation. The separate timing comparison shifts both force channels together. The analysis assumes local linear response and unchanged load conditions. It excludes clipped or unsupported simulations, incomplete records and mismatched intermediate commands. Unresolved excitation or slope prevents a separation claim.

From the [app directory](../README.md) run the default and widened examples and the [tests](../test_steering_uncertainty.py).

```sh
python -B steering_uncertainty.py
python -B steering_uncertainty.py --slip-mm-s .2 --spin-rad-s .02
python -B -m unittest test_steering_uncertainty test_steering_bench test_steering_load test_steering_isolation
```

All 25 checks passed. The six new tests include quantized readings with opposite fixed offsets on the two sides, agreement at zero error, limits on both sides of each separation crossing, rejected records and the 5 ms timing perturbation.
