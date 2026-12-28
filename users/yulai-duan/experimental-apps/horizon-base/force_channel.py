"""Offline four-plate experiment. Run python -B test_force_channel.py.
Input is vertical force in N at 1 kHz on a local µs clock. A 200 Hz poll
returns four low/loaded/unknown classifications. Illustrative faults and
limits only. No contact labels, actuator interface or hardware calibration.
"""
from collections import deque
from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Packet:
    stamp_us: int
    newtons: float


class Monitor:
    """One receiver per plate. The transport releases packets in arrival order."""

    def __init__(self):
        self.last = None
        self.since_us = None
        self.invalid = False

    def receive(self, packet, now_us):
        stamp = packet.stamp_us
        if (type(stamp) is not int or not 0 <= stamp <= now_us
                or not math.isfinite(packet.newtons)
                or (self.last is not None and stamp <= self.last.stamp_us)):
            self.invalid = True
            return
        if self.last is None or packet.newtons != self.last.newtons:
            self.since_us = stamp
        self.last = packet

    def classify(self, now_us, threshold_N):
        # Reserve the full 2 ms downstream budget when checking the age
        # limit, even if the current virtual bus takes less than 2 ms.
        p = self.last
        if (self.invalid or p is None or not 0 < threshold_N < math.inf
                or not 0 <= now_us - p.stamp_us <= 3000
                or p.stamp_us - self.since_us >= 10000):
            return 'unknown'
        return 'low' if p.newtons <= threshold_N else 'loaded'


@dataclass(frozen=True)
class Profile:
    """Change one sensor. The comparison threshold applies to all four."""
    delay_us: int = 1000
    noise_N: float = 1.
    bias_N: float = 0.
    fault: str | None = None
    threshold_N: float = 10.

    def __post_init__(self):
        if (type(self.delay_us) is not int or self.delay_us <= 0
                or self.fault not in (None, 'drop', 'stuck', 'repeat')
                or not np.isfinite([self.noise_N, self.bias_N, self.threshold_N]).all()
                or self.noise_N < 0 or self.threshold_N <= 0):
            raise ValueError('Invalid force profile')


class Plates:
    """Generate quantized, time-stamped, delayed plate readings on a 1 ms grid."""

    def __init__(self, corner, profile=Profile(), *, start_us=300000, seed=7):
        if type(start_us) is not int or start_us < 1000:
            raise ValueError("Need a sample before fault injection")
        if type(corner) is not int or not 0 <= corner < 4:
            raise ValueError('Expected a single corner index')
        self.corner, self.profile, self.start_us = corner, profile, start_us
        self.receivers = [Monitor() for _ in range(4)]
        self.pending = [deque() for _ in range(4)]
        self.rng = np.random.default_rng(seed)
        self.next_us = 0
        self.previous = self.filtered = self.held = None

    def sample(self, stamp_us, loads_N):
        forces = np.asarray(loads_N, dtype=float)
        if (type(stamp_us) is not int or stamp_us != self.next_us
                or forces.shape != (4,) or not np.isfinite(forces).all()):
            raise ValueError('Need four finite vertical reactions every millisecond')
        self.next_us += 1000
        if self.previous is None:
            self.filtered = forces.copy()
        else:
            # 1 ms time constant, zero-order hold over the *previous* ms.
            self.filtered += -math.expm1(-1.) * (self.previous - self.filtered)
        self.previous = forces.copy()
        for i, noise in enumerate(self.rng.standard_normal(4)):
            p = self.profile if i == self.corner else NOMINAL
            value = round(float(self.filtered[i] + p.bias_N + p.noise_N * noise), 1)
            packet = Packet(stamp_us, value)
            if i == self.corner and self.start_us <= stamp_us < self.start_us + 400000:
                if p.fault == 'drop':
                    continue
                if p.fault == 'stuck':
                    packet = Packet(stamp_us, self.held.newtons)
                elif p.fault == 'repeat':
                    packet = self.held
            elif i == self.corner:
                self.held = packet
            self.pending[i].append((stamp_us + p.delay_us, packet))

    def poll(self, now_us):
        states = []
        for queue, receiver in zip(self.pending, self.receivers):
            while queue and queue[0][0] <= now_us:
                arrival, packet = queue.popleft()
                receiver.receive(packet, arrival)
            states.append(receiver.classify(now_us, self.profile.threshold_N))
        return tuple(states)


NOMINAL = Profile()
