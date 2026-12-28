# E2 · Can hip torque detect an unloaded tire?

Yulai Duan · 2026-12-27 · Experimental V4 fixture · Base revision `f1760fb`

**The estimate missed all three observed losses of wheel load.** At those samples MuJoCo reported zero normal force while the estimate gave 159–183 N. The same calculation reproduced static reactions to within 0.001 N when the assumed spring and mass parameters matched the simulator. Using it to assert support during motion would conceal the losses. Keep unknown support inhibited.

## Method

The [diagnostic](../load_probe.py) assumes measured hip output torque is available. It uses the simulated applied hip torque from the last physics substep, hip angle and rate, wheel speed and body up at the start of the next 5 ms control tick. It reads [model constants](../sim/model/fixture.json) and link inertias from the [V4 fixture](../sim/model/fixture.xml). Contact forces enter only when scoring. The [exercise observer](../exercise.py) leaves the original command and support gate unchanged.

Holding the wheel orientation fixed while changing the hip angle by one radian gives a virtual displacement of +1, −2 and +1 rad at the hip, knee and relative wheel joint. The drive torque cancels because it acts equally at all three joints. For a level surface, the vertical axle displacement per radian is `J = −2 L cos(q) up_z`. The estimate is `F = (gravity torque − hip torque − spring torque + damping loss) / J`. Gravity torque comes from the vertical displacement of each link centre of mass. The signs are checked against MuJoCo's static generalized forces. This approximation omits inertia and assumes vertical reactions. It cannot resolve unknown surface normals, tangential forces or linkage compliance.

## Offline results

The table reports mean absolute error across four corners, in N. The delayed case compares the previous 5 ms estimate with current tire loads. The +10% case overstates the spring torque coefficient in the estimator only. Both sensitivities are illustrative.

| Case | Physics step | Ticks | Nominal | Spring +10% | Delayed | Estimated N at unloaded wheel |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stand | 1 ms | 200 | <0.001 | 15.16 | <0.001 | None unloaded |
| Stand | 0.5 ms | 200 | <0.001 | 15.16 | <0.001 | None unloaded |
| Pulse | 1 ms | 552 | 0.13 | 15.10 | 0.30 | None unloaded |
| Pulse | 0.5 ms | 552 | 0.13 | 15.10 | 0.30 | None unloaded |
| Turn | 1 ms | 45 | 1.77 | 16.27 | 2.02 | 158.79 |
| Turn | 0.5 ms | 552 | 0.22 | 15.10 | 0.30 | None unloaded |
| Strip | 1 ms | 226 | 1.51 | 15.96 | 1.84 | 182.66 |
| Strip | 0.5 ms | 242 | 1.46 | 15.87 | 1.78 | 172.62 |

Stand uses one second after one second of settling. Other traces run from first valid request through the first veto inclusive, or to the end. A wheel is classified as unloaded at ≤1 N, consistent with the simulated support check. All three variants missed the same three unloaded samples and raised zero false loss indications. These short traces cannot establish a field error rate.

## Reproduce and next measurement

Run `python -B load_probe.py` for JSON and `python -B test_load_probe.py` for [five tests](../test_load_probe.py). All five passed with seed 7, MuJoCo 3.14.0 and NumPy 2.4.6. No motors were connected.

Confirm what the drive reports, including torque or current units, effective reduction, direction and timestamp. Measure the spring torque versus hip angle on compression and rebound. Compare the inferred load with an independent wheel force reference during both sustained loads and unloading. Until then this is a diagnostic for evaluating candidate telemetry.
