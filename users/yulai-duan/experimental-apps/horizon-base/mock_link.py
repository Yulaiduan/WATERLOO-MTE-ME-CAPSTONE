"""Offline B2 stream exchange. Run python -B test_mock_link.py.
Jetson goals use m/s, rad/s and m. The MCU returns its uint32 microsecond clock.
Host receipts use local nanoseconds. No physical bus, real-time I/O or drive.
"""
from binascii import crc_hqx
from collections import deque
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from bridge import Goal
from operator_input import Status

_GOAL = struct.Struct('<IIIIIBfff')
_STATUS = struct.Struct('<III')
_CRC = struct.Struct('<H')
_GOAL_HEADER = b'HZ' + bytes((1, 1, _GOAL.size))
_STATUS_HEADER = b'HZ' + bytes((1, 2, _STATUS.size))
GOAL_BYTES = len(_GOAL_HEADER) + _GOAL.size + _CRC.size
STATUS_BYTES = len(_STATUS_HEADER) + _STATUS.size + _CRC.size
_MASK = 0xffffffff


class _Reader(ct.Structure):
    _fields_ = [('bytes', ct.c_uint8 * GOAL_BYTES), ('used', ct.c_uint8)]


@lru_cache(maxsize=1)
def _build():
    src = Path(__file__).with_suffix('.c')
    with tempfile.TemporaryDirectory() as folder:
        so = Path(folder) / 'link.so'
        subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-fPIC', '-shared', str(src), '-o', str(so)], check=True)
        library = ct.CDLL(str(so))
    library.hz_read_goal.argtypes = [ct.POINTER(_Reader), ct.c_uint8, ct.POINTER(Goal)]
    library.hz_read_goal.restype = ct.c_int
    library.hz_write_status.argtypes = [ct.POINTER(ct.c_uint8)] + [ct.c_uint32] * 3
    library.hz_write_status.restype = None
    return library


def encode_goal(goal: Goal) -> bytes:
    """Frame fields explicitly. Semantic checks belong to the C controller."""
    payload = _GOAL.pack(goal.boot, goal.session, goal.sequence, goal.echo_us, goal.model,
                         goal.mode, goal.forward, goal.yaw, goal.height)
    packet = _GOAL_HEADER + payload
    return packet + _CRC.pack(crc_hqx(packet[2:], 0xffff))


def _advances(new, old):
    return old is None or 0 < ((new - old) & _MASK) < (1 << 31)


class MockLink:
    """One pair of stream decoders per boot. Exhaust each iterator before the next feed."""

    def __init__(self, boot=1):
        if type(boot) is not int or not 0 < boot <= _MASK:
            raise ValueError('Expected a nonzero 32-bit boot ID')
        self.boot = boot
        self._lib = _build()
        self._goals = _Reader()
        self._status = deque(maxlen=STATUS_BYTES)
        self._sent = 0
        self._last_seq = self._last_tick = None

    def feed_goals(self, data: bytes):
        """Yield every complete Goal in order. Deliver each once to hz_step."""
        goal = Goal()
        for byte in data:
            if self._lib.hz_read_goal(self._goals, byte, goal):
                yield goal
                goal = Goal()

    def encode_status(self, status: Status) -> bytes:
        """C packs MCU fields only. Host receipt time stays local."""
        if (type(status.boot) is not int or not 0 < status.boot <= _MASK or
                type(status.tick_us) is not int or not 0 <= status.tick_us <= _MASK):
            raise ValueError('Invalid status boot ID or tick')
        self._sent = (self._sent + 1) & _MASK
        packet = (ct.c_uint8 * STATUS_BYTES)()
        self._lib.hz_write_status(packet, status.boot, status.tick_us, self._sent)
        return bytes(packet)

    def feed_status(self, data: bytes, received_ns: int):
        """Stamp completed records at receipt. Reject stale counters or the wrong boot."""
        if type(received_ns) is not int or received_ns < 0:
            raise ValueError('Expected host monotonic nanoseconds')
        for byte in data:
            self._status.append(byte)
            if len(self._status) < STATUS_BYTES or self._status[0] != _STATUS_HEADER[0]:
                continue
            packet = bytes(self._status)
            if (not packet.startswith(_STATUS_HEADER) or
                    _CRC.unpack(packet[-2:])[0] != crc_hqx(packet[2:-2], 0xffff)):
                continue
            self._status.clear()
            boot, tick, seq = _STATUS.unpack(packet[5:-2])
            if (boot == self.boot and _advances(seq, self._last_seq)
                    and _advances(tick, self._last_tick)):
                self._last_seq, self._last_tick = seq, tick
                yield Status(boot, tick, received_ns)

    def roundtrip_goal(self, goal: Goal | None) -> Goal | None:
        if goal is None:
            return None
        return next(self.feed_goals(encode_goal(goal)), None)

    def roundtrip_status(self, status: Status | None) -> Status | None:
        if status is None:
            return None
        return next(self.feed_status(self.encode_status(status), status.received_ns), None)
