/* Serialized, motor-off release and publication checks around the F1 scheduler. */
#include "supervisor.h"

_Static_assert(sizeof(Supervisor) == 260, "Check host supervisor layout");

static void lock(Supervisor *s, uint32_t reason) {
    Core *c = &s->scheduler.core;
    c->mode = LOCKED;
    c->reason = reason;
    c->fresh = 0;
    c->forward = c->yaw = c->height = 0;
    s->published = (Decision){.mode=LOCKED, .reason=reason};
    s->pending = 0;
}

int hz_supervisor_boot(Supervisor *s, uint32_t boot, uint32_t first_us,
                       uint32_t guard_periods) {
    if (boot <= s->scheduler.core.boot || guard_periods > 2u) {
        s->enabled = 0;
        lock(s, BAD_STATE);
        return 0;
    }
    *s = (Supervisor){.clock_us=first_us, .enabled=1, .guard_periods=guard_periods};
    hz_shadow_reset(&s->scheduler, boot, first_us);
    return 1;
}

void hz_supervisor_watchdog(Supervisor *s, uint32_t now) {
    const Core *c = &s->scheduler.core;
    if (!s->enabled || now - s->clock_us >= UINT32_C(0x80000000)) {
        /* Unknown event ordering requires a new boot. */
        s->enabled = 0;
        lock(s, BAD_STATE);
        return;
    }
    s->clock_us = now;
    if ((c->mode == RUN || c->mode == READY) && now - c->accepted >= LEASE_US) {
        lock(s, LEASE_END);
        return;
    }
    if (hz_shadow_due(&s->scheduler, now)) {
        /* A completed decision cannot survive into the next slot. Dispatch
         * jitter can still be tolerated within the core's 6 ms interval. */
        if (s->pending || ((c->mode == RUN || c->mode == READY) &&
                           (now - c->last > 6000u || now - s->scheduler.next_us >= PERIOD_US))) {
            lock(s, BAD_CYCLE);
        } else if (s->published.valid || s->published.accepted) {
            s->published = (Decision){.mode=c->mode};
        }
    }
}

static uint64_t ticket_for(const Supervisor *s) {
    return ((uint64_t)s->scheduler.core.boot << 32) | s->serial;
}

static int advanced(uint32_t now, uint32_t last) {
    return now != last && now - last < UINT32_C(0x80000000);
}

uint64_t hz_supervisor_begin(Supervisor *s, uint32_t now,
                             const Sample *a, const Goal *goal) {
    int overlapped = s->pending;
    uint32_t previous = s->scheduler.core.mode;
    hz_supervisor_watchdog(s, now);
    if (!s->enabled) return 0;
    if (overlapped || !hz_shadow_due(&s->scheduler, now)) {
        lock(s, BAD_CYCLE);
        return 0;
    }
    if (s->serial == UINT32_MAX) {
        s->enabled = 0; /* Never reuse a ticket in one boot. */
        lock(s, BAD_STATE);
        return 0;
    }
    if ((previous == RUN || previous == READY) && s->scheduler.core.mode == LOCKED) {
        /* Consume the release without accepting a late renewal or a retry. */
        uint32_t reason = s->scheduler.core.reason;
        hz_shadow_tick(&s->scheduler, now, a, 0);
        lock(s, reason);
        return 0;
    }
    s->published = (Decision){0};
    hz_shadow_tick(&s->scheduler, now, a, goal);
    const ShadowRecord *record = &s->scheduler.last;
    if (record->skipped) {
        lock(s, BAD_CYCLE);
        return 0;
    }
    if (!a || !s->scheduler.core.fresh) {
        s->published = record->decision;
        return 0;
    }
    if (s->have_capture && !advanced(a->imu_time, s->imu_us)) {
        lock(s, BAD_IMU);
        return 0;
    }
    if (s->have_capture && !advanced(a->encoder_time, s->encoder_us)) {
        lock(s, BAD_ENCODER);
        return 0;
    }
    s->imu_us = a->imu_time;
    s->encoder_us = a->encoder_time;
    s->have_capture = 1;
    if (record->decision.mode == LOCKED) {
        /* Healthy samples count toward re-entry, even without a goal. */
        s->published = record->decision;
        return 0;
    }
    s->pending = 1;
    s->serial++;
    return ticket_for(s);
}

void hz_supervisor_finish(Supervisor *s, uint64_t ticket, uint32_t now) {
    if (!s->pending || ticket != ticket_for(s)) {
        lock(s, BAD_STATE);
        return;
    }
    hz_shadow_finish(&s->scheduler, now);
    hz_supervisor_watchdog(s, now);
    if (!s->pending) return;
    /* Recheck acquisition age after the synthetic compute delay. */
    const Core *c = &s->scheduler.core;
    uint32_t guard_end = s->scheduler.last.due_us + s->guard_periods * PERIOD_US;
    if (c->mode == RUN && s->guard_periods && guard_end - c->accepted >= LEASE_US) {
        lock(s, LEASE_END);
    } else if (now - s->imu_us > 2000u) {
        lock(s, BAD_IMU);
    } else if (now - s->encoder_us > 5000u) {
        lock(s, BAD_ENCODER);
    } else {
        s->pending = 0;
        s->published = s->scheduler.last.decision;
    }
}
