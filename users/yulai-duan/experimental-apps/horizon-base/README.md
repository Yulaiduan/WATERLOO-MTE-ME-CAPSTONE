# HORIZON base control

Yulai Duan · 2026-12-27 · Experimental · Simulation and offline replay only

**Start with the [assembly test plan](context/bring-up.md) and [controls priorities](tasks.md).** Keep the first corner removable for calibration. The software uses scripted speed, yaw rate and height goals at 25 Hz. The same C function runs every 5 ms in host tests and the MuJoCo exercise. It checks sensor freshness and command validity, applies bounded LQR hip corrections and mixes left and right wheel speeds. MuJoCo is its only actuator consumer.

This folder includes the V4 test model, the C core, Python LQR and MPC experiments, a portable replay viewer and optional CAD checks. Physical device drivers, an approved wire protocol, live GPS and powered operation are pending. The [shared interfaces](../../../../shared/README.md) and [firmware](../../../../firmware/README.md) remain separate.

## Latest P0 software

**Keep the first corner removable.** The [measurement layout and load sheet](context/corner-load.md) show where to measure tire force, hip height and axle travel. The [slow unloading test](context/unload-detection.md) showed why a rig needs an independent force reference. Use the [angle sheet](context/corner-fit.md) for signed coupling and the [drive bench sheet](context/actuator-fit.md) for shaft drag.

- [Combined control](context/combined-control.md) compares the bounded C LQR and MPC under simultaneous height changes and off-centre disturbances. Both needed 565 ms for the nominal raised step after the pulse. Keep C LQR as the reference.
- [Command timing](context/send-timing.md) carries recorded IMU arrival times through simulated encoder polling and command transmission. An early feedback poll is a candidate for the bench. No embedded scheduling changes were made.
- [Steering analysis](context/steering-budget.md) separates the measured wheel speed difference in simulation from the resulting heading rate. Turning remains unresolved.

[Review the remaining build inputs](context/hardware-inputs.md). The [full replay](system_replay.py) connects the offline Jetson messages, IMU selection, two simulated drive buses, guarded C scheduler and MuJoCo. It includes the original wheel law and an experimental speed correction. The original law remains the default. Steering and contact detection still need validation.

## Run locally

From the repository root on a system with Python 3.11 and a C11 compiler named `cc`, use a virtual environment. Tested on macOS with Python 3.11.16, MuJoCo 3.14.0 and NumPy 2.4.6.

```sh
cd users/yulai-duan/experimental-apps/horizon-base
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -B design.py --check
python -B -m unittest discover -p 'test*.py'
python -B sim/verify.py --write
python -B exercise.py
python -B p0_replay.py
python -B system_replay.py
python -B compare_controls.py
python -B ride_height.py
python -B release_control.py
python -B combined_control.py
python -B send_timing.py
python -B unload_detection.py
python -B steering_budget.py
python -B virtual_corner.py
python -B corner_load.py results/rig/simulated_reference.csv
python -B sim/run.py --case pulse --controller all
```

- [Full P0 replay](system_replay.py) writes 19 summaries and tick traces under `results/system/`. The [end-to-end checks](test_system_replay.py) inject six original and six additional fault cases. See [assumptions and limitations](context/README.md).
- [First P0 replay](p0_replay.py) runs 15 scenarios with simulated feedback, IMU mounting, mock messages and the C scheduler. Open `results/p0/report.json` for the summary or the corresponding CSV files for each 5 ms tick. [Integrated tests](test_p0.py) cover 11 interruptions and compare nine complete decision traces with the original loop.
- Run `python -B drive_probe.py` for [wheel and tire diagnostics](context/drivetrain.md) and `python -B support_probe.py` for the [lift and contact tests](context/state-estimation.md). The [firmware](context/firmware.md) and [mock drive](context/motor-comms.md) notes describe the clock, feedback units and fault responses.
- `exercise.py` compiles the C loop in a temporary directory. It writes 19 scenario summaries to `results/report.json` and per-tick CSV files to `results/`. Inspect faults and actual motion even when the script exits normally.
- `sim/run.py` runs the standalone Python controllers. Open the generated `sim/runs/<timestamp>/HORIZON_Replay.html` in a WebGL browser. No server is required. The viewer embeds [Three.js 0.188.0](sim/web/THREE-LICENSE.txt).
- `sim/verify.py --write` emits diagnostic curves to `sim/checks/`. Use `python -B sim/sensitivity.py` for parameter sweeps. Use `python -m pip install -r requirements-optional.txt` followed by `python -B steering.py` for the turn plot after running the exercise.
- `sh arm_check.sh` uses GNU Arm Embedded to compile an unlinked Cortex-M33 object. This performs no flash or board I/O.

## Baseline and known failures

| Test | Observed in this experiment |
| --- | --- |
| Public checks | 184 public offline tests and 9 simulator checks passed. The optional recording test passed separately with a private fixture. |
| Logged IMU replay | 30,800 local samples. All four lift directions gave opposing corrections. IMU alone yielded zero valid full requests. |
| Leveling | Peak tilt of 3.23° during the pulse with the bounded C LQR. A +4 mm height command raised the simulated chassis by 3.90 mm. |
| Straight drive | 1.302 m forward and 0.519 m backward on separate command profiles. |
| Steering | **1.52° achieved for a 47.67° integrated request** in the uninterrupted turn at a 0.5 ms physics step. The right-minus-left wheel speed averaged 0.0172 m/s for a 0.2552 m/s request over seconds 1–2. |
| Faults | Host loss, stick loss, release, stop, IMU loss and encoder loss all revoked output with no further requests in the corresponding trace. Physical stopping behaviour remains unknown. |

The steering shortfall persists even when the support check permits the entire turn. In the model, lateral tire forces opposed almost all the yaw moment while wheel torque stayed below its limit. Check the assumed drive and tire behaviour against measurements before adding yaw feedback. The [engineering notes](context/README.md) cover contact sensitivity, provisional limits, CAD status and the differences between the Python and C controllers. See [local instructions](AGENTS.md) before editing.
