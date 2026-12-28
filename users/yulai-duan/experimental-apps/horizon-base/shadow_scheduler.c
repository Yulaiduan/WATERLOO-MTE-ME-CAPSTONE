/* Host and Cortex-M33 shadow scheduler. No actuator path. */
#include "shadow_scheduler.h"

_Static_assert(sizeof(ShadowRecord) == 96 && sizeof(ShadowScheduler) == 156,
               "Unexpected scheduler layout. Check the Python bridge.");

void hz_shadow_reset(ShadowScheduler *s, uint32_t boot, uint32_t first_us) {
    hz_reset(&s->core, boot);
    s->next_us = first_us;
    s->last = (ShadowRecord){0};
}

int hz_shadow_due(const ShadowScheduler *s, uint32_t now_us) {
    return (now_us - s->next_us) < UINT32_C(0x80000000);
}

void hz_shadow_tick(ShadowScheduler *s, uint32_t now_us,
                    const Sample *input, const Goal *goal) {
    /* Retain the phase of the original timer. Skip expired slots without
     * replaying stale feedback or synthesizing intervening controller ticks.
     * An injected early timer interrupt still reaches the core's cadence check. */
    uint32_t skipped = hz_shadow_due(s, now_us) ? (now_us - s->next_us) / PERIOD_US : 0;
    uint32_t due = s->next_us + skipped * PERIOD_US;
    s->next_us = due + PERIOD_US;
    s->last = (ShadowRecord){.due_us=due, .started_us=now_us, .skipped=skipped};

    Sample a = input ? *input : (Sample){0};
    a.now = now_us;
    hz_step(&s->core, &a, goal, &s->last.decision);
}

void hz_shadow_finish(ShadowScheduler *s, uint32_t finished_us) {
    ShadowRecord *r = &s->last;
    r->runtime_us = finished_us - r->started_us;
    r->deadline_missed = (finished_us - s->next_us) < UINT32_C(0x80000000);
    r->timed = 1;
}
