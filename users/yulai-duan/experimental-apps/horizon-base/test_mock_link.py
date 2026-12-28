"""Run python -B test_mock_link.py for B2 in-memory host/C framing tests.
Inputs are synthetic SI goals, MCU microseconds and host nanoseconds. Results
cover stream behaviour and control vetoes, without UART, hardware or motor I/O.
"""
from binascii import crc_hqx
import unittest

from bridge import LOCKED, READY, REASONS, RELEASE, RIDE, command, sample
from mock_drives import MockDrives
from mock_link import GOAL_BYTES, STATUS_BYTES, MockLink, encode_goal
from operator_input import Operator, Status, Stick
from shadow_scheduler import ShadowLoop


def altered(packet, offset, value):
    """Change one header or payload byte and recompute the checksum."""
    p = bytearray(packet)
    p[offset] = value
    p[-2:] = crc_hqx(p[2:-2], 0xffff).to_bytes(2, 'little')
    return bytes(p)


def damaged(packet):
    for pos in range(len(packet)):
        yield packet[:pos] + packet[pos+1:]
        for bit in range(8):
            yield packet[:pos] + bytes([packet[pos] ^ (1 << bit)]) + packet[pos+1:]
    for offset in (2, 3, 4):
        yield altered(packet, offset, 99)


