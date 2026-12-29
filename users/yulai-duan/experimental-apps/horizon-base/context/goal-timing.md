# Did the Jetson send a late goal during the IMU outage?

December 28, 2026 · Archived motor-off UART recordings

**The Jetson finished its write 0.314 ms after receiving status 27,848. The STM32 recorded the goal about 11–13 ms later.** The Jetson then received its acknowledgement 14.686 ms after the write. Two intervening statuses still showed the previous goal. The controller continued to veto the output.

The [offline comparison](../goal_timing.py) paired 112,072 accepted goals across eight captures. Only this one exceeded 10 ms from the start of the send attempt to the firmware's acceptance timestamp, under the clock assumption below. The other 112,071 had upper bounds of 5.703 ms or less. The 10 ms cutoff is a retrospective comparison point. It sets no operating limit.

## Where the delay occurred

The [interrupted acquisition](restart-audit.md) had already lost IMU data. Status 27,848 occurred during the four late dispatches. The timeout decisions at indices 27,848 through 27,851 referred to the same last read. The new goal first appeared in status 27,851. Its MCU timestamp was seven ticks before the [shorter dispatch](imu-signature.md) ending the burst.

The diagnostic's UART interrupt queues bytes. The foreground loop timestamps the final goal byte as it begins validation. A long sensor transfer can service timeout decisions between bytes while leaving the goal queue unprocessed. This would fit the observations. USB buffering or UART delivery delays also fit. The host write only puts data into the transport. No receive interrupt timestamp, reset trace or IMU header was recorded for the incident.

Across the eight recordings, only this goal used a source status dispatched at or after the 3,912-tick cutoff. The three deliberate resets had no send with that alignment. They cannot test repeatability at the same phase. The [drive activation experiment](receiver-staging.md) models a separate downstream link. These recordings measure no motor command or movement.

## Bounding the time without synchronizing clocks

The publisher records its attempt just before checking writability. The controller's acceptance timestamp must follow that attempt, and the host cannot receive a status before the controller finishes its corresponding decision. These two facts give a bound with no common clock origin.

Assume each MCU tick spans at least 980 ns on the host clock. The observed run averages, estimated from the first and last paired decision finishes and host arrivals, range from 997.045 to 997.432 ns per tick. These averages cannot establish an instantaneous minimum. Subtract one tick from each positive interval for counter rounding.

- Consecutive attempts were 39.988545 ms apart. Their acceptance timestamps were 51,909 ticks apart. The current delay is at least (51,909 − 1) × 980 ns − 39.988545 ms = **10.881295 ms**, even if the previous goal arrived immediately.
- The acknowledgement arrived 14.730188 ms after the attempt. Its decision finished 1,615 ticks after the acceptance timestamp. The delay is at most 14.730188 ms − (1,615 − 1) × 980 ns = **13.148468 ms**.
- The host write returned 0.044353 ms after the attempt, giving **10.836942 to 13.104115 ms** from write return to the recorded timestamp. Lowering the assumed tick minimum to 964 ns still gives a lower bound of 10.006414 ms. A sufficiently shorter tick would weaken that conclusion.

The first accepted goal in each recording has a zero lower bound. The checker pairs each source status with its final byte on the host, checks the accepted packet and its CRC against the status, and excludes 63 rejected commands from the timing comparison. It requires a short recording without counter wrap or missing acknowledgements.

## Reproduce

Run from the [app folder](../README.md) with NumPy. Each private directory must contain the original `serial.bin`, `chunks.csv` and `goals.jsonl`. The JSON follows input order. Use the interrupted capture and the seven full load captures from the deliberate resets, acquisition retry, stationary trial, monitor, tilt fixture, repeat and priority studies.

```sh
python -B goal_timing.py "$INTERRUPTED" "$DELIBERATE" "$ACQUISITION" "$STATIONARY" "$MONITOR" "$TILT" "$REPEAT" "$PRIORITY"
python -B goal_timing.py --min-tick-ns 964 "$INTERRUPTED"
python -B -m unittest test_goal_timing test_restart_audit test_restart_boundary test_capture_trigger test_imu_signature
```

All 33 tests passed. On the next isolated capture, timestamp the last UART receive interrupt and the foreground parse for the same goal. Capture the sensor transfer start, end, header and both reset lines on that clock. That would separate a queued goal from a late wire arrival and test whether a startup packet occupied the foreground.
