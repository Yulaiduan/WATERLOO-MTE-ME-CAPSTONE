# F03 steering with input-shaft torque

December 28, 2026 · Offline comparison using the [F03 four-corner model](f03-trials.md)

**Use the moving-carrier belt model for F03.** In the Onshape history all three gear relations pair a planar belt mate with a revolute mate. In front view the wheel marker held its orientation during the hip sweep. A +120° A03 drive sweep turned it 40° clockwise. These observations support the 3:1 model. They leave physical signs, zero offsets and travel limits open. The legacy mode name `cad` identifies a shaft-only counterfactual that omits belt carrier motion.

**Measure shaft torque and signed speed alongside heading.** With the belt model, reducing the speed-loop gain and increasing lateral tire resistance gave turn rates within 0.9% of each other. Mean absolute input torque differed by 1.07 N·m. A separate conversion error reduced speed even on the straight. These are simulated changes. The 0.85 lateral coefficient was selected on an earlier 3:1 fixture to produce similar yaw before repeating the comparison on F03.

## Where the yaw request went

The [input-shaft experiment](../cad/f03_steering.py) replays 0.24 m/s forward motion with ±0.40 rad/s or zero yaw using the same C loop and flat-floor [contact probe](steering-load.md). A 0.638 m track gives a 255.2 mm/s right-minus-left command in the left turn. The table summarizes 200 samples from 1 to 2 s at 0.5 ms physics steps for that turn in `belt` mode. Shaft torque is the mean absolute value over four drives. The wheel control row applies torque directly at the rims.

| Change from the input reference | Rim difference (mm/s) | Body yaw (rad/s) | Input torque (N·m) | Longitudinal slip magnitude (mm/s) |
|---|---:|---:|---:|---:|
| Wheel control | 11.22 | 0.007991 | — | 3.06 |
| Input reference | 11.22 | 0.007991 | 3.253 | 3.06 |
| Legacy speed conversion only | 2.80 | 0.001998 | 0.813 | 0.76 |
| Input gain reduced by one third | 7.59 | 0.005407 | 2.201 | 2.07 |
| Lateral friction 0.70 to 0.85 | 9.64 | 0.005455 | 3.274 | 3.08 |

The nominal loaded shafts delivered 4.40% of the commanded speed difference after conversion. The base achieved 45.45% of the kinematic rate implied by those rims, giving 2.00% of the original yaw request. Tire resistance also loads the shafts, so the first shortfall cannot be assigned to motor behavior alone. The longitudinal and lateral contact moments nearly canceled at +83.07 and −83.08 N·m. The same solver changes tangential compliance when the lateral friction coefficient changes. This comparison cannot identify a physical tire coefficient.

The legacy conversion experiment uses 0.75 input turns per wheel turn, the magnitude implied by the [previous CAD relations](assembly-coupling.md), only in the command conversion. The modeled transmission still requires three turns. This gives 0.05983 m/s on the straight against 0.23933 m/s with the F03 conversion. Check this scale error independently of a turn.

## Drive law and assumptions

The transmission expresses input position as a(π − hip) − b·spin in the four-corner coordinates. With knee rate equal to −2 times hip rate, wheel rate relative to the chassis is spin rate minus hip rate. The corresponding input rate is G times wheel rate plus C times hip rate, with G = −b and C = −(a + b). The controller maps the post-slew wheel target to a signed input speed, including the measured hip term. Its feedback is the solved input rate. The simulator applies drive torque only to the input joint. The previous wheel law remains a separate control. The sensor and shaft target are sampled together at the first physics step of each 5 ms tick in the steady window.

The assumed lossless input gain is 12/G² N·m·s/rad. Stall torque is the V4 wheel value divided by |G| and no-load speed is multiplied by |G|. This holds the equivalent gain and limits at fixed hip when changing coordinates. The separate reduced-gain run uses 8/G². These are sensitivity inputs for one servo per corner. Motor-side gearing ahead of the input, backlash, losses, synchronization errors and calibrated current limits are absent.

## What changes if the carrier is omitted?

With wheel and hip angles as independent coordinates, virtual work gives wheel torque G times input torque and a further generalized hip torque C times input torque. The moving carriers cancel the hip term. Omitting them introduces a modeled hip load even though yaw barely changes. Actual hip actuator torque remains unmeasured.

| Left turn, input reference | Moving carriers (`belt`) | Shaft-only counterfactual (`cad`) |
|---|---:|---:|
| G / C in the trial coordinates | −3 / 0 | −3 / −3 |
| Intermediate shaft rate (rad/s) | −2.394 | +2.396 |
| Body yaw (rad/s) | +0.007991 | +0.007992 |
| Mean absolute extra generalized hip torque (N·m) | 0 | 9.759 |
| Right minus left folded hip angle (°) | +0.008 | −1.326 |

Average the two corners on each side before subtracting. Folded angle is π minus the fixture hip coordinate. A right turn reverses both angle differences. The wheel-side control gives approximately +0.008° for both models during the left turn, so applying torque at the wheel hides this distinction. Use signed intermediate shaft rotation and a separate hip sweep with the drive held to check the coupling before inferring steering gains.

All 30 belt trials and 30 counterfactuals completed without controller vetoes or drive clipping. Both couplings use the same 84.976 kg provisional model with bearing corrections and V4 wheel, hip and contact assumptions. Across the three-second belt trials the folded hip angle ranged from 28.42° to 30.05°. These are simulated excursions with provisional limits. Switching between 1 and 0.5 ms physics steps changed mean yaw by less than 3.4 × 10⁻⁹ rad/s in the belt trials. The peak belt constraint error stayed below 2.21 × 10⁻⁶ rad. The sampled input power and its two projections agreed within 5.6 × 10⁻⁷ W.

## Next measurements

1. Measure input, intermediate and output angles against their own carriers. Excite the hip and drive separately. Check the signed input command conversion in a straight trial.
2. Compare synchronized shaft torque, shaft speed, independent rim speed and lateral tire force at matched normal loads. Reserve a mirrored turn as a check. The [steering worksheet](steering-bench.md) uses wheel-side torque, so establish the actual transfer and losses before converting shaft measurements.
3. Use the installed track, loaded radius and mechanical limits when available. No settings were written to the controller or hardware.

## Reproduce

From the [app folder](../README.md) use a trusted dynamic export.

```sh
python -B -m cad.f03_steering DYNAMIC.zip --mode belt
python -B -m cad.f03_steering DYNAMIC.zip --mode cad
python -B -m unittest test_f03_steering
```

A support veto anywhere after activation suppresses the entire run's score. The checker rejects missing motor samples, inconsistent shaft rates, mismatched contact reactions and clipped driven runs. [Eight synthetic checks](../test_f03_steering.py) cover force placement, feedback, moving-hip compensation, clipping, direction, conversion, rejection and a late veto.
