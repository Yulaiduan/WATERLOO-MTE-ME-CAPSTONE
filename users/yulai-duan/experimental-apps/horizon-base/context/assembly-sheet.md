# Collect one corner's independent CAD measurements

December 28, 2026 · HORIZON · Offline inspection

**The [V126 check](assembly-coupling.md) supersedes the V125 mate repair request for the moving leg.** V126 passes the wheel ancestry check. The separate static tab still reports an unresolved mate. Complete this worksheet with independent measurements before accepting the model. Reconcile the 0.069 g excess in the V126 exported mass.

## Earlier V125 diagnosis

**The V125 leg export fails the moving-corner check.** In the December 28 read-only assembly, the first connector of `Fastened 2` could not resolve its origin on the tibia backplate. The second connector references the knee leg pulley. Inspect the backplate reference and verify the intended orientation before creating a corrected revision. The missing connector is a repair lead. Only a new export and pose check can establish whether correcting it restores the chain.

V125 puts the tibia backplate on the root. The wheel joint (`revolute_5`) also starts at the root. It must descend from the knee (`revolute_4`). In the [guided calculation](assembly-dynamics.md) the axle stays fixed over all 11 samples. The URDF contains five revolute or continuous joints and no mimic entries. Confirm signed motions independently for all five joints even after the parent is corrected. The eight CAD groups reproduce the displayed total, but the six exported link masses sum to 0.060 g more. Recheck the two merged groups on the corrected revision.

The [worksheet generator](../cad/assembly_sheet.py) rejected both V125 and the archived Main before writing a worksheet. V114 passed that structural check, but its empty worksheet was rejected and produced no reference. The earlier [archived dynamics](assembly-dynamics.md) remain a diagnostic comparison.

In the archived Main, the tibia backplate, frontplate, right plate, belt and stiffener are all assigned to the root. In V114 those five visual parts descend from the knee. All three exports contain wheel shaft geometry. None establishes the installed tire, the purchased component masses or the current signed shaft motion. A visual mesh count cannot establish a bill of materials.

## Make a private CSV

Use a trusted single-corner ZIP. Record the exact immutable revision, configuration including corner and installed wheel, and mapped joint names. Use those same arguments for creation and checking. Run from the [app directory](../README.md) with an existing private results folder. The historical example below identifies an archived leg with a wheel shaft. Use the actual revision, configuration and joint names for any new export.

```sh
python -B -m cad.assembly_sheet HORIZON-LegV114-Rigid.zip --revision V114 \
  --configuration "Archived leg with wheel shaft" --chain revolute_2 revolute_4 revolute_5 \
  --new results/corner.csv
```

Only archive identity and labels are prefilled. Preserve the header and units. Enter numbers in `value` with a decimal point. Keep occurrence IDs as text. For V114 with two signed poses, 113 cells need independent input at minimum.

| Rows | What to enter | Minimum cells |
|---|---|---:|
| report | Revision, configuration and source identifier from each report, root origin and signed frame axes, independent total mass in kg | 8 |
| tolerance | Positive absolute tolerances for mass, COM, tensor entries, joint points and unit axis based on measurement precision | 5 |
| bom | One row per installed occurrence. Enter mass in kg and a unique occurrence ID. Duplicate the corresponding link's row for additional occurrences including fasteners | 12 |
| link | Local COM xyz in m and six signed centroidal matrix entries xx, yy, zz, xy, xz, yz in kg·m² for each of six rigid links | 54 |
| angle | Five signed unwrapped joint angles per pose in degrees, including held shafts | 10 |
| pose | Hip, knee and axle origins in root-frame mm and the signed unit wheel axis in that frame per pose | 24 |

Use the independent CAD report for all measurement cells. Do not transcribe URDF values into those cells. Give each report's source as a traceable document, version and view. The software compares the two labels against the supplied archive identity. It cannot authenticate a label or establish that measurements were taken independently. Preserve the signed matrix convention in the [import notes](assembly-import.md). For a nonlinear path, add intermediate poses using the same `--poses N` on creation and check. Each consecutive pair needs different hip angles.

## Check a completed CSV

```sh
python -B -m cad.assembly_sheet HORIZON-LegV114-Rigid.zip --revision V114 \
  --configuration "Archived leg with wheel shaft" --chain revolute_2 revolute_4 revolute_5 \
  --check results/corner.csv --save-reference results/corner.json
python -B -m cad.assembly_import HORIZON-LegV114-Rigid.zip --reference results/corner.json
python -B -m cad.assembly_dynamics HORIZON-LegV114-Rigid.zip --reference results/corner.json
```

The first command runs both checks before creating a JSON reference at a fresh path. Omit `--save-reference` for a read-only check. A changed ZIP, mixed revisions, duplicate IDs, incorrect units or missing data block the handoff. A successful inspection leaves the simulation untouched. Independent mounting, loaded motion and actuation checks are still required.

All 46 checks passed with `python -B -m unittest test_assembly_sheet test_assembly_import test_assembly_dynamics`. The [ten worksheet tests](../test_assembly_sheet.py) include a four-link analytical fixture with five distinct occurrences, a signed 90° knee change and a 1,000 mm axle rise. The independently calculated work of 20.601 J matched the dynamics result. The V125 figures come from CAD. No physical load was measured.
