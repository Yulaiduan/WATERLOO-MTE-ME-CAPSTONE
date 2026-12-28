# F2 · Checking commands before publication

Yulai Duan · 2026-12-27 · Offline experiment based on `f1760fb`

A control calculation can produce a plausible result and still miss its deadline. The [supervisor](../supervisor.c) retains the [scheduler](firmware.md) decision for diagnostics and exposes a separate result for MuJoCo. A test with 1,000 µs left before the next release accepted a 999 µs calculation and blocked a 1,000 µs calculation. Both raw decisions were valid.

## Event order and limits

1. Zero-initialize the [C state](../supervisor.h) once. Supply a nonzero, strictly increasing 32-bit boot ID and the first release in local microseconds. A rejected boot ID disables publication. The test process retains the high-water mark in RAM. A device would need its own means of preventing boot ID reuse after a power cycle.
2. Call `hz_supervisor_begin` on a scheduled release. It clears the previous publication. A nonzero return is a ticket for that specific calculation. There is no result to finish on a zero return. Dispatch may arrive late within the 4,000–6,000 µs cadence check. An early interrupt relative to the scheduled release, a skipped slot or overlapping work locks output.
3. Call `hz_supervisor_finish` exactly once with the matching ticket and local completion time. Finish strictly before the next scheduled 5 ms release. At publication, the IMU must be at most 2,000 µs old and the oldest encoder report at most 5,000 µs old. Successive capture timestamps must advance even if the sequence counter changes. A repeated, mismatched or stale completion blocks publication.
4. Inject `hz_supervisor_watchdog` from a separate simulated clock event, including when no dispatch occurs. At the next release a previously valid result becomes invalid. A pending calculation at that boundary locks output. With no pending work, an active session locks when dispatch spacing exceeds 6,000 µs or a whole slot is missed. Check `published.valid` on the current snapshot before using its values. A zeroed, invalid result carries no motion request.
5. The last accepted goal expires at exactly 100 ms. With the optional guard, the nominal release time plus the guard interval must also fall strictly before expiry for a motion result to be published. The guard uses release phase, so jitter can change the exact elapsed age at cutoff. A rejected guard locks the current session.

The core requires two fresh frames, a new higher-numbered neutral session and a subsequent hold for re-entry after a fault. Backward or ambiguous clock order, exhausted tickets or a rejected boot ID require a fresh boot. Sensor and timer counters can wrap. Consecutive events must remain less than half a 32-bit timer range apart. Boot and session IDs cannot wrap within their respective histories.

## Reproduce

Use the [host environment](../README.md) and run `python -B test_supervisor.py`. The [adapter](../supervisor.py) uses synthetic event times. For a combined replay, assign `stack.local = Supervisor()` on a new [SimulatedStack](../p0_replay.py) for each case. Omitting `finished_us` models zero computation time. Use separate `begin`, `watchdog` and `finish` calls to test abandoned work. All events use one serialized caller. No hardware timer, independent execution context or actuator is present.

| Offline check | Observed |
| --- | --- |
| [12 tests](../test_supervisor.py) | Passed, including stale feedback, old sessions, sensor age boundaries, deadlines and clock wrap |
| 400 dispatches with 0–1 ms jitter and injected 500 µs computation | 49 goals accepted, 384 active ticks. State and decisions matched F1 byte for byte |
| No renewal, phase-aligned releases | First block at 100, 95 or 90 ms for guard settings 0, 1 or 2 respectively |
| 15 P0 simulations, default zero-slot guard | All summaries identical to F1, including contact interruptions and six loss or stop cases |

Using the [F1 compile options](firmware.md), compile `supervisor.c` alongside `base.c` and `shadow_scheduler.c`. GNU Arm 13.2.1 produced 676 bytes of text for the supervisor and 2,432 bytes total after relocatable linking with `-nostdlib -r`. The supervisor state occupied 260 bytes. The maximum static stack reported for a single supervisor function was 32 bytes, excluding callees and interrupts. Math and memory routines remain unresolved until final link.

## Needed from Andy

Confirm which clock and execution context can monitor a stalled controller independently, what guarantees a fresh boot ID, the permitted age of the last command and the actual drive response to lost traffic. Measure acquisition age, dispatch jitter, worst-case computation and output latency under bus load with motors disconnected. The 0–2 slot sweep is a comparison only. A serialized simulation cannot establish a physical stop or bound target execution time.
