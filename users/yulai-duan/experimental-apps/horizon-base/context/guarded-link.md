# B2 · Command age across a timer wrap

Yulai Duan · 2026-12-27 · Offline experiment based on `f1760fb`

The [v1 mock](mock-link.md) carries a 32-bit MCU tick in microseconds. Its low bits repeat after 4,294,967,296 µs, about 71.58 minutes. An unseen neutral command and subsequent hold arriving one full wrap late in the same boot can therefore satisfy the 35 ms echo check. In the [regression](../test_guarded_link.py), the original path accepted the delayed pair and produced a 0.2 m/s simulated request. The [guarded path](../guarded_link.py) rejected both.

## Assumptions and use

- Create `link = GuardedLink(boot=1)` for each new boot with a distinct boot ID. Call `link.roundtrip_status(status)` using an extended MCU issue time in `status.tick_us`. If only the low bits are in the status, supply the full issue time using `sent_us=...`. The operator still receives the normal wrapped tick. Host time stays separate.
- For immediate delivery call `link.roundtrip_goal(goal, now_us=...)` with the unwrapped MCU clock. For delayed delivery call `envelope = link.capture(goal)` at creation, retain that exact envelope and call `link.receive(envelope, now_us=...)` after the delay. A newer status supersedes the previous one. Each status permits one response. Future echoes and ages over 35,000 µs are discarded.
- The simulator retains original status time as metadata outside the v1 bytes. Bare bytes alone cannot recover their epoch. The experiment assumes trustworthy metadata, monotonic clocks, one outstanding transaction and fresh boot identities. A real link needs an enforceable queue lifetime or a revised wire format with an epoch. The mock provides no authentication. A lost or discarded message cannot renew the lease. A lost release can leave an earlier hold active until expiry.

Run `python -B test_guarded_link.py` from the [app folder](../README.md). Six tests cover the delayed pair, legitimate short wrap, lifetime boundaries, supersession, dropped and corrupted packets, restart and comparison with direct drive and link-loss simulation.
