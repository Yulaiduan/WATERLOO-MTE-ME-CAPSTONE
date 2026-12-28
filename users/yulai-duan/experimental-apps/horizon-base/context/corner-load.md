# C3 · First corner measurement layout

Yulai Duan · December 27, 2026 · Offline V4 rehearsal based on `f9b7f4e`

**Reserve two displacement readings and an independent wheel load measurement before closing the first corner.** If we record chassis height alone, tire compression will be counted as linkage travel. If we record the hip encoder alone, we cannot verify actual ground clearance. The [unloading experiment](unload-detection.md) also found a sustained loss of tire contact that was invisible to both the static hip estimate and the acceleration warning.

![One removable test corner with a load reference under the contact plate and separate hip-to-axle and hip-to-plate readings](corner-rig.svg)

## Before assembly

| Part of the setup | Preserve access for | Evidence to collect |
|---|---|---|
| Removable chassis interface | Actual mounting pattern, fixed datum, encoder fastener and motor leads throughout travel | Assembly and preload revision, tool paths, shaft indexing and cable clearances |
| Hip and drive input | Independent marks on both inputs and the wheel before covers | [Paired unloaded angles](corner-fit.md), signed coupling, play and repeatability |
| Wheel centre and local plate | Two vertical readings with the same hip centre reference, a calibrated plate reaction, time synchronization | Absolute lengths, measured force, unloaded reference, gauge uncertainty and tare |
| Drive bench | Torque and speed at the same shaft, removable coupling and independent measurement of applied loads | [Shaft drag](actuator-fit.md) before combining motor, wheel and spring losses |

This drawing specifies measurement locations only. It omits the structural frame, load application, restraints, stops and guards. Use the [assembly review](bring-up.md) for those separate decisions. The caps, forces and times in the simulation are not equipment ratings, physical test limits or permission to load the rig.

## Record and check one configuration

From the [app folder](../README.md), generate blank sheets with exclusive creation. Replace FL with the actual corner. Use a separate file for each assembly and setting. Keep measurements in the ignored results folder.

```sh
python -B corner_fit.py results/FL-angles.csv --template FL
python -B corner_load.py results/FL-load.csv --template FL
```

1. Use the angle sheet before the marks become inaccessible. Complete the independent mechanical and load review before any loaded work. Record the fixed datum, vertical alignment, spring setting, tire condition, motor state, temperature, calibration records and raw trace IDs under one `setup` identifier.
2. For each settled sample, enter the independent normal reaction in N and the two positive vertical distances A and P in mm. P ends at the top face of the plate at the tire. Avoid using an actuator stroke that includes frame or transducer deflection. The loaded radius is R = P − A.
3. Keep one continuous series per direction. Use increasing measured force for `load` and decreasing force for `unload`. The template has five rows per pass. At least three distinct forces per pass and a common interval across passes are required. Obtain an independent repeat inside each fitted force range. Keep the original run in `fit` and the repeat in `repeat`.
4. Compare repeat prediction errors, directional differences and total travel with instrument uncertainty and the control tolerance. A nonpositive compression slope has no reported stiffness. A tiny apparent compression near the gauge resolution cannot establish a large stiffness. The program does not decide acceptance.

```sh
python -B corner_fit.py results/FL-angles.csv
python -B corner_load.py results/FL-load.csv
```

The [load analysis](../corner_load.py) fits each length against measured force separately for loading and unloading. The model is `length = length_at_reference − compliance × (force − reference)`. The reference is the midpoint of the four overlapping load ranges. Reciprocal compliance gives an **effective vertical stiffness** over the fitted interval. The signed difference between fitted unloading and loading lengths at the reference captures a directional offset. Inspect the raw curves for nonlinearity. The held-out cycle never updates the slopes.

## What the simulation revealed

The [virtual rehearsal](../virtual_corner.py) uses the existing four-corner V4 stand on level ground, fixed neutral servo targets and zero wheel commands. This exercise isolates the measurement procedure from LQR. It is not a model of a standalone physical fixture. The script adds a downward force at the chassis centre of mass and samples the **actual simulated front-left reaction**. Assuming that the corner always takes a quarter of the chassis load would hide load distribution changes.

| Simulation input | Loading stiffness A (N/mm) | Unloading stiffness A (N/mm) | Worst independent repeat error A (mm) |
|---|---:|---:|---:|
| Reference, hip gain 350 N·m/rad | 1.266 | 1.266 | 0.181 |
| Hip gain 280 N·m/rad | 1.001 | 1.001 | 0.276 |
| Spring support scaled to 90% | 1.229 | 1.229 | 0.176 |

Reducing only servo gain by 20% changed apparent loading stiffness by about 21%. **Record the motor state on every sheet.** A complete corner's response includes actuator stiffness, linkage geometry and preload. Do not enter this fit as a bare spring coefficient. The modeled change in R was only about 0.019 mm through the reference loading pass. That is a consequence of the contact model and gives no physical tire stiffness.

Each of the three synthetic profiles has 20 holds. The added whole-chassis forces are 0, 40, 80, 120 and 160 N for the fit, and 10, 45, 85, 115 and 150 N for the repeat, then reversed within each cycle. The model integrates at 1 ms and records at 5 ms. It averages the last 200 ms of each 3.5 s hold. A span over 0.1 N or 0.1 mm in that window, a support loss at a sampled tick or a modeled command or torque limit stops the rehearsal. These are numerical checks for this experiment. All 60 holds completed. No plant settings were saved.

```sh
python -B virtual_corner.py
python -B corner_load.py results/rig/simulated_reference.csv
python -B test_corner_load.py
```

The rehearsal rewrites only its three named synthetic CSVs under `results/rig/`. The [regressions](../test_corner_load.py) exercise known slopes, directional bias, an independent repeat, invalid lengths, mixed setups, extrapolation, template protection and the reference MuJoCo run.
