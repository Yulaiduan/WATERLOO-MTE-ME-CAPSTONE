# DP#25 · VSL V7 structural FEA handoff

**Run all four poses at 540 N upward per wheel.** Use the last column for the common benchmark. The reference forces describe different events and are only for comparison. No safety factor is included.

| Case | Pose | θ₂ (°) | λ₂ (°) | Slide reference (N) | Apply Fₙ (N) |
|---|---|---:|---:|---:|---:|
| 1 | Fall recovery — touchdown | 120 | 30 | 193 | **540** |
| 2 | Fall recovery — peak force | 162 | 72 | 545 | **540** |
| 3 | Fall recovery — max compression | 180 | 90 | 530 | **540** |
| 4 | Ride height — 2g bump | 150 | 60 | 350 | **540** |

Apply at the bottom contact patch. +y points right, +z up, Fᵧ = 0, F_z = Fₙ and λ₂ = θ₂ − 90°. Hold each pose with the corresponding hip torque or an equivalent rotational restraint. Keep spring and belt preload consistent. Record reaction forces, displacements and stress hot spots for each pose.

## What the benchmark represents

The tables below use **static equilibrium** at each pose with DP#25 gravity, distributed link weights and the saved spring and belt settings. No fall accelerations are applied. These are equivalent load cases, not four instants of a single trajectory. The required holding torque is an equilibrium result, not a motor command. If a study omits gravity, changes preload or represents a massless mechanism, recompute the reactions for those assumptions.

For a linear model with unchanged restraints and contact state, solve each pose at 0 N and 540 N with other loads held fixed. Scale the incremental response using `X(F) = X(0) + (F/540) × [X(540) − X(0)]`. Use displacement or stress components and then recompute equivalent stress. Avoid scaling total stresses including preload. Re-solve if the belt unloads, contact changes or a nonlinear response matters. No general 78% reduction applies.

## Original fall study for comparison only

The original 1 m minimum-power trajectory with distributed inertia gives these simultaneous loads. Torques in this table are magnitudes. The common 540 N benchmark does **not** bound the collision or all dynamic loads.

| Case | Actual θ₂ (°) | Time (ms) | Fₙ (N) | Hip (N·m) | Knee AB (N·m) | Horn cable (N) |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 120 | 0+ | 192.62 | 69.38 | 21.41 | 672.69 |
| 2 | 162.35754 | 91.53 | 544.33 | 198.48 | 151.19 | 1355.99 |
| 3 | 180 | 219.56 | 532.18 | 198.48 | 155.29 | 1613.71 |

- Case 1 starts after the idealized inelastic impact. The model removes 25.33 J per leg without resolving the impact force pulse.
- Case 2 uses a rounded benchmark angle. At exactly 162° the dynamic force is 540.50 N.
- Case 3 is just before switching to hold. At rest under equal sharing, the ground force is 177.32 N per wheel.
- Case 4 is a separate nominal 2g load factor, 2 × 72.3 × 9.81 / 4 = 354.63 N. The 150° point during a 1 m recovery would instead have 458.35 N. Neither replaces the 540 N benchmark.

## Static benchmark loads at 540 N per wheel

Signed couples are positive counterclockwise. Hip torque acts on the femur, AB torque on the tibia, and mount torque on the fixed pulley. Spring torque is already produced by the cable force at H. Upper and lower refer to the V7 span labels.

| Case | Hip (N·m) | Cable (N) | Spring (N·m) | Knee (N·m) | Mount (N·m) | ΔT AB (N) | AB upper (N) | AB lower (N) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | -109.610 | 672.686 | -45.014 | 79.129 | 158.258 | 2485.910 | 2817.064 | 331.155 |
| 2 | -203.120 | 1350.468 | -90.993 | 150.512 | 301.025 | 4728.481 | 4728.481 | 0 |
| 3 | -212.780 | 1613.713 | -96.469 | 158.258 | 316.516 | 4971.819 | 4971.819 | 0 |
| 4 | -185.771 | 1160.132 | -82.047 | 137.055 | 274.111 | 4305.722 | 4305.722 | 0 |

Cases 2 and 3 exceed the 198.48 N·m hip limit in static equilibrium. Treat them as imposed structural tests with a rotational restraint. Cases 2–4 exhaust the saved AB preload. The benchmark would need about 4,943 N bulk AB preload just to avoid a negative slack-side result at 180° in the symmetric model.

