# Horizon hardware handoff

**For Yulai and the controls team** · Andy Zhang · 12 December 2026

The Jetson and Nucleo can already stream BNO086 orientation. Start with the viewer in demo mode while your own Jetson login is being arranged. Connecting to the running bench requires no rebuild or flash.

| I want to… | Open |
| --- | --- |
| Get my own login and test the network | [Tailscale, SSH keys and first connection](jetson-access.md) |
| Clone the repo or use my editor | [Per-user workspace, VS Code and ChatGPT Desktop](jetson-access.md#your-own-workspace) |
| Prepare a teammate's account | [Administrator checklist and Jetson inventory](jetson-admin.md) |
| Check wiring or launch the dashboard | [IMU bench README](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md) |
| Follow a packet through the code | [Firmware, serial protocol and build notes](imu-implementation.md) |
| Review the evidence | [Measurement log](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md#stationary-baseline-at-50-hz) · [full-size plot](assets/imu-results.png) |

## Five-minute walkthrough

1. Get [a local checkout](../../setup.md#new-checkout) on your Windows PC. In [the toolkit folder](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/) use Windows Python 3.10+ and run `start.cmd --demo` in a terminal. Confirm the **DEMO** indication, then stop it with Ctrl+C. This is synthetic data.
2. Follow [the access guide](jetson-access.md). Once `ssh -o BatchMode=yes horizon hostname` prints `horizon`, ask the current operator to stop their viewer. Only one reader can own the serial port.
3. Double-click [start.cmd](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/start.cmd) from your local checkout. It opens [the viewer on your PC](http://127.0.0.1:8765/). Look for **LIVE**, a rising frame count and about 200 Hz at serial. Refresh the tab if an old page was open. Use Ctrl+C in the launcher window when finished. Repeat the double-click to restart.
4. Without touching the fixture, run `python drift.py --seconds 300` from the same folder in a second terminal. Record the conditions and any movement. The browser's zero button affects that tab only. Coordinate physical motion with the operator.

## What worked

The sensor talks to the STM32 over **software I²C**. The STM32 sends a one-way UART stream over the ST-LINK USB cable to the Jetson. Only the Jetson-to-desktop hop uses OpenSSH over Tailscale. The proposed SPI and CAN-FD links remain future work.

The two-minute confirmation delivered **24,007 frames in 119.91 s** at **200.216 Hz** with no new sequence jumps or error diagnostics. First-to-last five-second means changed by +0.0060° roll, −0.0003° pitch and +0.0349° yaw. The 50 Hz baseline ran longer and included a stale reading. Neither run establishes absolute accuracy or a control deadline. A later desktop interruption of 10.9 s and a pose change occurred outside these runs.

![Relative orientation changes at 200 Hz and 50 Hz, Jetson arrival rate and desktop frame age](assets/imu-results.png)

**Next experiment** · Clamp the board for a 30-minute cold-to-warm run. Repeat indexed turns and returns with an independent angle reference. Capture MCU timestamps before drawing latency conclusions. Leave the programmed 200 Hz image in place until another change is approved.
