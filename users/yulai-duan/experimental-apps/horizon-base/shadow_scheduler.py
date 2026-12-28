"""Run the motor-off test scheduler with a synthetic MCU clock in microseconds.

Use python -B test_shadow_scheduler.py. ShadowLoop returns logged decisions in SI
units. Optional completion timestamps are injected, never board measurements.
"""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile

from bridge import Core, Decision, Goal, Sample, U, types


class Record(ct.Structure):
    _fields_ = types('due_us started_us skipped timed runtime_us deadline_missed', U) + [
        ('decision', Decision)]


class _Scheduler(ct.Structure):
    _fields_ = [('core', Core), ('next_us', U), ('last', Record)]


@lru_cache(maxsize=1)
def _build():
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'shadow.so'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                        '-fPIC', '-shared', str(here / 'base.c'),
                        str(here / 'shadow_scheduler.c'), '-lm', '-o', str(path)], check=True)
        lib = ct.CDLL(str(path))
    state = ct.POINTER(_Scheduler)
    lib.hz_shadow_reset.argtypes = [state, U, U]
    lib.hz_shadow_due.argtypes = [state, U]
    lib.hz_shadow_tick.argtypes = [state, U, ct.POINTER(Sample), ct.POINTER(Goal)]
    lib.hz_shadow_finish.argtypes = [state, U]
    lib.hz_shadow_reset.restype = lib.hz_shadow_tick.restype = lib.hz_shadow_finish.restype = None
    lib.hz_shadow_due.restype = ct.c_int
    return lib


class ShadowLoop:
    """One log-only loop per simulated boot. Consume last before the next tick."""

    def __init__(self, boot=1, *, first_us=None):
        if not 0 < boot <= 0xffffffff:
            raise ValueError('Expected a nonzero 32-bit boot ID')
        self._lib = _build()
        self._s = _Scheduler()
        self._lib.hz_shadow_reset(ct.byref(self._s), boot, first_us or 0)
        self._start_on_input = first_us is None
        self.last = None

    @property
    def state(self):
        return self._s.core

    @property
    def next_us(self):
        return None if self._start_on_input else self._s.next_us

    def due(self, now_us):
        """In a polling loop, check this before consuming feedback or a goal."""
        return self._start_on_input or bool(self._lib.hz_shadow_due(ct.byref(self._s), now_us))

    def step(self, sample, goal=None, *, now_us=None, finished_us=None):
        """Inject one timer event, including early or late interrupts in fault tests."""
        if now_us is None:
            if sample is None:
                raise ValueError('Missing feedback requires an independent clock')
            now_us = sample.now
        if self._start_on_input:
            self._s.next_us = now_us
            self._start_on_input = False
        self._lib.hz_shadow_tick(ct.byref(self._s), now_us, sample, goal)
        if finished_us is not None:
            self._lib.hz_shadow_finish(ct.byref(self._s), finished_us)
        self.last = Record.from_buffer_copy(self._s.last)
        return self.last.decision
