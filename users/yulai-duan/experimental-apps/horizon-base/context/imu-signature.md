# Can dispatch timing identify why the IMU stopped?

December 28, 2026 · Retrospective motor-off bench study

**The interrupted run shares a controller timing pattern with three deliberate resets. The same pattern can occur without a sensor reset.** Use it to find records worth inspecting. Keep the [10 ms capture trigger](capture-trigger.md) independent so a real outage without that pattern is still recorded.

## What the timing screen selects

The [replay](../imu_signature.py) groups consecutive controller timeouts into episodes. A candidate contains at least three consecutive dispatches at least 3,912 timer ticks after their scheduled releases, with the timeout decided at dispatch. The next dispatch must arrive earlier in its period and wait before deciding the timeout. All must refer to the same last completed IMU read, with no new read through the waited decision. Count the longest qualifying burst once per episode.

The screen uses MCU timing. Pulse markers and the [host-side silence trigger](capture-trigger.md) are compared only after selection. The existing [restart audit](restart-audit.md) links the three tagged bursts to 284-byte startup transfers. No such transfer record exists for the interrupted run.

| Capture | Timeout episodes | At least five timeouts | Host silence triggers | Matching episodes | Pulse tags in matches |
|---|---:|---:|---:|---:|---:|
| Dec 26 interrupted acquisition | 200 | 1 | 1 | 1 | 0 |
| Dec 26 deliberate reset run | 1,003 | 3 | 3 | 3 | 3 |
| Dec 26 completed acquisition | 1,000 | 0 | 0 | 0 | 0 |
| Dec 26 stationary | 11 | 10 | 0 | 0 | 0 |
| Dec 27 monitor | 1,000 | 0 | 0 | 0 | 0 |
| Total | 3,214 | 14 | 4 | 4 | 3 |

Counting five timeouts alone would also select ten stationary episodes. All four timing matches overlapped a host trigger. The tagged cases had complete recording windows and subsequent IMU reports. The interrupted run ended after 459 timeouts without a recorded return. No host stream gap of 10 ms or longer occurred inside the paired status intervals.

## Limits and counterexample

Requiring two, three, four or five cutoff dispatches selected **4, 4, 3 or 0** episodes. Four would already miss a deliberate reset. The threshold was chosen after inspecting these recordings, and the three comparison captures lack independent electrical labels. These counts cannot estimate sensitivity or a false-alarm rate.

In the [synthetic tests](../test_imu_signature.py), ordinary sensor silence triggered the host recorder but did not match this pattern. Adding a generic foreground delay during the same silence produced a match with no reset event. This constructed counterexample establishes ambiguity in the recorded fields. It does not show a particular stall occurred. Capture both supply rails, both reset lines, data-ready and telemetry on a common clock to investigate a recurrence.

## Reproduce

Run from the [app directory](../README.md) with five private folders, each containing `serial.bin` and `chunks.csv`. The JSON follows argument order and omits paths, identities and absolute timestamps. Each capture must use the short 42-byte bench format with a non-wrapping MCU timer.

```sh
python -B imu_signature.py "$INTERRUPTED" "$DELIBERATE" "$ACQUISITION" "$STATIONARY" "$MONITOR"
python -B -m unittest test_imu_signature test_capture_trigger test_restart_audit test_restart_boundary
```

All 26 tests passed, including six timing-pattern tests. This offline tool neither configures a live trigger nor changes firmware.
