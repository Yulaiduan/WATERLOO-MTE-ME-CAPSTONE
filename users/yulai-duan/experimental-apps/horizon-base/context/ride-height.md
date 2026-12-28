# C2 · Ride height and spring sensitivity

Yulai Duan · 2026-12-27 · V4 simulation based on `7f2a00e`

**Measure loaded neutral height first.** With 90% of the modeled spring support, the simulated chassis rose 4.14 mm on a +4 mm request but remained 4.84 mm below the original model pose. Correct travel alone would have hidden the starting error.

## Repeated height commands

The [script](../ride_height.py) uses the [C LQR](../base.c) without a physical input device. It sends zero speed and yaw and requests 0, +4, 0, −4, 0 mm. Each hold lasts 1.2 s. A neutral session opens at 200 ms and starts holding at 240 ms. The step applies the whole change. The ramp applies five increments of 0.8 mm, 40 ms apart. Both reach the same final request. This ramp is a candidate for further trials, with no change to the default controller.

| Assumption | Loaded neutral from model reset | Rise / fall from neutral, step | Worst overshoot, step → ramp | Longest settling, step → ramp |
| --- | ---: | ---: | ---: | ---: |
| Nominal | −0.09 mm | +4.00 / −4.02 mm | 0.519 → 0.433 mm | 375 → 295 ms |
| 10 ms actuator lag | −0.09 mm | +4.00 / −4.02 mm | 0.598 → 0.487 mm | 390 → 290 ms |
| 90% spring support | −8.98 mm | +4.14 / −4.03 mm | 0.649 → 0.561 mm | 435 → 505 ms |
| 110% spring support | +8.52 mm | +3.87 / −3.98 mm | 0.528 → 0.444 mm | 380 → 300 ms |

The ramp reduced the worst overshoot in all four cases. It made the slowest transition with reduced support 70 ms longer. In the nominal step test the two returns to neutral ended within 0.01 mm of the first settled height. The spring changes are sensitivity tests. They are not supplier tolerances or a spring identification result.

## How to repeat and interpret

From the [app folder](../README.md), run `python -B ride_height.py` and `python -B test_ride_height.py`. The [five tests](../test_ride_height.py) cover goal timing, both directions, ramp response, static sag and rejection of interrupted traces. The script writes eight CSVs and `summary.json` under `results/height/`.

- Python 3.11.16, NumPy 2.4.6, MuJoCo 3.14.0, seed 7. The [fixture](../sim/model/fixture.json) runs on flat ground at a 1 ms physics step, a 5 ms controller interval and 40 ms goal interval. Each case changes only the stated [assumption](../sim/calibration.json).
- The plant's vertical position is used only for scoring. The controller estimates height change from four hip angles. The first hold's last 200 ms defines the median loaded neutral. Each subsequent hold uses its own last 200 ms. All changes are relative to the first median.
- Overshoot is the largest excursion beyond the requested displacement in the direction of the change. Settling starts at the first command of each transition and requires remaining within 0.5 mm until the end of the hold, with at least 200 ms of samples. This is a comparison rule. The hardware team must define its own tolerance.
- An active veto ends the trial and discards its score. None of the eight runs lost eligibility or reached a modeled torque limit. The support signal came from simulated contacts. There was no measured payload, encoder error, drive bus or real wheel-load sensor.

On the [corner fixture](bring-up.md), record spring setting, wheel load, compression and rebound. On the supported chassis, use an independent gauge at a marked datum and record absolute height before applying offsets. Correct the load model and reference before changing gains.
