# What changes when the wheel is attached to the wrong link?

December 28, 2026 · HORIZON · Offline single-corner diagnostic

**Keep the existing fixture.** The [two archived leg exports](assembly-import.md) differ by 11.6 g overall. At a hip angle of 27.5°, V114 has 3.20 times the effective inertia and 2.59 times the gravity holding torque magnitude of Main along the same prescribed joint motion. Main assigns the tibia to the fixed root and the wheel to a separate branch. That removes their contribution to hip motion. Other mass and geometry differences between revisions also affect the comparison.

## Archived results

The root was fixed with gravity acting along −Z at 9.81 m/s². The trial moved the hip from 30° to 25° in 11 positions, prescribed twice that angle at the knee and held every other relative angle at zero. This includes the wheel angle relative to its parent. The trial assumes ideal coupling and omits springs, tire contact, actuator dynamics and friction.

| Quantity | Main | V114 |
|---|---:|---:|
| Total export mass, kg | 6.724 | 6.712 |
| Mass downstream of the hip, kg | 3.155 | 4.918 |
| Axle rise, mm | 0.00 | 45.86 |
| Whole assembly COM rise, mm | 6.21 | 16.10 |
| Increase in potential energy, J | 0.410 | 1.060 |
| Effective inertia at 27.5°, kg·m² | 0.1661 | 0.5320 |
| Signed gravity holding torque at 27.5°, N·m | −4.695 | −12.150 |
| Wheel ancestry check | Blocked | Inspection only |

A negative holding torque acts toward decreasing hip angle. The hip angle decreases during this lift, so the work against gravity is positive. These are generalized loads along one assumed motion. Actual shaft loads depend on gearing, mass distribution, support and preload. Neither archive establishes values for motor selection or tuning.

## Check a new export

From the [app folder](../README.md), run the [audit](../cad/assembly_dynamics.py) with the independent reference described in the [import instructions](assembly-import.md). Supply consecutive poses with different hip angles and unwrapped signed angles at every joint. The audit runs the reference checks first, then interpolates each adjacent pair at 11 positions. Each segment has its own constant joint slopes. Extra poses are important where the transmission ratio changes. The actual motion between supplied poses remains unverified.

```sh
python -B -m cad.assembly_dynamics CORNER.zip --reference results/new_corner.json
python -B -m unittest test_assembly_dynamics test_assembly_import
```

To repeat the historical diagnostic, use the following commands with trusted local exports. Main returns status 1 because the wheel fails the ancestry check. The numerical outputs remain available to explain that failure. V114 returns status 0 for inspection only. Neither command writes the model.

```sh
python -B -m cad.assembly_dynamics HORIZON-LegMain-Rigid.zip --guided revolute_2 revolute_4 revolute_5
python -B -m cad.assembly_dynamics HORIZON-LegV114-Rigid.zip --guided revolute_2 revolute_4 revolute_5
```

## Independent calculation

Let h be hip angle in radians and s = dq/dh the signed joint-rate ratios. A direct traversal of the URDF applies joint offsets, axis rotations and these ratios to each rigid link. At unit hip rate, the sum of m‖v‖² + ωᵀIω gives the effective inertia, where v is COM velocity and ω and I use the same local axes. The sum of mg dz/dh gives the holding torque. The second calculation uses MuJoCo's mass matrix and zero-speed bias forces projected along s, giving sᵀMs and sᵀb.

Across both archives the largest discrepancies were below 2 × 10⁻¹⁶ m in link COM position, 8 × 10⁻¹⁶ kg·m² in inertia and 8 × 10⁻¹⁵ N·m in torque. The numerical checks stop at 10⁻⁸ m or 10⁻⁷ in either load quantity. Both methods use the same source inertials. Agreement checks the implementation, while physical validation still requires a revision-matched CAD report and measured loaded response.

All 36 import and energy tests passed under Python 3.11 with MuJoCo 3.14.0. The [eleven new cases](../test_assembly_dynamics.py) include an analytical two-link mechanism, direction reversal, wheel spin, incorrect ancestry and a deliberately incorrect projected mass matrix. A regression test holds the wheel exactly at its 12° upper limit. Interpolating each joint directly prevents roundoff from rejecting that constant angle while preserving the limit check.
