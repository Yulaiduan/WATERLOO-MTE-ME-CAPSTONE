# HORIZON base operation · parallel tasks

**Current milestone** — demonstrate supported standing, reversible height changes, leveling and loss of feedback with scripted requests. Keep physical outputs disconnected. Use the [assembly plan](context/bring-up.md) to preserve access before covers, preload and final installation.

## Current P0 work · December 29, 2026

Yulai Duan with Codex · Based on `67eaaf8` · Offline checks only

| Priority | Evidence | Next action |
|---|---|---|
| [Suspension](context/installed-suspension.md) | The intended crank phase covers 97.54% of mean ride torque on V127. A 5 ms point sample missed the first zero load under 400 N. | Confirm pin indexing, first idler, rear knees and actual preload. Verify the two [fallback paths](context/cable-options.md) only if clocking is constrained. Measure contact bandwidth and installed height. |
| [Steering](context/steering-mirror.md) | Signed shaft response separated drive and tire changes at two simulated turn rates despite nearly identical yaw. | Record paired turns with independent slip, heading, loads, radii and shaft channels. Check both raw directions and repeatability before fitting gains. |
| [Firmware](context/goal-trace.md) | Host hooks distinguish queue wait, read overlap and validation time. The archived capture lacks the receive and reset evidence. | Integrate on an isolated diagnostic build, measure timing overhead and correlate RX, IMU, supplies and reset. Verify receiver activation and expiry separately. |

## Archived P0 work · December 28, 2026

Yulai Duan with Codex · Based on `4d4f454` · Offline chassis, steering and recorded timing checks.

| Priority | Evidence | Next action |
|---|---|---|
| [Suspension](context/suspension.md) | The V127 front-right cable loses leverage at 30°. None of 36 sensitivity runs held the height target. | Check assembled pin angle, spring part, seat length, slack, carriage clearance and loaded torque. Confirm rear knee orientation. Keep both dowel pairs and the mass subtotal open. |
| [Steering](context/f03-balance.md) | Different drive and tire changes produced nearly identical yaw but a 1.07 N·m difference at the input. | Compare signed shaft speed and torque with independent heading, radius and tire slip on the same clock under a mirrored turn. |
| [Firmware](context/goal-timing.md) | One of 112,072 accepted goals took more than 10 ms during the recorded IMU outage. | Timestamp UART reception and parsing alongside IMU transfer boundaries, supply and reset. Verify active sequence and expiry on isolated receivers. |

## Archived V126 work · December 28, 2026

Yulai Duan with Codex · Based on `612f391` · Offline comparisons with the V4 controller and a separate V126 corner model.

| Priority | Evidence | Next action |
|---|---|---|
| [Simulation](context/assembly-trials.md) | V126 lifts the axle 45.86 mm from 30° to 25°. Loaded neutral is 3.67 mm low with the retained hip allowance and 6.30 mm high without it. | Check [shaft angles](context/assembly-coupling.md) with hip and drive excited separately. Reconcile the 0.069 g mass discrepancy. Measure installed mass, track and loaded neutral before tuning. |
| [Steering](context/assembly-steering.md) | Both models deliver 4.50% of the requested rim speed difference and 2.04% of requested yaw with the same wheel-side servo. | Measure signed shaft speeds, loaded wheel torque, normal and lateral force, and slip on a common clock. Check [measurement errors](context/steering-uncertainty.md) and reserve a mirrored turn. |
| [IMU](context/imu-signature.md) and [receivers](context/receiver-budget.md) | A simulated stall reproduces the timing signature of a reset. A missed drive reduces the modeled grant ceiling from 483 to 163 µs on the limiting trace. | Record supplies, resets, data-ready and TX independently. On isolated receivers measure actual activation and expiry at 150 µs and bracket 163–164 µs with one command withheld. |

## Earlier P0 measurement work · December 28, 2026

Yulai Duan with Codex · Based on `ac7db7b` · Offline only. Retain the existing C controller and V4 fixture.

| Priority | Evidence | Next action |
|---|---|---|
| [Steering](context/steering-bench.md) | Both simulated changes reduced the rim speed difference. The contact change caused a 34.6 N force error. The gain change caused a 2.47–2.48 N·m torque error. | Measure wheel-side torque, normal load, lateral force and slip together. Fit two or more distinct left-turn levels and keep a mirrored right turn for validation. |
| [IMU](context/capture-trigger.md) and [receiver](context/receiver-emulator.md) | The host trigger caught all three intentional resets and the unexplained loss. Seven receivers could activate before a missing acceptance stopped the next grant. | Capture both supplies, resets, data-ready and TX on one clock with 1 s before and 3 s after the event. On an isolated bench, compare frame completion, application acceptance, activation and expiry. |
| [Moving assembly](context/assembly-sheet.md) | V125 still groups the tibia with the fixed root. Its axle moves 0 mm under the diagnostic sweep. | Resolve the tibia-to-knee mate and verify the wheel descends from the knee in a new export. Reconcile grouped masses and check two independently measured signed poses. |

