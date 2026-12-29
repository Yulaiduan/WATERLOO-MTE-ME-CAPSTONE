# HORIZON base control

Yulai Duan · 2026-12-28 · Experimental · Simulation and offline replay only

**Start with the [assembly test plan](context/bring-up.md) and [controls priorities](tasks.md).** Keep the first corner removable for calibration. The software uses scripted speed, yaw rate and height goals at 25 Hz. The same C function runs every 5 ms in host tests and the MuJoCo exercise. It checks sensor freshness and command validity, applies bounded LQR hip corrections and mixes left and right wheel speeds. MuJoCo is its only actuator consumer.

This folder includes the V4 test model, the C core, Python LQR and MPC experiments, a portable replay viewer and optional CAD checks. Physical device drivers, an approved wire protocol, live GPS and powered operation are pending. The [shared interfaces](../../../../shared/README.md) and [firmware](../../../../firmware/README.md) remain separate.

## Latest P0 software

Use the first two [V127 leg tabs](context/v127.md) for new work. The A06 mate spans −180° to 0°. At −90° the leg straightens and the direction of height change reverses. Keep the existing command range. See the [F03 mass and belt model](context/f03.md). The dynamic tibia and axle move together. A 120° drive sweep produced 40° of wheel rotation. The [loaded model](context/f03-trials.md) held four-wheel support under 150 N pulses and missed brief unloading at 400 N between controller reads. The [steering comparison](context/f03-steering.md) uses a 3:1 reduction. Physical stops and installed masses remain open. V126 is archived.

The [reset timing](context/restart-audit.md) disfavors a repeat of the long commanded reset. [Timed receiver activation](context/receiver-staging.md) reduces modeled skew but still permits partial application. These checks leave the V4 controller and hardware unchanged.

Use the [steering error analysis](context/steering-uncertainty.md) with the [measurement sheet](context/steering-bench.md). The [IMU timing comparison](context/imu-signature.md) helps inspect past events. Keep the [capture trigger](context/capture-trigger.md) independent. The [command delay study](context/receiver-budget.md) uses the [receiver emulator](context/receiver-emulator.md) assumptions. Collect independent masses and poses with the [moving corner worksheet](context/assembly-sheet.md).

For the calculations behind these checks, see the [wheel force comparison](context/steering-load.md), [end of the IMU recording](context/restart-boundary.md), [single-drive command loss](context/delivery-faults.md) and [moving mass and gravity loads](context/assembly-dynamics.md).

The [steering experiment](context/steering-isolation.md), [restart investigation](context/restart-audit.md), [command timing comparison](context/endpoint-timing.md) and [moving assembly preflight](context/assembly-import.md) run independently. The existing drive settings, C scheduler and V4 fixture remain unchanged.

**Keep the bounded C LQR as the reference and leave motor outputs disconnected.** The [standing trials](context/standing-trials.md) reproduced raising, lowering and return to neutral under an off-centre load. With less spring assistance the commanded travel looked correct while the chassis remained 4.56 mm low. Measure the starting height independently.

- [Wheel unloading](context/force-channel.md) compares a simulated force channel with contact labels at all four wheels. It adds a veto during timed height replay. It missed three brief gaps and failed with sensor bias. The original support guard remains.
- [Command delivery](context/command-delivery.md) tests the last frame, partial batches, stalls, lost reports and reboot. A separate replay uses recorded IMU timing. Actual drive responses to delayed and partial updates remain unknown.
- [Removable corner](context/corner-validation.md) checks whether a calibration transfers across drive and spring settings. Keep the [force and displacement references](context/corner-load.md), [shaft marks](context/corner-fit.md) and [drive bench](context/actuator-fit.md) accessible.
- [Steering analysis](context/steering-budget.md) separates wheel response from achieved yaw. Continue the P0 steering experiments in parallel with standing work. Physical rolling trials follow supported checks.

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
python -B system_replay.py --delivery
python -B system_replay.py --plates
python -B delivery_clock.py
python -B endpoint_timing.py
python -B delivery_faults.py
python -B receiver_emulator.py
python -B receiver_budget.py
python -B imu_signature.py --help
python -B steering_uncertainty.py
python -B steering_isolation.py
python -B steering_load.py
python -B steering_bench.py --example
python -B restart_audit.py --help
python -B restart_boundary.py --help
python -B capture_trigger.py --help
python -B -m cad.assembly_import --help
python -B -m cad.assembly_dynamics --help
python -B -m cad.assembly_sheet --help
python -B -m cad.assembly_coupling --help
python -B -m cad.assembly_trials --help
python -B -m cad.assembly_steering --help
python -B force_replay.py
python -B standing_trials.py
python -B compare_controls.py
python -B ride_height.py
python -B release_control.py
python -B combined_control.py
python -B send_timing.py
python -B unload_detection.py
python -B steering_budget.py
python -B virtual_corner.py
python -B corner_validation.py --example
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
| Public checks | 269 public offline tests and 9 simulator checks passed. The optional recording test passed separately with a private fixture. |
| Logged IMU replay | 30,800 local samples. All four lift directions gave opposing corrections. IMU alone yielded zero valid full requests. |
| Leveling | Peak tilt of 3.23° during the pulse with the bounded C LQR. A +4 mm height command raised the simulated chassis by 3.90 mm. |
| Straight drive | 1.302 m forward and 0.519 m backward on separate command profiles. |
| Steering | **1.52° achieved for a 47.67° integrated request** in the uninterrupted turn at a 0.5 ms physics step. The right-minus-left wheel speed averaged 0.0172 m/s for a 0.2552 m/s request over seconds 1–2. |
| Faults | Host loss, stick loss, release, stop, IMU loss and encoder loss all revoked output with no further requests in the corresponding trace. Physical stopping behaviour remains unknown. |

The steering shortfall persists even when the support check permits the entire turn. In the model, lateral tire forces opposed almost all the yaw moment while wheel torque stayed below its limit. Check the assumed drive and tire behaviour against measurements before adding yaw feedback. The [engineering notes](context/README.md) cover contact sensitivity, provisional limits, CAD status and the differences between the Python and C controllers. See [local instructions](AGENTS.md) before editing.
