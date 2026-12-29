# HORIZON base experiment context

Yulai Duan · 2026-12-29 · Experimental workspace based on local commit `67eaaf8`

The goal is to test the base software while the drivetrain, sensing and CAD are being finalized. See [setup and results](../README.md), [parallel work](../tasks.md), the [IMU implementation](../../../../../docs/design/hardware/imu-implementation.md) and [shared contract conventions](../../../../../shared/README.md).

## December 29 · Crank phase, mirrored turns and receive timing

- [Intended suspension](installed-suspension.md) compares standing height, spring preload and two ways to catch brief unloading. [Cable options](cable-options.md) checks the fixed second idler.
- [Mirrored steering](steering-mirror.md) tests two command levels, signed offsets and independent slip channels.
- [Goal trace](goal-trace.md) records receive and validation times separately in a host-tested C buffer. The physical reset cause is unresolved.

## December 28 · Chassis and recorded delays

- [Suspension](suspension.md) checks the front-right cable against the earlier height target. Confirm the installed geometry before selecting a range.
- [Steering](f03-balance.md) separates speed tracking and two tire responses in matched simulated turns.
- [Goal timing](goal-timing.md) bounds the delay after the host write without assuming synchronized clocks.

## December 28 · V127 hip mate

[The V127 comparison](v127.md) confirms the first two tabs and maps the limited A06 bearing carrier to the folded hip. The wider simulated interval left 114 matched trials unchanged. The existing operational bounds remain in place.

## December 28 · F03 and command activation

- [F03 assembly](f03.md) replaces the obsolete V126 pair. Check pending joint stops before using the [simulated travel](f03-trials.md). Bearing corrections and the overlapping dowels need separate review.
- [Steering with input torque](f03-steering.md) distinguishes weak tracking from tire resistance at similar yaw. Signed speed and torque remain unmeasured.
- [Reset pulse duration](restart-audit.md) narrows the possible incident timeline. [Timed activation](receiver-staging.md) tests a shared activation time and echoes of the active command.

## December 28 · Archived V126 and follow-up measurements

- [Leg coupling](assembly-coupling.md) confirms the revised wheel parent and compares CAD rotation with an open-belt hypothesis. [Standing and contact](assembly-trials.md) show how the hip mass allowance changes the loaded height.
- [Rolling trials](assembly-steering.md) separate the rim speed difference from the resulting yaw. [Instrument error](steering-uncertainty.md) tests how much uncertainty the earlier V4 comparison tolerates.
- [Controller timing](imu-signature.md) shows why a restart cannot be inferred from timeouts alone. [Command delay](receiver-budget.md) compares all eight healthy receivers with a missed update.

## December 28 · Earlier measurement and fault checks

- [Steering bench](steering-bench.md) fits wheel torque and lateral force on left turns, then checks both on separate right turns. Use measured loads, slip, torque and rim speed on a common clock.
- [IMU capture](capture-trigger.md) tests the trigger against five recordings. [Receiver emulation](receiver-emulator.md) separates frame receipt, acceptance and activation. A later echo can stop the next command after a partial update has already occurred.
- [Assembly worksheet](assembly-sheet.md) checks the wheel parent before requesting measured mass, inertia and pose data. V125 fails this check. Keep the CAD files and independent reports private.

## December 28 · Follow-up results

- [Steering loads](steering-load.md) splits drive and lateral yaw moments, and checks if each tire is near saturation. Turning changes with contact impedance even below the friction limit.
- [End of recording](restart-boundary.md) separates sensor silence from the later loss of controller status. [Receiver loss](delivery-faults.md) identifies when a surviving drive might refresh after another drive's timeout.
- [Moving assembly dynamics](assembly-dynamics.md) checks gravity work and inertia independently against MuJoCo for each signed motion segment. The archived exports are diagnostic cases.

## December 28 · Parallel P0 checks

- [Steering](steering-isolation.md) compares drive gain and lateral resistance using a matched contact model. The earlier pyramidal friction results remain a separate control.
- [Restart timing](restart-audit.md) compares the interrupted capture with three deliberate resets and three other runs. [Command timing](endpoint-timing.md) tests two recorded sensor clocks, receiver timeouts and partial commands. Keep the data-ready edge distinct from the end of a read.
- [Moving assembly](assembly-import.md) requires signed joint motion and a link-by-link mass and inertia comparison before changing the simulator. The archived Main leg failed the wheel ancestry check.

## Third P0 integration

The [task list](../tasks.md) prioritizes supported standing before rolling. The default 19 runs still use the original support check. The additional experiments use the same C controller and gains.

- [Timed delivery](command-delivery.md) uses the previous poll's joint measurements and only admits a complete batch at a physics substep. Compare the fixed-rate model with the separate recording-based timing replay. Neither can establish actual endpoint behavior.
- [Force sensing](force-channel.md) first scores identical trajectories, then adds a veto to timed height replay. The V4 contact guard remains independent of that veto. The plate model cannot certify support.
- [Standing trials](standing-trials.md) compare a fixed transport delay with actuator lag and preload error. Unlike the timed delivery path, the delayed servo receives a continuous sequence of slewed targets. These experiments test different assumptions about the interval between commands.
- [Calibration checks](corner-validation.md) compare repeat measurements across one change in setup. Preserve the reference corner and keep hardware results separate from generated calibration sheets.

