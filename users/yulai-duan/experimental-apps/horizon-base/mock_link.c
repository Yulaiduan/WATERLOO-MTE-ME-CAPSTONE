/* Offline v1 Jetson/MCU byte framing. Run python -B test_mock_link.py.
 * Serializes named fields in little-endian order. No HAL, ports or motor commands. */
#include "mock_link.h"
#include <float.h>
#include <string.h>

_Static_assert(sizeof(float) == 4 && FLT_RADIX == 2 && FLT_MANT_DIG == 24 &&
               FLT_MAX_EXP == 128, "Requires binary32 floats");
enum { VERSION = 1, GOAL_KIND = 1, STATUS_KIND = 2, OVERHEAD = 7 };

static uint16_t crc16(const uint8_t *p, unsigned n) {
    uint16_t crc = 0xffffu;
    for (unsigned i = 0; i < n; ++i) {
        crc ^= (uint16_t)p[i] << 8;
        for (unsigned j = 0; j < 8; ++j)
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000u) ? 0x1021u : 0u));
    }
    return crc;
}

static void put32(uint8_t *p, uint32_t n) {
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(n >> (8*i));
}

static uint32_t get32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static float get_float(const uint8_t *p) {
    uint32_t bits = get32(p);
    float value;
    memcpy(&value, &bits, sizeof(value));
    return value;
}

void hz_write_status(uint8_t out[HZ_STATUS_BYTES], uint32_t boot, uint32_t tick_us,
                     uint32_t sequence) {
    out[0] = 'H';
    out[1] = 'Z';
    out[2] = VERSION;
    out[3] = STATUS_KIND;
    out[4] = HZ_STATUS_BYTES - OVERHEAD;
    put32(out + 5, boot);
    put32(out + 9, tick_us);
    put32(out + 13, sequence);
    uint16_t crc = crc16(out + 2, HZ_STATUS_BYTES - 4);
    out[17] = (uint8_t)crc;
    out[18] = (uint8_t)(crc >> 8);
}

int hz_read_goal(HzGoalReader *reader, uint8_t byte, Goal *out) {
    /* Keep every potential start until a complete, valid packet consumes it.
     * A dropped byte cannot swallow the next frame, even if payload contains HZ. */
    uint8_t *p = reader->bytes;
    if (reader->used == HZ_GOAL_BYTES) {
        memmove(p, p + 1, HZ_GOAL_BYTES - 1);
        reader->used--;
    }
    p[reader->used++] = byte;
    if (reader->used < HZ_GOAL_BYTES || p[0] != 'H' || p[1] != 'Z' ||
        p[2] != VERSION || p[3] != GOAL_KIND || p[4] != HZ_GOAL_BYTES - OVERHEAD)
        return 0;
    uint16_t crc = crc16(p + 2, HZ_GOAL_BYTES - 4);
    if (p[38] != (uint8_t)crc || p[39] != (uint8_t)(crc >> 8)) return 0;
    *out = (Goal){.boot = get32(p + 5), .session = get32(p + 9),
                  .sequence = get32(p + 13), .echo_us = get32(p + 17),
                  .model = get32(p + 21), .mode = p[25],
                  .forward = get_float(p + 26), .yaw = get_float(p + 30),
                  .height = get_float(p + 34)};
    reader->used = 0;
    return 1;
}
