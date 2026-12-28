"""python -B test_guarded_link.py exercises a bounded-lifetime offline B2 mailbox.
The source retains extended MCU time in microseconds for each simulated record.
Only normal v1 bytes cross the mock decoders. No device, queue driver or authentication.
"""
from dataclasses import dataclass

from bridge import Goal
from mock_link import GOAL_BYTES, MockLink, encode_goal
from operator_input import Status

MASK = (1 << 32) - 1
MAX_AGE_US = 35_000  # Match base.c's echo limit, using unwrapped time here.


@dataclass(frozen=True)
class Envelope:
    """Simulator metadata recorded at source. Never reconstruct it from received bytes."""
    status_us: int
    data: bytes


class GuardedLink:
    """One latest status and one goal per echo, per boot. A new status supersedes both."""
    def __init__(self, boot=1):
        self._link = MockLink(boot)
        self._last_status = self._last_rx = -1
        self._available = self._pending = None

    def roundtrip_status(self, status: Status | None, *, sent_us=None):
        """Use the full status issue tick, or specify sent_us when tick_us is wrapped."""
        self._available = self._pending = None
        if status is None:
            return None
        issued = status.tick_us if sent_us is None else sent_us
        if (type(issued) is not int or issued <= self._last_status or
                type(status.tick_us) is not int or status.tick_us not in (issued, issued & MASK)):
            return None
        raw = Status(status.boot, issued & MASK, status.received_ns)
        decoded = self._link.roundtrip_status(raw)
        if decoded is not None:
            self._last_status = self._available = issued
        return decoded

    def capture(self, goal: Goal | None):
        """Enqueue immediately at goal creation. Delay the envelope, never the raw goal."""
        if goal is None or self._available is None:
            return None
        issued, self._available = self._available, None
        if goal.boot != self._link.boot or goal.echo_us != issued & MASK:
            return None
        self._pending = issued
        return Envelope(issued, encode_goal(goal))

    def receive(self, envelope: Envelope | None, *, now_us: int):
        """Deliver at most once. Missing or rejected records do not renew the command lease."""
        if type(now_us) is not int or now_us < 0 or now_us < self._last_rx:
            self._available = self._pending = None
            raise ValueError('Expected monotonic extended MCU time in microseconds')
        self._last_rx = now_us
        if envelope is None or self._pending is None or envelope.status_us != self._pending:
            return None
        issued, self._pending = self._pending, None
        if not 0 <= now_us-issued <= MAX_AGE_US or len(envelope.data) != GOAL_BYTES:
            return None
        goal = next(self._link.feed_goals(envelope.data), None)
        if goal is None or goal.boot != self._link.boot or goal.echo_us != issued & MASK:
            return None
        return goal

    def roundtrip_goal(self, goal: Goal | None, *, now_us: int):
        """Convenience path for the one-tick simulations."""
        return self.receive(self.capture(goal), now_us=now_us)