## Earlier pre-hardware work

- Use the [combined height and tilt experiment](combined-control.md) for the new comparison. The independent [steering breakdown](steering-budget.md) covers wheel response and actual yaw. Neither changes the default C controller.
- The [command schedule](send-timing.md) screens both transmit start and predicted arrival of the last frame. Optional replay arguments select an observation callback and an IMU-relative feedback phase. Default timing and guards are unchanged.
- A [slow contact-loss example](unload-detection.md) motivates the [first corner layout](corner-load.md). Retain a place for the force reference. Log both vertical lengths, motor mode and preload with every test. Fit [shaft drag](actuator-fit.md) separately on the drive bench.
- Hold off on replacing the fixture until a representative corner has a verified moving lower link, signed transmission relationships and a single wheel configuration. The archived export test below is a kinematic comparison only.

## Standing control and assembly

Run the [matched LQR and MPC comparison](control-comparison.md), [ride-height profiles](ride-height.md) and [sensor release tests](release-control.md) before matching the plant to hardware. The [assembly plan](bring-up.md) lists fixtures, independent references and evidence at each build stage. Use [one measurement sheet per corner](corner-fit.md) to separate hip and drive coupling. Contact detection and physical stop behavior remain open. The firmware, gain table, simulator assumptions and shared interfaces have not changed.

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

GNU Arm 13.2.1 compiled a 1,592-byte text section for the core. Linking, board timing, motor communication, fault response on the drive and physical performance are unverified. No controller or firmware was deployed. For the last host run, see [the baseline table](../README.md). See the [P0 results and open tasks](../tasks.md).

## Second P0 integration

Run `python -B system_replay.py` and `python -B test_system_replay.py`. The [system replay](../system_replay.py) includes the following steps.

1. Host intents cross the [experimental link](mock-link.md). The [age guard](guarded-link.md) uses extra simulation metadata to reject messages delayed by a full timer wrap.
2. Each tick uses a [two-bus poll](bus-timing.md) with synthetic 100 µs turnaround per drive and a 2 ms collection window. Channel values come from the same MuJoCo observation. Only the timestamps model the sweep. This does not measure skew in actual joint states.
3. Encode the current tilt as a yaw-free Q14 attitude and rates as Q10, aligned to the body. [Report selection](imu-timing.md) checks both counters before the C controller sees a sample. The integrated simulation uses one synchronous report per tick. The separate recording replay tests asynchronous timing.
4. The [supervisor](supervisor.md) checks validity at dispatch and after an illustrative 800 µs computation. Timing gates use a synthetic clock. The simulator does not advance within that computation. Only a valid publication reaches the virtual wheels. The original fallback remains specific to the simulator.
5. [Wheel feedback](wheel-control.md) is an optional downstream experiment. The [load estimator](load-probe.md) runs separately. Only the simulator supplies support. Neither experimental estimate grants permission to move.

The full run includes straight travel, reverse, the pulse, both strip resolutions, both directions of turn at two resolutions with two wheel laws and the six original fault scenarios. Separate tests also cover a lost drive poll, missing IMU report, expiry during computation, missed release, drive fault and unknown support. The last valid goal expires after 100 ms in the default experiment. A physical fallback and independent watchdog are pending [hardware review](hardware-inputs.md).

GNU Arm 13.2.1 compiled the controller, scheduler, supervisor, goal decoder and IMU selector as C11 with the [same Cortex-M33 flags](firmware.md). Their combined relocatable text occupied 3,416 bytes, excluding math and memory routines. No board image, cross-compiled Python components or real-time guarantees are implied.

## First P0 integration

The [15-run replay](../p0_replay.py) adds a simulated 90° IMU mount, named-field messages, mock encoder batches and the log-only C scheduler. The standard exercise keeps its original direct path. The simulation still supplies support and the synthetic clock. A replay is a test of the software path, with no measurement of real-time performance.

The [integration test](../test_p0.py) compares every decision and internal core state to a direct call before advancing the plant. It covers drive, reverse, pulse, both turns and the strip, with both integration steps for turns and strip. The six original interruptions plus a missing channel, a stale channel, a drive fault, an old IMU reading and unknown support all inhibited requests on the expected tick. The exercise stops issuing goals after a veto. [Scheduler tests](../test_shadow_scheduler.py) separately check late messages and deliberate re-entry.

The [D1 report](drivetrain.md) isolates tire scrub. The [E1 report](state-estimation.md) shows why relative axle heights cannot establish support. In the [B1 replay](motor-comms.md) all shaft conversions use synthetic calibrations. The [F1 scheduler](firmware.md) compiled with the core using GNU Arm 13.2.1. Their combined relocatable object contained 1,756 bytes of text and still required math and memory routines. No board image was produced.

## Optional CAD check

Run `python -B cad/check_cad.py --leg LEG.zip --chassis CHASSIS.zip --pinned V114.zip` with trusted local URDF exports. The headless check writes `cad/audit/checks.json`. Add `--visuals` for local inspection models before using `python -B cad/preview.py --angle 150` with the optional dependencies. The latest export tested produced zero axle travel on a 5° hip movement. V114 with assumed 2:1 coupling gave about 45.86 mm. Repeat after the mates and coupling are confirmed. This evidence concerns the exported kinematic tree only.
