"""Run python -B -m unittest test_goal_trace with a C11 host compiler.

Construct synthetic MCU tick events through the C hooks and check the decoded
RAM image and tick intervals. No recorded data, board I/O or timing guarantees.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from goal_trace import analyze


PROBE = r"""
#include <inttypes.h>
#include <stdio.h>
#include "goal_trace.h"
int main(void)
{
    HzGoalTrace trace;
    uint32_t at, kind, a, b;
    const uint32_t origin = UINT32_MAX - 999;
    hz_trace_start(&trace, 77, 0x42, origin);
    while (scanf("%" SCNu32 "%" SCNu32 "%" SCNu32 "%" SCNu32,
                 &at, &kind, &a, &b) == 4) {
        if (kind == HZ_PARSE) b += origin;
        hz_trace_note(&trace, origin + at, (enum HzTraceKind)kind, a, b);
    }
    hz_trace_stop(&trace, origin + 20000);
    hz_trace_note(&trace, origin + 20001, HZ_LOSS, 1, 0);
    hz_trace_stop(&trace, origin + 20002);
    return fwrite(&trace, sizeof trace, 1, stdout) != 1;
}
"""


class GoalTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.probe = Path(folder.name) / 'probe'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                        '-DHZ_TRACE_CAPACITY=8', '-I', str(Path(__file__).parent),
                        '-x', 'c', '-', '-o', str(cls.probe)],
                       input=PROBE.encode(), check=True)

    def image(self, *rows):
        data = ''.join('%d %d %d %d\n' % row for row in rows)
        return subprocess.check_output([self.probe], input=data.encode())

    def read(self, *rows):
        return analyze(self.image(*rows))

    def test_same_parse_time_different_waits_and_header(self):
        for rx, queue, overlap in ((1000, 11000, 10990), (11998, 2, 0)):
            result = self.read((500, 3, 0, 0), (11990, 4, 284, 0x0302011c),
                               (12000, 1, 7, rx), (12007, 2, 7, 1))
            goal = result['goals'][0]
            self.assertEqual((goal['queue_ticks'], goal['validation_ticks'],
                              goal['overlap_ticks']), (queue, 7, overlap))
            self.assertEqual(result['transfers'], [dict(begin=500, end=11990,
                                                       bytes=284, header_hex='1c010203')])

    def test_clock_and_counter_wrap_with_rejection(self):
        goals = self.read((1000, 1, 65535, 997), (1000, 2, 65535, 2),
                          (1001, 1, 0, 1000), (1005, 2, 0, 1))['goals']
        self.assertEqual([g['queue_ticks'] for g in goals], [3, 1])
        self.assertEqual([g['result'] for g in goals], [2, 1])

    def test_reset_request_is_not_pin_sample(self):
        result = self.read((50, 6, 0, 0), (51, 7, 1, 0), (52, 8, 0, 0), (60, 9, 5, 0))
        self.assertEqual((result['boot'], result['reset_flags'], result['duration']),
                         (77, 0x42, 20000))
        self.assertEqual([m['kind'] for m in result['markers']],
                         ['reset_command', 'reset_sample', 'drdy', 'status_tx'])
        self.assertFalse(result['lost'])

    def test_bus_failure_and_incomplete_right_edge(self):
        result = self.read((1, 3, 0, 0), (5, 5, 91, 0), (10, 3, 0, 0), (15, 1, 1, 2))
        self.assertEqual(result['transfers'], [dict(begin=1, end=5, error=91),
                                               dict(begin=10, end=None)])
        self.assertEqual(result['goals'][0]['overlap_ticks'], 8)
        self.assertIsNone(result['goals'][0]['validation_ticks'])

    def test_clipped_prefix_and_early_rx(self):
        data = self.read((0, 1, 1, 0), (2, 3, 0, 0), (3, 2, 1, 1),
                         (4, 4, 10, 10), (5, 1, 2, 2), (6, 2, 2, 1),
                         (7, 1, 3, 3), (8, 2, 3, 1), (9, 8, 0, 0), (10, 8, 0, 0))
        self.assertTrue(data['clipped'])
        self.assertIsNone(data['transfers'][0]['begin'])
        self.assertEqual([g['overlap_ticks'] for g in data['goals']], [None, None, 1])

    def test_missing_boundaries_or_sticky_loss(self):
        for first in (3, 10):
            result = self.read((0, first, 0, 0), *[(1, 8, 0, 0)]*6,
                               (3, 1, 9, 1), (5, 2, 9, 1))
            self.assertTrue(result['clipped'])
            self.assertEqual(result['lost'], first == 10)
            self.assertIsNone(result['goals'][0]['overlap_ticks'])
            self.assertEqual(result['goals'][0]['queue_ticks'], None if first == 10 else 2)

    def test_invalid_or_unfrozen_image(self):
        raw = self.image((0, 8, 0, 0))
        for invalid in (b'', raw[:-1], raw+raw, bytes(4)+raw[4:], raw[:8]+bytes(4)+raw[12:]):
            with self.assertRaises(ValueError):
                analyze(invalid)

    def test_reject_unpaired_or_noncausal_events(self):
        for rows in ([(1, 1, 1, 2)], [(1, 1, 1, 0), (2, 2, 2, 1)],
                     [(1, 1, 1, 0), (2, 2, 1, 1), (3, 1, 3, 3)],
                     [(1, 2, 1, 1)], [(5, 8, 0, 0), (4, 8, 0, 0)],
                     [(1, 3, 0, 0), (2, 3, 0, 0)], [(2, 4, 4, 4)],
                     [(1, 3, 0, 0), (2, 4, 3, 4)], [(2**31, 9, 0, 0)],
                     [(2, 1, 1, 2), (3, 2, 1, 1), (4, 1, 2, 1)],
                     [(1, 7, 2, 0)], [(1, 9, 19, 1)]):
            with self.assertRaises(ValueError):
                self.read(*rows)


if __name__ == '__main__':
    unittest.main()