## How to use the free-body tables

1. Choose a single case and isolate the component being analysed. Coordinates are (y, z) in mm from hip A. Forces are in N and couples in N·m about +x. Multiply couples by 1,000 for N·mm. The diagrams are planar. Use the CAD shaft offsets, bearing spacing, bolt pattern and contact surfaces for 3D load distribution.
2. For an isolated part, use the loads on its own rows. Rᵢⱼ is the total force from i onto j, including the relevant belt preload. R₁₂ acts on the femur at A. R₃₂ and R₅₂ are distinct paths at knee B. R₆₃ acts on the tibia at axle C. Joint resultants are not individual bearing loads. Use support reactions as checks where the FE supports already solve them.
3. For a connected assembly, let the connections transmit internal reactions. Do not also impose those R values. Apply the ground force once. Never add a belt torque to its equivalent tangent forces on the same pulley, or a spring torque to the horn force. Apply forces through realistic interfaces rather than singular point loads when evaluating local stresses.
4. W denotes weight. Include it once if your FE software applies gravity. For the dynamic reference cases, use the fall solver's additional −ma and −Iα terms only in equivalent-static analysis.
5. Link 1 is only fixed pulley a. Its mounting couple excludes spring mounts. S and the remote spring anchor require their own reactions for chassis analysis. Their equivalent cable forces are given below. Resolve the actual 2:1 tackle and physical spring attachments separately for local bracket checks.

### Preload and limitations

Saved bulk shaft preloads are AB 3,130 N, CD 715 N and EF 1,192 N. The appendix reproduces those inputs. AB is the 8 mm pitch, 50/25 tooth leg drive. ΔT = |τ_b| / 0.031831. In the original fall the slack span unloads at 143.94°. In the 540 N benchmark check each lower tension below. Zero entries use V7's zero clamp and assume continued torque transmission. They cannot establish tooth engagement or belt survival.