## Previous P0 checks · December 28, 2026

Yulai Duan with Codex · Based on `3366ee9` · Follow-up checks only. Keep the current settings and V4 model.

| Priority | Evidence | Next check |
|---|---|---|
| [Steering](context/steering-load.md) | The front tires reached 69.5% of modeled capacity. Changing contact impedance alone cut yaw delivery from 2.05% to 0.53%. | Measure loaded wheel torque, rim speed and lateral force versus slip at front and rear wheel loads. Check a mirrored turn before changing gains. |
| [IMU](context/restart-boundary.md) and [command delivery](context/delivery-faults.md) | Controller status continued for 2.30 s after sensor loss. A debugger address matches flash startup but the probe reported a read fault. A missed receiver could expire before another drive receives its command. | Capture both reset lines and supplies on one clock. In an isolated emulator check application acceptance with grant delay increases of 400, 413, 414 and 683 µs under the documented 5.2 ms read interval. |
| [Moving assembly](context/assembly-dynamics.md) | At 27.5° the two archives differ by 3.20× in effective inertia and 2.59× in gravity torque along the assumed path. | Keep Main blocked. Check a current moving export with matching inertias, signed poses and independent load measurements before tuning. |

## Initial P0 checks · December 28, 2026

Yulai Duan with Codex · Based on `0ddd6f6` · Offline experiments and archived motor-off recordings

Steering analysis runs alongside the supported-standing work. This supersedes the earlier P1 label for development. Rolling tests still follow support and stopping checks.

| Track | Latest result | Next evidence |
|---|---|---|
| [Steering](context/steering-isolation.md) | At fixed longitudinal friction, increasing gain by one third raised mean torque 31% and yaw tracking from 2.05% to 2.70%. Lowering lateral resistance had a much larger effect in the diagnostic sweep. Eight of 48 trials lost support. | Measure rim speed, load and torque first, then wheel paths and independent heading. Leave the gains unchanged. |
| [IMU restart](context/restart-audit.md) and [delivery](context/endpoint-timing.md) | The outage timing is consistent with a restart. No repeat occurred in the 650 s monitor. Polling at +2.25 ms allowed a 683 µs wait in both offline replays. | Check the reset signal and sensor supply on recurrence. Compare +2 and +2.25 ms polls under measured bus load with motor outputs isolated. Verify which drives accept partial updates. |
| [Moving assembly](context/assembly-import.md) | A guided sweep moved the archived V114 axle 45.86 mm. The Main export put the wheel under the fixed root. | Export a single moving corner, the independent mass breakdown, centroidal tensors and at least two signed CAD poses from one version. Verify loading and wheel calibration separately. |

## P0 update · December 27, 2026

Yulai Duan with Codex · Based on `65873b4` · Offline V4 fixture only

**Keep C LQR and the existing contact guard.** The next decisions depend on the real drive's behavior between updates, the unloaded force offset and the loaded starting height. No physical output, firmware, motion limit or model calibration changed.

| Priority | What the latest test established | Evidence still needed |
|---|---|---|
| P0 · [Wheel unloading](context/force-channel.md) | A separate simulated plate signal flagged all eight sustained events. It missed all three short gaps. A +15 N offset hid every sustained loss. | Keep an independent tire load reference. Measure tare drift, bandwidth and acquisition age before choosing a threshold. |
| P0 · [Height and leveling](context/standing-trials.md) | With 2 ms of modeled delay, height and tilt recovered in 550 ms after the raise disturbance and 590 ms after the lower disturbance. Removing 4 N·m of assistance per hip left the chassis 4.56 mm low despite +4.02 mm of travel. | Measure absolute neutral height and loaded actuator response. Keep MPC experimental after a solver failure under overload. |
| P0 · [Command delivery](context/command-delivery.md) | Six injected timing and transport faults at both steps inhibited new requests. On the recorded IMU clock, simulated delivery accepted all 120,783 eligible batches with a 511 µs wait. A 512 µs wait stopped the session after 24,183. | Timestamp both loaded buses through the final endpoint. Check whether individual drives act before the group completes and how they respond between commands. |
| P0 · [Removable corner](context/corner-validation.md) | Reusing nominal calibration after changing servo gain or spring support gave peak simulated hip-to-axle errors of 7.65 or 11.36 mm. Separate fits stayed below 0.28 mm on held-out repeats. | Record drive settings, spring setup, actual forces, both length readings and uncertainty per build. Preserve the signed shaft checks on each mirrored corner. |

