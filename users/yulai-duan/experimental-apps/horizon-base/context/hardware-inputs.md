# HORIZON · Build inputs for the first control tests

Yulai Duan · 2026-12-27 · [Assembly sequence and test records](bring-up.md)

**First handoff for Andy and the build team** — reserve one removable hip and wheel pair, one representative corner and the actual controller harness. Retain access until the measurements below are repeatable. Where a design already exists, share the current drawing or configuration export. Mark any unbuilt item as proposed.

| When needed | What to obtain | How it will be used |
| --- | --- | --- |
| Before closing the first corner | Revision of the corner and its mounting pattern, clearances, belt path, encoder indexing, preload adjustment, structural load cases, fixture limits and visible datums | Design the mount and restraint. Verify access and gather [signed coupling and travel](corner-fit.md) before making mirrored copies. |
| Before the electronics test | Drive configuration and harness map for the first hip and wheel, including bus, IDs, encoder location, units, gearing applied inside each drive, firmware and available timestamped feedback | Replace synthetic fields in the [two-bus test](bus-timing.md). Repeat with four suspension and four wheel devices. Verify the installed host link separately from the bench transport. |
| Before powered work | Approved travel, speed, current, thermal and energy limits, braking and independent shutdown provisions, and the expected physical response and restart rule per fault | Test host loss, controller stall, missing CAN replies, stale IMU, encoder failure, drive trip and emergency stop separately. Distinguish loss of travel demand from loss of safe load support. |
| Before the load test | [Independent force and length references](corner-load.md), shaft angles, drive mode and spring setting, rated load path, independent restraint and instrumentation range | Compare [estimated unloading](unload-detection.md) against the contact plate. Separate effective linkage response from tire compression and characterize [shaft drag](actuator-fit.md) independently. Unknown support continues to inhibit base operation. |

## Bring forward existing work

- The recorded 200 Hz orientation and gyro path and 25 Hz host exchange already support [offline timing tests](release-control.md). Check the installed axes, [last command timing under bus load](send-timing.md) and physical fault response. The earlier [orientation-only bench](../../../../../docs/design/hardware/imu-implementation.md) is a separate configuration.
- Two four-drive CAN-FD networks are the design baseline for the mock. An actual bus capture should establish frame lengths, cadence, age, missing replies and timeouts. Do not infer installation from the software.
- Measure wheel radius under load, effective track, wheelbase and slip on the installed machine. The test model assumes 300 mm diameter, 638 mm track and 698.5 mm wheelbase. Its [turning result](wheel-control.md) does not establish real steering performance.
- Keep interaction hardware, navigation and learning experiments outside the first standing and leveling tests. Scripted goals cover the present software cases.

This is an experimental request for evidence. Actual hardware limits and permission to run remain with the hardware and lab leads.
