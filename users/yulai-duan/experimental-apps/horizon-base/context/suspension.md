# As-exported crank at the 30° ride target

**December 29 update.** The [intended crank](installed-suspension.md) is offset 60° from the export and provides 80.23 N·m at ride. The results below describe the earlier, uncorrected CAD pairing only.

December 28, 2026 · Front-right chassis and V127 Dynamic · Offline MuJoCo

**The modeled cable passes through the hip axis at 30° folded. It supplies no useful lifting moment there, regardless of spring force.** The 84.98 kg four-corner model needs 82.25 N·m per hip on average to hold that pose, above the assumed 74.31 N·m stall torque. The existing ±4° command envelope limits the simulated servo to 24.43 N·m at rest there. That leaves a mean shortfall of 57.82 N·m even at the most assisting command. The old [cosine assistance](f03-trials.md) masked this problem. Do not use the earlier 5.21 mm height error to select preload.

## Registration and range

The [geometry reader](../cad/suspension.py) uses the Dec 28 coarse rigid chassis and [V127 Dynamic](v127.md) exports. It requires the inspected URDF digests and checks selected mesh features. The older master assembly still showed all four knees pointing aft in its top view. It predates this leg revision. The new rigid chassis has a detailed front-right bellcrank, a cosmetic rope and mirrored route references. It does not establish final rear-leg orientation or cable length.

| Front-right check | Result |
|---|---|
| Hip axis in chassis Y, Z | −349.250, 0 mm |
| Bolt pattern on 82.5 mm radius | All 20 holes within 0.002 mm in the YZ projection |
| Bellcrank registration at H = 0° | Eight matching holes within 0.0005 mm, plus a separate keying feature on V127 |
| Hip X from both belt alignments | −190.644 mm. The tab center remains 0.286 mm from the rope plane |
| Terminal relative to hip, Y, Z | −55.065, 46.388 mm |
| First idler relative to hip, Y, Z | −22.555, 103.500 mm |
| Cable centerline radius | 14.000 mm from the upper strand, 14.003 mm from the terminal face normal |
| Spring seats and slider copy | 162.600 mm separation, 82.296 mm separation between the two modeled slider poses |

These are registration residuals on CAD meshes. They do not indicate manufacturing tolerance. The previous chassis put the first idler 45.11 mm farther aft. Its 54.6° turnover is obsolete.

Take positive H as the negative of the A06 angle. Rotate the terminal clockwise by H in the YZ view. The variable cable length L is the straight tangent plus the first wrap up to the horizontal exit. The two return spans of 129.1 and 180.1 mm shorten together when the slider moves toward the spring. Thus the spring compression changes by half the change in L for a fixed winch. The hip assistance is −F dL/dH / 2 with F in newtons, L in metres and H in radians. The sign reverses at 30°. The analytic length and derivative agreed with a separate MuJoCo cylinder and spatial tendon over 241 poses from 0° through 60° to within 10⁻⁶ mm and 10⁻⁶ mm/rad.

- **Carriage travel.** The 24 mm bolt head has 6.90 mm of nominal travel to the middle tube. A taut cable held at its exported length would use this at H = 13.25°, and require 11.05 mm at H = 30°. At least 8.31 mm of winch take-up would be needed just to avoid that geometric overlap at 30°. A 700 lb/in coil would require about 22.09 mm of take-up to start carrying load at 30° and the 300 lb/in coil about 36.11 mm. With zero take-up neither remains loaded across the path. The geometric intersection assumes a taut cable throughout. This is not a measured hard stop or an adjustment recommendation.
- **Knee clearance.** If the rear knees instead face inward on the same lateral stations, reflecting the front femur sideplate across the midplane gives first touch at 28.37° for equal angles while retracting from 30°. The gap is 8.52 mm at 30°. This test does not apply to the older all-aft layout and does not cover asymmetric articulation or other collision pairs.
- **Loaded travel.** The next table gives two necessary mean torque conditions on the approach to 30°. The stall column allows the full motor limit. The servo column also applies the ±4° command bound. At rest, maximum assist is the smaller of stall and 350 N·m/rad times (34° − H) in radians. A corner can saturate earlier. These values cannot establish a hardware range.

