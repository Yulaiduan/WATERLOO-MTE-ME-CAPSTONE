# How late can an eight-drive command arrive?

December 28, 2026 · HORIZON · Offline replay on two motor-off recordings

**Test polling 2.25 ms after each IMU read on the isolated bench.** In both replays this gave the same 683 µs command wait allowance as 2.50 ms, and finished the feedback poll 250 µs earlier. The existing 2.00 ms schedule remains unchanged. The candidate would miss feedback if the next read arrived less than 4.25 ms later.

## Recorded clock, simulated commands

The [replay](../endpoint_timing.py) uses the existing read-triggered C supervisor, 800 µs modeled computation, 25 Hz scripted host, known support and stationary synthetic encoder values. The two buses each carry four 128.8 µs command frames in the same 2 ms reservation. A 2 ms feedback window opens at the chosen offset after each read. Its feedback is used at the following read. The end of the last frame must satisfy the existing IMU, encoder and lease checks. The controller and drive timers are separate.

| Dec 26 recording | Poll starts after read | Least time from poll close to next read | Oldest encoder at final frame with no wait | Largest extra wait |
|---|---:|---:|---:|---:|
| Tilt fixture | 2.00 ms | 817 µs | 4,488.2 µs | 511 µs |
| Tilt fixture | 2.25 ms | 567 µs | 4,238.2 µs | 683 µs |
| Tilt fixture | 2.50 ms | 317 µs | 3,988.2 µs | 683 µs |
| Stationary | 2.00 ms | 779 µs | 4,515.2 µs | 484 µs |
| Stationary | 2.25 ms | 529 µs | 4,265.2 µs | 683 µs |
| Stationary | 2.50 ms | 279 µs | 4,015.2 µs | 683 µs |

The tilt recording reproduced the [earlier 511 versus 512 µs result](command-delivery.md) exactly. The same 511 µs setting failed on the stationary recording after 18,960 batches. Moving the poll 250 µs later made the oldest encoder value 250 µs younger. Both recordings then accepted all 120,783 and 120,756 eligible batches, respectively, with a 683 µs wait. At 684 µs the first publication failed the IMU check on both traces. Rounding the read time down and dispatch up can consume 1 µs. These limits have no allowance for unmodeled overhead.

For each publication the calculation subtracts the compute and frame times from the earliest deadline, preserving exclusive expiry and the 0.1 µs frame resolution. A fixed wait cancels out of successive completion gaps. For variable waits between zero and the bound, a zero wait followed by the maximum creates the longest gap. Require that gap to stay strictly below the assumed 6 ms endpoint timeout. Both bounds happened to match on these recordings. A missing feedback sweep, controller lock or failed zero-wait session gives no whole-session allowance.

## Where the age clock starts

The existing 2 ms limit starts at **read completion**. Without extra wait, the oldest read at the last frame was 1.3162 ms. Measuring instead from the recorded **data-ready edge** includes about 1.58 ms of acquisition before the read completes.

| Edge to modeled final frame | Minimum | Median | Maximum |
|---|---:|---:|---:|
| Tilt fixture | 2.861 ms | 2.895 ms | 2.976 ms |
| Stationary | 2.867 ms | 2.892 ms | 2.982 ms |

Even at zero computation cost, the recorded edge-to-read time plus 515.2 µs of modeled transmission exceeded 2 ms on every eligible batch. A hypothetical 2 ms edge-to-drive requirement would therefore require a different acquisition or transport path. It is a separate design question. The sensor's internal latency and the physical actuator response are unknown.

## A partial update can outlive a veto

In the [synthetic interruption test](../test_endpoint_timing.py), the last read arrived at 145 ms. With either one missing report or 459 missing reports (a 2.30 s interval), the independent controller timer locked at 151.001 ms. None of the next 31 fresh reports restarted the command stream. This checks the offline controller under silence. The [recorded outage](restart-audit.md) was a different firmware build.

The [prior experiment](command-delivery.md) assumes all eight drives commit together. Compare that with receivers acting on individual frames and holding each until their own assumed 6 ms timeout. Use two releases 5 ms apart, then silence. Times below start at the second read.

| Second batch | Drives receiving a fresh command | Group expiry | Latest individual expiry |
|---|---:|---:|---:|
| All frames | 8 | 7.3152 ms | 7.3152 ms |
| Missing last wheel frame | 7 | 2.3152 ms | 7.3152 ms |
| Wheel bus paused for 800 µs after frame two | 6 | 2.3152 ms | 7.3152 ms |

Individual receivers could update 386.4 µs apart even in the healthy case. In either partial case, the last refreshed drive could hold its command **5 ms longer** than the all-or-none model predicts. A sender cannot undo a frame that has already arrived. Capture the first and last receipts, actual activation times, partial-frame response and timeout on each installed drive with outputs isolated. No stop response or safe timeout is inferred here.

## Reproduce

Run `python -B endpoint_timing.py` for the public 4,000-read fixture and the three receiver examples. Run `python -B -m unittest test_endpoint_timing` for the clock, lockout, timeout and boundary checks. Use `python -B endpoint_timing.py reports.npz` for private data. The [report format](imu-timing.md) accepts an optional signed integer `edge` per report in the same unwrapped timer counts as `end`. Without it the edge timing stays unavailable. Keep the complete acquisition interval and never substitute USB receipt time.

The private runs use the first through last report referenced by control indices 1,600 through 122,199 inclusive, before deliberate interruptions. Use each capture's measured pin clock scale. The tilt fixture supplied 120,800 reports at 0.9971937671 µs/count and the stationary run 120,773 at 0.9969965925 µs/count. Only sensing and the read timeline came from the board. Polling, queue delay, frame lengths, parallel bus starts and receiver expiry are modeling assumptions. No hardware settings changed.
