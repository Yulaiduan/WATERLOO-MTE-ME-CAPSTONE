# Measure how hip and drive motion rotate one wheel

Codex for Yulai Duan · 2026-12-27 · Experimental, offline

Use the [corner fit](../corner_fit.py) before the input shafts and wheel marks are hidden.
It reads a CSV and sends no commands. Keep the raw file in the ignored `results/` folder.
From [horizon-base](../README.md), create a separate sheet for each corner and setup.

```sh
python -B corner_fit.py results/FL.csv --template FL
```

Use FL, FR, RL or RR. The tool refuses to overwrite an existing file. Record the
gear train, assembly revision, positive directions, measurement resolution and loading
condition with the sheet. Use a fixed chassis datum and the approved fixture procedure.

| Sheet rows | Readings to record |
| --- | --- |
| `reference` | Choose a repeatable midrange pose. Record the physical hip angle, drive input angle, wheel angle and upward axle height. |
| `hip_a`, `hip_b` | Use two other hip positions with the drive input near its reference mark. Track wheel rotation and axle height. |
| `drive_a`, `drive_b` | Use two other drive input angles with the hip near its reference mark. Measure the wheel independently. |

For every pose, approach the same marks from opposite directions (`out` and
`return`). Record actual readings even on the held shaft. Use unwrapped degrees
relative to the chassis, counting full turns, and millimetres for axle height.
A wheel mark measured relative to the moving lower link would include a frame error.
Keep the same zero throughout. Add more paired poses to check the fit at other heights.

```sh
python -B corner_fit.py results/FL.csv
```

The JSON reports the least-squares fit to paired means,
`wheel_deg = wheel_offset_deg + wheel_per_hip × hip_deg + wheel_per_drive × drive_deg`.
Compare the two signed slopes to [Jonathan's coupling model](../../../../jonathan-xie/experimental-apps/torque-coupling/README.md)
only after matching shaft coordinates, reductions and signs. A moving hip can rotate
the wheel even with no drive input motion.

- `axle_from_reference_mm` is the change in mean axle height. `axle_travel_mm` is the span across measured means.
- `wheel_rms_deg` and `wheel_peak_abs_deg` include both approaches. `wheel_return_residual_deg` is return minus outward wheel angle after removing the fitted effect of input mismatch. `axle_return_mm` is the raw height difference. A gap can reflect play, compliance or measurement error.
- The fit needs at least four distinct paired poses including `reference`. Each input span must exceed five times its worst return mismatch. Absolute input correlation must be below 0.98 so the slopes can be separated. These are data screening choices. Compare spans against instrument resolution and residuals against the assembly's own tolerances. A fit provides no mechanical limits or approval to run.

All seven [synthetic tests](../test_corner_fit.py) passed with `python -B test_corner_fit.py`
on Python 3.11.16. The example recovered slopes −0.375 and +0.25, a 1° return
difference and 28 mm axle travel. No physical data were used.
