# F3 · Releasing control on IMU read completion

Yulai Duan workspace · Codex · 2026-12-27 · Offline experiment based on `7f2a00e`

**Read-triggered control kept the IMU data fresh in the drift test.** Its oldest encoder report reached 4,799 µs at publication, leaving only 201 µs below the 5 ms limit. A late read can also leave the current output invalid even when the controller accepts the interval. Keep the [fixed-rate supervisor](supervisor.md) unchanged pending measurements and a decision about what the drive should do during these gaps.

## Matched comparison

The [replay](../release_control.py) runs the same 4,000 synthetic 200.24 Hz reports, independent drive poll clock and scripted goals through both schedules. The periodic timer starts at the first read and dispatches every 5 ms without waiting. The read-triggered adapter services the previous deadline before moving the next scheduled release to each visible read completion. Both paths retain the [C selector](../imu_selector.c), [controller](../base.c) and [supervisor](../supervisor.c), including the overlap, cadence and publication checks. The [earlier age audit](imu-timing.md) allowed waiting for a new read. Its decision times differ from this fixed timer.

| Synthetic run, 800 µs calculation | Periodic | Read completion |
| --- | ---: | ---: |
| Releases through the final report | 3,995 | 4,000 |
| Unusable IMU selections including startup | 2,326 | 1 |
| Fresh selections that would exceed 2 ms by finish | 668 | 0 |
| Valid publications | 185 | 3,983 |
| Maximum IMU age at valid publication | 1,999 µs | 800 µs |
| Maximum encoder age at valid publication | 3,800 µs | 4,799 µs |
| Interval between valid publications | 5,000 µs | 4,994–4,995 µs |
| Active sessions locked during the run | 1 | 0 |

The fixed timer fell behind the IMU by about 6 µs per release. The first active session locked at 1.005800 s when the selected reading passed the 2 ms limit during computation. The eligibility counts continue after a lock. A fresh sensor alone cannot restart a session. The next valid publication after a deliberate restart counts toward the maximum gap.

- **Feedback.** The last closed 2 ms [two-bus poll](bus-timing.md) supplies four stationary hips at 150° and four stationary wheels. Each drive takes an assumed 100 µs to turn around. Polling starts before the first control tick. Each selected batch gets one control index. The [mock adapter](motor-comms.md) retains per-channel capture times and rejects repeats. The oldest age is 2,000 µs plus the wait since the window closed plus computation. Late replies are discarded without simulating backlog.
- **Goals and support.** A neutral request at 40 ms precedes a 0.2 m/s hold at 80 ms, renewed every 40 ms. The replay logs decisions only. Support is a provisional test input. Unknown support gave zero valid publications on both schedules. A recording supplies IMU data alone. Encoder, command and support inputs remain synthetic.
- **Time.** Age starts at local read completion. The input axes are assumed aligned. The replay subtracts the initial timer count before scaling. Reports become visible on the next whole microsecond at or after completion. Capture time rounds toward the past, costing up to 1 µs of age at dispatch. Physical acquisition, transfer delay, mounting, concurrent bus load and execution time remain unverified.

## Independent timer and faults

Each release schedules separate watchdog calls at +5,000 and +6,001 µs. The timer wins ties with a finish. It continues after the last report even when no next release exists. At +5,000 µs a published result becomes invalid and pending work locks. A running session with no further release locks at +6,001 µs. The JSON reports the final silence probe separately. No hardware watchdog or real-time execution context was tested.

`early_timer_withdrawals` counts valid results cleared strictly before the next release. The `temporary_withdrawals` total includes only those followed by a valid replacement in the same session. For a 5,173 µs interval, the previous result expired 173 µs before dispatch. The new publication took a further 800 µs, leaving a 973 µs pause. The normal calculation interval also has no valid publication. These additional counts exclude on-time ties and terminal silence.

In the [synchronous fault tests](../test_release_control.py), withholding the 120 ms report blocked the periodic tick immediately. The read-triggered timer withdrew output at 120 ms and locked at 121.001 ms, before the 125 ms report arrived. The original hold could not restart either controller. A new neutral session at 200 ms followed by a hold at 240 ms restored publication at 240.8 ms. A latched drive fault prevented that restart.

## Replay of the recorded IMU stream

The December 26 steady window in the [IMU study](imu-timing.md) supplied 120,800 consecutive orientation and rate reports spanning 603.106 s. This replay starts both clocks at the first read, runs the same 800 µs synthetic workload and opens only one session. Both schedules processed all input reports without a counter discontinuity.

| Offline result | Fixed 5 ms, no wait | Release on each read |
| --- | ---: | ---: |
| Releases | 120,622 | 120,800 |
| Valid publications | 0 | 120,783 |
| First session lock | 45 ms, IMU age at dispatch | None |
| Time between valid publications | No samples | 4.817–5.173 ms |
| Maximum read / encoder age at publication | No samples | 0.801 / 4.799 ms |
| Temporary timer withdrawals | No live output | 55,547 |
| Longest pause after early expiry | No live output | 0.973 ms |

The fixed experiment locked after the neutral session opened and before its first hold. Its zero count is specific to this phase and restart policy. The original bench waited for samples and used different checks. This experiment does not show a failure of that bench.

At read completion, the first 17 reports preceded eligibility for a valid hold. All subsequent reports produced a valid decision. The existing 5 ms expiry still cleared the old output before 55,547 later releases. The longest pause includes the modeled 800 µs calculation. This counts changes to an internal validity flag. It does not count missed sensor reports, interrupted motor torque or confirmed stops. Repeating with support unknown yielded zero valid publications in either path.

**Next bench comparison** — observe the validity flag and the exact time each CAN task samples it. Test a late frame, absent frame and stalled task separately with outputs inhibited. Record the decoded drive response and worst sensor age. Do not extend the deadline or resend a stale target to hide a gap.

## Reproduce

From the [app folder](../README.md), run the following commands. Python 3.11.16 passed all 39 checks, including 11 for this comparison.

```sh
python -B release_control.py
python -B release_control.py --unknown-support
python -B release_control.py --fault late_drive --rearm-us 200000
python -B -m unittest test_release_control test_supervisor test_imu_selector test_report_clock test_bus_timing
```

Use `--compute-us` for a constant 0–5,000 µs workload. The optional fault applies at the first release at or after 120 ms. Other options are `stale_imu` (2,001 µs calculation), `stale_encoder` (4,201 µs initial age), `drive_fault` and `abandon` (no completion). A late drive raises the last turnaround to 800 µs, putting the reply outside the poll window.

For a local NPZ, pass its path as the positional argument. Use the [report clock](../report_clock.py) arrays `end` (signed increasing timer counts), `scale` (µs per count), `count`, `packet`, `q14` (N × 4 xyzw) and `g10` (N × 3 rad/s in Q10). An optional nonzero `tag` withholds a row while preserving the observation window. Keep the span below 2³¹ µs. The program prints aggregate JSON only. Keep private recordings and output outside Git.
