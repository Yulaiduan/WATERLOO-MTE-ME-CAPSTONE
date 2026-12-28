# IMU loss and the timing of a sensor restart

Yulai Duan · Dec 28, 2026 · Offline replay of motor-off bench captures

**A sensor restart fits the controller timing. The cause remains unknown.** The interrupted recording ended about 2.30 s after the last valid read. The controller continued accepting goals while withholding 459 corrections. We do not know how long the sensor would have stayed silent.

## What the controller recorded

The 5,015-tick controller period is approximately 5 ms. While reading a long I²C packet, the diagnostic firmware services a controller timeout once 3,912 ticks have elapsed since the scheduled release. Its first dispatch can then be very late, even when the veto finishes within its deadline. After the transfer, the next dispatch may come sooner and wait for the timeout. Counting only delays exceeding 2 ms omitted that last dispatch in two of the deliberate resets.

For each burst, [the decoder](../restart_audit.py) finds consecutive first dispatches at or beyond that cutoff and includes the next shorter dispatch. It checks the timeout decisions against the same last completed sensor read and compares the timing with the separately tagged 284-byte startup transfers.

| Capture | Consecutive cutoff dispatches | Next dispatch delay, ticks | Next dispatch after transfer end, ticks | Next dispatch after reset release, ticks |
|---|---:|---:|---:|---:|
| Interrupted | 4 | 2,348 | Unknown | Unknown |
| Deliberate reset 1 | 4 | 1,778 | 17 | 137,678 |
| Deliberate reset 2 | 3 | 3,508 | 17 | 137,548 |
| Deliberate reset 3 | 4 | 1,785 | 17 | 137,587 |

The shorter dispatch in the interrupted trace occurred **139,001 ticks** after the last good read. Subtracting the three measured release-to-dispatch intervals places an equivalent release **1,323, 1,453 or 1,414 ticks** after that read. All three fall inside the estimated 3,421 ticks until the next data-ready edge. That estimate uses the median of the preceding 1,000 edge intervals minus the final edge-to-read duration.

This comparison assumes comparable timer rates and startup timing across builds. The offsets describe when a release would fit the data. They are neither measured reset times nor confidence bounds. A different long transfer or foreground stall with the same timeout servicing could also explain the timing. The incident contained no reset line or startup header record.

## Could the same commanded reset fit?

The three assertion-to-release software marker widths were 20,065, 20,061 and 20,060 ticks. For each tagged pulse, subtract the assertion timestamp from its matching release in the 0x75 event records. The shortest observed width plus the shortest release-to-dispatch interval gives 20,060 + 137,548 = 157,608 ticks. That is 18,607 ticks longer than the incident's 139,001 ticks. Allowing assertion at the last data-ready edge, 1,579 ticks before the last read completed, still leaves a 17,028 tick discrepancy.

With comparable startup timing the incident allows at most 1,453 ticks for a pulse beginning after the last read. This disfavors a repeat of the long commanded pulse. The markers are software timestamps. The pin was not measured during the incident. A shorter reset, faster startup, supply disturbance or [software stall](imu-signature.md) remains possible. The three examples impose no universal timing bound.

## Cross-checks

- The original capture contained 28,284 decisions and 29,789 complete IMU records. Following the final valid correction, 58 additional goals were accepted during the 459 timeouts. No local correction, combined command or applied goal was present during those vetoes. Eight trailing bytes are outside the complete records.
- The completed acquisition sweep, stationary run and subsequent monitoring run each had 126,000 decisions. Across these 378,000 decisions, none reached the dispatch cutoff. The maxima were 1,649, 1,660 and 1,640 ticks respectively.
- The largest reported angular rate in the interrupted recording was 1.21°/s approximately 30 ms before the last read. The uninterrupted stationary run reached 2.39°/s. These observations cannot attribute the outage to movement.
- The Dec 27 instrumented run **did complete**. Over 650 s it captured 130,195 reports with no packet jumps or restart markers. All 126,000 decisions carried both monitor self-check bits. No reset pin transition, MCU voltage alarm, reset-code change or missed deadline was recorded. The MCU detector cannot rule out a dip at the IMU connector. The original fault did not recur during that interval.

## Next evidence

On recurrence, capture sensor supply at the connector, reset and data-ready edges, startup headers, reset cause and controller timestamps on a common time reference. Keep [command timing](command-delivery.md) separate. Meeting the controller deadline during a timeout does not establish drive response.

## Reproduce offline

Run from the app folder with NumPy installed. Each positional path points to the corresponding local `serial.bin` file. Captures stay outside Git.

```sh
python -B -m unittest test_restart_audit
python -B restart_audit.py "$INCIDENT" "$DELIBERATE_RESETS" "$COMPLETED_SWEEP" "$STATIONARY" "$MONITOR"
```

The [six synthetic tests](../test_restart_audit.py) need no recordings. For the private comparison, use the interrupted Dec 26 acquisition, the three-reset load test and optionally the three comparison load runs in the order above. The diagnostic supports the short 42-byte 0x2A bench format with a non-wrapping MCU timer. It reports cropped boundary bytes, rejects bad complete-record CRCs and checks paired decisions and status. The incident must have a single cutoff burst in the terminal silence. The reference must have at least two deliberate resets with matching tagged transfers. Other patterns require independent review.