For the original fall the symmetric model needs about 4,850 N AB bulk preload just to reach zero slack tension at peak demand. The earlier Gates equivalent-load screen gave 6.47–7.06 kN for a new 8MGT-896-21. Use these as sensitivity cases only. The 21 mm width and shock loading remain unverified. Confirm installed tensions and rerun all reactions before design release. A common AB/CD centre adjustment can also raise CD preload. See [Gates installation tension, Formula 14 and Table 11](https://www.gates.com/content/dam/documents-library/catalogs/poly-chain-gt-carbon-drive-design-manual-en.pdf#page=105).

The four poses may miss component peaks. In a separate sensitivity run with AB at 6,762 N and CD held at 715 N, peak |R₁₂| was about 7.84 kN near 128.3°. With CD increased to 3,890 N under the shared-strain assumption, that peak was about 10.99 kN near 127.4°. Sweep the actual installed configuration before choosing a governing case.

## Reproduction notes for another solver or Codex session

- Repository path `users/jonathan-xie/experimental-apps/vsl-solver/v7/`. Open `v7-configs.xlsx` read-only. Find key `DP:25` on `VSL state` (B20 at review, saved 2027-01-01T15:49:43.779Z, “01/01 FINAL MASSES”). Use its snapshot, not the workbook's last-loaded design. The exact model inputs are embedded at the end in case the workbook changes.
- Use Fall Height mode, h = 1 m, minimize power, 120–180°, α = β = φ₀ = 0°. Use fixed GR 28, 140 KV line-to-line, 42 V, 32 kHz, 120 A peak, 1,333 W ceiling. The actual derived hip ceiling is 198.478 N·m. The independent GR takes precedence over stale stored torque and free-speed fields. No proposed 130 N·m belt limiter is active.
- Chassis share 14.125 kg, femur 1.70 kg, tibia 1.20 kg, knee 1.05 kg, wheel 0 kg. Both links are 296.3 mm slender rods. Equal landing across four legs, rigid contact after touchdown, fixed pitch. Reflected motor inertia, belt compliance, tyre compliance and asymmetric impacts are excluded.
- Spring Lab 2 complex case, clockwise, 300 lbf/in, 2:1 tackle. Cable-equivalent k = 13.13451 N/mm and p₀ = 376.783 N. Use those equivalent values directly. The physical spring force is twice the cable tension in the ideal tackle.
- The GitHub checkout may predate the local DP#25 workbook or joint labels. Use the embedded snapshot as the input reference. See `verify-joints.cjs` if available for loading the inline models from `v7-springlab.html` and the scripts `fall-model.js` and `fall-analysis.js`. Use the first loop for the benchmark and the second only to reproduce the original fall. The saved static force fields alone do not represent the fall.

```js
const p = snapshot.parameters
const bench = {...p, loadMode:'yz', Fy:0, Fz:540, Fn:540, Ft:0, beta:0}
for (const theta of [120, 162, 180, 150]) {
  const s = VSLStatic.solve(bench, theta, true)
  console.log(theta, s.Fn, s.bodies, s.maxForce, s.maxMoment)
}
const r = VSLFall.withBelts(p, VSLFall.solve(p, 1, {samples: 4000}))
if (!r.valid) throw Error(r.reason)
const analysis = VSLFallAnalysis.create()
analysis.seed(p, 1, r)
for (const theta of [120, 150, 162.35754, 180]) {
  const s = analysis.solve(p, 1, theta, true)
  if (!s.valid) throw Error(s.reason)
  console.log(theta, s.Fn, s.bodies, s.maxForce, s.maxMoment)
}
```

**Cross-checks.** Peak hip speed 136.31 rpm, hip absorption 990.42 W, hip energy 151.77 J. Peak AB speed 272.63 rpm relative to the femur at touchdown. Peak AB power 1,588.16 W near 148.19°. Peak AB torque 155.29 N·m and tension difference 4,878.66 N at full compression. Fixed pulley mount torque reaches 310.59 N·m. These maxima occur at different times.

## Appendix · 540 N static loads by body

Each force row gives the point of application followed by the force components. Couples are free moments. The listed rows balance before rounding. Use the row for the body under study, including both belt spans where present.

### Case 1 · θ₂ = 120°

| Body | Load | y (mm) | z (mm) | Fy (N) | Fz (N) | Mx (N·m) |
|---|---|---:|---:|---:|---:|---:|
| 1 fixed | R_mount,1 | 0 | 0 | -1333.722 | 2844.188 | — |
| 1 fixed | T_ab,U | 58.233 | 25.724 | 1138.293 | -2576.847 | — |
| 1 fixed | T_ab,L | -51.394 | -37.570 | 195.428 | -267.341 | — |
| 1 fixed | τ_mount,1 | 0 | 0 | — | — | 158.258 |
| 2 femur | R_12 | 0 | 0 | 1273.909 | -4492.242 | — |
| 2 femur | R_32 | 148.150 | -256.603 | -737.722 | 4404.718 | — |
| 2 femur | R_52 | 148.150 | -256.603 | -953.500 | -423.395 | — |
| 2 femur | W_femur | 74.075 | -128.302 | 0 | -16.677 | — |
| 2 femur | F_s | -36.000 | 62.354 | 417.313 | 527.595 | — |
| 2 femur | τ₂ motor | 0 | 0 | — | — | -109.610 |
| 3 tibia | R_23 | 148.150 | -256.603 | 737.722 | -4404.718 | — |
| 3 tibia | R_63 | 0 | -513.207 | 596.000 | 1572.302 | — |
| 3 tibia | W_tibia | 74.075 | -384.905 | 0 | -11.772 | — |
| 3 tibia | T_ab,U | 177.267 | -243.741 | -1138.293 | 2576.847 | — |
| 3 tibia | T_ab,L | 122.453 | -275.388 | -195.428 | 267.341 | — |
| 4 drive | R_14 | 0 | 0 | -357.500 | 619.208 | — |
| 4 drive | T_cd,U | 25.696 | 18.784 | 212.203 | -290.290 | — |
| 4 drive | T_cd,L | -29.116 | -12.862 | 145.297 | -328.918 | — |
| 4 drive | τ₄ | 0 | 0 | — | — | 0 |
| 5 knee | R_25 | 148.150 | -256.603 | 953.500 | 423.395 | — |
| 5 knee | W_5 | 148.150 | -256.603 | 0 | -10.301 | — |
| 5 knee | T_cd,U | 199.543 | -219.035 | -212.203 | 290.290 | — |
| 5 knee | T_cd,L | 89.919 | -282.327 | -145.297 | 328.918 | — |
| 5 knee | T_ef,U | 116.368 | -235.411 | -331.341 | -496.902 | — |
| 5 knee | T_ef,L | 182.395 | -273.531 | -264.659 | -535.401 | — |
| 6 wheel | R_36 | 0 | -513.207 | -596.000 | -1572.302 | — |
| 6 wheel | F_n | 0 | -663.207 | 0 | 540.000 | — |
| 6 wheel | F_t | 0 | -663.207 | 0 | 0 | — |
| 6 wheel | W_6 | 0 | -513.207 | 0 | 0 | — |
| 6 wheel | T_ef,U | -47.673 | -481.417 | 331.341 | 496.902 | — |
| 6 wheel | T_ef,L | 51.367 | -538.598 | 264.659 | 535.401 | — |

Cable force on S at (14, 103) mm is (255.374, -527.595) N. Equivalent remote anchor force is (-672.686, 0) N.

### Case 2 · θ₂ = 162°

| Body | Load | y (mm) | z (mm) | Fy (N) | Fz (N) | Mx (N·m) |
|---|---|---:|---:|---:|---:|---:|
| 1 fixed | R_mount,1 | 0 | 0 | -4314.055 | 1935.836 | — |
| 1 fixed | T_ab,U | 26.063 | 58.082 | 4314.055 | -1935.836 | — |
| 1 fixed | T_ab,L | -13.054 | -62.309 | 0 | 0 | — |
| 1 fixed | τ_mount,1 | 0 | 0 | — | — | 301.025 |
| 2 femur | R_12 | 0 | 0 | 4150.813 | -3712.878 | — |
| 2 femur | R_32 | 281.798 | -91.562 | -3180.396 | 2832.412 | — |
| 2 femur | R_52 | 281.798 | -91.562 | -1813.665 | -157.702 | — |
| 2 femur | W_femur | 140.899 | -45.781 | 0 | -16.677 | — |
| 2 femur | F_s | -68.476 | 22.249 | 843.248 | 1054.845 | — |
| 2 femur | τ₂ motor | 0 | 0 | — | — | -203.120 |
| 3 tibia | R_23 | 281.798 | -91.562 | 3180.396 | -2832.412 | — |
| 3 tibia | R_63 | 0 | -183.123 | 1133.659 | 908.348 | — |
| 3 tibia | W_tibia | 140.899 | -137.343 | 0 | -11.772 | — |
| 3 tibia | T_ab,U | 294.830 | -62.521 | -4314.055 | 1935.836 | — |
| 3 tibia | T_ab,L | 275.271 | -122.716 | 0 | 0 | — |
| 4 drive | R_14 | 0 | 0 | -680.005 | 220.947 | — |
| 4 drive | T_cd,U | 6.527 | 31.154 | 351.939 | -73.736 | — |
| 4 drive | T_cd,L | -13.031 | -29.040 | 328.066 | -147.211 | — |
| 4 drive | τ₄ | 0 | 0 | — | — | 0 |
| 5 knee | R_25 | 281.798 | -91.562 | 1813.665 | 157.702 | — |
| 5 knee | W_5 | 281.798 | -91.562 | 0 | -10.301 | — |
| 5 knee | T_cd,U | 294.852 | -29.255 | -351.939 | 73.736 | — |
| 5 knee | T_cd,L | 255.736 | -149.642 | -328.066 | 147.211 | — |
| 5 knee | T_ef,U | 272.360 | -54.546 | -578.727 | -147.559 | — |
| 5 knee | T_ef,L | 295.920 | -127.056 | -554.933 | -220.789 | — |
| 6 wheel | R_36 | 0 | -183.123 | -1133.659 | -908.348 | — |
| 6 wheel | F_n | 0 | -333.123 | 0 | 540.000 | — |
| 6 wheel | F_t | 0 | -333.123 | 0 | 0 | — |
| 6 wheel | W_6 | 0 | -183.123 | 0 | 0 | — |
| 6 wheel | T_ef,U | -14.157 | -127.600 | 578.727 | 147.559 | — |
| 6 wheel | T_ef,L | 21.183 | -236.364 | 554.933 | 220.789 | — |

Cable force on S at (14, 103) mm is (507.220, -1054.845) N. Equivalent remote anchor force is (-1350.468, 0) N.

### Case 3 · θ₂ = 180°

| Body | Load | y (mm) | z (mm) | Fy (N) | Fz (N) | Mx (N·m) |
|---|---|---:|---:|---:|---:|---:|
| 1 fixed | R_mount,1 | 0 | 0 | -4943.047 | 534.114 | — |
| 1 fixed | T_ab,U | 6.839 | 63.294 | 4943.047 | -534.114 | — |
| 1 fixed | T_ab,L | 6.839 | -63.294 | 0 | 0 | — |
| 1 fixed | τ_mount,1 | 0 | 0 | — | — | 316.516 |
| 2 femur | R_12 | 0 | 0 | 4758.675 | -2375.216 | — |
| 2 femur | R_32 | 296.300 | 0 | -3751.047 | 1062.342 | — |
| 2 femur | R_52 | 296.300 | 0 | -1907.000 | -10.300 | — |
| 2 femur | W_femur | 148.150 | 0 | 0 | -16.677 | — |
| 2 femur | F_s | -72.000 | 0 | 899.371 | 1339.851 | — |
| 2 femur | τ₂ motor | 0 | 0 | — | — | -212.780 |
| 3 tibia | R_23 | 296.300 | 0 | 3751.047 | -1062.342 | — |
| 3 tibia | R_63 | 0 | 0 | 1192.000 | 540.000 | — |
| 3 tibia | W_tibia | 148.150 | 0 | 0 | -11.772 | — |
| 3 tibia | T_ab,U | 299.720 | 31.647 | -4943.047 | 534.114 | — |
| 3 tibia | T_ab,L | 299.720 | -31.647 | 0 | 0 | — |
| 4 drive | R_14 | 0 | 0 | -715.000 | 0 | — |
| 4 drive | T_cd,U | -3.419 | 31.646 | 357.500 | 38.628 | — |
| 4 drive | T_cd,L | -3.419 | -31.646 | 357.500 | -38.628 | — |
| 4 drive | τ₄ | 0 | 0 | — | — | 0 |
| 5 knee | R_25 | 296.300 | 0 | 1907.000 | 10.300 | — |
| 5 knee | W_5 | 296.300 | 0 | 0 | -10.301 | — |
| 5 knee | T_cd,U | 289.461 | 63.292 | -357.500 | -38.628 | — |
| 5 knee | T_cd,L | 289.461 | -63.292 | -357.500 | 38.628 | — |
| 5 knee | T_ef,U | 298.762 | 38.121 | -596.000 | 38.499 | — |
| 5 knee | T_ef,L | 298.762 | -38.121 | -596.000 | -38.499 | — |
| 6 wheel | R_36 | 0 | 0 | -1192.000 | -540.000 | — |
| 6 wheel | F_n | 0 | -150.000 | 0 | 540.000 | — |
| 6 wheel | F_t | 0 | -150.000 | 0 | 0 | — |
| 6 wheel | W_6 | 0 | 0 | 0 | 0 | — |
| 6 wheel | T_ef,U | 3.694 | 57.181 | 596.000 | -38.499 | — |
| 6 wheel | T_ef,L | 3.694 | -57.181 | 596.000 | 38.499 | — |

Cable force on S at (14, 103) mm is (714.342, -1339.851) N. Equivalent remote anchor force is (-1613.713, 0) N.

### Case 4 · θ₂ = 150°

| Body | Load | y (mm) | z (mm) | Fy (N) | Fz (N) | Mx (N·m) |
|---|---|---:|---:|---:|---:|---:|
| 1 fixed | R_mount,1 | 0 | 0 | -3476.007 | 2540.987 | — |
| 1 fixed | T_ab,U | 37.570 | 51.394 | 3476.007 | -2540.987 | — |
| 1 fixed | T_ab,L | -25.724 | -58.233 | 0 | 0 | — |
| 1 fixed | τ_mount,1 | 0 | 0 | — | — | 274.111 |
| 2 femur | R_12 | 0 | 0 | 3336.984 | -4277.799 | — |
| 2 femur | R_32 | 256.603 | -148.150 | -2443.704 | 3665.215 | — |
| 2 femur | R_52 | 256.603 | -148.150 | -1651.510 | -248.800 | — |
| 2 femur | W_femur | 128.302 | -74.075 | 0 | -16.677 | — |
| 2 femur | F_s | -62.354 | 36.000 | 758.231 | 878.061 | — |
| 2 femur | τ₂ motor | 0 | 0 | — | — | -185.771 |
| 3 tibia | R_23 | 256.603 | -148.150 | 2443.704 | -3665.215 | — |
| 3 tibia | R_63 | 0 | -296.300 | 1032.302 | 1136.000 | — |
| 3 tibia | W_tibia | 128.302 | -222.225 | 0 | -11.772 | — |
| 3 tibia | T_ab,U | 275.388 | -122.453 | -3476.007 | 2540.987 | — |
| 3 tibia | T_ab,L | 243.741 | -177.267 | 0 | 0 | — |
| 4 drive | R_14 | 0 | 0 | -619.208 | 357.500 | — |
| 4 drive | T_cd,U | 12.862 | 29.116 | 328.918 | -145.297 | — |
| 4 drive | T_cd,L | -18.784 | -25.696 | 290.290 | -212.203 | — |
| 4 drive | τ₄ | 0 | 0 | — | — | 0 |
| 5 knee | R_25 | 256.603 | -148.150 | 1651.510 | 248.800 | — |
| 5 knee | W_5 | 256.603 | -148.150 | 0 | -10.301 | — |
| 5 knee | T_cd,U | 282.327 | -89.919 | -328.918 | 145.297 | — |
| 5 knee | T_cd,L | 219.035 | -199.543 | -290.290 | 212.203 | — |
| 5 knee | T_ef,U | 239.676 | -113.905 | -535.401 | -264.659 | — |
| 5 knee | T_ef,L | 277.796 | -179.932 | -496.902 | -331.341 | — |
| 6 wheel | R_36 | 0 | -296.300 | -1032.302 | -1136.000 | — |
| 6 wheel | F_n | 0 | -446.300 | 0 | 540.000 | — |
| 6 wheel | F_t | 0 | -446.300 | 0 | 0 | — |
| 6 wheel | W_6 | 0 | -296.300 | 0 | 0 | — |
| 6 wheel | T_ef,U | -25.392 | -244.933 | 535.401 | 264.659 | — |
| 6 wheel | T_ef,L | 31.789 | -343.973 | 496.902 | 331.341 | — |

Cable force on S at (14, 103) mm is (401.901, -878.061) N. Equivalent remote anchor force is (-1160.132, 0) N.

## Snapshot inputs

```json
{
  "parameters": {
    "L2": 296.3,
    "L3": 296.3,
    "ra": 63.662,
    "rb": 31.831,
    "rc": 31.83,
    "rd": 63.66,
    "re": 38.199999999999996,
    "rf": 57.3,
    "rw": 150,
    "alpha": 0,
    "phi0": 0,
    "te": 120,
    "tc": 180,
    "m1": 14.125,
    "m2": 1.7,
    "m3": 1.2,
    "m5": 1.05,
    "m6": 0,
    "g": 9.81,
    "beta": 0,
    "Fn": 177.31574999999995,
    "Ft": 0,
    "Fy": 0,
    "Fz": 177.31574999999995,
    "loadMode": "yz",
    "Tab0": 3130,
    "Tcd0": 715,
    "Tef0": 1192,
    "springEnabled": true,
    "springK": 13.134512643485728,
    "hornR": 72,
    "Sv": 103,
    "rs": 14,
    "p0": 376.78312246811083,
    "nu": 0,
    "Su": 14,
    "mc": 56.5,
    "mp": 0,
    "massMode": "distributed",
    "fallTorqueCeiling": 188.02539192140094,
    "motorKV": 140,
    "motorFreeSpeedRpm": 3375,
    "speedSF": 1,
    "motorImax": 120,
    "motorConfigId": "140",
    "motorKvLNOverride": null,
    "motorKtOverride": null,
    "motorOverridesProfileId": "140",
    "motorIndependent": "gr",
    "motorGR": 28,
    "supplyConfigId": "supply-1794872327426",
    "supplyOverridesProfileId": "supply-1794872327426",
    "supplyBusV": 42,
    "supplyKhz": 32,
    "supplyVmaxLN": 16.97,
    "supplyPowerW": 1333,
    "supplyOverheatS": 0.4855,
    "supplyIpeak": 120,
    "supplyIcont": 18.6,
    "fallPowerCeiling": 1333,
    "motorFreeSpeedOverride": null,
    "pulleyWrap": "cw"
  },
  "springLab2": {
    "schema": "vsl-spring-lab2/v1",
    "simple": {
      "rate": 300,
      "rh": 72,
      "s": 103
    },
    "complex": {
      "rate": 300,
      "rh": 72,
      "rs": 14,
      "sv": 103,
      "su": 14,
      "linkSu": true,
      "route": "cw",
      "preloadMode": "fit",
      "manualPreload": null
    },
    "view": {
      "open": false
    }
  }
}
```
