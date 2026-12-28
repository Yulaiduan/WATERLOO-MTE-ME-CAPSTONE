# HORIZON assembly and controls test plan

Yulai Duan · 2026-12-27 · Proposed build sequence · No powered tests completed by this project release

**Keep one corner removable until its hip, drive, encoder and spring have been measured together.** In parallel, test the electronics with motor output isolated. Both efforts can start without a finished vehicle, hand controller, GPS or learning policy.

## What to reserve before closing the chassis

Start with the [one-corner layout](corner-load.md). It identifies three vertical datums and a separate tire reaction measurement. Keep the assembly open until the signals are observable and the gauges can be removed. The [shaft drag test](actuator-fit.md) also needs a defined torque measurement plane before the load path is fixed.

| Test unit | Minimum useful equipment | Access the design must preserve |
| --- | --- | --- |
| A. Electronics bench | One STM32, BNO086, Jetson, both CAN-FD interfaces, analyzer with a common time reference, test harness for one drive on each bus and then all eight endpoints | IMU interrupt and bus signals, timing pin, debug/programming port, both bus ends, accessible service cable, drive enable and independent stop indication. Label ends and corners. |
| B. Drive bench | A guarded, rigid mount for one hip and one wheel motor with their assigned drives, tested separately. Reviewed power, protection, energy absorption and independent shutdown. | Preserve the motor-to-encoder registration while disconnecting the load. Leave access for independent shaft marks, bus voltage, current and temperature measurement. |
| C. One representative corner | Reusable chassis-pattern fixture, both transmissions, wheel, actual encoder, removable spring assembly, captive load path and independent restraints. Angle reference, two vertical length readings and a calibrated tire load reference. | Sight lines to hip, drive input, wheel and axle against a fixed datum. Tool paths for hidden fasteners, belt tension, encoder removal and preload adjustment. Service loops clear of moving parts. |
| D. Rolling chassis | Independent body support and travel restraints, four synchronized load references, chassis height gauge, external tilt and heading references, synchronized log of both buses | Leave service panels removable where the structure permits. Preserve access to the stop, harnesses, motor leads, wheels and sensors after fitting guards. |

These are functional requirements for fixture design. Size the structure, restraints, guards, instrumentation, power protection and braking energy path against reviewed loads and fault cases. A wheel scale may measure static balance. A transient unloading test needs synchronized sensors with demonstrated bandwidth. Avoid ordering extra motors just to populate the early bench. Use the first matched pair again in the corner rig if the installation retains calibration.

## Assembly order and evidence to proceed

Treat each row as a review point. A missing tolerance, missing trace or unexplained fault leaves that row open. Record the actual result even when the test fails. A software pass never authorizes power.

| When | Test | Evidence required before moving on |
| --- | --- | --- |
| 0 · Before finishing brackets or cutting access panels | Dry-fit the actual IMU board, suspension hardware, computer, largest plugs, cable exits and tools. Check both installation and removal. Review motion clearance with the correct assembly revision. | Photos or marked CAD showing connector withdrawal, fastener access and the motor lead route. No contact, pinching or cable tension throughout reviewed travel. Record the sensor axes and position. |
| 1 · On the open electronics bench, in parallel with 0 | Reuse the 200 Hz IMU path and 25 Hz scripted goals. Inhibit power to actuators. Compare fixed vs IMU-triggered calculations with one endpoint per bus, then representative eight-drive traffic. Test missing reports, late replies, frozen counters, IMU reset, lost goal, reboot and independent timeout. | Timestamp receipt, calculation, publication and the last command frame separately. Compare the [two poll offsets](send-timing.md). Each fault inhibits the expected command. No stale result, unintended rearm or motion on reconnect. Verify the independent monitor still acts if the control task stops. See [timing](release-control.md). Simulated traffic alone leaves the installed-bus check open. |
| 2 · Before belts or springs couple a motor to a load | With the drive owner, review the stop circuit, energy handling and approved limits. Verify device identity and configuration. Where needed, use the manufacturer’s unloaded calibration process on the guarded bench. Check each motor separately for direction, scaling, restart position, timeout and physical stop response. | Per-device configuration readback, marked shaft motion and timestamped physical response within the approved envelope. No automatic motion after reset. Do not carry calibration across a changed motor or sensor registration without review. |
| 3 · First corner, before spring preload and covers | Complete fasteners that the encoder would obstruct, then fit and index the encoder. Check clearance with all hardware installed. Under the approved unpowered procedure measure five paired poses in both directions, moving one input at a time. Power-cycle sensing away from the datum with motor actuation isolated. | [Corner sheet and fit](corner-fit.md) plus independent encoder readings. Reconcile direction, zero, wrap, reduction, coupled wheel motion, axle travel, return difference and belt tracking against the revision. Investigate binding or a fixed axle before copying the assembly. |
| 4 · One restrained corner with measured preload | Under a separately reviewed load procedure record compression and rebound, spring setting, independent wheel load, [hip-to-axle and hip-to-plate lengths](corner-load.md), both motor states and temperatures. Compare the load reference with the estimator through [slow and transient unloading](unload-detection.md). Characterize each drive response separately before coupled tracking. | Load versus displacement in each direction, lag, achievable rates, tracking error, current and temperature within agreed limits. Quantify repeatability. Reject a contact estimate that reports support at reference unload. Never use the four-corner controller to energize this rig. |
| 5 · As each remaining corner is added | Repeat identity, unloaded calibration as needed, shaft signs, off-zero restart, travel, cable clearance and load checks. Check mirrored routing against FL, FR, RL, RR. Run the installed bus with all eight devices and actuator outputs disabled. | One physical change maps to the intended channels. No swapped axes, duplicate addresses or missing replies. Repeat the full fault matrix under load on the communications network. |
| 6 · Chassis assembled, before final closure | With outputs isolated, compare front, rear, left and right lifts with an external angle reference. Inspect the requested corrections. Recheck with service cables and final brackets fitted. Under a reviewed supported setup measure all four wheel loads, installed spring settings, actual neutral height and available travel. | The high side requests shortening and the low side extension near ride. Unknown support still blocks the full command. Record loaded neutral independently of encoder zero. Complete a separate drive, stop and support review before any powered standing trial. |
| 7 · Restrained standing, then rolling trials only after review | Start with zero travel demand. Verify hold, measured height increase, return, decrease and return. Compare actual and requested height. Assess leveling separately and then [score height and tilt together](combined-control.md). Characterize loaded radius, straight travel, stopping and mirrored turns in that order in an approved test area. | Compare absolute height, return error, tilt, settling, wheel loads and limit margin against approved criteria. Then compare wheel speed, [yaw and slip](steering-budget.md), stopping time and distance. Refit the simulation on one run and verify on a different run. Leave open-ground driving blocked if support, steering or stopping remains unresolved. |

