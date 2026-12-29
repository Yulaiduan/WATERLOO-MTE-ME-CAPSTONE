# Supported standing and transient unloading with F03

December 28, 2026 · Offline MuJoCo comparison with the bounded C controller

**Update.** The [chassis cable study](suspension.md) replaces the assumed cosine assistance for a separate sensitivity test. It found a loss of leverage at the ride angle. The results below retain the earlier assistance model.

**The moving-belt model starts 5.21 mm low and tracks the requested ±4 mm travel closely.** During a 400 N pulse, the rear right wheel first reached zero simulated reaction between 1.33175 and 1.332 s across four moving-belt step sizes. The 200 Hz controller missed that sample in every case. Use independent, faster contact measurements when checking the physical corner.

## Model and assumptions

The [trial](../cad/f03_trials.py) uses the corrected [F03 Dynamic groups](../cad/f03.py) and the [existing four-corner mount](../cad/assembly_trials.py). F03 replaces the earlier V126 corner for this experiment. The locked zero-pose groups remove massless export helpers and treat belt mass as carried by the corresponding link. The simulation retains V4 pivot locations, mirrored left corners, collision geometry, tires, spring law and wheel-side torque control. The [steering test](f03-steering.md) also applies torque at the drive input.

| Per corner | Mass (kg) |
|---|---:|
| Fixed parts and drive input | 0.951115 + 0.535046 |
| Remainder of assumed 3.56 kg hip group | 2.073839 |
| Upper link and intermediate shaft | 2.805208 + 0.512290 |
| Lower link | 1.853989 |
| Wheel shaft and remainder of assumed 2.70 kg wheel | 0.332529 + 2.367471 |

Adding four corners to the 39.25 kg chassis box gives 84.976 kg. Omitting the unassigned hip mass gives 76.681 kg. These are alternative mass assumptions. The tire center lies 24.488 mm farther out than the F03 shaft joint origin after aligning the folded frames. Alignment was checked using the mounting plate, fixed pulley and link plate meshes. Check actual track, wheel mass, hip hardware and loaded height before tuning.

Use folded angles H at the hip, K at the knee, W at the output, D at the input and E at the intermediate shaft. All five are opposite the corresponding raw F03 revolute signs. The fixture uses hip = π − H, knee = K − π and spin = −W. Both comparisons impose K = 2H and model the 30 to 45 tooth ratio as exactly 2/3.

- **Leading assumption (`belt`).** Moving, open belts without slip give D = 3(W − H) and E = 1.5W − 2H. Each F03 gear relation references a planar belt mate and a revolute mate. The wheel marker held its angle in the front view during a hip sweep. A +120° A03 drive sweep gave 40° clockwise wheel rotation in that view. Together these observations support a 3:1 reduction with carrier motion.
- **Shaft-only counterfactual (`cad`).** The historical command name selects D = 3W and E = −1.5W. Omitting the belt planes preserves the fixed-hip reduction, but predicts wheel rotation with hip motion when the drive is held.

The observed view directions do not establish positive motor or encoder signs on hardware. The 12 guide and shaft equations stayed within 3.64 × 10⁻⁶ rad across the stance and unloading runs. A separate check of all six mounted groups on each corner at five poses per model found no mass change or centroid or tensor discrepancy above 10⁻¹² in SI units relative to the reduced groups.

## Height and pending joint stops

The [standing sequence](standing-trials.md) commands 0, +4, 0, −4 and 0 mm at 1.2 s intervals. The first loaded plateau sets the relative reference. The absolute reference is 446.30 mm. A 150 ms downward force acts at the front left hip during the upward step, then at the rear right hip during the downward step. Pulse runs include a 2 ms delay. Recovery requires 0.5 mm height and 0.5° tilt tolerances through the rest of the plateau for at least 200 ms.

