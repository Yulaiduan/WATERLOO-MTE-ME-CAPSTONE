"""Offline 0x2A stream selector. Run python -B test_imu_selector.py.
Inputs are decoded Q14 xyzw, Q10 rad/s, local microseconds and two counters.
Output is a copy of bridge.Sample in sensor axes. No device, bus or mounting inference.
"""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile

from bridge import Sample, U


class Report(ct.Structure):
    _fields_ = [('end_us', U), ('count', ct.c_uint16), ('packet', ct.c_uint8),
                ('valid', ct.c_uint8), ('xyzw', ct.c_int16*4), ('gyro', ct.c_int16*3)]


class _Selector(ct.Structure):
    _fields_ = [('latest', Report), ('issued', U), ('faults', U), ('superseded', U),
                ('seen', ct.c_uint8), ('pending', ct.c_uint8), ('paired', ct.c_uint8),
                ('bad', ct.c_uint8)]


@lru_cache(maxsize=1)
def _build():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/'selector.so'
        subprocess.run(['cc', '-std=c11', '-O2', '-shared', '-fPIC', '-Wall', '-Wextra',
                        '-Werror', str(Path(__file__).with_suffix('.c')), '-o', str(out)], check=True)
        lib = ct.CDLL(str(out))
    state = ct.POINTER(_Selector)
    lib.hz_imu_reset.argtypes = [state]
    lib.hz_imu_push.argtypes = [state, ct.POINTER(Report)]
    lib.hz_imu_take.argtypes = [state, ct.POINTER(Sample)]
    lib.hz_imu_reset.restype = lib.hz_imu_take.restype = lib.hz_imu_push.restype = None
    return lib


class Selector:
    """Push each decoded report in receive order. Take once per local control tick."""
    def __init__(self):
        self.lib = _build()
        self.stats = _Selector()
        self.lib.hz_imu_reset(ct.byref(self.stats))

    def push(self, report):
        self.lib.hz_imu_push(ct.byref(self.stats), ct.byref(report))

    def take(self, frame):
        out = Sample.from_buffer_copy(frame)
        self.lib.hz_imu_take(ct.byref(self.stats), ct.byref(out))
        return out
