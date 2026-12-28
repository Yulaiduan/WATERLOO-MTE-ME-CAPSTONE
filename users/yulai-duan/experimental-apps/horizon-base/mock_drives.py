"""Offline HORIZON B1 mock. Run python -B test_mock_drives.py for replay.
MockDrives.step maps eight virtual shaft reports (rad, rad/s, uint32 us) to a
fresh bridge.Sample (rad, rad/s, m/s). No device I/O, bus protocol or actuator.
"""
from dataclasses import dataclass
import json

from bridge import Goal, Sample
from operator_input import Status

CORNERS = ('FL', 'FR', 'RL', 'RR')
CHANNELS = tuple(f'{kind}.{leg}' for kind in ('hip', 'wheel') for leg in CORNERS)
MASK = 0xffffffff
MAX_AGE_US = 5000  # Mirrors the experimental base.c encoder check.


def _u32(x):
    return type(x) is int and 0 <= x <= MASK


def _finite(x):
    return type(x) in (float, int) and -float('inf') < x < float('inf')


@dataclass(frozen=True)
class Calibration:
    """One corner. Ratios are shaft radians per output radian, zero at hip q=0."""
    hip_sign: int = 1
    wheel_sign: int = 1
    hip_zero_rad: float = 0.
    hip_ratio: float = 1.
    wheel_ratio: float = 1.
    radius_m: float = .15  # Experimental V4 sim/plant.py radius.

    def __post_init__(self):
        if any(type(sign) is not int or sign not in (-1, 1)
               for sign in (self.hip_sign, self.wheel_sign)):
            raise ValueError('Encoder signs must be +1 or -1')
        if not _finite(self.hip_zero_rad) or not all(
                _finite(v) and v > 0 for v in (self.hip_ratio, self.wheel_ratio, self.radius_m)):
            raise ValueError('Check encoder zero, reductions and radius')


@dataclass(frozen=True)
class Frame:
    """One channel at a common capture sequence. Timestamps use the MCU clock."""
    channel: str
    boot: int
    sequence: int
    stamp_us: int
    rate_rad_s: float
    position_rad: float | None = None  # Hip only
    ok: bool = True
    fault: bool = False


