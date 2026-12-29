# V127 steering under combined drive and tire changes

December 28, 2026 · Four-corner simulation · Moving belts

**Measure signed shaft torque and speed on the same clock as heading.** The [two changes that give nearly equal yaw](f03-steering.md) give different torque for each unit of speed error. A weaker drive needs a larger speed error to deliver the same torque. Higher lateral resistance reduces body rotation per unit of turning moment. The [new comparison](../cad/f03_balance.py) found both effects together in a separate simulated turn.

| Left turn at +0.40 rad/s, 0.5 ms physics | Mean absolute input torque (N·m) | Estimated drive moment (N·m) | Body yaw (rad/s) | Yaw per drive moment (µrad/s per N·m) |
|---|---:|---:|---:|---:|
| Reference | 3.253 | 83.02 | 0.007991 | 96.26 |
| Input gain reduced by one third | 2.201 | 56.17 | 0.005407 | 96.26 |
| Lateral coefficient raised from 0.70 to 0.85 | 3.274 | 83.56 | 0.005455 | 65.28 |
| Both changes together | 2.211 | 56.41 | 0.003683 | 65.28 |
| Contact impedance ratio raised from 1 to 4 alone | 3.364 | 85.85 | 0.002066 | 24.06 |

## How to separate the effects

Over the steady second from 1 to 2 s, Δ is the mean of the right wheels minus the mean of the left. The track B is 0.638 m, wheel radius R is 0.150 m and the signed shaft ratio G is −3. With parallel wheels and ideal belts, drive moment M ≈ G B Δτ / R, using signed input torque. The table uses absolute values only for its first column of measurements. Convert the post-slew shaft target and actual shaft rate into turn rates A and W by multiplying their respective differences by R / (G B). Let Y be the independent rate of change of heading.

| Quantity | Estimate | Independent comparison |
|---|---|---|
| Drive speed error per moment | (A − W) / M | Inverse of input gain times R² / (G² B²) for the proportional drive |
| Longitudinal slip per moment | (W − Y) / M | Negative right-minus-left forward contact velocity divided by (B M) |
| Lateral motion per moment | Y / M | Front-minus-rear sideways contact velocity divided by (wheelbase × M) |

To predict another turn, divide A by the sum of the three estimates to obtain M. Multiply M by the lateral estimate to predict Y. For the combined case use the drive term from the weaker drive and both tire terms from the higher lateral resistance trial. The sum equals A / M by definition in a fitted run. The useful test is prediction on a separate run.

## Checks and limits

Only the first three left turns in the table supplied coefficients. Across 21 held-out runs, including both changes together, the largest relative yaw error was 0.005%. The combined left turn gave 0.00368265 rad/s against 0.00368283 predicted. These are repeatable runs of the same ideal simulator with the interventions known. Physical prediction accuracy remains unknown.

The 36 trials used +0.40, −0.40 and −0.30 rad/s equivalents with 0.24 m/s forward speed at 0.5 and 1 ms. The smaller command scales the post-mixer wheel difference by 0.75. Six impedance controls reduced both slip terms by about a factor of four at unchanged friction. This dependence on model compliance prevents interpreting the lateral response as measured tire friction. Six deliberately slippery trials at lateral coefficient 0.07 reached the friction limit and were excluded from the linear fits. Every run retained support without drive clipping.

Across the 30 unsaturated trials the estimated drive moment agreed with the forward contact moment and opposing lateral moment to within 0.082%. The two slip estimates agreed with direct point velocities to within 0.153%. The 1% numerical cross-check applies to this fixture alone. Unequal rolling radii, shaft losses, acceleration, braking and sensor bias can invalidate the balance. Verify input and wheel signs, loaded radius and torque conversion separately. Compare both axle loads and slip velocities in a held-out mirrored turn before changing gains.

## Reproduce

Run from the [app folder](../README.md) with a trusted V127 Dynamic export. The [eight tests](../test_f03_balance.py) use synthetic inertials. All 16 tests in the command below passed. A missing slip sample initially reached the trace summary before validation. The balance now rejects incomplete and missing samples first.

```sh
python -B -m cad.f03_balance DYNAMIC.zip
python -B -m unittest -v test_f03_balance test_f03_steering
```
