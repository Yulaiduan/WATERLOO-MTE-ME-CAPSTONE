# F1 · Motor-off scheduler

Yulai Duan workspace · Codex · 2026-12-27 · Experimental · Based on `494d812`

[Scheduler](../shadow_scheduler.c) and [header](../shadow_scheduler.h) drive the [C controller](../base.c) from a caller-supplied clock. One timer event produces one decision in RAM. No actuator, queue, serial link, independent watchdog or device driver is present.

## How to integrate

- Reset with a fresh nonzero boot ID and the first release time. Use the same MCU microsecond clock for the timer, feedback timestamps and echoed status. Keep intervals under half the 32-bit timer range. A reboot must change the boot ID even if the timer returns to zero.
- In a polling loop, check `hz_shadow_due` before consuming any goal or snapshot. Call `hz_shadow_tick` once on each release. Pass a null goal if no new message arrived. A null sample represents lost feedback. The dispatch clock replaces the sample's current time while preserving sensor timestamps.
- The release phase advances in 5,000 µs increments. Late dispatch skips elapsed slots without replaying samples. The core sees the actual interval and accepts 4,000–6,000 µs. To model faulty timer events directly, invoke the tick even for early arrivals.
- Optionally call `hz_shadow_finish` with the completion time. Copy `last` before the next tick. `skipped` counts releases missed before dispatch. `deadline_missed` records completion at or after the next release only when `timed` is set. This diagnostic never modifies a decision.
- The [Python wrapper](../shadow_scheduler.py) exposes `ShadowLoop(boot=1, first_us=0)`, `due(now_us)`, `step(sample, goal=None, now_us=..., finished_us=...)`, `state` and `last`. If omitted, the first release aligns to the first sample and the dispatch time defaults to the sample clock. Pass `now_us` explicitly for frozen or missing feedback. An invalid decision is never a joint target.

## Verification

Run `python -B test_shadow_scheduler.py` from the app folder. All eight tests passed on the host with warnings treated as errors. During 400 synthetic 200 Hz ticks with 0–1,000 µs injected delay, the scheduler accepted 49 goals at 25 Hz after startup, produced 384 valid decisions and skipped zero releases. The decisions and controller state matched the direct C calls byte for byte. An injected 15,750 µs interval skipped two slots and locked the controller. Invalid feedback, duplicate counters and commands from an earlier boot inhibited output. At 100 ms without renewal, a late update could not restore motion. A new neutral session followed by a held command restored it. The checks also cover clock and sensor counter rollover and injected completion timestamps.

Compile only, with GNU Arm Embedded available on the path, from the same folder.

```sh
arm-none-eabi-gcc -std=c11 -Os -ffreestanding -mcpu=cortex-m33 -mthumb \
  -mfpu=fpv5-sp-d16 -mfloat-abi=hard -fstack-usage -Wall -Wextra -Werror \
  -c shadow_scheduler.c -o shadow_scheduler.o
arm-none-eabi-size shadow_scheduler.o
arm-none-eabi-nm -u shadow_scheduler.o
cat shadow_scheduler.su
```

GNU Arm 13.2.1 produced 164 bytes of text for this unlinked object. The compiler reported 144 bytes of static stack for `hz_shadow_tick` alone, excluding callees and interrupts. Linking still needs the controller, memory routines and runtime. No target timing is available. On a motor-off target, measure worst execution time, start jitter, skipped slots and deadline misses under bus load. Verify independent watchdog and drive behaviour separately. See the [integration tasks](../tasks.md).