class MockDrives:
    """Use one instance per boot. A fault or boot mismatch latches until reset.

    Sample.encoder_id is the expected batch sequence supplied by the simulator.
    A missing or invalid channel invalidates the entire batch. The C controller
    independently handles fresh samples, neutral re-entry and session checks.
    """

    def __init__(self, boot=1, calibration=None):
        if not _u32(boot) or not boot:
            raise ValueError('Boot ID must be a nonzero uint32')
        if calibration is None:
            calibration = {leg: Calibration() for leg in CORNERS}
        if set(calibration) != set(CORNERS) or not all(
                isinstance(c, Calibration) for c in calibration.values()):
            raise ValueError('Provide one calibration per FL, FR, RL, RR')
        self.cal = tuple(calibration[leg] for leg in CORNERS)
        self.boot = boot
        self._last = None
        self._stamps = {}
        self._fault = False
        self.reason = 'initial'

    def frames(self, obs: Sample):
        """Synthesize shaft signals from fixture truth. Replace individual frames to inject faults."""
        shared = dict(boot=self.boot, sequence=obs.encoder_id, stamp_us=obs.encoder_time,
                      ok=obs.encoders_ok == 1, fault=bool(obs.fault))
        hips, wheels = [], []
        for i, c in enumerate(self.cal):
            scale = c.hip_sign * c.hip_ratio
            hips.append(Frame(CHANNELS[i], rate_rad_s=obs.dq[i] * scale,
                              position_rad=c.hip_zero_rad + obs.q[i] * scale, **shared))
            wheels.append(Frame(CHANNELS[4+i], rate_rad_s=obs.wheels[i] * c.wheel_sign
                                * c.wheel_ratio / c.radius_m, **shared))
        return tuple(hips + wheels)

    def step(self, obs: Sample, frames=None) -> Sample:
        """Return a copy. Invalid encoder data carry no usable values or partial updates."""
        batch = self.frames(obs) if frames is None else tuple(frames)
        out = Sample.from_buffer_copy(obs)
        out.encoders_ok = 0
        out.q[:] = out.dq[:] = out.wheels[:] = (0.,) * 4

        def reject(why):
            self.reason = why
            return out

        # Evaluate explicit drive faults even on incomplete batches.
        if obs.fault or any(isinstance(f, Frame) and
                            (f.fault is True or (_u32(f.boot) and f.boot != self.boot))
                            for f in batch):
            self._fault = True
        if self._fault:
            out.fault = 1
            return reject('drive_fault')

        seq = obs.encoder_id
        if self._last is not None:
            delta = (seq - self._last) & MASK
            if delta == 0 or delta >= 1 << 31:
                return reject('duplicate_or_old_batch')
            self._last = seq  # Recover after the missing cycle, never replay it.
            if delta != 1:
                return reject('sequence_gap')
        self._last = seq

        if obs.encoders_ok != 1 or len(batch) != len(CHANNELS):
            return reject('incomplete')
        readings = {}
        oldest_age = 0
        for f in batch:
            if (not isinstance(f, Frame) or type(f.channel) is not str
                    or f.channel not in CHANNELS or f.channel in readings):
                return reject('channel')
            if (not _u32(f.boot) or not _u32(f.sequence) or f.sequence != seq
                    or not _u32(f.stamp_us) or f.ok is not True or f.fault is not False
                    or not _finite(f.rate_rad_s)):
                return reject('invalid_frame')
            age = (obs.now - f.stamp_us) & MASK
            previous = self._stamps.get(f.channel)
            if age > MAX_AGE_US or (previous is not None and
                                    not 0 < ((f.stamp_us - previous) & MASK) < (1 << 31)):
                return reject('timestamp')
            oldest_age = max(oldest_age, age)
            readings[f.channel] = f

        q, dq, wheels = [], [], []
        for i, c in enumerate(self.cal):
            hip, wheel = readings[CHANNELS[i]], readings[CHANNELS[4+i]]
            if not _finite(hip.position_rad) or wheel.position_rad is not None:
                return reject('position')
            q.append(c.hip_sign * (hip.position_rad - c.hip_zero_rad) / c.hip_ratio)
            dq.append(c.hip_sign * hip.rate_rad_s / c.hip_ratio)
            wheels.append(c.wheel_sign * wheel.rate_rad_s * c.radius_m / c.wheel_ratio)
            # Same provisional limits as base.c, before narrowing to C floats.
            if not (2.09439 <= q[-1] <= 3.14160 and abs(dq[-1]) <= 32 and abs(wheels[-1]) <= 8):
                return reject('range')

        out.q[:], out.dq[:], out.wheels[:] = q, dq, wheels
        out.encoder_time = (obs.now - oldest_age) & MASK
        out.encoders_ok = 1
        self._stamps = {channel: f.stamp_us for channel, f in readings.items()}
        self.reason = 'ok'
        return out


def roundtrip_status(status: Status | None) -> Status | None:
    """Replay named fields. received_ns is assigned locally at host receipt."""
    if status is None:
        return None
    record = dict(boot=status.boot, tick_us=status.tick_us)
    return Status(**json.loads(json.dumps(record)), received_ns=status.received_ns)


def roundtrip_goal(goal: Goal | None) -> Goal | None:
    """Clone a local intent via named values. C still checks the session and bounds."""
    if goal is None:
        return None
    record = dict(boot=goal.boot, session=goal.session, sequence=goal.sequence,
                  echo_us=goal.echo_us, model=goal.model, mode=goal.mode,
                  forward=goal.forward, yaw=goal.yaw, height=goal.height)
    return Goal(**json.loads(json.dumps(record, allow_nan=False)))
