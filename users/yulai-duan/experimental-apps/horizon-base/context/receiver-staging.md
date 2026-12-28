# Can eight drives switch closer together?

December 28, 2026 · Offline receiver study

**A shared activation timestamp reduced the modeled maximum spread from 486.4 to 100 µs. It still allowed seven drives to update when one failed.** A receiver that accepted a command and then stalled returned the expected acceptance number. Checking the active command number caught that failure before the next grant in all eight positions.

## Time available

The [study](../receiver_staging.py) replays the two [IMU clocks](endpoint-timing.md) with 750 and 850 µs publication delays. Both endpoints gave the same eligible batches, 120,783 tilt and 120,756 stationary. The calculations assume this eligibility throughout that range. Keep the [earlier assumptions](receiver-budget.md) of two parallel buses, 0–100 µs application processing, clock mapping within ±25 µs, polling at +2.25 ms and a 6 ms watchdog. Only the IMU observations and read times were recorded on hardware.

For this comparison, allow 150 µs of grant wait. Stage the frame strictly before local time reaches the read timestamp plus 1,750 µs. Allow 0–50 µs of extra wake delay. These are test inputs. Each receiver checks freshness again at activation, with 25 µs added to its local time. The watchdog counts from activation on that same monotonic timebase.

| Quantity after the IMU read | Immediate application | Timed application |
|---|---:|---:|
| Latest activation | 1,615.2 µs | 1,825 µs |
| Maximum spread within one healthy batch | 486.4 µs | 100 µs |
| Margin to earliest missed-drive expiry, stationary | 13.6 µs | 700 µs |
| Margin to earliest missed-drive expiry, tilt | 40.6 µs | 727 µs |

The latest staged frame is ready at 850 + 150 + 515.2 + 100 = 1,615.2 µs. The fastest clock reaches the target at 1,725 µs, leaving 109.8 µs. The latest guarded application time is 1,750 + 50 + 25 = 1,825 µs. Both recordings allow whole-µs targets from 1,641 through 1,924 µs, including the 1 µs lost to timestamp rounding. The candidate adds 209.8 µs to the latest activation. Its impact on control response remains untested.

Opposite clock errors and the wake delay give 2 × 25 + 50 = 100 µs of skew. The earliest old expiry precedes its nominal time by 25 µs. The latest new activation follows its nominal time by 75 µs. At a 5,200 µs read interval the remaining time is 6,000 − 5,200 − 100 = 700 µs. The estimate requires a bounded mapping throughout each hold and an independent timer that keeps running during a stall.

## Faults on synthetic clocks

Three releases A, B and C are 5,200 µs and then 5,000 µs apart. A is healthy. B has the 150 µs grant wait. A wheel-bus interruption after frame two leaves the hip bus running. The last wheel uses a fast clock. There is no assumed cancellation of frames already staged.

| B fault | Received | Accepted | Activated | C activated |
|---|---:|---:|---:|---:|
| 109 µs interruption | 8 | 8 | 8 | 8 |
| 110 µs interruption | 8 | 7 | 7 | 0 |
| 800 µs interruption | 6 | 6 | 6 | 0 |
| Stall after acceptance, echo accepted number only | 8 | 8 | 7 | 7 |
| Same stall, echo active number | 8 | 8 | 7 | 0 |

A 259 µs grant wait alone fit the target. At 260 µs one receiver missed it in this example. Even with the active echo, feedback starts after B activates. The example assumes a stalled application can still return telemetry. A latched acceptance number survives watchdog expiry in the [emulator](../receiver_emulator.py). Neither simultaneous application nor stopping behavior is established.

## Reproduce and measure

Run from the [app folder](../README.md). Without recordings the public synthetic clock supplies 3,983 eligible batches and a 1,641–1,925 µs interval. The fault study always uses synthetic time. All 29 checks passed, including [seven new tests](../test_receiver_staging.py).

```sh
python -B receiver_staging.py
python -B receiver_staging.py "$TILT" "$STATIONARY"
python -B -m unittest test_receiver_staging test_receiver_budget test_receiver_emulator test_delivery_faults
```

On isolated receivers, first establish whether they can stage a timestamped command and expose both accepted and active sequence numbers. Capture wire completion, processing, actual activation and expiry on one clock. Repeat the 109 and 110 µs interruptions and suppress one activation after acceptance. Verify that an active-sequence mismatch inhibits the next grant. The modeled delays, message fields and timer behavior need independent measurements.
