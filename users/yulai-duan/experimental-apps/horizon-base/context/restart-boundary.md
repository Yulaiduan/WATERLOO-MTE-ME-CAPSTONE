# Did the controller stop when the IMU went silent?

December 28, 2026 · Motor-off bench archive · Dec 26 interrupted acquisition

**The controller was still running for at least 2.30 s after the last IMU report.** A later debugger record points to the original firmware's reset entry. The record lacks a timestamp and the debugger reported a read fault. It cannot establish a reset time, cause or order relative to the last bytes.

## Evidence in order

1. The [sensor trace](restart-audit.md) ends with timing consistent with a sensor startup transfer. A separate, intact controller record continues. Across all 28,284 paired decisions and status records the time origin stays fixed and the index advances by one every 5,015 MCU ticks. Decisions 27,825 through 28,283 vetoed all 459 updates while the receiver accepted 58 more goals. An immediate loss of the whole controller cannot explain that sequence.
2. The last decision finished 2,307,049 timer ticks after the last valid read. The Jetson received the last complete status **2,300.947 ms** after the final sensor record. The MCU and Jetson use different clocks and measure different events. The Jetson numbers use the arrival of the chunk containing each record's final byte.
3. The longest gap between received chunks up to the final complete status was **7.176 ms**. The next eight bytes appeared in three chunks **251.093 to 251.734 ms** after that status. They do not form a full record. Excluding them prevents a quarter-second overestimate of observed controller activity. They cannot identify a boot or a command.
4. The debugger reported an exception and a failed probe read. Its only frame points to the normalized reset vector in the verified original flash image, outside the temporary RAM diagnostic. The archived supervisor detected that the debugger had exited before entering its recovery procedure. The restored flash readback matched both backups. Neither a valid exception stack nor a timestamp for the frame was saved.

## What this changes

Treat sensor silence and the end of the diagnostic as separate observations. A common electrical or reset event remains possible. The controller evidence rules out an immediate continuous MCU shutdown at sensor loss. It does not identify what happened after the last valid status. The [later monitor](restart-audit.md) saw no recurrence, so it cannot settle the cause.

For a repeat with outputs isolated, time-align IMU supply at the connector, IMU reset and data-ready, MCU supply and reset, controller status and probe exit. Preserve the first reset-cause flags and boot marker before diagnostic recovery. Continue independent capture after the final valid packet. Distinguish the loss of sensor traffic, any subsequent MCU restart and the supervisor's own reset.

## Reproduce offline

Run from the [app folder](../README.md). Keep images, session logs and raw data outside Git. The [checker](../restart_boundary.py) reports only comparisons, counts and elapsed times. It expects the interrupted session's status, verification and staged manifests, probe log, serial recording and byte-count timeline. The saved flash image and temporary RAM executable are read as bytes only.

```sh
python -B -m unittest test_restart_boundary test_restart_audit
python -B restart_boundary.py "$SESSION" "$FLASH_BACKUP" "$STAGED_RAM_ELF"
```

All 11 synthetic tests passed. They include a changed clock origin, mismatched byte counts, partial records, conflicting debugger addresses and wrong images. The private recording reproduced the figures above. The checker assumes this diagnostic format and a short non-wrapping recording.
