/* E2 offline latest-report selection. Test with python -B test_imu_selector.py. */
#include "imu_selector.h"

void hz_imu_reset(ImuSelector *s) {
    *s = (ImuSelector){0};
}

static float norm2(const ImuReport *r) {
    float n = 0;
    for (int i=0; i<4; ++i) {
        float v = r->xyzw[i] / 16384.f;
        n += v*v;
    }
    return n;
}

void hz_imu_push(ImuSelector *s, const ImuReport *r) {
    const float n = norm2(r);
    const uint32_t dt = r->end_us - s->latest.end_us;
    const int consecutive = s->seen && dt && dt <= 10000u &&
        (uint8_t)(r->packet - s->latest.packet) == 1u &&
        (uint16_t)(r->count - s->latest.count) == 1u;
    const int usable = r->valid == 1 && n >= .98f && n <= 1.02f;
    if (!usable || (s->seen && !consecutive)) {
        s->bad = 1;
        ++s->faults;
    }
    if (s->pending) ++s->superseded;
    s->paired = usable && consecutive;
    s->seen = usable;
    s->latest = *r;
    s->pending = 1;
}

void hz_imu_take(ImuSelector *s, Sample *out) {
    const ImuReport *r = &s->latest;
    /* imu_id is a decision-slot number. Never mint validity on an empty slot.
     * Both independent sensor counters are checked at ingestion, before thinning. */
    out->imu_id = s->issued++;
    out->imu_time = r->end_us;
    out->imu_ok = s->pending && s->paired && !s->bad && out->now-r->end_us <= 2000u;
    s->pending = s->bad = 0;
    if (!out->imu_ok) {
        for (int i=0; i<3; ++i) out->up[i] = out->gyro[i] = 0;
        return;
    }
    const float x=r->xyzw[0]/16384.f, y=r->xyzw[1]/16384.f;
    const float z=r->xyzw[2]/16384.f, w=r->xyzw[3]/16384.f;
    const float twice = 2.f/norm2(r);
    out->up[0] = twice*(x*z-w*y);
    out->up[1] = twice*(y*z+w*x);
    out->up[2] = 1.f-twice*(x*x+y*y);
    for (int i=0; i<3; ++i) out->gyro[i] = r->gyro[i]/1024.f;
}
