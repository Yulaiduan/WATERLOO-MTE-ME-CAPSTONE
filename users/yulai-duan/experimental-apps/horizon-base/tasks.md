# HORIZON base operation · parallel tasks

**First milestone** — replay an operator driving straight, turning both ways and stopping in MuJoCo. Compare requested and measured speeds, yaw and tilt on one timeline. Interrupt each input separately and verify that no valid request survives the veto. Keep physical output disconnected.

The current [baseline](README.md) already connects scripted input, a host build of the C controller and a simulated plant. Steering is the biggest measured gap. The tasks below can start independently. Pick one ID and record the owner, test result and commit here when ready.

## Ready now

| ID | Task | First change | Evidence to bring back |
| --- | --- | --- | --- |
| D1 | **Wheel speed and steering** | Start with [steering.py](steering.py) and [sim/plant.py](sim/plant.py). Compare free wheel, loaded straight and mirrored turns. Log the target after slew limiting, wheel speed, torque limit, slip and heading. | Explain where the 0.2552 m/s requested right-minus-left difference falls to 0.0172 m/s. Show both turn directions at 1 and 0.5 ms with the original case retained. |
| O1 | **Hand controller to Jetson** | Feed recorded axes and button events to [Stick](operator_input.py). Add a device adapter separately. Map physical neutral and dead zones before generating fresh sample IDs. | Replay neutral start, held enable, release, frozen samples, unplug and reconnect. No motion request on reconnect until a fresh neutral session and new hold. |
| F1 | **STM32 timing and fault handling** | Call [hz_step](base.c) every 5 ms from a test scheduler with simulated feedback and a log-only sink. Inject jitter, reboot, missing messages and timestamp wrap. | Compare decisions with [host tests](tests.py). Log worst execution time and missed deadlines separately on the target once available. Prove expired sessions cannot restart motion. |
| B1 | **Drive feedback and communications** | Use fake drives to populate [Sample](base.h) for all four hips and wheels. Define units, channel IDs, sequence, clock, status and fault semantics. Draft host status and goal messages without copying C memory to the wire. | Replay one reversed encoder, stale channel, duplicate packet, drive fault and reboot. Verify units, age and fault handling. Map to the actual bus only after review. |
| E1 | **IMU, encoder alignment and support** | Reuse [the IMU bench](../../../../docs/design/hardware/imu-implementation.md). Check axis transforms against four lifts. Compare contact estimates to simulated loads in [exercise.py](exercise.py) with added delay and a lifted wheel. | Document sign conventions and sample ages. Report false stops and missed loss of support at both time steps. Keep real support unknown until there is a defensible measurement. |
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
