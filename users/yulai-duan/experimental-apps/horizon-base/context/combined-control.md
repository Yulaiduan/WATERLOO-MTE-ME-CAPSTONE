# Height changes under an off-centre load

Yulai Duan · 2026-12-27 · Offline V4 experiment based on `f9b7f4e`

**Keep the bounded C LQR as the reference.** During the +4 mm step with a 150 N front-left pulse, LQR recovered tilt in 275 ms but took **565 ms** to recover both tilt and height. MPC took 270 ms and 565 ms respectively. Peak hip torque over the entire profile rose from 47.48 N·m to 49.43 N·m with MPC. An IMU reading alone would miss the extra time needed to settle vertically.

## Comparison

Every cell with two times gives milliseconds after pulse removal for the +4 and −4 mm steps. Recovery requires simultaneous tilt ≤0.5° and height error ≤0.5 mm relative to the first loaded neutral, through the final sample of that hold with at least 200 ms of confirmation. These are comparison thresholds. A veto stops the trace without awarding a recovery score.

| Change from nominal | C LQR | Single-clip LQR | MPC | Peak tilt, C / MPC (°) |
|---|---:|---:|---:|---:|
| No pulse, same scoring window | 50 / 225 | 50 / 225 | 50 / 225 | 0.009 / 0.009 |
| 150 N, front left then rear right | 565 / 600 | 565 / 595 | 565 / 595 | 1.513 / 1.477 |
| Rear right then front left | 585 / 575 | 585 / 575 | 585 / 570 | 1.497 / 1.415 |
| 0.5 ms integration | 565 / 600 | 565 / 595 | 565 / 595 | 1.515 / 1.479 |
| 10 ms actuator lag | 710 / 570 | 710 / 565 | 705 / 565 | 1.634 / 1.588 |
| 5 ms command delay | 555 / 590 | 555 / 585 | 555 / 585 | 1.556 / 1.518 |
| 90% spring support | 585 / 615 | 585 / 610 | 585 / 610 | 1.529 / 1.485 |
| 50% hip torque scale | 580 / 620 | 580 / 620 | 575 / 620 | 1.669 / 1.616 |

- **Absolute height.** At 90% support the initial neutral was 8.98 mm below the 446.30 mm reset datum. LQR raised the body 4.10 mm to 441.42 mm. Neither controller recovered the absolute target in either loaded step. Record preload and chassis height independently of encoder motion.
- **Limits.** Under the nominal pulse, C LQR issued a bounded hip target on 34 ticks, single-clip LQR on 54 and MPC on 53. No modeled motor torque limit was reached. At 50% hip torque scale the respective pre-lag requests exceeded a modeled motor limit on 307, 321 and 317 integration substeps. The angle box in MPC does not constrain motor torque.
- **Two additional stress cases.** At 15% hip torque scale, the support check blocked C LQR and single-clip LQR at 1.995 s and MPC at 2.045 s. With a 400 N pulse at nominal torque it blocked the same laws at 1.350 s and 1.545 s. A tire reached zero simulated load in each interrupted trace. Different stopping times prevent a fair comparison of peaks in those runs. Neither input represents a measured operating limit.

## Reproduction and interpretation

Run `python -B combined_control.py` and `python -B test_combined_control.py` from the [app folder](../README.md). The [experiment](../combined_control.py) writes 30 CSV traces and a JSON summary under `results/combined/`. The [tests](../test_combined_control.py) check force location, MPC feedforward, bounded commands, static sag, torque saturation, support loss and solver failure.

1. Each law gets a fresh [V4 plant](../sim/plant.py), seed 7, flat ground, 1 ms integration unless specified, 5 ms decisions and 40 ms scripted goal renewals. The [height sequence](../ride_height.py) holds 0, +4, 0, −4 and 0 mm for 1.2 s each. Speed and yaw stay zero.
2. Apply a world-vertical downward force at the moving hip pivot during the first 150 ms of each nonzero step. The equivalent moment about chassis centre of mass is the rotated lever arm crossed with force. This models an external disturbance without adding payload inertia. The nominal LQR upward step reached 19.57 mm peak tracking error despite settling within 0.1 mm of the requested change.
3. All paths use [C validation and state estimation](../base.c). C clips feedback before adding the height feedforward and clips the sum again. Single-clip LQR uses the double-precision design gain and clips only the sum. This local comparison separates the effect of clipping order to within arithmetic precision. The [matched MPC](../compare_controls.py) holds the current target constant over 200 ms and shifts its optimization variables by the feedforward so the ±4° constraint covers the total offset. The solver has no preview of the disturbance.
4. World height and tilt score the trials. Contact forces supply the existing simulated support check every 5 ms. Shorter losses between ticks may be missed. The CSV records measurements before each request, the upcoming force, the previously applied motor torques and cumulative saturation count. Reported peak motor torques include integration substeps. Held heights use the median of the last 200 ms. Absolute recovery references reset height plus the requested offset. A missing absolute recovery time means the trace did not meet the combined condition.

On Python 3.11 with MuJoCo 3.14, 24 runs completed and six stopped on support loss. All seven regression tests passed. Spring, contact, torque and timing assumptions still need bench data. No device, physical output or firmware change is involved.
