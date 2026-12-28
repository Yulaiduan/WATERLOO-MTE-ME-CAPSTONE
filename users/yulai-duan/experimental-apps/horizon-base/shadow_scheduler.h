/* Motor-off 200 Hz scheduler. All times are local uint32 microseconds.
 * One caller, one coherent snapshot, gaps under half the clock range.
 * Log only. No HAL, queues, bus operations or physical command sink. */
#ifndef HORIZON_SHADOW_SCHEDULER_H
#define HORIZON_SHADOW_SCHEDULER_H
#include "base.h"

typedef struct {
    uint32_t due_us, started_us, skipped;
    uint32_t timed, runtime_us, deadline_missed;
    Decision decision;
} ShadowRecord;

typedef struct {
    Core core;
    uint32_t next_us;
    ShadowRecord last;
} ShadowScheduler;

/* Provide a fresh nonzero boot identifier on each restart. */
void hz_shadow_reset(ShadowScheduler *s, uint32_t boot, uint32_t first_us);

/* Poll the release time before reading a snapshot or removing a queued goal. */
int hz_shadow_due(const ShadowScheduler *s, uint32_t now_us);

/* Call exactly once per timer event. A null input marks missing feedback.
 * The clock argument overrides Sample.now, but never the sensor timestamps.
 * A null goal means no new message. The only output is the overwritten log. */
void hz_shadow_tick(ShadowScheduler *s, uint32_t now_us,
                    const Sample *input, const Goal *goal);

/* Optional diagnostic immediately after a tick, before the next one.
 * Completion at or beyond the next release consumes the full slot budget. */
void hz_shadow_finish(ShadowScheduler *s, uint32_t finished_us);
#endif
