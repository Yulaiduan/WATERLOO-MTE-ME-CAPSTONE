# F4 · From IMU read to the final command frame

Yulai Duan · 2026-12-27 · Offline HORIZON experiment based on `f9b7f4e`

**Test immediate dispatch after publication and reserve the next feedback sweep 2 ms after each IMU read.** This schedule fit all 120,783 eligible batches in the recorded IMU replay with up to 400 µs of simulated extra wait. The motors, drive traffic, support and computation were simulated. No firmware change or physical transmission took place.

## Why scheduling matters

The [earlier comparison](release-control.md) found temporary gaps between valid C publications. A separate send timer can fall into these gaps. A valid result can also expire while waiting for a busy bus. [This screen](../send_timing.py) evaluates both effects after the same read-triggered C controller and supervisor.

- **Timing.** Use the [previous IMU window](imu-timing.md) of 120,800 reads over 603.106 s. The first 17 reads precede a valid hold. Calculation takes an assumed 800 µs. The previous independent 2 ms polling clock is compared with one sweep per read. After read *n*, reserve the next sweep at +2 or +2.5 ms. At read *n+1*, use that sweep only if its full 2 ms window has closed. Each alternative therefore changes the feedback rate as well as its phase.
- **Traffic.** [Two buses](bus-timing.md) serve four drives each in parallel. A sweep occupies 4 × (128.8 + 100 + 112.8) = 1,366.4 µs on each bus. Four consecutive command-only frames take another 4 × 128.8 = 515.2 µs. A fixed 2 ms poll leaves 118.4 µs for placement of this block. The assumed command length comes from the request example. Actual payloads, responses, arbitration, losses and retries remain unverified.
- **Admission.** Sample once at publication or at the first subsequent 5 ms task with phase 0, 1, 2, 3 or 4 ms. Ties see the new publication. Extra wait is a uniform integer from zero through the listed maximum, with seed 7. Reserve a whole block outside the polls. Reject a withdrawn result at the next read, the 5 ms watchdog or 100 ms command lease, whichever comes first. At the modeled start and predicted last frame, apply the existing age bounds again, 2 ms from IMU read completion and 5 ms from oldest encoder request. This **additional offline criterion** screens the entire batch before any frame gets credit. It has no effect on C publication.
- **Scope.** A delivered batch means all eight modeled frames fit. These counts cannot establish drive receipt, torque continuity or physical stopping. The offline screen knows the next read time and bus reservations. Actual firmware would need bounded transmission time, independent timeout handling and a reviewed response to partial or missing commands. Missed sends are scored independently without simulating a drive latch or recovery. IMU internal delay precedes the read timestamp.

## Recorded IMU with simulated drives

Each schedule produced 120,783 valid C publications. Entries count complete batches passing the additional timing checks. The periodic ranges span the five phases with zero added wait.

| Feedback schedule | Periodic task | Immediate | Immediate + 0–400 µs | Immediate + 0–800 µs |
|---|---:|---:|---:|---:|
| Fixed 2 ms | 2,390–2,470 | 41,380 | 29,413 | 17,632 |
| Read + 2 ms | 15,872–16,104 | 120,783 | 120,783 | 99,923 |
| Read + 2.5 ms | 16,382–16,646 | 120,783 | 120,783 | 103,233 |

With a fixed poll and immediate dispatch, the first failing check at transmit start was IMU age for 41,235 batches and encoder age for 38,168. With +2 ms polling and up to 800 µs of wait, the predicted last frame failed the IMU check 17,550 times and the encoder check 3,310 times. The later poll removed those 3,310 encoder vetoes. Each rejection counts only its first failed check.

At up to 400 µs of wait, both staggered cases saw a maximum 1,716.2 µs IMU age and a maximum 5,537 µs gap between final frames. The +2 ms sweep reached 4,878.2 µs encoder age, leaving 121.8 µs on this trace. The +2.5 ms sweep increased this margin to 621.8 µs, but its window closed just 317 µs before the shortest recorded interval of 4,817 µs. The controller permits intervals down to 4,000 µs. An injected 4,499 µs interval locked the later schedule on an incomplete sweep. At 4,500 µs it passed. For this reason the earlier sweep is the first bench candidate.

## Delay margin on this trace

A zero-failure random trial does not bound worst-case delay. For each eligible staggered publication, subtract the existing age and the 515.2 µs command block from both age limits. Use the smaller remainder and check the separate lease and timer. With a +2 ms sweep the worst encoder age at publication was 3,973 µs, leaving `5,000 − 3,973 − 515.2 = 511.8 µs` to start the batch. A constant 512 µs wait would reject two batches in the trace. With +2.5 ms polling the IMU bound dominated at `2,000 − 801 − 515.2 = 683.8 µs`. Both minima use the assumed 800 µs calculation. Extra computation consumes the same margin. Variation outside this recording and partial sends still require bench tests.

## Repeat and verify

From the [app folder](../README.md), run the following commands.

```sh
python -B send_timing.py
python -B send_timing.py --fault abandon
python -B send_timing.py --unknown-support
python -B -m unittest test_send_timing test_release_control test_supervisor test_imu_selector test_report_clock test_bus_timing
```

The public 4,000-read fixture yielded 3,983 eligible publications. With immediate dispatch and no extra wait, the fixed sweep fit 1,367 and both staggered schedules fit 3,983. All 48 tests passed, including the [nine send checks](../test_send_timing.py). Missing IMU data, abandoned work, late feedback and a drive fault stopped subsequent sends in their test sessions. Unknown support allowed none. Supply the optional [decoded NPZ](release-control.md) as the first argument for a private recording.

On an output-inhibited bench, timestamp read completion, actual calculation finish, transmission start, last command frame and drive reply on one clock. Measure payloads and response times with both buses occupied. Compare both poll offsets and verify the independent timer during sensor silence and a stalled control task before choosing any physical configuration.
