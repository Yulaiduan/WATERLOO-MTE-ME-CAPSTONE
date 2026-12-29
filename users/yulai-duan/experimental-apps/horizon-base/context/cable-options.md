# Can the exported crank keep leverage?

Yulai Duan with Codex · December 29, 2026 · Based on `67eaaf8` · Offline front-right geometry

**Check the intended crank phase first.** It preserves the two fixed idlers and gives the most wrap. If the crank must stay as exported, the level alternative keeps the existing upper cable line and gives 74.69 N·m at ride. Its first idler moves 128.05 mm aft. Both alternatives need a new mount and cable length check.

| Configuration | First idler Y, Z (mm) | Minimum wrap (°) | Minimum arm (mm) | Spring compression (mm) | Ride assist (N·m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Intended crank, +60° | −22.555, 103.500 | 69.10 | 60.11 | 24.55–60.42 | 80.23 |
| Exported crank, level exit | +105.496, 103.500 | 21.35 | 57.01 | 21.92–57.73 | 74.69 |
| Exported crank, 8.21° rising exit | +98.336, 95.000 | 10.70 | 59.07 | 22.38–58.31 | 76.08 |

Arm and compression cover the provisional H = 0–60° sweep. Ride is H = 30°. Wrap includes the preload reference at H = 90°. All three reach dead center near 90°. The lower mounting height is an illustrative tradeoff. Its extra 1.40 N·m at ride costs 10.64° of minimum wrap. No minimum acceptable wrap or hardware range is established.

## Why the outlet matters

The [installed chassis check](suspension.md) defines +Y aft and +Z up from the hip. In the same coarse export, face 4 of the front-right rope mesh spans Y = −22.555 to +157.250 mm at centerline Z = 117.500 mm. The second pulley (`Rope_Pulley__copy__1`, bore face 11) is at (+157.250, 103.500) mm. Keep this pulley fixed and use the upper common tangent of the two 14 mm pitch circles.

- Rotating the first center 60° clockwise about the hip would reproduce the intended crank-to-idler geometry. At (+78.356, 71.283) mm the exit rises 22.21° to the second pulley. The minimum signed wrap becomes −13.12°, so the assumed path loses contact. No torque is credited for this route.
- With the exported crank the existing idler gives zero leverage at H ≈ 30°. The previous Y = +22.555 mm location reverses at 54.59°. At Z = 103.5 mm even Y = +32.679 mm only moves dead center to 60°. To place it at 90°, solve Y = (Z cos θ + 14 mm) / sin θ for the radial tangent, where θ = 139.88846° − H.

## Assumptions and checks

Take λ₂ = 90° − H. The intended case assigns the exported pin direction to λ₂ = 30°. This interpretation still needs an assembly check. At each H, the [calculation](../cad/cable_options.py) finds the pin tangent and adds the changing first wrap to the straight span L. The signed arm is −dL/dH in mm/rad. Its extrema and the wrap extrema occur at interval ends or where the pin radius parallels the contact normal. Length extrema also include dead center.

Assume a 300 lb/in spring, no human payload and 13.5 mm spring compression at λ₂ = 0 for each route separately. With a lossless 2:1 tackle the compression changes by half the cable length change and tension is half the spring force. Negative signed compression means slack. Check actual clocking, spring seats, carriage travel, rope retention and clearance through the loaded sweep before treating any result as usable. The planar screen omits out-of-plane offsets, mounting constraints and collisions, including the conditional knee interference in the [earlier analysis](suspension.md).

From the [app](../README.md), run `python3.11 -B -m cad.cable_options` and `python3.11 -B -m unittest -v test_cable_options`. All five tests passed, including a 0.1° sweep against analytic extrema, a finite-difference check of the moment arm and rejection of the lost-wrap case.
