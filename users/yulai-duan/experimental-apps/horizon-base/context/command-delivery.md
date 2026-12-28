# F5 · Command arrival during standing and feedback loss

Yulai Duan with Codex · 2026-12-27 · Offline V4 experiment based on `65873b4`

**All 552 batches arrived in each timed standing trial, but the chassis rose less and tilted more under load.** The model uses its neutral fallback while each new batch is in transit. Measure drive behavior during that interval before selecting a scheduler or retuning the controller.

## What the replay changes

The optional [delivery path](../command_delivery.py) in [system replay](../system_replay.py) keeps the C controller, publication checks, and request limits intact. It uses synchronous simulated 5 ms reads and the [two-bus timing assumptions](send-timing.md). The earlier recording-based screen used the next read time to check each publication. This experiment needs only the current read, the last accepted goal, and the reserved poll window.

1. After each read, allow 800 µs for computation. At grant, reserve four 128.8 µs command frames on each parallel bus. Screen both start and last completion against the 2 ms IMU and 5 ms encoder ages, the exclusive goal lease and the 5 ms publication slot. If one bus loses arbitration mid-batch, recheck its remaining frames at the new grant. No retries.
2. The simulator accepts a request only after all eight frames complete. The [plant](../sim/plant.py) applies it at the next available physics substep. At each new control slot and on a veto the target returns to the simulation's neutral reference, subject to the existing slew limits. No command is reissued. A partial batch blocks further delivery for the run. This assumes a group commit in simulation. Independently acting drives might already have moved on the first frames.
3. At +2 ms, capture all eight virtual encoder values from the actual substep state, before updating the target. Both feedback sweeps use the same capture time. The poll takes 1,366.4 µs within a reserved 2 ms window. The next read consumes that completed poll once. There is no initial history or feedback from future states. The model excludes skew between encoder captures.
4. The C watchdog keeps running during silence or stalled computation. A separate hypothetical 6 ms endpoint timeout starts at the last complete batch and cannot be refreshed by partial traffic. It can expire even without another controller call. This timing assumption uses the upper control interval for comparison. It is not a verified drive setting.

## Standing and height results

The pulse and +4 mm step are **separate** [scripted cases](../exercise.py). Each ran for 3 s with seed 7. Height is the median change from the initial pose over ticks 350–419. The original path applies requests immediately and uses same-tick joint values. The timed path changes both feedback capture and command application.

| Physics step | Original | Timed | Timed + 400 µs wait |
|---|---:|---:|---:|
| 0.5 ms, peak tilt | 3.232° | 3.618° | 4.158° |
| 0.5 ms, height change | 3.902 mm | 3.384 mm | 2.974 mm |
| 1 ms, peak tilt | 3.227° | 4.153° | 4.153° |
| 1 ms, height change | 3.902 mm | 2.977 mm | 2.977 mm |

With a 0.5 ms step, final arrivals at +1,315.2 and +1,715.2 µs first affect the plant at +1.5 and +2 ms respectively. A 1 ms step rounds both to +2 ms. The neutral interval shortens the time available to correct tilt and height. The numbers depend on that fallback and the integration grid. They cannot establish how a drive holds torque between updates.

## Faults on a 5 s straight run

At both step sizes, the nominal and constant 400 µs wait cases completed 952 of 952 requested batches. The maximum IMU and encoder ages at the last endpoint were 1,315.2 and 4,315.2 µs, increasing to 1,715.2 and 4,715.2 µs with the extra wait. In each fault trial 172 complete batches preceded tick 220 at 1.100 s. No later request reached the virtual plant.

| Injection at tick 220 | Completed frames that tick | First consequence |
|---|---:|---|
| Wait 685 µs for grant | 0 | Predicted last age of 2,000.2 µs fails the IMU check. |
| Wheel bus loses 800 µs after frame two | 6 | Four hip and two wheel frames finish. The remaining pair cannot finish in time. |
| Last wheel frame missing | 7 | An incomplete set cannot commit or renew the endpoint timer. |
| IMU reports cease | 0 | The old publication expires at 1.100 s. The C watchdog locks at 1.101001 s. |
| Calculation never finishes | 0 | The pending C operation locks at the next release at 1.105 s. |
| Controller reboot after publication | 0 | A new boot ID clears the pending publication before bus grant. No restart is requested. |

Each last complete batch arrived at 1.0963152 s, so the separate endpoint timer expired at 1.1023152 s. Delivery failures use an additional offline inhibit. The top-level fault records the first unavailable slot. The delivery summary distinguishes the affected frames, C timer lock during silence or stall, and independent expiration. This does not prove hardware can detect a missing frame or enforce a simultaneous stop. Verify those behaviors and the inter-update target on an output-inhibited bench.

## Reproduce

From the [app folder](../README.md) run the following commands. The first writes 16 summaries to `results/system/delivery.json`. All 34 tests in the second command passed, including end-to-end faults, standing at 0.5 ms, timing boundaries, and the original guards. The nine simulator checks also passed.

```sh
python -B system_replay.py --delivery
python -B -m unittest test_command_delivery test_system_replay test_send_timing test_supervisor
```

To repeat the standing comparison at both integration steps, use this code in Python from the same folder.

```python
from system_replay import run
for dt in (.001, .0005):
    for case in ('height', 'pulse'):
        for mode in (None, 'nominal', 'wait_400'):
            row = run(case, dt, delivery=mode)
            print(dt, case, mode, row['peak_tilt_deg'], row['height_change_mm'], row['fault'])
```

## Recorded IMU clock and a latched transmission failure

Run `python -B delivery_clock.py` for the public fixture, or supply a local [decoded recording](release-control.md) as a positional argument. The [clock replay](../delivery_clock.py) runs each fixed wait as a separate session. A failed batch or a gap of at least 6 ms between completions ends delivery for that session. C publications continue to be counted. Unlike the earlier [independent batch screen](send-timing.md), admission never consults the next read. This timing-only calculation assumes support, constant joint states, a +2 ms feedback poll and an 800 µs calculation. Only the IMU reports and clock came from the bench.

| Extra grant wait | Completed batches on 4,000 synthetic reads | Completed batches on 120,800 recorded reads |
|---|---:|---:|
| 0, 400 or 511 µs | 3,983 each | 120,783 each |
| 512 µs | 3,983 | 24,183 before an encoder age failure |
| 684 µs | 3,983 | 0 |
| 685 µs | 0 | 0 |

At 120.824809 s in the recorded trace, the oldest encoder sample was 3,973 µs old at publication. A 512 µs wait plus 515.2 µs on the wire brought the last age to 5,000.2 µs. The sender therefore rejected the whole batch and latched. At 511 µs the largest interval between completions was 5,173 µs. Rounding the IMU capture down and the release up can consume another microsecond of IMU age, explaining the difference at 684 µs. Treat these as trace-specific timing margins. No drive or arbitration time was measured. The [clock tests](../test_delivery_clock.py) cover the boundary, timeout ties, missing support and controller locks.
