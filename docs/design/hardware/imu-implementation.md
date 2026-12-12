# How the Horizon IMU bench works

[Handoff](README.md) · [Wiring, build commands and experiments](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md) · [Source folder](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/)

The measured path on 12 December 2026 used the SparkFun BNO086, NUCLEO-G564RE (MB2067B) and Jetson Orin Nano Super. The firmware is a standalone, read-only orientation preview from an operator's perspective. It initializes the sensor and sends telemetry. It cannot drive the robot.

## Follow one measurement

| Stage | Implementation | What to inspect |
| --- | --- | --- |
| 1. Boot | [g564.ld](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/g564.ld) and [main.c](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/main.c) | Cortex-M33, 512 KiB flash, 112 KiB RAM, initial HSI 64 MHz, TrustZone disabled. Vector table at 0x08000000. No HAL or general runtime initialization. |
| 2. Identify and request | [reset and transfer](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/main.c) | PC6 resets the hub. Address attempts alternate 0x4B and 0x4A, with 0x4B observed. Set Feature requests SH-2 report 0x08 every 5,000 µs. |
| 3. Fetch | [packet acquisition](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/main.c) | Active-low INT on PC7. Software I²C on PA15 SCL and PB9 SDA. Read the length in the first two bytes, bound the packet to 4–1024 bytes and complete one transaction. See [the six wires](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md#wiring-reported-by-andy) before connecting. |
| 4. Decode | [reports.h](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/reports.h) and [captured-packet test](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/test_reports.c) | Check SHTP channel 3, length and continuation bit. Skip recognized five-byte time records. Decode 12-byte Game Rotation Vector reports. This parser omits reassembly and other report types. |
| 5. Transmit | [USART2](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/main.c) | PA2 AF7 TX, 460800 baud, 8N1, ST-LINK virtual COM over CN1. Diagnostic lines begin with #. No sensor or actuator command channel from the PC. |
| 6. Timestamp | [Linux serial reader](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/serial_reader.py) | Find one ST-LINK ACM port, acquire an advisory lock, configure raw mode, prefix Q lines with @ and Linux monotonic nanoseconds. USB batching and scheduling affect these times. |
| 7. Display | [viewer.py](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/viewer.py) and [index.html](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/index.html) | OpenSSH carries the reader and its stdout. The desktop checks and normalizes quaternions, serves /data and / on loopback and marks a pause after 500 ms. The browser draws the latest frame. |
| 8. Analyze | [drift.py](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/drift.py) and [plot_results.py](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/plot_results.py) | Poll around 10 Hz for angle statistics. Use cumulative frame counts for throughput. Preserve raw JSONL privately. |

## Serial example

The regression packet produces this ASCII line followed by LF.

~~~text
Q,48,-302,-279,5,16379,3
~~~

| Field | Meaning |
| --- | --- |
| Q | Quaternion message |
| 48 | Report sequence, wraps from 255 to 0. A discontinuity records an event, not the exact number of lost packets. |
| −302, −279, 5, 16379 | Signed little-endian Q14 components decoded to decimal integers in x, y, z, w order. Divide each by 16384 and normalize. |
| 3 | Two-bit SH-2 quality status in the range 0–3. It is not an angular error bound. |

The frame is the sensor's reference. No chassis alignment has been measured. Game Rotation Vector uses gravity to reference tilt and integrates gyro information for yaw. It has no magnetic heading reference. Do not substitute it for an absolute heading sensor. See [CEVA's fusion description](https://www.ceva-ip.com/wp-content/uploads/BNO080_085-Datasheet.pdf#page=31).

## Rate limits and experiments

The firmware requests 200 Hz. Earlier two-read code could observe different SHTP headers in a single logical packet. The initial 200 Hz prototype showed 128 discontinuities in 5,001 reports. Completing the message in one I²C transaction removed that recurring failure in both measured 200 Hz windows. See the [results graph](assets/imu-results.png) and [full test notes](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md#200-hz-development).

At 460800 baud with ten bits per byte, UART carries at most 46,080 bytes/s. Budgeting 36 ASCII bytes per valid normalized Q14 report gives 7,200 bytes/s at 200 Hz and 14,400 bytes/s at 400 Hz. That estimate excludes diagnostics, USB buffering and CPU time. The driver polls, clocks I²C in software and waits on the UART. No test here establishes a maximum sustainable rate.

[CEVA figure 6-16](https://www.ceva-ip.com/wp-content/uploads/BNO080_085-Datasheet.pdf#page=50) rates Game Rotation Vector up to 400 Hz and Gyro Rotation Vector up to 1,000 Hz. The second report needs a different decoder and timing validation. The current build supports only 50 and 200 Hz. A 400 Hz experiment would require code changes and approval to flash. For 500 Hz or 1 kHz, evaluate the different report's semantics, sensor timestamps, buffered binary output and hardware bus bandwidth. A future [SPI conversion at the sensor](https://docs.sparkfun.com/SparkFun_VR_IMU_Breakout_BNO086_QWIIC/hardware_hookup/) involves breakout mode selection and rewiring. A Jetson-to-STM32 SPI link is a separate design decision.

## Rebuild and recovery boundary

Follow the [build-only procedure](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/README.md#build-on-the-jetson). The original operator extracted Ubuntu's gcc-arm-none-eabi and binutils-arm-none-eabi packages into a private tool directory. Other users need their own tools on PATH. No firmware download occurs during a build.

| Source | Profile | Verified binary SHA-256 |
| --- | --- | --- |
| [firmware](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/firmware/) | 200 Hz single transaction, 460800 baud | `10e588de48b45e0b58f1e5f9409f5073feb78bebd2915eaf3ee6d91ebfcf0091` |
| [baseline50](../../../users/andy-zhang/experimental-apps/horizon-imu-bench/baseline50/) | 50 Hz earlier two-read driver, 115200 baud | `b17ddb52e78946f31d72e111d5e4aa8a6818dca194ba222b9f8578c491341516` |

The operator verified both binaries from an independent source copy on the Jetson using Arm GCC 13.2.1. The factory image is separate. Before the approved programming session the operator verified the SWD target, flash size and protection state and compared two 512 KiB reads. Programming used probe-rs 0.32.0 with a pinned STM32G5 target description, preservation of unwritten bytes, verification and an independent readback. The active 1,549 bytes matched. The previous preview left 20 bytes outside that image, and flash from offset 1,569 onward matched the original. Only the STM32 was reset.

**Do not flash during onboarding.** For a future authorized change, coordinate downtime, close the viewer, verify the physical target and tool definitions, back up the current contents and validate the rollback image first. Ask the operator for the private recovery record. Keep backup images off GitHub.
