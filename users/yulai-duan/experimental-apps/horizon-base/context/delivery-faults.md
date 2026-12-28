# What if one drive silently skips an update?

December 28, 2026 · Offline replay · Motor outputs isolated during IMU recording

**Check what the drives actually accept before changing the polling offset.** In the model, seven receivers can refresh even when one ignores its command. A sequence echo could block the next batch. By then, the seven updates have already arrived.

## Single-drive fault sweep

The [replay](../delivery_faults.py) uses the two Dec 26 read clocks and the [existing sender](endpoint-timing.md). For every three successive eligible publications A, B and C, all drives accept A. Each of the eight drives in turn silently discards B while the sender sees a complete transmission. C is the next possible receipt if no interlock acts. Each scenario starts fresh. Counts below describe counterfactual cases, not observed failures.

Both buses start together, each with four 128.8 µs frames. Assume individual receivers act on receipt and expire 6 ms after their last accepted command. Expiry wins a tie. The comparison group updates together only on complete acceptance and expires 6 ms after A's last frame. For the hold calculation, assume subsequent commands are inhibited after B. Without inhibition the other seven receivers may keep refreshing. No finite bound on that continued operation follows from this experiment.

| At +2.25 ms polling with 0–683 µs extra grant wait per batch | Tilt fixture | Stationary |
|---|---:|---:|
| Eligible publications | 120,783 | 120,756 |
| Single-drive losses examined | 966,248 | 966,032 |
| Longest healthy interval at any drive | 5,856 µs | 5,883 µs |
| Latest survivor expiry after group expiry | 5,856 µs | 5,883 µs |
| Latest survivor expiry after missed receiver expiry | 6,242.4 µs | 6,269.4 µs |
| Latest survivor receipt after missed receiver expiry | 242.4 µs | 269.4 µs |
| Shortest time from missed receiver expiry to possible C receipt | 3,073 µs | 3,045 µs |
| Least time from feedback window close to next read | 567 µs | 529 µs |

The longest healthy gap uses an immediate grant on A and the latest admitted grant on B. The largest separation between receiver expiries also includes three frame intervals (386.4 µs) when the missed drive occupies the first slot and a survivor occupies the last. Across all 1,932,280 cases, the missing drive expires before C could arrive. Whether a new command can restart it remains unknown.

## Feedback tradeoff

Assume, for diagnosis, each reply carries the last accepted command sequence with no increase in frame length. The existing [poll model](../bus_timing.py) uses 100 µs turnaround, so the first reply finishes 341.6 µs into the sweep and the fourth finishes 1,366.4 µs in. A delayed reply, absent sequence echo or different drive behavior invalidates those detection times. The existing encoder sample sequence alone does not establish command acceptance.

| Worst across both recordings | Poll +2.00 ms | Poll +2.25 ms | Poll +2.25 ms |
|---|---:|---:|---:|
| Modeled wait range | 0–400 µs | 0–400 µs | 0–683 µs |
| Margin before healthy receiver timeout | 400 µs | 400 µs | 117 µs |
| Last receipt relative to first missed expiry, worst case | −13.6 µs | −13.6 µs | +269.4 µs |
| First survivor refresh to last possible echo | 2,437.6 µs | 2,687.6 µs | 2,687.6 µs |
| Feedback close to next read, minimum | 779 µs | 529 µs | 529 µs |

At the same 400 µs limit, moving the poll later costs 250 µs of feedback time. At +2.25 ms with this limit, even the earliest modeled echo for each loss comes after the missed drive expires. Increasing the wait limit to 683 µs permits later grants on the preceding batch and can push that expiry past the echo. The 117 µs minimum healthy margin excludes extra delays within a batch, clock drift and actual drive processing. Treat 683 µs as a stress case.

The worst observed interval between reads was 5,200 µs on the stationary trace. Add 386.4 µs for the difference between first and last frame and subtract the assumed 6,000 µs timeout. A grant delay increase of **413.6 µs** between batches consumes all remaining time. With an integer delay increase of 413 µs, the last surviving drive receives its command 0.6 µs before the missed one expires. At 414 µs that receipt comes 0.4 µs after expiry. This is a test boundary for the emulator. A 400 µs delay already leaves just 13.6 µs for this ordering, even though individual healthy receivers have 400 µs to spare. None of these timings establishes a safe setting.

## Next isolated measurement

1. Keep physical outputs disconnected. Establish which drive signals distinguish frame arrival, application acceptance and target activation. Log boot ID, command sequence and acceptance times alongside the two bus traces on one clock.
2. With a receiver emulator, suppress acceptance of one early and one late command separately while preserving the wire transaction. Check whether the feedback reports the previous command sequence, how the other receivers react, when the missed drive expires and whether the next grant is withheld.
3. Compare both offsets at equal measured load. Measure actual watchdog duration, response after expiry and time from confirmed mismatch to inhibition. A sender-side echo alone cannot guarantee simultaneous activation. No firmware setting or physical stop response was tested.

## Reproduce

Run from the [app folder](../README.md). The public fixture produced 3,983 publications and 31,848 single-loss scenarios. All 29 tests in the command below passed, including direct enumeration of individual receipt events on a short irregular clock and checks on each side of the 413.6 µs boundary.

```sh
python -B delivery_faults.py
python -B -m unittest test_delivery_faults test_endpoint_timing test_command_delivery test_delivery_clock
```

For each private [recording window](endpoint-timing.md), run `python -B delivery_faults.py reports.npz`, then repeat with `--poll-us 2000 --wait-us 400` and `--poll-us 2250 --wait-us 400`. The program refuses an invalid sender baseline, controller lock, overlapping feedback or a healthy interval reaching the modeled timeout. Only IMU data and timing came from the bench.
