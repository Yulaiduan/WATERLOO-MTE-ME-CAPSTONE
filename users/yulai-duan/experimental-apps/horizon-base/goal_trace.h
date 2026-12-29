/* Offline, motor-off timing experiment. Include from C11 and call hz_trace_start,
 * hz_trace_note and hz_trace_stop as in context/goal-trace.md. Input times are
 * 32-bit MCU ticks. Output is one frozen little-endian RAM image for goal_trace.py.
 * Caller serializes writes. No timer, transport, driver, reset or control actions. */
#ifndef HORIZON_GOAL_TRACE_H
#define HORIZON_GOAL_TRACE_H
#include <stdint.h>

#ifndef HZ_TRACE_CAPACITY
#define HZ_TRACE_CAPACITY 512u
#endif
_Static_assert(HZ_TRACE_CAPACITY >= 2 && HZ_TRACE_CAPACITY <= 65536 &&
               (HZ_TRACE_CAPACITY & (HZ_TRACE_CAPACITY - 1u)) == 0, "power of two");

enum HzTraceKind {             /* a, b */
    HZ_PARSE = 1,              /* attempt count, RX interrupt tick of final byte */
    HZ_RESULT = 2,             /* same count, diagnostic result code 1..6 */
    HZ_IMU_BEGIN = 3,          /* 0, 0 (one foreground read at a time) */
    HZ_IMU_END = 4,            /* bytes read, first four bytes packed little-endian */
    HZ_IMU_ERROR = 5,          /* error code, 0 */
    HZ_RESET_COMMAND = 6,      /* requested pin level, 0 */
    HZ_RESET_SAMPLE = 7,       /* independently observed IMU pin level, 0 */
    HZ_DRDY = 8,               /* 0, 0 */
    HZ_STATUS_TX = 9,          /* controller status index, 0 */
    HZ_LOSS = 10               /* caller's drop or overrun reason code, 0 */
};

typedef struct {
    uint32_t tick, kind, a, b;
} HzTraceEvent;

typedef struct {
    uint32_t frozen, capacity, boot, reset_flags, start_tick, total, lost, stop_tick;
    HzTraceEvent ring[HZ_TRACE_CAPACITY];
} HzGoalTrace;
_Static_assert(sizeof(HzGoalTrace) == 32 + 16 * HZ_TRACE_CAPACITY, "trace layout");

/* Initialize before enabling producers. A new boot needs a fresh nonzero ID.
 * Keep a previous frozen buffer separate. Never clear a trace in an interrupt. */
static inline void hz_trace_start(HzGoalTrace *t, uint32_t boot,
                                  uint32_t reset_flags, uint32_t tick)
{
    *t = (HzGoalTrace){.capacity = HZ_TRACE_CAPACITY, .boot = boot,
                      .reset_flags = reset_flags, .start_tick = tick};
}

/* Serialize clock read + append, never the operation being timed. Record the RX
 * tick beside each queued byte instead of running framing logic in the ISR. */
static inline void hz_trace_note(HzGoalTrace *t, uint32_t tick, enum HzTraceKind kind,
                                 uint32_t a, uint32_t b)
{
    if (t->frozen) return;
    if (kind == HZ_LOSS || t->total == UINT32_MAX) t->lost = 1;
    if (t->total == UINT32_MAX) return;
    t->ring[t->total & (HZ_TRACE_CAPACITY - 1u)] = (HzTraceEvent){tick, kind, a, b};
    ++t->total;
}

/* Export only after all writers are quiescent. This is a format tag, not a CRC. */
static inline void hz_trace_stop(HzGoalTrace *t, uint32_t tick)
{
    if (!t->frozen) {
        t->stop_tick = tick;
        t->frozen = UINT32_C(0x31545a48); /* HZT1 */
    }
}
#endif