## Standing and contact

The [trial runner](../cad/suspension_trials.py) replaces only the old assistance law. It repeats the measured front-right geometry on all four previous V4 mounts, retaining their mass distribution, contact model, track, actuator model, original C controller and moving-belt coupling. The static calculation displaces all hips together, keeping the wheel centers stationary. Projection of the MuJoCo gravity vector agrees with an independent potential-energy difference. The trials assume lossless massless cable, fixed winch, no spring damping or load-dependent routing, and no additional mechanical stops. A run ends on the first crossing of the existing 0–60° folded test interval.

The chassis mesh names two [FOX steel springs](https://tech.ridefox.com/bike/general-info/918/spring-calculator--all-rear-shock-spring-information). Part 803-04-154 is 300 lb/in with 155.60 mm free length and 82.296 mm marked travel. Part 803-04-152 is 700 lb/in with 162.61 mm free length and 71.12 mm marked travel. The exported coil is 162.59 mm long. The slider copy displacement matches the 300 lb/in stroke and exceeds the 700 lb/in stroke by 11.18 mm. Neither the purchased spring nor its working compression is confirmed. Marked stroke does not establish solid height.

| Rate (lb/in) | Assumed compression at 30° (mm) | Stall bound | Servo bound | Initial height (mm) | Lowest reaction with 150 N (N) |
|---:|---:|---:|---:|---:|---:|
| 300 | 10 | 13.94° | 13.94° | Folded limit at 0.354 s | Pulse never reached |
| 300 | 20 | 23.76° | 22.17° | Folded limit at 0.399 s | Pulse never reached |
| 300 | 40 | 27.62° | 23.81° | 379.97 | 127.81 |
| 700 | 10 | 25.21° | 22.61° | 374.38 | 107.93 |
| 700 | 20 | 28.04° | 24.27° | 381.13 | 139.67 |
| 700 | 40 | 29.11° | 26.11° | 400.94 | 133.69 |

Even allowing full marked compression at every angle, irrespective of the slider, the mean servo-plus-spring limit is 25.76° for the 300 lb/in spring and 27.42° for the 700 lb/in spring. This optimistic calculation overstates the available stroke of the shorter coil. Neither result overlaps the conditional inward-facing clearance interval below 30°. The all-aft case avoids that specific knee-to-knee constraint but still lacks torque at the target.

The height column averages the last 0.2 s of the first 1.2 s hold without pulses at a 0.5 ms step. It is not a claim of convergence. The contact column covers every physics step from 0.24 s on, in a separate delayed run. At 700 lb/in and 40 mm, the +4/−4 mm requests produced only +2.06/−2.08 mm without pulses. No 150 N run met both relative height and tilt recovery criteria.

Both 1 and 0.5 ms gave the same outcome classes. Of 36 scheduled trials, 12 reached the folded limit before the first possible pulse, 16 finished and eight ended in support veto after a 400 N pulse. The first zero reaction in those eight was at the rear right, 1.287–1.327 s into the run. Each initial zero fell between 200 Hz reads. The later veto timing varied with step size. The largest moving-belt equation residual was below 2.5 × 10⁻⁶ rad.

## Decision and reproduction

Confirm the actual pin angle and cable tangent in a side view of one installed corner with the hip, axle and first idler visible. Record the installed spring part number, spring seat spacing, winch position and the nearest carriage clearance at that same angle. Resolve rear-leg orientation and compare measured actuator torque with the actual corner load before assigning any usable interval. Do not increase controller travel or preload to offset a lost moment arm.

From the [member app](../README.md), use the inspected private ZIPs. The tests use small offline fixtures.

```sh
python -B -m cad.suspension CHASSIS.zip DYNAMIC.zip
python -B -m cad.suspension_trials CHASSIS.zip DYNAMIC.zip
python -B -m unittest test_suspension
```