| F03 moving belts at 0.5 ms | Loaded offset (mm) | Up / down travel (mm) | Recovery after release |
|---|---:|---:|---|
| No pulse | −5.21 | +4.10 / −4.02 | Absolute target missed |
| 150 N | −5.21 | +4.03 / −4.11 | 590 / 625 ms relative |
| No pulse, omit unassigned hip mass | +6.45 | +3.91 / −3.98 | Absolute target missed |
| 150 N, extra simulated assistance | +0.005 | +3.97 / −4.13 | 575 / 615 ms absolute |

At 150 N with original assistance, the 0.5 ms moving-belt case reached 1.54° peak tilt. The smallest normal reaction was 155.055 N at controller reads and 154.849 N when including intermediate steps. The provisional V4 hip interval of 120° to 180° corresponds to folded H from 0° to 60°. The 150 N primary trials used H from 25.49° to 30.34° and K from 50.98° to 60.68° after rounding outwards. These observed excursions include every integration step. They are not prescribed stops. Recheck with released F03 limits, clearances and tolerances.

Interpolating between separate no-pulse trials at 0 and +6 N·m per hip at 1 ms gives approximately +4.606 N·m of assistance. With this value held fixed, the two integration steps gave a worst absolute plateau error of 0.122 mm under the moving-belt assumption. The change in sign when omitting hip mass makes a physical preload recommendation premature. No control gains or hardware settings changed.

## Which losses does a 5 ms support check see?

The optional probe recomputes contact forces on a copy of the simulation state between controller reads. It checks load agreement at every read and never supplies feedback. A low episode is a contiguous sequence with a minimum wheel reaction of 1 N or less from the first active sample until veto. Under 400 N the first episode lasted one or two integration samples at the rear right wheel, between reads. A zero reaction alone cannot establish a physical gap.

| Coupling | Physics step (ms) | First zero reaction (s) | Low episodes missed before veto | Veto (s) |
|---|---:|---:|---:|---:|
| Moving belts | 1 | 1.332 | 3 | 1.420 |
| Moving belts | 0.5 | 1.332 | 5 | 1.425 |
| Moving belts | 0.25 | 1.33175 | 24 | 1.615 |
| Moving belts | 0.125 | 1.33175 | 4 | 1.365 |
| Shaft-only counterfactual | 1 | 1.332 | 6 | 1.590 |
| Shaft-only counterfactual | 0.5 | 1.332 | 51 | 3.820 |

The two extra moving-belt checks refine the timestep only for a separate contact probe. Both preserve the 5 ms control period, 2 ms command delay, slew rates and zero actuator lag. The first unloading time spans 0.25 ms, while the delay to the first sampled veto ranges from 33.25 to 283.25 ms. In the 150 N runs the minimum stayed between 154.819 and 154.849 N across all four steps. The numerical evidence for transient unloading is stronger than the estimate of the controller delay.

In the finer shaft-only run, the first sampled veto occurred on the second pulse. Controller veto time is sensitive to the integration step and the relative phase of brief reactions and controller reads. None of these runs establishes a safe applied force.

In a separate [virtual load-channel test](force-channel.md), 200 N of lift unloaded each front wheel. The rear wheels retained about 27 N at 200 N of lift and unloaded at 240 N. The nominal channel detected all 16 sustained episodes across modes and steps. A +15 N offset hid every sustained loss. These longer events are separate from the short overload transients above.

## Reproduce

From the [app folder](../README.md), use the inspected private F03 Dynamic ZIP. Run the primary checks for both couplings and refine the moving-belt case. Nine [tests](../test_f03_trials.py) check shaft directions, mounting, mass accounting, travel, support scoring and independent substep sampling.

```sh
for mode in belt cad
do
    python -B -m cad.f03_trials DYNAMIC.zip --mode "$mode"
    python -B -m cad.f03_trials DYNAMIC.zip --mode "$mode" --substeps
done
python -B -m cad.f03_trials DYNAMIC.zip --mode belt --refine
python -B -m unittest test_f03_trials
```
