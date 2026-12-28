/* B2 offline framing exercise. See context/mock-link.md and test_mock_link.py.
 * Controller timestamps are uint32 microseconds. No device or actuator access. */
#ifndef HORIZON_MOCK_LINK_H
#define HORIZON_MOCK_LINK_H

#include "base.h"

enum { HZ_GOAL_BYTES = 40, HZ_STATUS_BYTES = 19 };

/* Zero-initialize per link, including on reboot. One reader per input stream. */
typedef struct {
    uint8_t bytes[HZ_GOAL_BYTES];
    uint8_t used;
} HzGoalReader;

/* Returns 1 for one intact frame, 0 for no frame. Only consume out on 1.
 * hz_step still checks the boot, lease, model, session, sequence, mode and axes. */
int hz_read_goal(HzGoalReader *reader, uint8_t byte, Goal *out);

/* The caller supplies the boot ID, local timer and status sequence. */
void hz_write_status(uint8_t out[HZ_STATUS_BYTES], uint32_t boot, uint32_t tick_us,
                     uint32_t sequence);

#endif
