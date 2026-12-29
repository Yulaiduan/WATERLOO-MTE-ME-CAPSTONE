# Indexed crank, standing height and wheel contact

December 29, 2026 · V127 Dynamic, Dec 28 chassis and V4 mounts · Offline MuJoCo

**Keep the current idlers in the simulation and check the crank angle against the assembled leg.** With the intended 60° correction the front-right cable supplies 80.23 N·m at H = 30°. The four-corner model requires 82.25 N·m per hip on average, so the modeled spring supports 97.54% of that demand. The [as-exported case](suspension.md) still reaches dead center at ride. The [two alternative routes](cable-options.md) are fallback layouts if the crank orientation cannot be corrected.

## What the simulation assumes

The [reader](../cad/suspension.py) checks the inspected chassis and leg exports. In the front-right YZ plane, +Y points aft and +Z points up. The first pulley center is 22.555 mm forward and 103.500 mm above the hip, with a 14 mm cable radius. The [indexed calculation](../cad/installed_suspension.py) rotates only the modeled pin by +60° about the hip at H = 0°. Its coordinates change from (−55.065, 46.388) to (−67.706, −24.494) mm. No shared CAD was edited. Check the locating features and crank-to-leg assembly before relying on this phase.

Take λ₂ = 90° − H. The exported crank direction corresponds to λ₂ = 30° at H = 60°, while the leg in the export has H = 0°. The corrected cable's zero moment arm occurs near H = 90°. That angle only defines the preload reference. The folded simulation stays within 0–60°. A MuJoCo spatial tendon agreed with the changing tangent and wrap length and moment arm at 241 poses within 10⁻⁶ mm and 10⁻⁶ mm/rad.

At λ₂ = 0, assume 13.5 mm of spring compression. During motion the change in spring compression is half the change in cable length. Rope tension is half the spring force. The effective rope stiffness is one quarter of spring stiffness. At ride, the predicted spring compression is 43.08 mm and the arm is 70.89 mm.

| Spring | Rope stiffness (N/mm) | Tension at ride (N) | Assistance (N·m) |
|---|---:|---:|---:|
| 300 lb/in nominal | 13.13 | 1,132 | 80.23 |
| 700 lb/in static comparison | 30.65 | 2,641 | 187.19 |

The 84.976 kg fixture uses [V127 moving groups](v127.md), moving-belt constraints, all-aft legs and the same front-right suspension law on every corner. The nominal case carries no additional payload. The 700 lb/in row uses the same preload solely to show sensitivity. These results are specific to V127. A different mass revision or front/rear layout changes the load split and average required torque.

## Standing and changing height

The unchanged C controller requested 0, +4, 0, −4 and 0 mm relative to 446.3 mm in five 1.2 s holds. The table gives the median of the last 200 ms of the initial hold, the next two nonzero height changes relative to that median, and the lowest wheel load after the 240 ms startup. Values use a 0.125 ms physics step. Pulsed runs apply 150 ms at front left on the up step and rear right on the down step with 2 ms command delay. The unforced comparison has zero delay.

| Pulse | Initial height (mm) | Rise (mm) | Drop (mm) | Minimum load (N) |
|---|---:|---:|---:|---:|
| None | 443.376 | +3.961 | −3.987 | 142.98 |
| 150 N | 443.374 | +3.934 | −4.068 | 142.81 |

The spring leaves a 2.92 mm initial height error. Each additional mm of modeled preload adds 1.862 N·m at ride. At a 0.5 ms step the unforced model settled at 441.30, 443.38 and 445.45 mm for 12.5, 13.5 and 14.5 mm preload. Balancing mean gravity alone predicts 14.587 mm, which still settled 0.67 mm low at 445.63 mm. The mean ignores unequal corner loads, tire compression and closed-loop response. All eight sensitivity trials with zero and 150 N pulses completed. Retain 13.5 mm as the nominal assumption until measured.

## What a 5 ms read missed

The [contact probe](../cad/f03_trials.py) recomputes contact on a copy of the physics state to avoid disturbing integration. The point check requires every tire to exceed 1 N and no other contact at each controller read. The optional interval check also requires every intervening sample to exceed 1 N. It can only withdraw support. The logged instantaneous loads remain unchanged. Both use the same C decision, with no look-ahead. A veto ends the trial, so it measures detection time only.

| Physics step (ms) | First RR zero (ms) | Point veto (ms) | Interval veto (ms) |
|---:|---:|---:|---:|
| 1 | 1343 | 1560 | 1345 |
| 0.5 | 1342.5 | 1590 | 1345 |
| 0.25 | 1342.5 | 1580 | 1345 |
| 0.125 | 1342.5 | 1580 | 1345 |

The first rear-right unloading under 400 N lasted two samples on the finest grid. At 1345 ms the instantaneous loads had recovered. The interval check caught the event 215–245 ms earlier across all four grids. The zero and 150 N runs gave identical results with either check. The contact model, sampling grid and threshold affect this result. There is no verified physical load sensor with this bandwidth. Neither response time nor recovery on hardware follows from the simulation.

At the finest step H spanned 28.02–31.07° without a pulse and 24.81–31.08° under 150 N. These are observed excursions. Inward-facing knees on the same tracks would require a separate asymmetric clearance test because the [equal-angle sideplate check](suspension.md) reaches first touch at 28.37°. Confirm the rear layout, installed spring seats, loaded angles and rope retention before choosing a physical operating range.

## Reproduce

From the [app](../README.md), supply the inspected coarse chassis and V127 Dynamic ZIPs. The first command runs 24 trials, the second eight. The tests also run without CAD.

```sh
python -B -m cad.installed_suspension CHASSIS.zip V127.zip --refine
python -B -m cad.installed_suspension CHASSIS.zip V127.zip --trim
python -B -m unittest test_installed_suspension test_suspension test_cable_options
```
