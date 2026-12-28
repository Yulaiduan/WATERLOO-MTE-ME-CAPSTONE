# E4 · Can a separate load channel detect wheel unloading?

Yulai Duan with Codex · December 27, 2026 · Offline V4 experiment based on `65873b4`

**Keep the original support check. Use the simulated plate as an extra veto.** The nominal channel caught all eight sustained unloads across four corners and both solver steps. It missed three short gaps. Adding 15 N of sensor bias hid all eight sustained losses. A valid timestamp cannot establish a valid tare.

## How the comparison works

The [previous test](unload-detection.md) applied a slow upward force at the axle while the tires rested on the floor. The front-left wheel lost contact even though the hip still reacted against that force. The new [replay](../force_replay.py) repeats the ramp on all four corners. Each profile sees an identical trajectory with neutral servo targets. The detector has no access to the commanded lift, contact labels or other sensor estimates.

1. The virtual plate measures vertical tire reaction. At 1 ms intervals the replay uses the wheel's external wrench and excludes the applied hub load that bypasses the plate. It evaluates a copy of the state to avoid changing the original trajectory. The scoring label is the sum of contact normal forces on each tire at each 5 ms control tick. The two values agree on the flat floor and can differ at an obstacle. Both come from one physics model. This is a separate measurement path, with no independent physical validation.
2. The [sensor model](../force_channel.py) uses a 1 ms first-order response to the previous input, Gaussian noise with 1 N standard deviation, 0.1 N resolution, seed 7 per trace and 1 ms transport. The receiver sees only the delivered force and acquisition timestamp. The nominal low threshold is 10 N. Ground truth for scoring is ≤1 N, matching the existing fixture guard.
3. A missing or stale sample, malformed or repeated timestamp, nonfinite value or an unchanged digital code over 10 ms gives unknown support. A timestamp or data error latches. The receiver allows at most 3 ms age at the poll to reserve another 2 ms for the modeled command path within an assumed 5 ms force age. The unchanged-code test can also reject quiet signals and cannot detect a stuck input with changing noise.
4. Only a reading of loaded on all four channels leaves the fixture's support decision intact. Low or unknown input can only inhibit. The existing C supervisor still checks the other inputs. A veto ends the scripted session even if the sensor recovers.

## Identical trajectories

Each case runs at 1 and 0.5 ms integration. After a one-second settle, the lift rises over 300 ms, holds 100 ms and falls over 300 ms. A 200 N lift unloaded either front tire for 51 samples (255 ms). The rear tires each retained about 13.6 N under that same lift. Those four rear trials are loaded controls. A separate 240 N lift unloaded each rear tire for 52 samples (260 ms). These are simulation inputs only.

The table covers the eight sustained-loss trials. The 6,400 individual wheel readings contain 412 unloaded and 5,988 loaded labels. False low includes warnings on the approach to loss and during recontact. Unknown vetoes are counted separately. Detection delay starts at the first unloaded control sample and ends at the first low sample inside the event. Zero means the channel was already low at the first scored sample. It does not imply instantaneous response.

| Change from nominal | False low while loaded | Unloaded called loaded | Unloaded called unknown | First detection during loss |
|---|---:|---:|---:|---|
| None | 24 | 0 | 0 | All eight at 0 ms |
| Threshold 1 N | 4 | 68 | 0 | 0–5 ms |
| Noise 5 N | 26 | 12 | 0 | All eight at 0 ms |
| Bias +15 N | 0 | 412 | 0 | None |
| Transport 3 ms | 18 | 0 | 0 | All eight at 0 ms |
| Transport 4 ms | 0 | 0 | 412 | None |
| Dropout, stuck code or repeated timestamp, tested separately | 0 | 0 | 412 each | None |

The threshold change applies to all channels. All other perturbations affect only the tested corner. Dropout, stuck code and replayed packets begin 300 ms into the scoring window and last 400 ms. The nominal channel reported no low values during the loaded rear controls. In the original stand, pulse, turn and strip windows, it had zero false low readings but called all three [one-step gaps](unload-detection.md) loaded. In an abrupt synthetic 180 N to zero step, a noise-free test at five sampling phases took 4–8 ms to report low. A single 1 ms gap escaped detection. Counts are specific to these traces and sensor assumptions.

## Timed integration

The [system replay](../system_replay.py) adds the channel to the [two-bus delivery model](command-delivery.md) during the +4 mm height command. Unlike the identical-trajectory comparison, a veto now changes the subsequent motion. No recovery score is inferred from the response after a veto.

- At both physics steps the clean run delivered 552 batches. Stale force data from startup allowed zero. With dropout or repeated timestamps at 1.300 s, the session stopped at 1.305 s. With a frozen digital value it stopped at 1.310 s.
- The eight gradual lifts produced a low indication 5–10 ms before the first sampled loss on their respective trajectories. With +15 N bias on the front-left channel the original fixture guard alone stopped the command at 1.380 s. No request followed any veto.
- Use the [removable corner](corner-validation.md) to compare simultaneous plate load, shaft motion and independent displacement. Record zero offset before and after each repeat. Measure quiet-code runs, response bandwidth and acquisition-to-use time before selecting any detector on hardware.

## Repeat

Run the commands below from the [app folder](../README.md). The first prints 20 trajectory summaries. The second writes 20 timed trials to `results/system/plates.json`. The [checks](../test_force_channel.py) exercise latency, corner mapping, unknown support, fault isolation and preservation of the original veto.

```sh
python -B force_replay.py
python -B system_replay.py --plates
python -B -m unittest test_force_channel
```
