# HORIZON base experiment context

Yulai Duan · 2026-12-27 · Experimental workspace based on main at `190a632`

The goal is to test the base software while the drivetrain, sensing and CAD are being finalized. See [setup and results](../README.md), [parallel work](../tasks.md), the [IMU implementation](../../../../../docs/design/hardware/imu-implementation.md) and [shared contract conventions](../../../../../shared/README.md).

## Model and boundary

- The [fixture metadata](../sim/model/fixture.json) records source hashes for the November 30 V4 linkage model. This is an experimental model. The [canonical manifest](../../../../../assets/manifest.json) currently has no approved robot. Friction, delays, contact compliance and actuator parameters in [calibration.json](../sim/calibration.json) are assumptions. Record measurements and revision before replacing them.
- Order is front left, front right, rear left, rear right. The simulated chassis starts facing +X in world coordinates. Positive yaw requests a left turn. The [local C types](../base.h) carry body-frame up direction, gyro in rad/s, hip angles and rates in rad and rad/s, wheel surface speeds in m/s, plus sample IDs, validity and local timestamps. Serialize only through a separately reviewed protocol.
- [Operator](../operator_input.py) limits normalized input to ±0.55 m/s forward, ±0.8 rad/s yaw and ±4 mm height offset. On a fresh session open with neutral and the button released, then hold to request motion. The host echoes the MCU timestamp. Expiry is 100 ms after the last accepted goal. A stale sample, stop or fault invalidates the request. Invalid output must never be interpreted as a zero-angle target. The simulator substitutes its own stand reference.
- [C loop](../base.c) expects a 5 ms period with 4–6 ms accepted. IMU and encoder ages are limited to 2 and 5 ms respectively, with consecutive sample IDs. The current simulated feedback assumes coherent 200 Hz updates. Check those assumptions against real device rates and acquisition latency before considering hardware integration.
- [LQR](../sim/controllers.py) uses height, two tilt angles and their rates near a four-contact, 150° ride pose. Height comes from the average hip displacement using the local linkage slope. The C loop limits offsets to ±4°. Wheel speed requests are forward speed plus or minus half the assumed 0.638 m track times yaw rate, scaled together if needed. This is open-loop in yaw.
- Standalone Python LQR has no equivalent ±4° cap. Python MPC predicts ten 20 ms intervals and enforces that bound. The standalone pulse run is useful for inspection, but cannot rank the two fairly. Match constraints before interpreting differences. Run `python -B design.py --check` after changes. Regenerate `gain.h` with `python -B design.py` only after reviewing the changed inputs.

## Evidence and gaps

The [exercise](../exercise.py) uses seed 7 and 1 or 0.5 ms integration. At 1 ms, the instantaneous requirement for more than 1 N under each tire and no other contacts interrupted the turn at 0.460 s and the strip at 1.365 s. At 0.5 ms the turn continued and the strip still tripped. A mean over the preceding 5 ms allowed both to continue, but could hide short losses of contact. Keep it diagnostic. The robot has no verified equivalent support signal yet.

The optional local recording consists of `data/fixture.npz` plus `data/provenance.json` with an extract digest and timestamp scale. It tests the tilt term only. Private data, generated logs, CAD archives, compiled objects and trained weights stay outside this repository. The standard test suite includes synthetic lift directions.

GNU Arm 13.2.1 compiled a 1,592-byte text section for the core. Linking, board timing, motor communication, fault response on the drive and physical performance are unverified. No controller or firmware was deployed. For the last host run, see [the baseline table](../README.md). The immediate investigation is D1 in [tasks.md](../tasks.md).

## Optional CAD check

Run `python -B cad/check_cad.py --leg LEG.zip --chassis CHASSIS.zip --pinned V114.zip` with trusted local URDF exports. The headless check writes `cad/audit/checks.json`. Add `--visuals` for local inspection models before using `python -B cad/preview.py --angle 150` with the optional dependencies. The latest export tested produced zero axle travel on a 5° hip movement. V114 with assumed 2:1 coupling gave about 45.86 mm. Repeat after the mates and coupling are confirmed. This evidence concerns the exported kinematic tree only.
