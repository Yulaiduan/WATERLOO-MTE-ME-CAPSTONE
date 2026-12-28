# How long can a command wait before all eight receivers apply it?

December 28, 2026 · HORIZON · Offline timing study

**Start the isolated emulator at a 150 µs grant wait.** Under the example bounds below, 150 µs leaves only 13.6 µs between the last possible refresh and the earliest expiry if another drive misses its command. This is a diagnostic test point. The clocks, processing time and watchdog assumptions still need measurements.

## What changed

The [previous sender calculation](endpoint-timing.md) ends at the last frame. The [receiver emulator](receiver-emulator.md) showed a correctly sequenced frame can still be stale by activation. This [budget](../receiver_budget.py) includes the delay between frame completion and application, possible publication jitter, and a conservative receiver time check.

Both recorded IMU timelines were replayed through the existing C supervisor. The same publications, sensor timestamps and lease deadlines were obtained with computation fixed at 750, 800 and 850 µs in separate runs. The study allows publication anywhere from 750 to 850 µs after read completion, **conditional on that eligibility remaining unchanged**. It assumes 0–100 µs of processing per receiver, mapped receiver time within ±25 µs of sender time, a common variable grant delay between zero and the reported ceiling, and a 6 ms independent timeout. These are sensitivity inputs. Only the IMU observations and read clocks were recorded on hardware.

| IMU clock | Poll offset | Earlier sender baseline | All eight healthy | Also finish before a missed drive expires | Poll close to next read, minimum |
|---|---:|---:|---:|---:|---:|
| Tilt fixture | 2.00 ms | 511 µs | 311 µs | 190 µs | 817 µs |
| Stationary | 2.00 ms | 484 µs | 284 µs | 163 µs | 779 µs |
| Tilt fixture | 2.25 ms | 683 µs | 483 µs | 190 µs | 567 µs |
| Stationary | 2.25 ms | 683 µs | 483 µs | 163 µs | 529 µs |

The baseline uses fixed 800 µs computation with no receiver delay or clock error. At +2.00 ms the oldest encoder sample limits application. At +2.25 ms the IMU age limits application. Moving the poll later helps the healthy case but costs 250 µs of feedback time and does not change the missed-drive ordering limit. No timing settings were changed.

## Derivation

The two buses transmit four 128.8 µs frames each in parallel. The local time estimate may be 25 µs slow. A receiver that adds 25 µs before testing the [original freshness and lease conditions](../send_timing.py) guards against that error. A fast estimate plus that guard can consume 50 µs. This requires trusted original timestamps and bounded synchronization. A sequence echo alone cannot provide either.

- **Age.** On the recorded clocks the most restrictive read rounds the IMU timestamp down relative to the release by 1 µs. At +2.25 ms the grant allowance is 2,000 − 1 − 850 − 515.2 − 100 − 50 = 483.8 µs. Use integer waits up to 483 µs. Encoder age, exclusive withdrawal time and the original 2 ms wire reservation are checked separately.
- **One receiver's timer.** The longest stationary read gap is 5,200 µs. An early previous publication and late current publication add 100 µs. Processing variation adds 100 µs. Mapping errors at opposite limits can increase the local elapsed time by 50 µs. The wait must be strictly below 6,000 − 5,200 − 100 − 100 − 50 = 550 µs. A watchdog tie expires the old command.
- **Different receivers.** A missed first-slot drive can expire another 386.4 µs before a last-slot survivor, so the wait must be below 163.6 µs to enforce that ordering on this trace. At 163 µs the gap is +0.6 µs. At 164 µs it is −0.4 µs. Even positive margin permits seven drives to update while the eighth misses. It cannot guarantee simultaneous activation or a stopping time.

## Stress results

At +2.25 ms all 241,539 eligible batches met the guarded application test at 483 µs. At 484 µs every individually stressed batch passed wire admission but the final slot on each bus exceeded the guarded IMU limit. Six receivers could activate and two reject. At +2.00 ms and 400 µs, 6,762 tilt and 6,775 stationary batches had partial age rejection. At +2.25 ms and 400 µs, all eight passed the healthy checks, yet a last survivor could refresh 236.4 µs after a missed first-slot receiver expired. At 683 µs with 850 µs computation the sender rejected every batch.

Each row of the stress test assumes a fresh healthy predecessor at the earliest extreme and a current batch at the latest extreme. Numbers count independent hypothetical cases. No fault rate or continued operation through a latch is inferred. The timing model assumes symmetric bus order and no mid-batch interruptions. Test those failures separately.

## Reproduction and next evidence

From the [app folder](../README.md), the public fixture supplies 4,000 reports and 3,983 publications. It has different timestamps and yields 484 µs healthy and 368 µs for the missed-drive ordering at either offset. Use the same [private recording windows](endpoint-timing.md) as the earlier study to reproduce the table.

```sh
python -B receiver_budget.py
python -B receiver_budget.py --early-us 750 --late-us 850 --processing-us 100 --error-us 25 "$TILT" "$STATIONARY"
python -B -m unittest test_receiver_budget test_receiver_emulator test_delivery_faults
```

All 22 tests passed. The [seven new tests](../test_receiver_budget.py) include direct frame and age comparisons at timing extremes, watchdog ties, partial activation, lease expiry and a missing IMU report. An initial synthetic check for the early poll expected 334 µs. Including the full publication and receiver delay corrects that expectation to 284 µs.

With outputs isolated, measure earliest and latest publication, every frame end and application timestamp, worst clock mapping error and actual watchdog expiry on a common reference. Compare 150, 163 and 164 µs waits under the 5.2 ms read gap with deliberate first-slot rejection. Repeat after substituting measured timing bounds. Confirm the receivers reject stale commands and that partial acceptance inhibits subsequent grants.
