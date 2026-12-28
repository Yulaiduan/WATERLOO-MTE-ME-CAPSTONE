# E1 · IMU alignment and support detection

Yulai Duan · 2026-12-27 · Experimental V4 fixture · Base revision `494d812`

**The IMU and hip encoders alone cannot confirm four loaded wheels.** Raising the entire fixture 30 mm from a settled stance left its estimated axle-height spread unchanged at about 0.0035 mm. All four tire loads went to zero. Keep unknown support inhibited. Neither diagnostic threshold below drives the controller.

## Frame and timing

[The alignment code](../state_estimation.py) accepts normalized sensor-to-world quaternions in xyzw order and gyro rates in rad/s. Rotate both the estimated up vector and gyro from sensor to chassis with the same proper rotation. The V4 body axes point left, rearward and up. At ride, positive rotation about body X tips the front down and positive rotation about body Y raises the right side. The fixture uses identity mounting. The physical [IMU bench](../../../../../docs/design/hardware/imu-implementation.md) still requires a measured mount transform and gyro delivery verification.

The age checks use the local microsecond clock. Samples older than 2 ms for the IMU or 5 ms for the encoders inhibit output. For the delayed diagnostic below, only the already-computed spread is held for 5 ms. This preserves the original sensor timing and controller response.

## Offline support comparison

[The probe](../support_probe.py) projects each axle onto world vertical using body up and the ideal linkage drop of twice the link length times the sine of the hip angle. On flat, level ground, equal-radius wheels should have similar axle elevations. A larger spread can reflect either wheel lift or different ground heights.

The [original exercise](../exercise.py) requires more than 1 N under each tire and no loaded non-wheel contact. The comparison starts at the first valid command and ends at the first veto, inclusive, or the end of the run. Each entry counts 5 ms ticks. A false stop means the diagnostic exceeded the threshold while the simulated support check passed. A miss means the diagnostic did not exceed the threshold when that check failed. Several false ticks may belong to one continuous event.

| Case | Physics step | Scored ticks | Unsupported ticks | 0.1 mm, current, false / missed | 0.1 mm, 5 ms late, false / missed | 2 mm, current, false / missed | 2 mm, 5 ms late, false / missed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Turn | 1 ms | 45 | 1 | 1 / 0 | 1 / 1 | 0 / 1 | 0 / 1 |
| Turn | 0.5 ms | 552 | 0 | 2 / 0 | 2 / 0 | 0 / 0 | 0 / 0 |
| Strip | 1 ms | 226 | 1 | 22 / 0 | 21 / 0 | 21 / 0 | 20 / 0 |
| Strip | 0.5 ms | 242 | 1 | 38 / 0 | 37 / 0 | 36 / 0 | 35 / 0 |

The 1 ms turn lost simulated support with only 0.110 mm of spread. A 2 mm threshold missed it. Tightening the threshold to 0.1 mm caused false stops even in the uninterrupted 0.5 ms turn. The strip violates the equal-ground-height assumption. These small samples illustrate failure modes and do not establish field error rates.

In a separate pose sweep, the model settled for one second before imposing relative joint changes at zero velocity. A 0.1° front-left hip increase with a −0.2° knee change unloaded that tire and left the other three above 1 N. Spread was 0.90 mm. At a 5° hip increase it reached 45.86 mm. These are forward-dynamics evaluations at imposed poses, without integrating the modified state.

## Reproduce

Using the [app environment](../README.md), run the following commands from the app folder.

```sh
python -B support_probe.py
python -B -m unittest -v test_state_estimation test_support_probe
```

Both commands ran locally with seed 7, MuJoCo 3.14.0 and NumPy 2.4.6. All ten tests passed. The probe prints JSON and returns the C loop's decisions unchanged. Next, compare a candidate load-sensitive signal with independent wheel load measurements during lifts, turns and transitions onto uneven ground.
