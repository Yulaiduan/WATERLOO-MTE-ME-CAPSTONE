/* F2 simulation only. Serialize all events using one uint32 microsecond clock.
 * Zero-initialize once before the first boot. No hardware, ISR or actuator sink. */
#ifndef HORIZON_SUPERVISOR_H
#define HORIZON_SUPERVISOR_H
#include "shadow_scheduler.h"

typedef struct {
    ShadowScheduler scheduler; /* Last decision here is a candidate only. */
    Decision published;        /* Read only after finish or watchdog, check valid. */
    uint32_t clock_us, imu_us, encoder_us, have_capture;
    uint32_t enabled, pending, serial, guard_periods;
} Supervisor;

/* Boot IDs increase strictly even if the local clock restarts.
 * An optional 0, 1 or 2 period lease margin applies only to motion. */
int hz_supervisor_boot(Supervisor *s, uint32_t boot, uint32_t first_us,
                       uint32_t guard_periods);

/* A zero return signals a rejected dispatch. Match each nonzero ticket once. */
uint64_t hz_supervisor_begin(Supervisor *s, uint32_t now_us,
                             const Sample *sample, const Goal *goal);
void hz_supervisor_finish(Supervisor *s, uint64_t ticket, uint32_t now_us);

/* Inject separately even when the controller stops dispatching. */
void hz_supervisor_watchdog(Supervisor *s, uint32_t now_us);
#endif
