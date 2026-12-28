# Does the wheel turn while the hip lifts?

December 28, 2026 · Archived V126 comparison · [Current F03 assembly](f03.md)

**V126 restores the moving wheel branch. The observed CAD gear relations predict four times the wheel rotation suggested by pulley geometry.** The tibia now descends from the knee and carries the wheel shaft. The [checker](../cad/assembly_coupling.py) still rejects V125, where the wheel turns on the root. V126 exports five hinges and zero mimic relations. The three signed relations below reproduce Onshape motion for inspection. The drive ratio remains unresolved for hardware.

## Historical assembly selection

**Superseded by the first two [F03 tabs](f03.md).** This archived comparison used the right-hand pair named `Leg Assembly` and `[Static] Leg Assembly`, now marked obsolete. All motion and exported inertias here come from the moving `Leg Assembly` in V126. Both tabs list the same eight groups and report 7.024957 kg. The V126 static tab still reports unresolved mate connectors for `Fastened 2`. Its mass is a useful cross-check, but its pose cannot validate the moving joint chain. Inspect and restore the static mate separately before using its pose as a reference.

## What moved in Onshape

Let q1 through q5 denote the relative angles of revolute joints 1 through 5. Their signed axes at zero in the export frame are approximately −X, −X, −X, +X, −X. The free inputs are q2 at the hip and q1 at the drive. The positive absolute spin of the wheel about its own signed axis is approximately q2 − q4 + q5. The simulator calculates the spin using a body angular Jacobian, including ancestor motion.

The observed V126 relations give **q3 = −2q1**, **q4 = 2q2** and **q3 = −1.5q5** for changes between poses. The drive therefore gives q5 = 4q1/3. In the right view, positive q1 and q2 both moved clockwise. During an isolated drive sweep from 5° through 15° to 25°, the left view showed a knee shaft marker moving clockwise and a wheel shaft marker moving counterclockwise.

| For successive +10° drive steps | First interval | Second interval | Expected from CAD relations |
|---|---:|---:|---:|
| Intermediate shaft q3 | −20.14° | −20.14° | −20° |
| Wheel q5 with hip held | +13.14° | +13.74° | +13.33° |

These readings use the change in unwrapped marker angle about each shaft center with the image's downward Y direction reversed. They are approximate visual observations. During the separate hip sweep from 25° to 30°, the wheel remained laterally aligned with the hip and moved about 17 pixels down. A 110-pixel upper link with the observed 2:1 knee relation predicts 2 × 110 × (sin 30° − sin 25°) = 17.02 pixels downward. This checks direction and scale qualitatively. Complete calibrated signed poses, zero offsets and loaded shaft rotations remain unmeasured.

## What distinguishes the models

| Simulated input and response | V126 CAD pairs | Open belts on moving links |
|---|---:|---:|
| Hip 30° to 25°, drive fixed at zero · change in q3 | 0° | +2.5° |
| Change in knee q4 | −10° | −10° |
| Change in q5 relative to tibia | 0° | −5° |
| Wheel rotation relative to fixed root | +5° | 0° |
| Upward axle travel | 45.856 mm | 45.856 mm |
| Drive −5° to +5°, hip fixed at 27.5° · change in q3 | −20° | +5° |
| Change in q5 | +13.333° | +3.333° |
| Axle displacement | 0 mm | 0 mm |

The alternate model assumes open belts without slip or compliance and the pulley counts below. The first belt sees the drive relative to the rotating femur, giving q3 = (q1 − q2)/2. The second belt sees the shaft relative to the tibia, giving q5 = 2(q3 + q4)/3. With q4 = 2q2, hip motion cancels out of absolute wheel spin.

**Next evidence.** Confirm which pulley faces are engaged and which shafts they share. Check whether each gear definition uses an input-to-output or output-to-input ratio. Independently verify the actual belt path and measure relative and absolute shaft angles during both sweeps. Track the wheel shaft relative to the root during the hip sweep with the drive held. Reversing both drive signs can preserve wheel direction while reversing intermediate rotation. Record signed angles in the export frames and compare with the [measurement sheet](assembly-sheet.md).

## What the exported geometry supports

The candidate pulley counts come from repeating tooth-tip clusters on six visual meshes. They support the ratio magnitudes. They do not establish direction or the intended constraints.

