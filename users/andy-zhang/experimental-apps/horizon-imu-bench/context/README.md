# IMU bench handoff

Andy Zhang · 12 December 2026 · Member hardware experiment on main, initially assembled against 50a3a43

Start with the [team handoff](../../../../../docs/design/hardware/README.md) and [operating record](../README.md). The bench answers whether the BNO086 can deliver a stable stream of relative orientation to the Jetson via the Nucleo. It has no robot model or actuator interface. Keep the board frame separate from the chassis frame until the mounting rotation is measured.

- The programmed source is [firmware](../firmware/main.c). [baseline50](../baseline50/main.c) preserves the earlier two-read implementation for comparison. Rebuild each from its own directory's sources. A 50 Hz compile of today's driver differs from that reference.
- The desktop streams [serial_reader.py](../serial_reader.py) to Linux Python over noninteractive SSH. No remote checkout is required for the live viewer. The local SSH alias is `horizon`. Run one live reader at a time. [start.cmd](../start.cmd) opens http://127.0.0.1:8765/ using Windows Python and OpenSSH. Use Ctrl+C and double-click again to restart. Errors appear in that terminal. A browser zero lives only in its current tab.
- Standard library only for live use and tests. Windows Python 3.13.12 and Jetson Python 3.12.3 tested. [Pinned plotting packages](../requirements-plot.txt) are optional. Logs, toolchains, compiled images and factory backups stay private. The [plot](../../../../../docs/design/hardware/assets/imu-results.png) and [measurement tables](../README.md#stationary-baseline-at-50-hz) are shareable.
- The single-read change resolved recurring header mismatches. Short 200 Hz windows passed the bench checks. A startup jump, stale desktop samples and an interruption outside the windows limit timing claims. No measured axis transform, thermal study, SPI link, CAN integration or closed-loop validation yet. Test a clamped warm-up and reference turns next.
