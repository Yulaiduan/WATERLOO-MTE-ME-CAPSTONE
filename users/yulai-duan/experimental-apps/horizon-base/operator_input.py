"""Motor-off mapper from normalized operator input to a proposed 25 Hz intent.
python -B tests.py checks connection loss, neutral start and deadman release.
The device driver must supply a real sample counter and host-local receipt timestamp.
This layer has no USB, radio, port or motor access.
"""
from dataclasses import dataclass
from math import isfinite
from bridge import command, OPEN, HOLD, RELEASE


@dataclass(frozen=True)
class Stick:
    source_id: int
    received_ns: int
    held: bool
    forward: float
    left: float
    raise_body: float


@dataclass(frozen=True)
class Status:
    boot: int
    tick_us: int
    received_ns: int


class Operator:
    """One explicit session. Start with neutral, then press and hold to move.
    New input is required every publish. A fault ends the session.
    """
    def __init__(self,boot,session):
        if not 0<boot<=0xffffffff or not 0<session<=0xffffffff:
            raise ValueError('Expected nonzero 32-bit session identifiers')
        self.boot=boot
        self.session=session
        self.previous=-1
        self.seq=0
        self.closed=False

    def read(self,now_ns,status,stick):
        if self.closed:
            return None
        if (status is None or self.boot!=status.boot or
            not 0<=now_ns-status.received_ns<=35_000_000):
            # No usable local echo. Do not mint one. The independent MCU lease runs out.
            self.closed=True
            return None
        self.seq+=1
        if self.seq>0xffffffff:
            self.closed=True
            return None
        good=(stick is not None and stick.source_id>self.previous and
              0<=now_ns-stick.received_ns<=40_000_000 and type(stick.held) is bool)
        axes=(stick.forward,stick.left,stick.raise_body) if good else (0.,0.,0.)
        good=good and all(isfinite(n) and abs(n)<=1 for n in axes)
        if good:
            self.previous=stick.source_id
        if good and self.seq==1 and not stick.held and not any(axes):
            mode=OPEN
        elif good and self.seq>1 and stick.held:
            mode=HOLD
        else:
            self.closed=True
            mode=RELEASE
            axes=(0.,0.,0.)
        return command(status.tick_us,self.seq,.55*axes[0],.8*axes[1],.004*axes[2],
                       self.session,self.boot,mode)
