# Horizon IMU bench

Andy Zhang with Codex · 2026-12-12 · Experimental hardware record

This bench connects the SparkFun BNO086 to the STM32 and streams orientation to a Windows dashboard through the Jetson. It covers these three boards only. The robot architecture and previous wiring sketches remain proposals. Use [Horizon](https://github.com/Yulaiduan/WATERLOO-MTE-ME-CAPSTONE/blob/main/docs/decisions/0001-horizon-name.md) for development folders.

[Team handoff](../../../../docs/design/hardware/README.md) · [Personal SSH setup](../../../../docs/design/hardware/jetson-access.md) · [Packet walkthrough](../../../../docs/design/hardware/imu-implementation.md) · [Results graph](../../../../docs/design/hardware/assets/imu-results.png) · [App context](context/README.md) · [Contributor notes](AGENTS.md)

## See the live board

1. Plug a USB **data** cable from the Jetson's USB-A port into the Nucleo's **CN1 ST-LINK** connector. Keep CN13 free.
2. On the desktop, connect Tailscale and check `ssh -o BatchMode=yes horizon hostname`. Set the OpenSSH alias to select your personal login and key. Never copy another user's key or sign-in files.
3. Double-click [start.cmd](start.cmd). It uses Windows Python 3.10+ and OpenSSH. After HTTP readiness it opens [the dashboard](http://127.0.0.1:8765/). It binds only to 127.0.0.1 on Windows. No Jetson web server, public port or SSH forwarding rule is required.
4. Check **LIVE**, the frame count, both rates and the latest message. Zero takes the inverse of the current quaternion for this tab. It does not calibrate the sensor. Use Ctrl+C in the launch window to stop. Close the live instance before `start.cmd --demo` to view generated data.

The launcher discovers a single ST-LINK serial port by USB vendor and product name. With multiple probes, pass a verified `--device /dev/serial/by-id/...` after inspecting the links. Missing ports are retried every three seconds. An SSH failure triggers a new connection after five seconds. The dashboard clears the angles after 500 ms without a valid frame. Allow only one serial reader at a time.

## Hardware path

| Link | Observed on the bench |
| --- | --- |
| Jetson Orin Nano Super → Nucleo MB2067B | USB ST-LINK V3, VID:PID 0483:3754. Linux assigned `/dev/ttyACM0`. The Windows COM number may differ. |
| STM32G564RE → ST-LINK | USART2 TX on PA2 AF7. No commands from the dashboard. |
| SparkFun BNO086 → STM32 | Open-drain software I²C with clock stretching. The device acknowledged 0x4B and delivered SH-2 Game Rotation Vector reports. |
| ST-LINK → Windows | [Serial reader](serial_reader.py) runs on Linux via SSH, timestamps arrivals, then [viewer](viewer.py) checks and normalizes each signed Q14 quaternion. |
| Browser | [Canvas viewer](index.html) polls the latest sample on animation frames. Browser refresh, USB receipt and the sensor report rate are distinct. |

### Wiring reported by Andy

Component side up with CN1 at the top. Disconnect power before changing wires. USB power selection is JP1 pins 1–2 (STLK). Neither the jumper nor solder bridges were visually inspected in this session.

| Breakout | ST morpho | Function |
| --- | --- | --- |
| 3V3 | CN7-16 | 3.3 V supply |
| GND | CN7-20 | Ground |
| SCL | CN10-3 | PA15 on this working configuration. Check PE2 alternative and SB16 on a different board. |
| SDA | CN10-5 | PB9 |
| INT | CN10-33 | PC7, active low |
| RST | CN10-23 | PC6, open-drain active low |

See [ST UM3659](https://www.st.com/resource/en/user_manual/um3659-stm32g5-nucleo64-board-mb2067-stmicroelectronics.pdf) sections 7.6–7.7 and tables 19–20, [G564 datasheet](https://www.st.com/resource/en/datasheet/stm32g564re.pdf) and [SparkFun hookup](https://docs.sparkfun.com/SparkFun_VR_IMU_Breakout_BNO086_QWIIC/hardware_hookup/).

## What went wrong and what worked

- Early cables produced no USB enumeration despite a lit COM LED. After the PC cable check and reconnection to the Jetson, Linux saw ST-LINK. Use `lsusb -d 0483:`, `ls -l /dev/serial/by-id/`, `id` and `fuser /dev/ttyACM0` before diagnosing firmware.
- The serial port belonged to `dialout`. Membership in that group plus a fresh SSH login enabled access. Programming required a separate temporary ACL on the one verified USB node. A replug clears that ACL. Do not reuse a stale USB bus/device number.
- The board had existing firmware. Two independent reads of its 512 KiB flash matched byte for byte. The original is backed up privately on both machines. The preview write used sector preservation, verification and an independent readback. Only the STM32 was reset.
- The first build reported a successful feature request but emitted no Q lines. The repeated header after a four-byte I²C read set the continuation flag. The earlier 50 Hz fix kept the first header flags. At 200 Hz even some length fields disagreed across the two reads. The current driver reads the length after two bytes and finishes the complete bounded packet in the same I²C transaction. It rejects true continuations. The [C regression](firmware/test_reports.c) uses an observed 21-byte packet.
- A serial line is `Q,sequence,x,y,z,w,quality`. Sequence wraps modulo 256. Components use a scale of 16384. Quality 0–3 is the sensor's status, never a measured angular error. Diagnostic lines begin with `#`. The preview handles a narrow subset of SHTP and SH-2.

## Measurement record · 2026-12-12

Game Rotation Vector fuses the accelerometer and gyro. Gravity provides a tilt reference. Yaw has no magnetic reference and can drift. Increasing report frequency cannot establish absolute heading. See [the fusion description](https://www.ceva-ip.com/wp-content/uploads/BNO080_085-Datasheet.pdf#page=31) and [CEVA BNO08X datasheet, maximum data rates](https://www.ceva-ip.com/wp-content/uploads/BNO080_085-Datasheet.pdf#page=50).

### Stationary baseline at 50 Hz

The dashboard accepted 15,264 new frames in 304.95 s (50.054 Hz). The analysis used 3,008 desktop snapshots, roughly ten per second. It did not use every raw sample. The worst snapshot age was 586 ms. No modulo-256 sequence discrepancy was observed between polls. The maximum observed angular separation from the initial orientation was 0.167°. No external precision reference, temperature control or independently verified clamping was available.

| Axis | Last 5 s mean minus first 5 s mean | Fitted slope | RMS about fit | Peak-to-peak |
| --- | ---: | ---: | ---: | ---: |
| Roll | +0.038° | +0.0026°/min | 0.0177° | 0.123° |
| Pitch | +0.123° | +0.0102°/min | 0.0298° | 0.160° |
| Yaw | −0.089° | −0.0040°/min | 0.0215° | 0.095° |

The fitted slope uses the whole window. Endpoint changes use only the ends, so the two statistics need not agree. Residual RMS includes low-frequency movement and drift. Do not extrapolate to degrees per hour. A separate hand-motion run reached 101.68° from the initial pose, with one 1.5 s stale interval and one sequence discontinuity. It demonstrated motion response without measuring angular accuracy.

### 200 Hz development

The preview requests a 5,000 µs interval and uses 460800 baud. The previous 20,000 µs profile used 115200 baud. A first two-read prototype delivered 195.60 Hz with 128 sequence discontinuities in 5,001 reports. Waiting before reading reduced the count to five in 1,601 reports. With [the single-read driver](firmware/main.c), the Jetson read 1,601 valid quaternions at 200.32 Hz, zero jumps, median interval 4.995 ms, p99 5.62 ms and maximum 7.00 ms. These intervals were measured in Linux user space and include USB buffering.

The sensor's specified maximum for this report is 400 Hz. A 500 or 1,000 Hz effort would require a different report (Gyro Rotation Vector, rated up to 1,000 Hz), new decoding, and a fresh bandwidth and latency test. At 460800 baud, 8N1 carries at most 46,080 payload bytes/s. At 1 kHz that leaves about 46 bytes per sample before overhead. Evaluate binary packets, hardware I²C or SPI, buffered UART and acquisition timestamps before raising the rate. This bench has not demonstrated those rates.


### Decision · keep 200 Hz for the bench

| Window | New frames | Average | New sequence jumps | New error diagnostics | Worst sampled desktop age | Max rotation from start |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Trial, 64.94 s | 13,003 | 200.231 Hz | 0 | 0 | 282.25 ms | 0.061° |
| Confirmation, 119.91 s | 24,007 | 200.216 Hz | 0 | 0 | 141.76 ms | 0.077° |

Both runs used the same 200 Hz firmware. Earlier startup observation showed a sequence jump outside a measured window. The confirmation session had one accumulated jump before its window and still had one after 60,351 frames. The longest Linux arrival gaps recorded by the two viewer sessions were 11.26 ms and 11.00 ms respectively. A desktop snapshot's age measures elapsed time since its latest accepted frame. It cannot determine sensor-to-screen latency. The delivery rate supports preview use. Neither USB nor SSH guarantees a new frame every 5 ms.

The confirmation run sampled 1,223 snapshots, all at quality 3. At 200 Hz the first shorter trial had 671 snapshots and endpoint changes of +0.006°, +0.012° and +0.001° in roll, pitch and yaw. The following table gives the longer confirmation result. Differences between these short tests and the 50 Hz baseline cannot establish a rate-dependent accuracy improvement.

| Axis | Last 5 s mean minus first 5 s mean | Fitted slope | RMS about fit | Peak-to-peak |
| --- | ---: | ---: | ---: | ---: |
| Roll | +0.0060° | +0.00285°/min | 0.01296° | 0.05621° |
| Pitch | −0.0003° | −0.00072°/min | 0.00672° | 0.06978° |
| Yaw | +0.0349° | +0.01635°/min | 0.01046° | 0.06350° |

## Repeat the checks

From Windows in this folder, with a live viewer and a stationary board, use the following commands. The last command tests SSH with a synthetic pseudo-terminal. It leaves the physical port alone.

~~~powershell
python -m unittest -v test_viewer test_drift
python drift.py --seconds 300
python test_transport.py horizon
~~~

For a permanent local observation file, add `--save <new-file.jsonl>` to the drift command. Analyze a saved file with `python drift.py --input <file.jsonl>`. Keep observations outside Git. The analysis samples the latest orientation, reads cumulative counters, unwraps Euler angles and rejects demo data. It cannot reconstruct high-frequency noise, measure true sensor latency or disambiguate losses of whole multiples of 256 frames. Check for pauses and motion before interpreting a slope. The viewer error counter counts recognized diagnostic strings only.

Seven Python tests passed on Windows. The SSH test delivered 30 of 30 generated frames at about 49 Hz. The Edge check covered desktop, narrow mobile layout and the tab-local zero. The Windows launcher was tested from outside the folder, including stop, restart and a repeated launch. Disabling address reuse on Windows fixed duplicate listeners. A physical disconnect/reconnect under load and a calibrated turntable test remain open.

### Build on the Jetson

Start in this toolkit's root in your own Jetson checkout. The original operator used a private Arm GCC 13.2.1 installation. Use your own Arm GNU tools on PATH. The following is a build-only check from a Linux shell with native GCC. It assumes disabled TrustZone, a 64 MHz initial clock, 512 KiB flash and 112 KiB RAM. Use a separate build folder to preserve the programmed artifacts. The 200 Hz profile holds SCL for 3 µs per timing step, polls with a 50 µs wait and allows 250 µs after INT before reading. Inspect the vector table and load segments before considering any programming.

~~~bash
mkdir -p build-check
gcc -Wall -Wextra -Werror firmware/test_reports.c -o build-check/test_reports
build-check/test_reports
arm-none-eabi-gcc -mcpu=cortex-m33 -mthumb -Os -ffreestanding -Wall -Wextra -Werror -nostdlib -T firmware/g564.ld firmware/main.c -o build-check/imu.elf
arm-none-eabi-size build-check/imu.elf
arm-none-eabi-objdump -s -j .vectors build-check/imu.elf
arm-none-eabi-readelf -lW build-check/imu.elf
arm-none-eabi-objcopy -O binary build-check/imu.elf build-check/imu.bin
sha256sum build-check/imu.bin
~~~

The verified binary was 1,549 bytes, stack pointer 0x2001C000 and Thumb reset vector 0x0800029D. The SHA-256 was `10e588de48b45e0b58f1e5f9409f5073feb78bebd2915eaf3ee6d91ebfcf0091`. The [preserved 50 Hz source](baseline50/main.c) predates the single-read change. To reproduce it, substitute `baseline50/` for `firmware/` in the Arm GCC line only and use distinct output filenames for the ELF and binary. Compiling the current source with `-DREPORT_HZ=50` would make a different, untested image. Obtain approval before flashing or resetting. Only after a separately approved rollback, stop the viewer and use `start.cmd --baud 115200`.

## Validation still needed

1. Secure the breakout to a rigid reference away from vibration. From cold start, log 30 minutes. Repeat after thermal stabilization, record temperature separately and compare the same time windows across several power cycles. Report each axis's slope, endpoint change, residual RMS, maximum quaternion excursion, sequence jumps and gaps. Do not zero halfway through.
2. Use an indexed fixture. Return to the starting stop after each +90°, −90° and full turn. Repeat in both directions on each axis, dwell at the stops, then compare mean orientation, return error and repeatability. Use quaternion angular distance near vertical pitch to avoid Euler singularities.
3. Compare motors off and on at the same fixed pose once mounted. Record vibration and temperature. Capture every frame on the Jetson for timing and noise analysis. For gyro bias and Allan deviation, add timestamped raw gyro samples in a separate experiment.
4. For control use, compare a synchronized motion reference to MCU timestamps and Jetson arrival times. Measure the delay distribution and dropped frames under load. Define acceptable error and delay from the control requirements before declaring a pass.

## Plots and later interruption

[plot_results.py](plot_results.py) reproduces the 12 December plots with [NumPy and Matplotlib](requirements-plot.txt) on the desktop. The original logs are private. The [summary graph](../../../../docs/design/hardware/assets/imu-results.png) is included. Run `python plot_results.py <observation-folder>` with `20261212-034658.jsonl`, `rate-200-trial.jsonl` and `rate-200-confirm.jsonl` in that folder. It writes `Horizon-IMU-results.png` there. Each orientation trace is relative to that axis's mean over the first five seconds. Dots are snapshots, lines are one-second averages. The 200 Hz confirmation's sampled Jetson rate ranged from 199.6 to 200.5 Hz over rolling 400-frame intervals. Desktop age was 3.47 ms median and 24.78 ms at the 95th percentile.

The last saved run ended at 04:01 Toronto time. A later viewer session showed a 10.919 s desktop receipt gap and a different pose, with yaw near 17.8° compared with about 0.2° at the end of the test. The bench may have moved during a connectivity interruption. The cause was not established. The Jetson-side gap counter in that later session was 10.75 ms when checked, and SSH and live data were working again. The extra event is outside all three test windows. No saved samples were trimmed in response to the report.
