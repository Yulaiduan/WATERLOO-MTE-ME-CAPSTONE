/* HORIZON V4, motor-off evaluation. These are local C data types, never wire packets.
 * Timestamps are uint32 microseconds on the receiving controller's clock.
 * One caller per state. No hardware writes. FL, FR, RL, RR throughout. */
#ifndef HORIZON_BASE_H
#define HORIZON_BASE_H
#include <stdint.h>
enum { IDLE=0, READY=1, RUN=2, LOCKED=3 };
enum { OK=0, BAD_CYCLE, BAD_IMU, BAD_ENCODER, DRIVE_FAULT, NO_SUPPORT,
       STOPPED, LEASE_END, BAD_GOAL, RELEASED, BAD_STATE };
enum { OPEN=1, HOLD_TO_RUN=2, RELEASE=3 };
enum { MODEL=0x56340001u, PERIOD_US=5000, LEASE_US=100000 };
typedef struct {
    uint32_t boot, session, sequence, echo_us, model, mode;
    float forward, yaw, height; /* m/s, rad/s left positive, m above nominal */
} Goal;
typedef struct {
    uint32_t now, imu_time, encoder_time, imu_id, encoder_id;
    uint32_t imu_ok, encoders_ok, supported, fault, stop;
    float up[3], gyro[3], q[4], dq[4], wheels[4]; /* body up, rad/s, rad, rad/s, m/s */
} Sample;
typedef struct {
    uint32_t boot, session, sequence, accepted, last, imu_id, encoder_id;
    uint32_t seen, fresh, mode, reason;
    float forward, yaw, height;
} Core;
typedef struct {
    uint32_t mode, reason, valid, accepted;
    float x[6], hip[4], wheel[4];
} Decision;
void hz_reset(Core *s, uint32_t boot);
void hz_step(Core *s, const Sample *a, const Goal *g, Decision *d);
/* Diagnostic only. Missing encoders imply unknown height and zero height contribution. */
int hz_tilt_only(const float up[3], const float gyro[3], float delta[4]);
#endif
