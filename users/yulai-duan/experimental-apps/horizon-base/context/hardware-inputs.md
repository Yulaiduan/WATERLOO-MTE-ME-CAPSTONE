# HORIZON · Questions for Andy

Yulai Duan · 2026-12-27 · P0 design review

**Most useful input now** — the current drive configuration export, bus map and CAD revision. A marked-up drawing or table is enough for anything still provisional. The figures below are design candidates. The software does not treat them as installed values.

| Decision | Please confirm or correct | Why it matters |
| --- | --- | --- |
| Wheel and transmission | Which wheels go on the first prototype, approximately 400 mm or 600 mm outside diameter, or another size? Confirm wheel and hip reductions, belt routing, steering arrangement and current track and wheelbase. | The test model uses 300 mm diameter, a 638 mm track and a 698.5 mm wheelbase. Tire scrub dominates its [turns](wheel-control.md). |
| Drive setup | Are there still four hip and four wheel drives using moteus X1? Share the configuration export or intended control mode, units, reduction applied in the drive, limits and encoder map by corner. | The mock must distinguish shaft and joint measurements, command signs, sensor zeros and whether the wheel speed loop runs inside the drive. |
| Timing and communications | Confirm the two CAN-FD buses, device IDs, nominal/data rates, poll rate, requested fields, timestamps, timeout and retry settings. Is the final Jetson link SPI? Which controller receives radio commands? | [Two-bus headroom](bus-timing.md) depends on the actual traffic. The earlier USB bench and the [offline byte exchange](mock-link.md) use separate formats. |
| Fault response | On loss of Jetson, radio, encoder or IMU, which functions should stop? Should valid local suspension control continue after a lost host goal? Who owns the watchdog, physical stop and restart authorization? | A simulated veto only makes an output invalid. Actual torque, brake, coast and local hold behaviours need explicit decisions. |
| Sensors and support | Confirm IMU board orientation and report type, spring and preload data, and whether the drives report current or torque with timestamps. Is there a wheel-load reference or contact sensor available? | Relative axle position and [static load estimation](load-probe.md) both missed unloading. The [timing comparison](imu-timing.md) also needs a definition of when freshness is checked. |

## Measurements for later

1. **Electronics bench** — record acquisition, processing and publication times with concurrent bus traffic. Verify reboot, timeout, late reply and independent watchdog behaviour with motor output disconnected.
2. **Instrumented leg** — identify installed encoder signs, zero, ratio, current-to-output-torque scale, friction and spring torque throughout compression and rebound. Record a separate wheel load while measuring joint state.
3. **Drivetrain** — compare commanded and measured wheel speeds, current, yaw rate and lateral slip under known loads and surfaces. Measure loaded rolling radius and identify which tire was installed.

These are inputs to future validation. No physical testing or drive configuration is part of this software release.
