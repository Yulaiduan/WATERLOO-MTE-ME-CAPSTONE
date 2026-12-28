"""python -B bus_timing.py prints a synthetic eight-drive CAN FD polling screen.
Inputs are MCU-local microseconds and B1 frames. Output is JSON with durations,
late batches and the oldest sample age. No driver, device access or timing claim.
"""
from dataclasses import dataclass, replace
import json
from random import Random

from bridge import Sample
from mock_drives import CHANNELS, MASK, MAX_AGE_US, MockDrives

# Tenths of a microsecond. Planning inputs from the team's 32/24 byte DLC
# example at 1/5 Mbit/s, including intermission. No error frames modeled.
REQUEST = 1288
REPLY = 1128
N = len(CHANNELS)


@dataclass(frozen=True)
class Sweep:
    budget_us: int
    start: tuple[int, ...]     # first attempt, in tenths of a us from sweep start
    finish: tuple[int, ...]    # last reply, same units

    @property
    def elapsed_us(self):
        return max(self.finish) / 10

    def frames(self, drives: MockDrives, obs: Sample):
        """Deliver only on-time reports. Preserve older source stamps and flags."""
        # Round capture toward the past. Even a retry cannot refresh an old sample.
        source_age = (obs.now - obs.encoder_time) & MASK
        reports = []
        for frame, start, finish in zip(drives.frames(obs), self.start, self.finish, strict=True):
            if finish <= self.budget_us * 10:
                age = max(source_age, self.budget_us - start // 10)
                reports.append(replace(frame, stamp_us=(obs.now - age) & MASK))
        return tuple(reports)


def schedule(*, buses=2, budget_us=2000, turnaround_us=(100,)*N, retries=(0,)*N):
    """Plan one independent sweep ending at obs.now. Hips precede wheels in B1 order.

    Each bus serializes its own request, turnaround and reply. A retry consumes
    another whole transaction. Incomplete sweeps never supply cached replies.
    """
    if type(buses) is not int or buses not in (1, 2):
        raise ValueError('Expected one bus or two independent buses')
    if type(budget_us) is not int or not 0 < budget_us <= MAX_AGE_US:
        raise ValueError('Polling budget must fit the B1 encoder age gate')
    for values in (turnaround_us, retries):
        if len(values) != N or any(type(x) is not int or x < 0 for x in values):
            raise ValueError('Expected eight nonnegative integer inputs')
    clocks = [0] * buses
    starts, ends = [], []
    for i, (delay, retry) in enumerate(zip(turnaround_us, retries, strict=True)):
        bus = i // (N // buses)
        starts.append(clocks[bus])
        clocks[bus] += (1 + retry) * (REQUEST + 10*delay + REPLY)
        ends.append(clocks[bus])
    return Sweep(budget_us, tuple(starts), tuple(ends))


def screen(buses, budget_us, *, retry=False, seed=7, cycles=1000):
    """Independent 200 Hz timing trials, with no inter-cycle traffic backlog."""
    rng, drives = Random(seed), MockDrives()
    failures = 0
    durations, ages = [], []
    for tick in range(cycles):
        delays = tuple(rng.randint(50, 150) for _ in CHANNELS)
        plan = schedule(buses=buses, budget_us=budget_us, turnaround_us=delays,
                        retries=(0,)*(N-1) + (int(retry),))
        now = tick * 5000
        obs = Sample(now=now, encoder_id=tick, encoder_time=now, encoders_ok=1)
        obs.q[:] = (2.6,)*4
        out = drives.step(obs, plan.frames(drives, obs))
        durations.append(plan.elapsed_us)
        if out.encoders_ok:
            ages.append((now-out.encoder_time) & MASK)
        else:
            failures += 1
    return dict(buses=buses, budget_us=budget_us, retry_last=retry, cycles=cycles, seed=seed,
                incomplete=failures, peak_us=max(durations), oldest_us=max(ages, default=None))


if __name__ == '__main__':
    print(json.dumps([screen(n, budget, retry=retry) for n in (1, 2)
                      for budget in (2000, 4000) for retry in (False, True)], indent=2))
