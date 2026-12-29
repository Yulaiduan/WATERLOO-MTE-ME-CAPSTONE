# Where did the final UART byte wait?

December 29, 2026 · Offline motor-off instrumentation prototype

**Save the interrupt tick with each byte in the RX queue.** Only the foreground parser knows which byte ends a goal. Retaining that byte's timestamp separates the wait before validation from validation itself. The [archived outlier](goal-timing.md) has neither an RX timestamp nor an IMU transfer header. It cannot be classified retroactively.

## What the check separates

The [host test](../test_goal_trace.py) constructs two traces. Both have the same IMU read from ticks 500 through 11,990, a foreground validation start at 12,000 and an accepted result at 12,007. All times below are synthetic MCU ticks since trace start.

| Final byte ISR | Wait until validation | Wait overlapping read | Validation |
|---:|---:|---:|---:|
| 1,000 | 11,000 | 10,990 | 7 |
| 11,998 | 2 | 0 | 7 |

In the first trace almost the entire delay occurs after the interrupt. In the second, the byte is already late when the interrupt runs. Measure the UART RX line to distinguish a delayed interrupt from late delivery. Overlap measures elapsed time inside a foreground read, including pauses to service other work. It cannot establish bus occupancy or identify a restart. Keep the raw four-byte header and actual length. A 284-byte transfer alone cannot identify a [startup packet](restart-audit.md).

## Where to instrument a future isolated diagnostic

The [C11 hooks](../goal_trace.h) have no driver dependencies. The app and deployed diagnostic do not call them. Keep physical outputs disconnected.

1. Save the first MCU reset flags before clearing them. Start a static buffer with `hz_trace_start(&trace, boot, reset_flags, tick)` using a fresh nonzero boot ID, an empty RX queue and an idle sensor bus. Use the same 32-bit free-running tick as the diagnostic. Keep the whole capture below half the timer range, including time displaced from the ring.
2. In the byte ISR, save a tick beside the received byte before publishing its queue index. Read the pair before releasing the slot. At the existing final-byte validation timestamp call `hz_trace_note(&trace, tick, HZ_PARSE, count, final_rx_tick)`. Use the upcoming 16-bit attempt count echoed in status, including rejections. On the result path record `HZ_RESULT` with that count and code 1 for accepted or 2–6 for rejected. Compare the status acceptance tick against the parse tick, not the later result.
3. Log `HZ_IMU_BEGIN` immediately before each foreground read. Use `HZ_IMU_END` with byte count and first four bytes packed little-endian, or `HZ_IMU_ERROR` with error code on failure or short header. Keep reads serialized. Log data-ready, the status TX index, requested IMU reset levels and independent pin samples using the separate kinds in the header. Set unused fields to zero. Record `HZ_LOSS` for any dropped event, byte or timestamp.
4. Serialize each clock read and ring append across writers. The hooks provide no locking. Keep validation and transfers outside that short critical section. Measure ISR overhead, queue headroom and timing perturbation before relying on the result.
5. Call `hz_trace_stop(&trace, tick)` after the event of interest. With writers stopped, export exactly one little-endian buffer privately. Preserve a previous frozen buffer before starting another. RAM survival during a reset is unverified. Pair boot, attempt count and TX index with the independent [scope capture](capture-trigger.md), including both supplies, both resets and data-ready. Preserve the supervisor's recovery time separately.

The default buffer uses 8,224 bytes for 512 events plus metadata. Budget four additional bytes per RX queue slot. At an illustrative 850 events/s, history lasts about 0.60 s. Set a power-of-two `HZ_TRACE_CAPACITY` to suit measured rates and available RAM. An immediate freeze at the 10 ms silence trigger could miss the later goal. Allow enough follow-up to cover the [139,001-tick interval](restart-audit.md) after the final read. Keep the independent 1 s pretrigger and 3 s post-trigger scope acquisition running even if the MCU stops.

## Reproduce

Run in the [app](../README.md) with Python 3 and a C11 host compiler. The second command needs a private frozen buffer from these hooks.

```sh
python3 -B -m unittest test_goal_trace
python3 -B goal_trace.py "$FROZEN_IMAGE"
```

The [reader](../goal_trace.py) prints relative ticks, the raw start tick and boot metadata. Ring overwrite sets `clipped`. Unobserved boundaries and uncertain overlap are null. A sticky loss flag suppresses derived intervals even if the loss marker was overwritten. Invalid order, inconsistent counts, missing partners away from clipped edges and malformed images fail the check. The format tag does not check data integrity.

All eight host tests passed, including clock, count and ring wrap, failed reads, loss, truncated images and separate command and pin markers. Apple Clang 21 compiled unlinked Cortex-M33 wrappers for the three hooks with C11, `-Os -ffreestanding -mcpu=cortex-m33 -mthumb`. No target link, real-time measurement, reset reproduction or hardware capture was performed. The [drive acceptance study](receiver-staging.md) remains separate.
