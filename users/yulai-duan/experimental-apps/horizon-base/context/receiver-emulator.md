# Can application feedback prevent a partial command?

December 28, 2026 · HORIZON · Offline receiver emulation

**Checking all eight command echoes blocks the next batch. Seven drives can already be acting on the current one.** With feedback polling at +2.25 ms, the earliest reply arrives at +2.5916 ms and the final reply at +3.6164 ms. Both are later than the sender's 2 ms IMU age limit. Waiting for these replies to authorize the same command cannot meet that limit under this schedule.

## Three releases on two virtual buses

The [emulator](../receiver_emulator.py) uses the [existing sender](../command_delivery.py) and [poll schedule](../bus_timing.py). A is healthy, B carries a fault, C attempts to continue. Each trial starts in a fresh neutral session. Each bus carries four 128.8 µs commands in parallel with the other bus. Command computation takes 800 µs. B alone incurs extra wait. One application silently rejects B while its frame still arrives. The other fault cases alter only the feedback delivered to the sender.

The `stale` case returns an old feedback sequence. The separate payload test below delays a correctly sequenced command after the frame arrives.

The synthetic reads are 5.2 ms and then 5 ms apart. With a 683 µs wait and a rejection in the first slot, the following counts refer to B and C. The final column measures the interval between first and last receiver expiry after sending stops.

| Assumption | B received | B accepted | B activated | C activated | Expiry spread |
|---|---:|---:|---:|---:|---:|
| Independent activation, sender trusts wire completion | 8 | 7 | 7 | 7 | 10.5864 ms |
| Independent activation, next batch needs eight matching echoes | 8 | 7 | 7 | 0 | 6.2694 ms |
| Ideal simultaneous activation with the same echo rule | 8 | 7 | 0 | 0 | 0 ms |

The first case ends after C. More grants could keep seven receivers active longer. The third assumes perfect shared knowledge at the last frame, including whether each application accepted its command. It is a reference calculation. The sender cannot implement it using the scheduled replies. All three assume a 6 ms local timer that expires even if telemetry continues. An expired receiver rejects further holds until a new neutral session followed by a fresh command. The tests check that delayed commands cannot rearm it. No installed drive behavior has been measured.

## Does B finish before the missed drive expires?

The [recorded windows](endpoint-timing.md) supply IMU timing only. From the read-triggered C replay, select the first largest A-to-B gap with a subsequent C. Replay the three actual publication times, including the sender's age and lease checks. Signed times below compare the last B activation to the first-slot missed drive's expiry. Positive means the last survivor activates after that expiry.

| Extra grant wait on B | Synthetic and stationary, 5,200 µs A–B | Tilt fixture, 5,173 µs A–B |
|---:|---:|---:|
| 400 µs | −13.6 µs | −40.6 µs |
| 413 µs | −0.6 µs | −27.6 µs |
| 414 µs | +0.4 µs | −26.6 µs |
| 683 µs | +269.4 µs | +242.4 µs |

The event sequence reproduces the [413.6 µs crossover](delivery-faults.md) on the stationary trace. At 683 µs, rejecting the **last** slot instead gives −117 µs for the stationary case. Test both slot positions. The actual following B-to-C gaps were 4,853 µs stationary and 4,936 µs on the tilt fixture. Allowing C in the wire-only case gave expiry spreads of 10.4394 and 10.4954 ms, respectively. Blocking C reduced those spreads to 6.2694 and 6.2424 ms.

## Can a valid sequence arrive too late to apply?

Yes. In a separate synthetic case, B is read 5.2 ms after A. The last frame finishes **1,998.2 µs** after B's read with an 800 µs computation, 683 µs grant wait and four 128.8 µs frame slots. Only **1.8 µs** remain before the 2 ms IMU age limit. The receiver's independent 6 ms watchdog expires 2,115.2 µs after B's read, leaving 117 µs after frame completion. Both limits precede polling at +2.25 ms.

| Application delay after wire completion | Age at application attempt | Sequence and watchdog only | Also recheck sender age limits |
|---:|---:|---|---|
| 1.8 µs | 2,000.0 µs | Accept | Accept |
| 1.9 µs | 2,000.1 µs | Accept | Reject stale IMU |
| 116.9 µs | 2,115.1 µs | Accept | Reject stale IMU |
| 117.0 µs | 2,115.2 µs | Expired | Expired |

The age check allows equality. Watchdog expiry wins a tie. With sequence checks alone, even a command applied at 2,115.1 µs returns a matching echo. Rechecking the [sender gate](../send_timing.py) at application requires the original timestamps and a common clock. Both are hypothetical. Rejection still leaves seven B activations and blocks C. The calculation assumes an exact timestamp at B's read. Rounding or real transport and processing delays can further reduce the margin. Measure frame completion and application separately.

## Feedback and next bench check

With +2.25 ms polling, a rejection, stale sequence or prior-session echo inhibits further grants 2.5916 to 3.6164 ms after B's read, depending on slot. A missing echo or one presented 0.1 µs beyond the feedback deadline inhibits at +4.25 ms. Late feedback cannot clear the latch. Polling at +2 ms with a 400 µs wait moved each detection 250 µs earlier. Corrupting feedback alone left all eight B commands active even when the sender blocked C.

Keep physical outputs isolated. Capture the frame end, accepted session and command number, activation, expiry and next grant on one clock. Independently suppress application acceptance and delay a valid reply. Determine whether the drive can stage a command without activating it, how a partial set is cancelled, and whether expiry can clear without a new neutral session. The model assumes a session and accepted sequence echo in the existing reply time. Verify those fields and timings before relying on them. No physical stop or power response follows from these results.

## Reproduce

Run from the [app directory](../README.md). No device is opened. Each run exercises 576 combinations of four waits, three policies, eight target channels and six conditions, including healthy controls. The JSON shows selected examples. It counts scenarios and does not estimate failure probability.

```sh
python -B receiver_emulator.py
python -B -m unittest test_receiver_emulator test_delivery_faults
python -B receiver_emulator.py reports.npz
```

All 15 checks passed, including [nine emulator tests](../test_receiver_emulator.py). The two private recordings each supplied one stress window. The public fixture reproduces the 5.2 ms boundary without any recording. The eight additional comparisons in `synthetic_payload` always use the synthetic clock, separate from the 576 scenarios.