class StreamTest(unittest.TestCase):
    def test_fixed_wire_vectors(self):
        link = MockLink()
        goal = command(0xff000600, 2, .25, -.5, .003)
        raw = bytes.fromhex('485a010121010000000100000002000000000600ff01003456'
                            '020000803e000000bfa69b443bc2bb')
        self.assertEqual(encode_goal(goal), raw)
        self.assertEqual(bytes(next(link.feed_goals(raw))), bytes(goal))
        status = Status(1, 943430, 10**15)
        raw = bytes.fromhex('485a01020c0100000046650e0001000000ce51')
        self.assertEqual(link.encode_status(status), raw)
        self.assertEqual(list(link.feed_status(raw, 55)), [Status(1, 943430, 55)])
        self.assertIsNone(link.roundtrip_status(None))
        self.assertIsNone(link.roundtrip_goal(None))

    def test_all_split_points(self):
        goal = command(0x5a48, 1)
        packet = encode_goal(goal)
        for n in range(GOAL_BYTES+1):
            link = MockLink()
            messages = [*link.feed_goals(packet[:n]), *link.feed_goals(packet[n:])]
            self.assertEqual([bytes(g) for g in messages], [bytes(goal)])
        wire = MockLink().encode_status(Status(1, 0x5a48, 10**12))
        for n in range(STATUS_BYTES+1):
            link = MockLink()
            records = [*link.feed_status(wire[:n], 8), *link.feed_status(wire[n:], 9)]
            self.assertEqual(records, [Status(1, 0x5a48, 8 if n == STATUS_BYTES else 9)])

    def test_all_single_bit_flips_deletions_and_wrong_headers_recover(self):
        wanted = command(40000, 2, .15)
        for bad in damaged(encode_goal(command(0, 1))):
            got = MockLink().feed_goals(bad + encode_goal(wanted))
            self.assertEqual([bytes(g) for g in got], [bytes(wanted)])
        tx = MockLink()
        packet = tx.encode_status(Status(1, 2000, 0))
        valid = tx.encode_status(Status(1, 7000, 0))
        for bad in damaged(packet):
            self.assertEqual(list(MockLink().feed_status(bad + valid, 42)), [Status(1, 7000, 42)])

    def test_bursts_wrong_direction_and_noise(self):
        link = MockLink()
        status = [link.encode_status(Status(1, i*5000, 0)) for i in range(3)]
        goals = [encode_goal(command(i*5000, i+1)) for i in range(3)]
        noise = b'HZ' * 1000
        mixed = noise + status[0] + b''.join(goals) + noise + b''.join(status[1:])
        self.assertEqual([g.sequence for g in link.feed_goals(mixed)], [1, 2, 3])
        self.assertEqual([s.tick_us for s in link.feed_status(mixed, 8)], [0, 5000, 10000])
        self.assertLessEqual(link._goals.used, GOAL_BYTES)
        self.assertLessEqual(len(link._status), STATUS_BYTES)

    def test_status_replay_gaps_boot_and_wrap(self):
        rx = MockLink(boot=5)
        tx = MockLink(boot=5)
        tx._sent = 0xfffffffe
        first = tx.encode_status(Status(5, 0xfffffff0, 0))
        second = tx.encode_status(Status(5, 5000, 0))
        frozen = tx.encode_status(Status(5, 5000, 0))
        back = tx.encode_status(Status(5, 4000, 0))
        other = MockLink(6).encode_status(Status(6, 20000, 0))
        newest = tx.encode_status(Status(5, 15000, 0))
        received = rx.feed_status(first+first+second+first+frozen+back+other+newest, 900)
        self.assertEqual([s.tick_us for s in received], [0xfffffff0, 5000, 15000])

    def test_invalid_clock_metadata(self):
        with self.assertRaises(ValueError):
            MockLink(boot=0)
        with self.assertRaises(ValueError):
            MockLink().encode_status(Status(1, -1, 1))
        with self.assertRaises(ValueError):
            list(MockLink().feed_status(b'', -1))


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.link = MockLink()
        self.drives = MockDrives()
        self.loop = ShadowLoop()

    def step(self, tick, goal=None):
        obs = sample(tick, up=(0., 0., 1.), gyro=(0.,)*3, q=(RIDE,)*4,
                     dq=(0.,)*4, wheels=(0.,)*4, supported=True, valid=True, stamp=tick*5000)
        return self.loop.step(self.drives.step(obs), self.link.roundtrip_goal(goal))

    def start(self):
        self.step(0)
        self.assertEqual(self.step(1, command(5000, 1)).mode, READY)
        self.assertTrue(self.step(2, command(10000, 2, .2)).valid)

    def test_operator_to_shadow(self):
        host = Operator(1, 1)
        for tick in range(18):
            goal = None
            if tick in (1, 9, 17):
                t = 10**12 + tick*5_000_000
                status = self.link.roundtrip_status(Status(1, tick*5000, t))
                moving = tick == 9
                goal = host.read(t, status, Stick(tick, t, moving, .5 if moving else 0., 0., 0.))
            d = self.step(tick, goal)
            self.assertEqual(d.valid, 9 <= tick < 17)
        self.assertEqual((d.mode, REASONS[d.reason]), (LOCKED, 'release'))

    def test_corruption_cannot_renew_lease(self):
        self.start()
        for tick in range(3, 23):
            wire = encode_goal(command(tick*5000, tick, .2))
            corrupted = wire[:-1] + bytes([wire[-1] ^ 1])
            self.assertEqual(list(self.link.feed_goals(corrupted)), [])
            d = self.step(tick)
            self.assertEqual(d.valid, tick < 22)
        self.assertEqual((d.mode, REASONS[d.reason]), (LOCKED, 'lease'))
        self.assertEqual(self.loop.state.accepted, 10000)
        self.assertFalse(self.step(23, command(115000, 23, .2)).valid)

    def test_invalid_semantics_reach_controller_and_veto(self):
        for key, value in [('boot', 2), ('sequence', 2), ('session', 2), ('echo_us', 15001),
                           ('yaw', float('nan')), ('forward', .56), ('model', 1), ('mode', 7)]:
            with self.subTest(key=key):
                self.setUp()
                self.start()
                g = command(15000, 3, .2)
                setattr(g, key, value)
                d = self.step(3, g)
                self.assertEqual((d.valid, d.mode, REASONS[d.reason]), (0, LOCKED, 'goal'))
                self.assertEqual(self.loop.state.accepted, 10000)

    def test_fresh_command_after_loss_and_release(self):
        self.start()
        packet = encode_goal(command(15000, 3, .1))
        self.assertFalse(list(self.link.feed_goals(packet[:-1])))
        self.assertTrue(self.step(3).valid)
        self.assertTrue(self.step(4, command(20000, 4, .15)).valid)
        self.assertEqual(self.loop.state.sequence, 4)
        self.assertFalse(self.step(5, command(25000, 5, mode=RELEASE)).valid)


if __name__ == '__main__':
    unittest.main(verbosity=2)