| Candidate belt | First mesh | Tips | Second mesh | Tips |
|---|---|---:|---|---:|
| Hip guide | Fixed_Pulley | 50 | Knee__Leg_Pulley | 25 |
| Femur drive | Input_Drive_Shaft | 25 | _3rd_Drive_Pulley | 50 |
| Tibia drive | _4th_Drive_Pulley | 30 | _5th_Drive_Pulley | 45 |

To reproduce the visual count, transform each OBJ vertex by its URDF visual origin into the link frame. Use local Y for the shaft axis except root X for the fixed pulley. Round axial position to 0.01 mm and select the plane with the most vertices. In the perpendicular plane, sort the angles of vertices within 0.3 mm of that plane's maximum radius from the shaft axis. Count circular gaps above 0.04 rad, including the wrap. Repeating at 0.1 and 0.5 mm produced identical counts. The largest spacing deviation from uniform pitch was below 1%. These mesh checks do not enter the solver.

## Loads and constraint checks

The root is fixed, gravity is −9.81 m/s² along Z, and the full exported link masses sum to 7.025026 kg. These results use the exported inertias and exclude tire contact, springs, losses, drive limits and external loading. They cannot establish actuator selection or loaded performance.

| At 27.5° hip, zero drive | V126 CAD pairs | Open belts on moving links |
|---|---:|---:|
| Projected hip inertia, kg·m² | 0.574999 | 0.573818 |
| Projected drive inertia, kg·m² | 0.005279 | 0.001278 |
| Hip–drive cross term, kg·m² | −0.002388 | 0.000203 |
| Hip gravity holding torque, N·m | −13.131 | −13.131 |
| Gravity work over 30° to 25°, J | 1.14554 | 1.14554 |

Both cases have three independent constraints and two independent inputs. The two-column matrix P maps input rates to joint rates. At 11 hip positions and three drive angles the check projects the MuJoCo mass matrix and bias forces to PᵀMP and Pᵀb. The [independent link calculation](assembly-dynamics.md) cross-checks each swept coordinate. A positive input test at each coordinate then applies torque only at the two free inputs, compensating model bias and requesting 10 rad/s² for 20 ms. No positions or velocities are overwritten after initialization. At 0.25 and 0.125 ms integration steps, the two cases gave peak equality residual below 4.75 × 10⁻⁹ rad and final speed error below 1.85 × 10⁻¹⁰ rad/s. This checks numerical enforcement under idealized loads.

## Reproduce

Save this diagnostic setup as a private JSON file. A triple means dependent, driver and signed ratio. All relations pass through exported zero. Expected axes use root coordinates at zero. Confirm the names and axes for any newer archive.

```json
{
  "hip": "revolute_2", "drive": "revolute_1",
  "knee": "revolute_4", "wheel": "revolute_5",
  "expected_axes": {
    "revolute_1": [-1, 0, 0], "revolute_2": [-1, 0, 0],
    "revolute_3": [-1, 0, 0], "revolute_4": [1, 0, 0], "revolute_5": [-1, 0, 0]
  },
  "relations": [
    ["revolute_3", "revolute_1", -2],
    ["revolute_4", "revolute_2", 2],
    ["revolute_3", "revolute_5", -1.5]
  ]
}
```

For the moving-link comparison, replace the relations array with the following array. Each object defines an explicit weighted sum of joint angles equal to zero, implemented as a fixed-tendon equality.

```json
[
  {"revolute_3": 1, "revolute_1": -0.5, "revolute_2": 0.5},
  ["revolute_4", "revolute_2", 2],
  {"revolute_5": 1, "revolute_3": -0.6666666666666666, "revolute_4": -0.6666666666666666}
]
```

Run from the [app directory](../README.md).

```sh
python -B -m cad.assembly_coupling CORNER.zip settings.json
python -B -m unittest test_assembly_coupling test_assembly_sheet test_assembly_dynamics test_assembly_import
```

For independent measurements, include `measured_changes_deg` with at least two non-collinear changes. Each change maps every joint name to its signed, unwrapped angle difference in degrees. Supply a positive `angle_tolerance_deg` based on measurement uncertainty. This checks ratios while leaving zero offsets unresolved. Alternatively, include the complete [reference object](assembly-import.md) under `reference` with the same tolerance and independently excited inputs. Partial visual observations do not substitute for a complete angle dataset. All 61 CAD tests passed, including [15 coupling tests](../test_assembly_coupling.py) and a regression for the V126 ratio directions.