Run the [offline suite](README.md#run-locally) before changing the references. The [assembly sequence](context/bring-up.md) and [hardware inputs](context/hardware-inputs.md) remain open. No simulated pass clears the physical tests.

## Controls and fixture results · 2026-12-27

Yulai Duan · Based on `f9b7f4e` · Offline V4 tests, simulated drives and separate IMU replay. No change to controller defaults or physical outputs.

| Workstream | Evidence | Next decision or measurement |
|---|---|---|
| P0 · [Height and leveling](context/combined-control.md) | After the front-left pulse during a +4 mm step, both C LQR and MPC recovered in 565 ms. C LQR tilt alone recovered in 275 ms. | Keep C LQR as the reference. Score both tilt and absolute height when replaying measured delays and preload. |
| P0 · [Command delivery](context/send-timing.md) | With +2 ms feedback polling and immediate dispatch, 120,783 eligible batches fit with 0–400 µs of modeled wait. At 0–800 µs, 20,860 failed. | Measure from IMU read to the last frame on each loaded bus. The real drive timeout and response to a partial batch remain open. |
| P0 · [Wheel unloading](context/unload-detection.md) | Both the static estimate and acceleration warning missed a sustained simulated loss for 51 control samples. | Reserve independent force measurement on the rig. Unknown support still inhibits output. |
| P0 · [Removable corner](context/corner-load.md) | A 20% servo gain reduction changed effective loading stiffness by 21% in the static rehearsal. | Preserve vertical references at hip, axle and plate. Record drive mode separately from spring preload. |
| P1 · [Steering](context/steering-budget.md) | At 0.5 ms integration, a steady turn delivered 6.74% of requested wheel differential and 3.06% of requested yaw rate. | Compare wheel marks with encoders and an independent heading reference before adjusting yaw control. |
| P1 · [MPC constraints](context/combined-control.md) | Total hip angles were bounded. The derated case still reached modeled torque limits. | Add a torque and speed envelope to the prediction after identifying the drive response. |
| P1 · [System identification](context/actuator-fit.md) | Paired shaft measurements recover known synthetic Coulomb and viscous terms and expose held-out bias. | Confirm shaft, sign, calibration and losses included. Fit independent repeats before importing any coefficients. |

The [assembly sequence](context/bring-up.md) and [required build inputs](context/hardware-inputs.md) are the handoff for mechanical and electronics work. None of the numerical inputs here specify a physical test limit.

## Core controls and assembly · 2026-12-27

Yulai Duan · Based on `7f2a00e` · [Build inputs](context/hardware-inputs.md)

| Track | Evidence now | Next test |
| --- | --- | --- |
| C1 · [Standing control](context/control-comparison.md) | LQR and MPC recovered on the same tick in all six cases. Keep bounded C LQR as the reference. | Identify actuator delay under load and repeat both laws on the calibrated model. |
| C2 · [Ride height](context/ride-height.md) | Eight profiles separate absolute sag from incremental height. At 90% support the neutral pose shifted by about −9 mm. | Measure preload, wheel load and chassis height independently before tuning. |
| F3 · [Sensor timing](context/release-control.md) | The read-triggered replay maintained fresh data but exposed output gaps under the current timer. | Observe publication validity and bus send times with outputs inhibited. Verify timeout even when reports stop. |
| D3 · [First corner](context/corner-fit.md) | Paired measurements distinguish wheel rotation caused by hip motion from drive rotation. Synthetic fit checks passed. | Keep datum marks visible. Test the first corner before duplicating it and verify each mirrored assembly. |

**Order of work** — run the open electronics bench and first-corner fixture in parallel. Combine them only after reviewing calibration, physical stops and load support. Verify installed channels and standing before rolling tests. Steering and transient support remain unresolved.

## Second P0 results · 2026-12-27

Yulai Duan · Based on `f1760fb` · [Build inputs](context/hardware-inputs.md)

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

## Deferred work

- O1 · Physical hand controller. Revisit after supervised base operation, fault response and restart behavior have been verified. Existing input tests use synthetic requests.
- G1 · GPS and odometry. Add route and fix-quality tests after wheel calibration. Leveling must remain independent of GPS.
- Learning policies remain separate from base operation.

## Waiting on mechanical input

- [ ] Re-export the leg once the lower link follows the hip. Verify the coupling, wheel axis and axle travel against CAD using [cad/check_cad.py](cad/check_cad.py). Record the revision and coordinate frames.
- [ ] Check assembly mass, inertia and mount positions before replacing the fixture. Characterize friction, lag and motor response individually, then rerun the same tests.
