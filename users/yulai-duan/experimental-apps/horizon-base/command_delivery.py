"""Causal two-bus delivery model for python -B system_replay.py --delivery.

Fixed 5 ms reads, modeled microsecond delays, virtual joint angles (rad), rates
(rad/s) and wheel speeds (m/s). Return aggregate timings and a substep enable
for V4. No real bus, atomic drive commit, watchdog hardware or stop model.
"""
from dataclasses import dataclass

from bridge import Decision, LOCKED, REASONS, Sample
from bus_timing import N, REQUEST
from release_control import MAX_GAP_US, PERIOD_US, POLL_US
from send_timing import BATCH, LEASE_US, Publication, gate
from sim.plant import RADIUS

SCENARIOS = ('nominal', 'wait_400', 'wait_685', 'arbitration', 'partial',
             'silence', 'stall', 'restart')
FAULT_TICK = 220
PER_BUS = N // 2


@dataclass(frozen=True)
class Batch:
    # Times below are tenths of a microsecond. Count only completed frames.
    ends: tuple
    fault: str | None

    @property
    def last(self):
        return max(self.ends) if self.ends else None


def transmit(p, *, wait_us=0, wheel_pause_us=0, drop_last=False):
    """Reserve both buses at grant. Check again after an unexpected mid-batch wait.

    The wheel bus may be blocked between frames 2 and 3. The hip bus continues.
    A missing final wheel frame is discovered at its expected completion.
    """
    if any(type(n) is not int or n < 0 for n in (wait_us, wheel_pause_us)):
        raise ValueError('Expected nonnegative integer delays in us')
    if p.ready < p.read or max(p.imu, p.encoder) > p.read:
        raise ValueError('Check capture, read and publication order')
    start = 10*(p.ready + wait_us)
    poll = 10*(p.read + POLL_US)

    def check(at, remaining):
        end = at + remaining
        if why := gate(p, at):
            return 'start_' + why
        if why := gate(p, end):
            return 'last_' + why
        if end > poll:
            return 'poll_overlap'
        return None

    if fault := check(start, BATCH):
        return Batch((), fault)
    hips = tuple(start + i*REQUEST for i in range(1, PER_BUS+1))
    wheels = hips[:2]
    # No knowledge of this interruption at admission. Recheck the remaining
    # reservation only when arbitration returns the bus to the sender.
    grant = wheels[-1] + 10*wheel_pause_us
    if fault := check(grant, (PER_BUS-2)*REQUEST):
        return Batch(hips + wheels, 'partial_' + fault)
    wheels += tuple(grant + i*REQUEST for i in range(1, PER_BUS-1))
    if drop_last:
        return Batch(hips + wheels[:-1], 'partial_missing')
    return Batch(hips + wheels, None)


