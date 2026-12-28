# Check whether a corner calibration still applies

Yulai Duan with Codex · 2026-12-27 · Offline V4 experiment based on `65873b4`

**Keep separate calibrations for each drive configuration and spring setting.** In the [virtual stand](corner-load.md), the nominal calibration overpredicted hip-to-axle distance by as much as 11.36 mm after a change in spring support. That exceeds the magnitude of the 4 mm height request in the [standing experiment](combined-control.md). This comparison concerns a static calibration error at one corner. It does not predict a closed-loop height error.

## Reproduce the comparison

From the [app folder](../README.md), run the following commands. The first refreshes the three synthetic sheets in `results/rig/`. The [comparison](../corner_validation.py) reads those files and prints JSON.

```sh
python -B virtual_corner.py
python -B corner_validation.py --example
python -B -m unittest test_corner_validation test_corner_fit test_corner_load
```

| Simulated front-left setup | Peak error with its own fit (mm) | Peak error reusing nominal fit (mm) |
|---|---:|---:|
| Nominal | 0.181 | 0.181 |
| Hip servo gain reduced from 350 to 280 N·m/rad | 0.276 | 7.654 |
| Spring support scaled to 90% | 0.176 | 11.358 |

All 60 simulated holds completed. For each setup, only the first cycle fits a line per direction. At each measured force on the repeat, both that line and the nominal line predict hip-to-axle distance. The table reports the largest absolute residual over both directions. Lower servo gain changed the slope. Reduced support shifted the working height, even though the fitted loading stiffness only changed from 1.266 to 1.229 N/mm. The support scale is a model input. Its relation to physical preload is unknown.

## Check a new dataset

1. Use the [angle check](corner-fit.md) separately for each mirrored assembly. Keep one [load sheet](corner-load.md) per setup. Preserve the same datums, tire, assembly and corner throughout a comparison.
2. Run `python -B corner_validation.py --template results/rig/runs.csv` once. Add one row per sheet beside that index. Enter the CSV filename, matching corner and setup, fixed assembly revision, drive configuration, spring setting including preload and two distinct raw trace IDs. Enter positive absolute error bounds per reading in N for the plate reaction and mm for each length. Use the instrument and setup records.
3. Put the reference first. Each additional row must change just one of the drive configuration or spring setting relative to that reference. Run `python -B corner_validation.py results/rig/runs.csv`. Check the warnings and inspect both directions. The program rejects extrapolation, mixed assemblies and reused trace IDs. Labels alone cannot establish independent acquisition.
4. Compare `own_peak_mm` and `reference_peak_mm` on the same repeat points. A negative `measured_minus_reference_mean_mm` means the reference predicted too much length on average. These are point residuals. Review tolerances and uncertainties separately before interpreting them.

Each pass also reports a stiffness interval using only its endpoints. The lowest possible force span divided by the largest possible compression gives the lower bound, and vice versa. Each difference includes the error bounds of both endpoints. For loaded radius, each reading includes both length gauge errors. A force span or compression that could be zero yields `null`.

For illustration, the example assumes ±0.1 N and ±0.05 mm per length reading. The nominal loading cycle gives a hip-to-axle interval of 1.255–1.276 N/mm. The modeled radius change of 0.019 mm lies inside the ±0.20 mm bound on its change, so tire stiffness remains unresolved. These illustrative bounds are neither equipment specifications nor acceptance criteria.

All 21 focused tests passed, including [seven index and uncertainty checks](../test_corner_validation.py). No hardware measurements, controller changes or physical approvals are included.
