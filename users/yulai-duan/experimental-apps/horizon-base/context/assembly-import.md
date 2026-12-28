# Check one moving corner before changing the simulator

Yulai Duan with Codex · December 28, 2026 · Experimental CAD transfer

**Keep the existing fixture.** The archived leg exports differ by only 11.6 g in total, yet one assigns the tibia to the stationary root. This changes both the supported moving mass and the wheel path. The [new check](../cad/assembly_import.py) compares every rigid link and requires independent CAD poses. It never updates the simulator.

## What the archived exports showed

The same [guided probe](../cad/check_cad.py) prescribed hip 30° → 25° and knee 60° → 50° in each export. This is a diagnostic assumption about the coupling. The knee moved 25.85 mm in both.

| Export | Sum of link masses | Root | Knee child | Upward axle travel |
|---|---:|---:|---:|---:|
| Archived Main | 6.723602 kg | 2.60005 kg | 0.25439 kg | 0.00 mm |
| Archived V114 | 6.711983 kg | 1.25517 kg | 1.60488 kg | 45.86 mm |

In the Main tree the wheel joint descends directly from the root. The chain check rejected it. The V114 wheel descends from the knee. Both imports preserved their source inertias within 4.8 × 10⁻¹⁶ kg·m² per tensor entry. These results describe the exported trees only. Neither archive has a matched independent reference, and neither establishes current physical motion or mass. The separate coarse chassis has massless planar helper links and mimic constraints outside this check's scope.

## How to check the next Onshape export

From the [app directory](../README.md), use a trusted single-corner URDF ZIP with a single installed wheel configuration. Keep the ZIP and reference private. Write the template to a fresh path under the ignored results folder. Replace the three historical example names with the verified hip, knee and wheel joints.

```sh
python -B -m cad.assembly_import CORNER.zip --inventory
python -B -m cad.assembly_import CORNER.zip --chain revolute_2 revolute_4 revolute_5
python -B -m cad.assembly_import CORNER.zip --template > results/new_corner.json
```

Fill the template from the same version's independent CAD mass report and mated poses. Keep its archive digest intact. Avoid copying values back from the exported URDF as a reference.

| Field | Required record |
|---|---|
| Identity | Revision, configuration including corner and purchased wheel, independent reference source, root origin and signed axes. Enter the three joint names. Express all pose data in the export root frame. |
| Mass | Enter the independent corner total in kg. For each rigid link, map each unique assembly occurrence ID to its mass in kg in `instances_kg`. Give repeated bolts separate IDs. Include purchased parts once and exclude hidden alternatives. |
| COM and inertia | For each link give `com_m` in local link coordinates and `inertia_kg_m2` about its COM in those same axes. Supply [xx, yy, zz, xy, xz, yz] as signed matrix entries. Convert any opposite product-of-inertia convention first. |
| Poses | At two or more distinct positions record every moving joint in signed degrees, including held shafts. Record the hip, knee and wheel joint origins as XYZ in mm and the signed wheel rotation axis as a unit XYZ vector. Include intermediate poses for curved paths. |
| Tolerances | Supply positive absolute tolerances based on export precision and measurements. Mass applies per link and to the total. COM, joint positions and unit-axis differences use Euclidean distance. Inertia compares individual matrix entries. |

```sh
python -B -m cad.assembly_import CORNER.zip --reference results/new_corner.json
python -B -m unittest test_assembly_import
```

Only the reference command can report `consistent`. The other modes provide inspection details or a blank template. A blocked input returns a nonzero status. Check the reported cause before re-exporting. Missing inertia, unreviewed mimic constraints or helper links with sliding joints need a reviewed rigid grouping or another model. Never add a guessed mass to make a file compile.

The check rejects duplicate occurrence IDs and compares link sums with the independent overall mass. It cannot detect a common omission in both source reports. It also checks the hinge ancestry, signed wheel axis, joint limits and knee and axle motion relative to the hip. Both points must move by more than twice the position tolerance from the first pose. Prescribed poses do not validate the transmission law between samples. Verify the [signed coupling](corner-fit.md), mount transform, installed stops, spring settings and [loaded corner](corner-validation.md) independently before replacing the fixture.

All 25 [synthetic tests](../test_assembly_import.py) passed on Python 3.11 and MuJoCo 3.14.0. They include a rotated inertial frame, a mass transfer at constant total mass, a wheel attached to the root, reversed axis and height signs, missing joint data and an ambiguous sweep.
