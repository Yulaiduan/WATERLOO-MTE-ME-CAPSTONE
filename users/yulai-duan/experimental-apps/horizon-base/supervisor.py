"""Log-only C supervisor for offline SI replays, using injected MCU microseconds.
Run python -B test_supervisor.py. Returned Decision objects are event snapshots.
A separate watchdog invocation models time passing without controller dispatch.
"""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile

from bridge import Decision, Goal, Sample, U, types
from shadow_scheduler import _Scheduler, Record


class _Supervisor(ct.Structure):
    _fields_ = [('scheduler', _Scheduler), ('published', Decision)] + types(
        'clock_us imu_us encoder_us have_capture enabled pending serial guard_periods', U)


@lru_cache(maxsize=1)
def _build():
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'supervisor.so'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                        '-fPIC', '-shared', str(here / 'base.c'),
                        str(here / 'shadow_scheduler.c'), str(here / 'supervisor.c'),
                        '-lm', '-o', str(path)], check=True)
        lib = ct.CDLL(str(path))
    if ct.sizeof(_Supervisor) != 260:
        raise RuntimeError("Unexpected F2 host layout")
    ptr, ticket = ct.POINTER(_Supervisor), ct.c_uint64
    lib.hz_supervisor_boot.argtypes = [ptr, U, U, U]
    lib.hz_supervisor_boot.restype = ct.c_int
    lib.hz_supervisor_watchdog.argtypes = [ptr, U]
    lib.hz_supervisor_watchdog.restype = None
    lib.hz_supervisor_begin.argtypes = [ptr, U, ct.POINTER(Sample), ct.POINTER(Goal)]
    lib.hz_supervisor_begin.restype = ticket
    lib.hz_supervisor_finish.argtypes = [ptr, ticket, U]
    lib.hz_supervisor_finish.restype = None
    lib.hz_shadow_due.argtypes = [ct.POINTER(_Scheduler), U]
    lib.hz_shadow_due.restype = ct.c_int
    return lib


class Supervisor:
    """Serial synthetic events. Only the published snapshot can feed MuJoCo."""

    def __init__(self, boot=1, *, first_us=0, guard_periods=0):
        if type(guard_periods) is not int or guard_periods not in (0, 1, 2):
            raise ValueError("Expected a guard of 0, 1 or 2 periods")
        self._guard = guard_periods
        self._lib = _build()
        self._s = _Supervisor()
        self.reboot(boot, first_us=first_us)

    def reboot(self, boot, *, first_us=0):
        # Even a bad reset request invalidates the previous publication.
        candidate = boot if type(boot) is int and 0 < boot <= 0xffffffff else 0
        if not self._lib.hz_supervisor_boot(ct.byref(self._s), candidate, first_us, self._guard):
            raise ValueError('Expected a strictly increasing nonzero 32-bit boot ID')

    @property
    def state(self):
        return self._s.scheduler.core

    @property
    def last(self):
        """Raw scheduler diagnostics. Its decision precedes publication checks."""
        return Record.from_buffer_copy(self._s.scheduler.last)

    @property
    def published(self):
        return Decision.from_buffer_copy(self._s.published)

    @property
    def next_us(self):
        return self._s.scheduler.next_us

    def due(self, now_us):
        return bool(self._lib.hz_shadow_due(ct.byref(self._s.scheduler), now_us))

    def watchdog(self, now_us):
        self._lib.hz_supervisor_watchdog(ct.byref(self._s), now_us)
        return self.published

    def begin(self, sample, goal=None, *, now_us=None):
        if now_us is None:
            if sample is None:
                raise ValueError('Missing sample needs an independent clock')
            now_us = sample.now
        return self._lib.hz_supervisor_begin(ct.byref(self._s), now_us, sample, goal)

    def finish(self, ticket, now_us):
        if type(ticket) is not int or not 0 < ticket <= 0xffffffffffffffff:
            ticket = 0
        self._lib.hz_supervisor_finish(ct.byref(self._s), ticket, now_us)
        return self.published

    def step(self, sample, goal=None, *, now_us=None, finished_us=None):
        """Convenience replay. Missing finish time models zero compute delay."""
        ticket = self.begin(sample, goal, now_us=now_us)
        if not ticket:
            return self.published
        return self.finish(ticket, self.last.started_us if finished_us is None else finished_us)
