"""Use the same C functions in MuJoCo, tests and offline IMU replay.
python -m unittest -v tests. Seconds converted to local microseconds. Never opens a device.
"""
from ctypes import Structure, c_uint32 as U, c_float as F, CDLL, POINTER, c_int, byref
from pathlib import Path
import math
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
IDLE, READY, RUN, LOCKED=range(4)
OPEN, HOLD, RELEASE=1,2,3
MODEL=0x56340001
REASONS=('ok','cycle','imu','encoder','drive_fault','support','stop','lease','goal','release','state')
MODES=('idle','ready','run','locked')
RIDE=math.radians(150)


def types(names, t):
    return [(name,t) for name in names.split()]


class Goal(Structure):
    _fields_=types('boot session sequence echo_us model mode',U)+types('forward yaw height',F)


class Sample(Structure):
    _fields_=(types('now imu_time encoder_time imu_id encoder_id imu_ok encoders_ok supported fault stop',U)
              + types('up gyro',F*3) + types('q dq wheels',F*4))


class Core(Structure):
    _fields_=(types('boot session sequence accepted last imu_id encoder_id seen fresh mode reason',U)
              + types('forward yaw height',F))


class Decision(Structure):
    _fields_=types('mode reason valid accepted',U)+types('x',F*6)+types('hip wheel',F*4)


def command(now, seq, v=0., yaw=0., height=0., session=1, boot=1, mode=None):
    if mode is None:
        mode=OPEN if seq==1 else HOLD
    return Goal(boot,session,seq,now,MODEL,mode,v,yaw,height)


def sample(tick, *, up, gyro, q, dq, wheels, supported, valid, stamp, fault=False, stop=False):
    # Adapter for the coherent simulation observation. Real sensors require their own IDs.
    if tuple(map(len,(up,gyro,q,dq,wheels))) != (3,3,4,4,4):
        raise ValueError('Incomplete feedback vector')
    return Sample(tick*5000,stamp,stamp,tick,tick,valid,valid,supported,fault,stop,
                  (F*3)(*up),(F*3)(*gyro),(F*4)(*q),(F*4)(*dq),(F*4)(*wheels))


def compile_host():
    with tempfile.TemporaryDirectory() as p:
        file=Path(p)/'core.so'
        subprocess.run(['cc','-std=c11','-O2','-fPIC','-shared','-Wall','-Wextra','-Werror',
                        str(HERE/'base.c'),'-lm','-o',str(file)],check=True)
        lib=CDLL(str(file))
    lib.hz_reset.argtypes=[POINTER(Core),U]
    lib.hz_step.argtypes=[POINTER(Core),POINTER(Sample),POINTER(Goal),POINTER(Decision)]
    lib.hz_reset.restype=lib.hz_step.restype=None
    lib.hz_tilt_only.argtypes=[POINTER(F)]*3
    lib.hz_tilt_only.restype=c_int
    return lib


class Loop:
    def __init__(self,lib,boot=1):
        self.lib=lib
        self.state=Core()
        lib.hz_reset(byref(self.state),boot)

    def step(self,obs,goal=None):
        d=Decision()
        self.lib.hz_step(byref(self.state),byref(obs),byref(goal) if goal is not None else None,byref(d))
        return d

    def shadow(self,up,gyro):
        if len(up)!=3 or len(gyro)!=3:
            raise ValueError('Incomplete attitude input')
        delta=(F*4)()
        if not self.lib.hz_tilt_only((F*3)(*up),(F*3)(*gyro),delta):
            raise ValueError('Bad orientation or rate')
        return tuple(delta)
