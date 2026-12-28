# HORIZON base operation · parallel tasks

**First milestone** — replay an operator driving straight, turning both ways and stopping in MuJoCo. Compare requested and measured speeds, yaw and tilt on one timeline. Interrupt each input separately and verify that no valid request survives the veto. Keep physical output disconnected.

## Second P0 results · 2026-12-27

Yulai Duan · Based on `f1760fb` · [Questions for Andy](context/hardware-inputs.md)

| Track | What the software now does | Open decision |
| --- | --- | --- |
| [D2 · Wheel speed](context/wheel-control.md) | Compared the baseline, a ramp and two integral control variants. All 24 straight tests passed. None of 52 turns met all the provisional criteria. | Keep the original law while confirming actual wheel geometry and drive modes. |
| [F2 · Firmware](context/supervisor.md) | Vetoes late results, missed releases and stale command sessions. Checks freshness again at publication. | Agree on clock source, loss-of-link behaviour and independent monitoring. |
| [B2 · Messages](context/mock-link.md) and [bus timing](context/bus-timing.md) | Tested split/corrupt messages, [delayed commands](context/guarded-link.md), eight drives, two simultaneous sweeps, incomplete replies and retry timing. | Verify real payloads, rates and maximum response delay. |
| [E2 · IMU timing](context/imu-timing.md) and [contact](context/load-probe.md) | Distinguished extra IMU reports from packet loss. The static load estimate missed three transient unloads. | Compare scheduling at IMU read completion with periodic operation. Obtain independent load evidence. |

Run `python -B system_replay.py` for 19 offline scenarios or `python -B test_system_replay.py` for the combined checks. See the [run instructions](README.md) and [limitations](context/README.md). No physical output is connected.

## First P0 results · 2026-12-27

Yulai Duan · Offline experiments based on `494d812`. All four workstreams have runnable tests. Hardware verification is open for all four.

| ID and report | What ran | Next work |
| --- | --- | --- |
| [D1 · Drivetrain](context/drivetrain.md) | The loaded wheels reached 6.7% of the commanded speed difference. Lateral tire forces opposed almost all the turning moment. Doubling the torque ceiling had no effect. | Keep the mirrored turns as regressions. Measure loaded wheel response and lateral slip before selecting a tire model or adjusting the yaw controller. |
| [F1 · Firmware](context/firmware.md) | The log-only 5 ms scheduler matched the direct C loop. A 15.75 ms gap skipped two releases and locked output. Cortex-M33 objects compiled. | Measure worst execution time and jitter on the STM32 with real bus load and motor output disconnected. Verify the independent watchdog separately. |
| [B1 · Motor communications](context/motor-comms.md) | Eight simulated feedback channels reproduced 1,000 straight-drive samples exactly. Stale and duplicate data inhibited requests. Drive faults and boot changes latched. | Confirm bus, drive modes, feedback rate, channel map, ratios, encoder signs and the drive response to a lost link. |
| [E1 · State estimation](context/state-estimation.md) | Simulated mounting tests covered four lift directions. Identical axle-height spread occurred in a supported pose and with all wheels off the ground. | Measure the IMU mounting transform and check a separate load-sensitive signal against wheel loads. Unknown support must continue to block requests. |

**Combined replay** — Run `python -B p0_replay.py` from the [app folder](README.md) for 15 traces. Run `python -B test_p0.py` to compare the integrated path with direct control and inject 11 faults. Steering and transient support remain unresolved.

## Other parallel work

| ID | Task | First change | Evidence to bring back |
| --- | --- | --- | --- |
| O1 | **Hand controller to Jetson** | Feed recorded axes and button events to [Stick](operator_input.py). Add a device adapter separately. Map physical neutral and dead zones before generating fresh sample IDs. | Replay neutral start, held enable, release, frozen samples, unplug and reconnect. No motion request on reconnect until a fresh neutral session and new hold. |
| C1 | **LQR and MPC** | Replay the same sensor frames through both [controllers](sim/controllers.py). Match hip limits, reference, delays, sample rates and disturbance first. Test closed loop from identical initial states. | Compare peak tilt, recovery time, saturation, computation time and solver failures. Keep bounded C LQR as the reference. Report missed deadlines independently of the recovery result. |
| G1 | **GPS and odometry** | Build an offline reader with fix time, coordinate frame, quality, uncertainty and validity. Replay a known route with simulated wheel and gyro data. | Plot position error and drift with delayed, missing and bad fixes. Mark location unavailable when stale. Manual control and leveling must work with GPS absent. |

## How the work comes together

1. **O1 + F1 + B1** — replay one trace from joystick events to controller decisions through mock transport. Check session, ordering, units and timeout behaviour. Keep the [shared contract](../../../../shared/README.md) unchanged until reviewed.
2. **D1 + E1** — add measured wheel response and support status to the same trace. Separate a shutdown caused by the contact check from an active controller that cannot achieve the requested turn. Include forward, reverse, left, right, release and all six fault cases.
3. **C1** — use identical scenarios to decide whether MPC improves on LQR enough to justify its execution cost. **G1** can use the resulting odometry logs independently.
4. **Hardware review** — confirm drive mode, bus and IDs, gearing, encoder direction and zero, wheel radius, IMU mounting, limits, watchdog and physical stop behaviour. Review the response to invalid commands with the drive owner before any powered test. A simulator fallback is insufficient evidence.

## Waiting on mechanical input

- [ ] Re-export the leg once the lower link follows the hip. Verify the coupling, wheel axis and axle travel against CAD using [cad/check_cad.py](cad/check_cad.py). Record the revision and coordinate frames.
- [ ] Check assembly mass, inertia and mount positions before replacing the fixture. Characterize friction, lag and motor response individually, then rerun the same tests.
- [ ] Keep RL outside the base-operation milestone.