class Delivery:
    """One boot/session per trial. A transport failure latches independently of C."""

    def __init__(self, scenario):
        if scenario not in SCENARIOS:
            raise ValueError('Unknown delivery experiment')
        self.scenario = scenario
        self.capture = self.commit = self.deadline = None
        self.withdraw_us = 0
        self.first_failure = self.timeout = self.timer_lock = None
        self.completed = self.frames = self.attempts = 0
        self.peak_imu = self.peak_encoder = self.first_apply = None

    def substep(self, sim, index):
        """Latch real fixture state at +2 ms. Never apply a batch before its end."""
        offset = index * round(sim.dt * 1e6)
        now = sim.tick * PERIOD_US + offset
        if offset == POLL_US:
            self.capture = Sample(now=now + POLL_US, encoder_time=now,
                                  encoder_id=sim.tick+1, encoders_ok=1)
            self.capture.q[:] = sim.d.qpos[sim.hq]
            self.capture.dq[:] = sim.d.qvel[sim.h]
            self.capture.wheels[:] = sim.spin()*RADIUS
        self._advance(10*now)
        enabled = self.commit is not None and self.commit <= 10*now and now < self.withdraw_us
        if enabled and self.first_apply is None:
            self.first_apply = now
        return enabled

    def packets(self, sweep, drives, frame):
        # Consume the last completed poll once. Never synthesize boot history
        # or replace its data with the state at the current controller tick.
        capture, self.capture = self.capture, None
        if capture is None or capture.now > frame.now:
            return []
        return list(sweep.frames(drives, capture))

    def _advance(self, at):
        # A separate hypothetical endpoint timer. Expiry wins a tie, and no
        # partial frame, new read or C publication can refresh its deadline.
        if self.deadline is not None and at >= self.deadline:
            self.timeout, self.deadline = self.deadline, None
            self.commit = None

    def _block(self, now, cause, reason, frames=0):
        if self.first_failure is None:
            self.first_failure = dict(read_us=now, cause=cause, frames=frames, reason=reason)
        return Decision(mode=LOCKED, reason=REASONS.index(self.first_failure['reason']))

    def step(self, control, obs, goal, runtime):
        """Process one read slot. The next report time is never consulted."""
        now = obs.now
        fault_at = FAULT_TICK * PERIOD_US
        self.commit = None
        self._advance(10*now)
        if self.scenario == 'silence' and now >= fault_at:
            # The final read was one period ago. The timer keeps running
            # even though there is no new release or completed calculation.
            lock_at = fault_at - PERIOD_US + MAX_GAP_US + 1
            if self.timer_lock is None and now >= lock_at:
                if control.watchdog(lock_at).mode == LOCKED:
                    self.timer_lock = lock_at
            result = control.watchdog(now)
            if result.valid:
                raise RuntimeError('Publication survived IMU silence')
            return self._block(fault_at, 'silence', 'imu')

        if self.scenario == 'stall' and now >= fault_at:
            if now == fault_at:
                control.begin(obs, goal)
            elif control.watchdog(now).mode == LOCKED and self.timer_lock is None:
                self.timer_lock = now
            return self._block(fault_at, 'stall', 'cycle')

        result = control.step(obs, goal, finished_us=now+runtime)
        if self.first_failure:
            return self._block(now, 'latched', 'state')
        if not result.valid:
            return result
        if self.timeout is not None:
            return self._block(now, 'timeout', 'drive_fault')
        self.attempts += 1
        fault = self.scenario if now == fault_at else None
        if fault == 'restart':
            # Reboot after C completion, before grant. The old token is void.
            control.reboot(control.state.boot+1, first_us=now+PERIOD_US)
            return self._block(now, fault, 'state')
        expiry = min(now+PERIOD_US, control.state.accepted+LEASE_US)
        p = Publication(now, now+runtime, expiry, obs.imu_time, obs.encoder_time)
        wait = 400 if self.scenario == 'wait_400' else 685 if fault == 'wait_685' else 0
        batch = transmit(p, wait_us=wait, wheel_pause_us=800 if fault == 'arbitration' else 0,
                         drop_last=fault == 'partial')
        self.frames += len(batch.ends)
        if batch.fault:
            return self._block(now, batch.fault, 'drive_fault', len(batch.ends))
        self._advance(batch.last)
        if self.timeout is not None:
            return self._block(now, 'timeout', 'drive_fault', len(batch.ends))
        self.completed += 1
        self.commit = batch.last
        self.withdraw_us = expiry
        self.deadline = batch.last + 10*MAX_GAP_US
        self.peak_imu = max(self.peak_imu or 0, batch.last-10*p.imu)
        self.peak_encoder = max(self.peak_encoder or 0, batch.last-10*p.encoder)
        return result

    def summary(self):
        return dict(scenario=self.scenario, attempts=self.attempts,
                    completed=self.completed, frames=self.frames,
                    max_imu_us=None if self.peak_imu is None else self.peak_imu/10,
                    max_encoder_us=None if self.peak_encoder is None else self.peak_encoder/10,
                    first_apply_us=self.first_apply, failure=self.first_failure,
                    timer_lock_us=self.timer_lock,
                    endpoint_timeout_us=None if self.timeout is None else self.timeout/10)
