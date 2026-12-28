# E2 · IMU acquisition timing

Yulai Duan · 2026-12-27 · Motor-off study based on `f1760fb`

**Validate counters at reception.** A control tick can legitimately select every second sensor report on occasion. This happens when the sensor runs slightly faster than the local control timer. A skipped reading in the selected stream alone cannot distinguish that situation from a lost packet.

The [C selector](../imu_selector.c) checks the sensor sequence and receiver counter on **each** decoded input. It requires a consecutive pair at startup, increasing read-end timestamps within 10 ms, plausible quaternion norm and a valid decoder flag. A sequence gap, malformed report or timestamp fault blocks the affected selection even when a good report follows before the next decision. Each control tick consumes at most one latest reading. A missing, repeated or old reading cannot create a valid sample. The 32-bit slot number in `Sample.imu_id` advances once per decision. The original sensor counters remain in the selector.

## Replay evidence

The December 26 local motor-off 0x2A recording included orientation and angular velocity together. It differs from the [orientation-only viewer](../../../../../docs/design/hardware/imu-implementation.md). The existing archive validator checked 130,191 raw reports and 126,000 control records before the comparison. No private recordings are in Git. These results describe the recorded bench workload and the new software applied offline.

| Check | Steady control ticks 1,600 through 122,199 |
| --- | ---: |
| Decisions | 120,600 |
| Selected counter increments greater than one | 200 |
| Raw counter discontinuities | 0 |
| Unusable selections at decision | 0 |
| Decision intervals outside 4–6 ms | 200 |
| Read age above 2 ms at calculation start | 0 |
| Read age above 2 ms by calculation finish | 18,521 (15.36%) |
| Time from release to finish of 5 ms or more | 0 |

Read age starts at I²C completion. The sensor's own acquisition and I²C transfer add latency outside that measure. The old bench checked freshness at decision time. The [new supervisor](supervisor.md) checks it again at publication. A 5 ms deadline can be met even when the data have aged beyond the separate 2 ms requirement. These counts are individual eligibility tests. They do not represent the number of independent stops of a latched controller.

Subtract native timestamps before converting an elapsed age to integer microseconds. The [audit](../imu_audit.py) rounds the duration upward. Independently rounding the absolute read time down and decision time up would have rejected 15 samples with measured age 1,999.37 µs. An additional 3,800-tick window containing 11 intentional interruptions produced 11 discontinuities and 377 unusable selections. The audit also checks silence at the end of a recording.

## Scheduling implication

The shortest pair of consecutive read intervals totalled 9.757 ms. When a selection skips one report, two selected read completions are therefore at least 9.757 ms apart. Even using the full 2 ms freshness allowance on the first report, the two decisions must be at least 7.757 ms apart. The current 6 ms upper limit cannot accommodate that case. Renumbering samples alone cannot solve the scheduling problem.

For the same window, [report-triggered replay](../report_clock.py) sent 120,800 actual Q14/Q10 readings through the selector and direct C input checks at the recorded read times. The 120,799 intervals ranged from 4.817 to 5.173 ms. The first reading waited for a pair, then every reading reached the missing-encoder veto. No request was valid. The exercise omits execution delay, bus contention, drive feedback, and support. A separate 800 µs workload in the timing screen is illustrative.

The [report-triggered comparison](release-control.md) now exercises an independent timer offline. Repeat it on the bench in logging mode. Test stale sensor, missed reports and late drive feedback before considering a scheduling change. The current fixed-rate supervisor stays unchanged. A stopped sensor cannot be responsible for triggering its own timeout.

## Repeat without hardware

From the [app folder](../README.md) run `python -B imu_audit.py` and `python -B report_clock.py` for the synthetic 200.24 Hz example. Run `python -B -m unittest test_imu_selector test_report_clock` for boundary, rollover, drift and dropout checks.

Both tools accept an optional local NPZ argument. Supply only decoded numeric arrays with no pickled objects.

- Timing audit uses signed timer counts `due`, `decision` and `finish` per control tick, and increasing `end`, receiver `count`, sensor `packet` and `tag` per report. A nonzero tag represents an intentionally withheld report. `scale` is microseconds per timer count. `--start` is inclusive and `--stop` is exclusive.
- Report clock uses visible `end`, `count`, `packet`, `scale` and signed `q14` (N × 4 xyzw), `g10` (N × 3 rad/s in Q10). Use unwrapped local read times. Mounting and alignment remain separate checks.