**Stop and recheck** if a sign, mapping, physical limit, load, restraint, timing or fault response differs from the reviewed setup. Follow the lab's approved shutdown and energy-isolation procedure before changes. Account for gravity, stored spring energy, moving parts and electrical energy. Keep the chassis independently supported. A command veto, zero request or software timeout alone cannot secure the mechanism. Repeat affected rows after a change to routing, gearing, preload, sensors, drive configuration or firmware.

## Record the result

Copy one record per build, corner, condition and direction. Save it with the raw data outside Git. Capture repeated runs and record measurement accuracy. Name the reviewer and limits source **before** a physical trial.

| Field | Record |
| --- | --- |
| Run | Date, stage, operator, reviewer, setup photo, CAD revision, firmware commit, drive configuration and sensor transform |
| Configuration | Corner, drive ID, motor/encoder ID, gearing applied at each layer, spring/preload, wheel, load, surface, fixture, primary and independent protections |
| Criteria | Expected response, tolerance and units, approved limit or drawing reference, sensor range and uncertainty, stop condition |
| Trace | Common clock in µs, sample sequence, sensor-ready/read end, first poll/last reply, release, calculation finish, publication, drive receipt, physical response and fault indication |
| Measurements | Requested and measured angles (deg), rates (deg/s), axle and chassis height (mm), force (N), bus voltage (V), current (A), temperature (°C), speed (m/s) and heading (deg) as applicable |
| Decision | Observed range, worst error, repeatability, fault timing, pass / fail / blocked, raw log path, corrective action and retest owner |

## What can run now

Run from the [base application](../README.md). Commands write only local results or print summaries. The latest checks cover [separate load sensing](force-channel.md), [timed delivery](command-delivery.md), [standing under delay](standing-trials.md) and [calibration changes](corner-validation.md).

| Question | Offline check | Remaining physical evidence |
| --- | --- | --- |
| Which leveling law first? | `python -B compare_controls.py` · [six matched cases](control-comparison.md) | Loaded dynamics and time on the target processor |
| Does height recover after each direction? | `python -B ride_height.py` · [eight profiles](ride-height.md) | Absolute loaded height and preload at each corner |
| Can expired data leak through? | `python -B release_control.py` and `python -B test_system_replay.py` | [Message timing](bus-timing.md), independent timer, decoded drive acceptance and actual stop action |
| Which marks should be accessible? | `python -B corner_fit.py results/FL.csv --template FL` · [first-corner protocol](corner-fit.md) | Paired measurements at each corner. Template has no invented measurements. |

The 5 ms period, 4–6 ms accepted interval, 2 ms IMU read age, 5 ms encoder age and 100 ms goal lifetime are offline software checks. They do not specify safe motor settings or stopping time. IMU read age omits sensor-internal delay. Never override support to get a moving result. Neither [axle position](state-estimation.md) nor [static torque inference](load-probe.md) reliably established wheel contact.

Review the [open inputs](hardware-inputs.md), [moteus calibration requirements](https://mjbots.github.io/moteus/guides/calibration/), [drive electrical setup](https://mjbots.github.io/moteus/guides/electrical-setup/) and [energy control guidance hosted by Waterloo](https://uwaterloo.ca/safety-office/sites/default/files/uploads/files/wsps_lockout.pdf) with the hardware and lab leads. No hardware I/O or permission to energize equipment is included.
