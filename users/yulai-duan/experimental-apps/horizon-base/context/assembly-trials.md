# What changes when the leg moves with the knee?

December 28, 2026 · V126 inertial transfer into the V4 chassis, tires and virtual servos

**The updated four-corner model supports a height change, but the loaded starting height depends on the hip mass and spring assumption.** In the primary no-pulse run the base settled 3.67 mm low. A +4 mm command then raised it 4.06 mm, leaving it just 0.39 mm above the original 446.30 mm datum. Measure loaded height and hip hardware before changing the real spring preload.

## Transfer assumptions

The [trial](../cad/assembly_trials.py) imports a local V126-format moving corner, checks the topology, signed axes and 296.3 mm links, and reads six centroidal tensors in the folded root frame. The [single-leg calculation](assembly-coupling.md) gives the two independent inputs for each coupling. The CAD groups total 7.024957 kg. The six URDF links sum to 7.025026 kg. The remaining 0.069 g discrepancy exceeds the estimated display rounding. Use the URDF numbers only for these comparisons. No physical weight was measured.

| Per corner | Mass in the primary comparison |
|---|---:|
| Fixed shaft and rotating drive input | 1.249020 + 0.533090 kg |
| Remaining allowance within the old 3.56 kg hip budget | 1.777890 kg |
| Upper group and rotating knee drive | 2.416200 + 0.651077 kg |
| Knee and tibia | 1.740450 kg |
| Output shaft and remaining rim within the old 2.70 kg wheel budget | 0.435189 + 2.264811 kg |

The base uses a 39.25 kg box after removing the four old hip groups from the 53.49 kg V4 chassis. The primary case keeps the unassigned hip mass as a thin disc per pivot. The lighter sensitivity case omits it. Both assume the complete shaft is contained in the output allowance. The 83.520908 kg and 76.409348 kg totals are modeling choices. Neither represents a final bill of materials.

Each corner retains the [V4 fixture](../sim/model/fixture.xml) hip and tire positions, contact shapes, armatures and spring curve. The CAD origin is aligned with each V4 hip and the left assemblies reflect X. The tire center is 54.06 mm farther out along the common axle line than the exported joint origin. Track and contact leverage need an installed wheel measurement. The remaining 0.15 m rim uses the original thin-hoop approximation. The exposed shafts inherit CAD inertia. The wheel-side torque law is the same for both coupling cases, so similar yaw or height response cannot determine the motor reduction.

In V4 coordinates the hip is π − q2, knee is q4 − π and spin is −q5. Each corner has one knee equality and two fixed-tendon equalities for the drive and intermediate shaft. All 12 equations are checked on the current joint coordinates at every substep and the final pose. Both 1 and 0.5 ms integration steps kept the largest absolute residual below 0.000005 rad. Recomputing on current coordinates avoids using the previous step's cached constraints.

## Standing, height and contact

The existing 200 Hz bounded C LQR runs 0, +4, 0, −4, 0 mm commands with 1.2 s per plateau. The last 200 ms give the median heights. In disturbance runs a 150 ms downward pulse acts at the front left hip on raising and rear right on lowering with 2 ms command delay. Timing starts at pulse removal. Recovery requires the last 200 ms or more inside 0.5° tilt and 0.5 mm height error. The [scoring rules](standing-trials.md) distinguish changes from the loaded neutral and errors against the absolute datum.

| Run with V126 CAD pairs at 0.5 ms | Loaded neutral | Up / down travel | Outcome |
|---|---:|---:|---|
| No pulse | −3.67 mm | +4.06 / −4.02 mm | No active support veto |
| 150 N | −3.67 mm | +4.01 / −4.10 mm | Relative recovery in 580 / 615 ms, missed absolute height |
| 400 N | — | — | Lost support at 1.360 s. Stop scoring at veto |
| No pulse, omit hip allowance | +6.30 mm | +3.92 / −3.98 mm | Error changes sign |
| 150 N, simulated assistance shift | +0.002 mm | +3.97 / −4.11 mm | Absolute recovery in 570 / 610 ms |

The 1 ms overload veto occurred at 1.385 s. The difference in onset under both couplings makes the exact time step-sensitive. Both couplings agree on the support loss. The normal 150 N trial reached 1.54° peak tilt and kept at least 152 N on the lightest wheel during active control.

**Sensitivity only.** Use the first neutral plateau from separate 0 and +4 N·m assistance trials at 1 ms. Linear interpolation to zero loaded height error gives approximately +3.25 N·m per hip. Freeze this value and rerun the 150 N pulse at both resolutions. The largest absolute plateau error is 0.105 mm. This does not identify a physical spring parameter. An incorrect mass can produce a similar offset. V4 defaults remain unchanged.

The [virtual force channel](force-channel.md) was replayed at each integration step on nominal preload with feedback disconnected from the plate estimate. For each coupling, 200 N of simulated lift unloaded each front tire but left the rear tires supported. The rear lift needed 240 N in the two tested cases. The detector marked all eight sustained events per coupling across the two time steps. Adding +15 N sensor offset hid all eight. Keep an independent support reference. These injections do not establish a physical tipping threshold.

## Reproduce

Run from the [app folder](../README.md) using a trusted local V126 ZIP. No private archive is stored here. Both cases are offline. The comparison leaves the [reference simulations](standing-trials.md) available separately.

```sh
python -B -m cad.assembly_trials CORNER.zip --mode cad
python -B -m cad.assembly_trials CORNER.zip --mode belt
python -B -m unittest test_assembly_trials test_assembly_coupling
```

Seven [synthetic transfer checks](../test_assembly_trials.py) exercise mass accounting, mirror transforms, shaft angles, vertical travel, reset, missing ancestry, current-pose residuals and invalid interpolation. See also the [matched steering runs](assembly-steering.md).
