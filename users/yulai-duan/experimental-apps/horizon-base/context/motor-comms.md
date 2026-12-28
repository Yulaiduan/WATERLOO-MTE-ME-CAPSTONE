# B1 · Drive feedback and mock communications

HORIZON base experiment · 2026-12-27 · Codex for Yulai Duan · based on `494d812`

[MockDrives](../mock_drives.py) models eight logical encoder channels. It opens no device and sends no motor commands. The channel labels describe the experimental simulator. The number of physical drives, bus, IDs, modes, rates and watchdog behaviour remain open.

## Replay

Run `python -B test_mock_drives.py` from the [app directory](../README.md). The [12 tests](../test_mock_drives.py) passed locally. All 1,000 input samples in the five-second straight drive matched the original samples byte for byte after conversion, and both runs returned identical summaries. A separate test feeds independently specified raw measurements through a reversed wheel channel. With a synthetic sign of −1, 5 shaft turns per wheel turn and a 0.10 m radius, −20 rad/s at the shaft becomes +0.40 m/s at the wheel. This checks the conversion. It cannot identify an installed encoder's polarity.

Use one `bus = MockDrives(boot=1)` per simulated boot. Call `bus.step(obs)` each tick before passing the returned [Sample](../base.h) to the controller. To inject a fault, copy `frames = list(bus.frames(obs))`, modify a report with `dataclasses.replace`, then call `bus.step(obs, frames)`. The `reason` attribute records the latest result.

## Assumptions and failure behaviour

- Each of FL, FR, RL and RR has a hip and wheel report. For example, `hip.FR` carries shaft angle in rad and rate in rad/s. `wheel.FR` carries shaft rate in rad/s. Each output equals the signed shaft quantity divided by the corresponding reduction, subtracting the hip zero before scaling angles. Wheel speed also includes multiplication by the radius. Synthetic defaults use unit ratios, positive signs, zero hip offset and the [V4 radius](../sim/plant.py) of 0.15 m.
- A cycle uses exactly one report per channel. Each carries the expected capture sequence, boot ID, validity flag, fault flag and a timestamp in controller-local microseconds. The simulator supplies the expected sequence via `encoder_id`. Counters wrap modulo 2³². The oldest valid report sets the batch timestamp. Future, repeated and over-5-ms-old timestamps fail. These checks assume a single local clock and consecutive 200 Hz captures.
- A sequence gap, incomplete set, duplicate channel, invalid value or stale report clears `encoders_ok` and discards all encoder values. IMU, support and stop inputs are preserved. Any explicit drive fault or boot mismatch latches `fault`. Restart the simulated drive adapter and controller together with a fresh boot ID after clearing the cause. The [C controller](../base.c) independently requires a new neutral session and a subsequent hold to resume.
- `roundtrip_status` and `roundtrip_goal` copy named fields via local JSON for tests. Host receipt time stays outside the transmitted status fields. The echo retains the original controller timestamp. No C memory image is transported. A real protocol needs separate review of framing, timestamps, timeout handling and drive-specific fault response.
