"""E1 sensor alignment and axle-height diagnostic. Run python -B test_state_estimation.py.
Inputs are normalized xyzw orientation, gyro in rad/s and bridge.Sample in SI.
Outputs are body-frame measurements and relative heights. No contact authority.
"""
import numpy as np

from bridge import Sample
from sim.plant import LINK

# V4 fixture coordinates, FL FR RL RR. Body +X left, +Y rear, +Z up.
AXLE_XY_M = np.array([[.319, -.34925], [-.319, -.34925],
                      [.319, .34925], [-.319, .34925]])


def rotation(sensor_to_body):
    """Require a known right-handed rigid mounting transform."""
    r = np.asarray(sensor_to_body, dtype=float)
    if (r.shape != (3, 3) or not np.isfinite(r).all() or
            not np.allclose(r.T @ r, np.eye(3), atol=1e-6, rtol=0) or
            np.linalg.det(r) < 0):
        raise ValueError("Expected a proper sensor-to-body rotation")
    return r


def from_xyzw(xyzw, gyro, sensor_to_body):
    """Convert a sensor-to-world quaternion and sensor gyro to body up and body gyro."""
    r = rotation(sensor_to_body)
    q = np.asarray(xyzw, dtype=float)
    g = np.asarray(gyro, dtype=float)
    if (q.shape != (4,) or not np.isfinite(q).all() or abs(q @ q - 1.) > .02 or
            g.shape != (3,) or not np.isfinite(g).all()):
        raise ValueError("Invalid normalized quaternion or gyro")
    x, y, z, w = q / np.linalg.norm(q)
    up = np.array([2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)])
    return r @ up, r @ g


def aligned(frame: Sample, sensor_to_body) -> Sample:
    """Rotate raw sensor up/rates, retain vetoes and check local capture ages.

    The caller must supply the mounting transform. An unsupported or unknown
    support flag stays unsupported. The C core independently checks sequences.
    """
    r = rotation(sensor_to_body)
    out = Sample.from_buffer_copy(frame)
    up, gyro = r @ frame.up, r @ frame.gyro
    imu_age = (frame.now-frame.imu_time) & 0xffffffff
    enc_age = (frame.now-frame.encoder_time) & 0xffffffff
    if (frame.imu_ok != 1 or imu_age > 2000 or not np.isfinite(up).all()
            or abs(up @ up - 1) > .02 or up[2] < .5
            or not all(abs(v) <= 32 for v in gyro)):
        out.imu_ok = 0
        out.up[:] = out.gyro[:] = (0., 0., 0.)
    else:
        out.up[:], out.gyro[:] = up, gyro
    if (frame.encoders_ok != 1 or enc_age > 5000
            or not all(2.09439 <= q <= 3.14160 for q in frame.q)
            or not all(abs(rate) <= 32 for rate in frame.dq)
            or not all(abs(speed) <= 8 for speed in frame.wheels)):
        out.encoders_ok = 0
    out.supported = int(frame.supported == 1 and out.imu_ok and out.encoders_ok)
    return out


def axle_heights_m(body_frame: Sample):
    """World vertical offsets from the chassis, using only body up and hip encoders.

    Call with aligned() output. A lifted corner and a change in ground height
    can produce the same reading. Coplanarity does not establish normal load.
    """
    if body_frame.imu_ok != 1 or body_frame.encoders_ok != 1:
        return None
    up = np.asarray(body_frame.up)
    return AXLE_XY_M @ up[:2] - 2*LINK*np.sin(body_frame.q)*up[2]
