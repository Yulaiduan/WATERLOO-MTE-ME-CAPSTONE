/* E2. Offline, single caller in timestamp order, no HAL or device writes.
 * Inputs are decoded 0x2A reports, never wire structs. All times in local us.
 * Up and gyro remain in the input frame. Apply known mounting before control. */
#ifndef HORIZON_IMU_SELECTOR_H
#define HORIZON_IMU_SELECTOR_H
#include "base.h"

typedef struct {
    uint32_t end_us;              /* MCU read completion, not physical sample time */
    uint16_t count;               /* receiver counter */
    uint8_t packet, valid;        /* sensor sequence and decoder status */
    int16_t xyzw[4], gyro[3];     /* Q14, Q10 rad/s */
} ImuReport;

typedef struct {
    ImuReport latest;
    uint32_t issued, faults, superseded;
    uint8_t seen, pending, paired, bad;
} ImuSelector;

void hz_imu_reset(ImuSelector *s);
void hz_imu_push(ImuSelector *s, const ImuReport *r);
/* Once per decision. Overwrites only IMU fields, including on a veto. */
void hz_imu_take(ImuSelector *s, Sample *out);
#endif
