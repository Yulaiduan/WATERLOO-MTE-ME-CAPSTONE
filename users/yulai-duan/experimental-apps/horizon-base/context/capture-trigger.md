# When should the scope retain a dropout?

December 28, 2026 · Offline replay of five motor-off sessions

**Keep the previous second and at least three seconds after a trigger.** The [replay](../capture_trigger.py) flagged the interrupted run 10.502 ms after the last complete IMU report reached the host. The controller kept reporting for another 2.290 s. Independent scope memory must continue recording if the serial stream or debugger stops. The trigger marks a period of missing data. It cannot identify what caused it.

## Trigger rule

Use the arrival time of the chunk containing the last byte of each CRC-checked 42-byte frame. Arm once paired controller status and a subsequent or simultaneous IMU report have arrived. Stop evaluating at the last complete status. A paired status triggers only if its decision timed out on the same final sensor read and at least 10 ms have elapsed since that report reached the host. A report arriving at the same time takes precedence. Latch once per gap, then rearm on a new IMU report.

If neither a valid report nor a status arrived for 10 ms, count a separate stream gap on resumption. Wait for further traffic before treating the resumed status as evidence of ongoing IMU silence. A truncated recording cannot classify a permanent link stop or a reset. The [decoder](../restart_audit.py) rejects damaged complete records, lost counts and unpaired decisions. This version handles the archived short runs without MCU timer wrap.

Coverage uses the first and last paired controller statuses. The `pre_ms` and `post_ms` fields give the available span on each side. A window is `complete` only if the statuses span all four seconds and no stream gap of at least 10 ms overlaps the window. The replay reports `spans_window` and `window_link_gaps` separately. This distinguishes a continuous record from a four-second span with a blackout inside it.

## Results

Trigger time is elapsed from the first logged host chunk. Age and gap refer to IMU arrivals at the Jetson. Counts are complete IMU reports and paired statuses in the interval from 1 s before to 3 s after trigger, excluding the upper endpoint and clipped to recorded data.

| Dec 26 recording | Status index | Trigger time (s) | Age (ms) | Gap to next IMU report (ms) | IMU / status counts | Coverage |
|---|---:|---:|---:|---:|---:|---|
| Interrupted acquisition | 27,825 | 148.607518 | 10.502 | No return observed | 199 / 658 | 1 s before, 2.290 s after |
| Deliberate reset 1 | 117,002 | 594.603307 | 14.876 | 2,492.947 | 303 / 800 | Full |
| Deliberate reset 2 | 118,801 | 603.600305 | 13.003 | 298.766 | 742 / 800 | Full |
| Deliberate reset 3 | 120,602 | 612.608773 | 15.210 | 298.777 | 743 / 799 | Full |

Each deliberate case had one previously tagged reset pulse between the final report and trigger. Tags were excluded from detection. The [unmarked incident](restart-boundary.md) had 459 timeout decisions using the final read. Three additional timeouts were in the pretrigger second. The last eight bytes were incomplete and excluded. The completed acquisition and stationary recordings on Dec 26 and the Dec 27 monitor had zero triggers across 378,000 paired statuses. None of the five armed intervals had a stream gap of 10 ms or more. The largest was 9.500 ms. These few comparisons cannot establish a field false-alarm rate.

## Next isolated capture

Keep physical outputs disconnected. Use a common acquisition clock for the following signals. No simultaneous supply waveforms or complete pair of reset traces were available for this replay.

| Channel | Record |
|---|---|
| Analog 1 | IMU supply at its connector relative to local return |
| Analog 2 | MCU supply at the board relative to its local return |
| Digital 0, 1 | IMU reset and MCU reset levels |
| Digital 2 | IMU data-ready edges |
| Digital 3 | MCU telemetry TX, including the same decision indices as the host log |

Arm the scope before the run. Use an independent data-ready gap trigger or either reset edge if supported. For a 4 s record, reserve 25% pretrigger memory. Align the scope and host afterward using decoded TX status indices. Record debugger exit, first reset-cause flags and the supervisor's own recovery command separately. USB buffering, different clocks and the wait for a status shift the host trigger relative to physical edges. The host's 10 ms threshold is a diagnostic choice, not a drive timeout.

## Reproduce

In the [app directory](../README.md), point each argument to a private folder containing `serial.bin` and `chunks.csv` with integer host timestamps in ns and chunk sizes in bytes. JSON is printed in argument order. The program neither arms hardware nor writes a raw recording.

```sh
python -B capture_trigger.py "$INTERRUPTED" "$TAGGED_RESETS" "$ACQUISITION" "$STATIONARY" "$MONITOR"
python -B -m unittest test_capture_trigger test_restart_audit test_restart_boundary
```

All 20 tests passed. The [nine trigger tests](../test_capture_trigger.py) cover timestamp ties, split frames, startup, trailing bytes, rearming, stream blackout, clipped and complete captures, and timeline consistency. A 4,005 ms gap that spans the end of a window makes the record incomplete. A gap beginning exactly at the excluded upper endpoint leaves the preceding window intact.
