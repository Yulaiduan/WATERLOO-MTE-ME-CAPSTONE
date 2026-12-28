# D4 · Shaft drag from two steady speed runs

Yulai Duan · December 27, 2026 · Offline experiment based on `f9b7f4e`

**Reserve room for an independent torque transducer and a shaft speed reference.** The transducer should measure the signed effort needed to turn the mechanism under test. Only losses downstream of the measurement plane enter this estimate. A sensor between a gearbox and a wheel cannot identify the motor or gearbox's internal losses.

Use the [drive bench plan](bring-up.md) to review the setup. This [offline tool](../actuator_fit.py) does no device I/O. The following commands create a blank sheet and, after data entry, print JSON. The template refuses to overwrite an existing file.

```sh
python -B actuator_fit.py results/drag.csv --template FL-output
python -B actuator_fit.py results/drag.csv
python -B test_actuator_fit.py
```

## Measurement plan

1. Use one named measurement plane for both quantities. Document the sign convention, sensor calibration and uncertainty, fixture tare, configuration, temperature and time windows with the raw records. Keep external braking, spring and gravity loads out of the fitted torque or independently account for them. Unknown loads confound the fit.
2. Each row represents one settled plateau at nonzero speed. Enter signed mean speed in rad/s and synchronized mean applied torque in N m. Exclude breakaway, reversals, acceleration, current clipping and thermal drift. A setpoint, PWM duty or uncalibrated current cannot substitute for measured torque. Check speed stability and residual acceleration against the instrumentation and expected inertia before reducing traces to means.
3. Use at least three distinct, well-separated speed magnitudes in both directions. A, B and C identify matching targets within the reviewed bench range. Supply one run ID for `fit` and a different one for `repeat`. Keep the same shaft, levels, directions and configuration. Use a new acquisition for the repeat. The script cannot independently verify the provenance of these averages.
4. Review the repeat RMS, signed bias, worst absolute error and largest paired speed difference against the instrument uncertainty and the team's control error budget. Inspect a flagged repeat for swapped levels. Additional runs at different temperatures or configurations need separate comparisons.

## Interpretation

The tool fits equal-weight least squares to the first run only. At measured shaft speed ω the sustaining effort is modeled as `offset + C sign(ω) + B ω`. Opposite directions distinguish a constant offset from symmetric drag. Varying speed separates the Coulomb term C from viscous coefficient B. For a numerical check, speed is divided by the largest absolute fit speed and the scaled design matrix must have condition number ≤50. This is a screening choice. A small residual alone cannot establish identifiable physical parameters.

A negative coefficient triggers a warning. The fitted offset may combine sensor zero and directional asymmetry. Do not add it as damping. This procedure cannot resolve stiction, inertia, backlash, actuator lag or individual bearing losses. Check shaft mapping and reflected gearing with the [corner measurements](corner-fit.md) before comparing against the simulator. No calibration file is modified.

## Synthetic verification

The [six checks](../test_actuator_fit.py) passed. A synthetic fit at ±1, ±3 and ±5 rad/s recovered C = 0.42 N m, B = 0.037 N m s/rad and offset = 0.06 N m. A separate repeat with a deliberately added 0.03 N m bias gave 0.03 N m RMS and peak error. A further 10 N m outlier changed the repeat score while leaving the fitted coefficients unchanged. No physical drag has been measured.
