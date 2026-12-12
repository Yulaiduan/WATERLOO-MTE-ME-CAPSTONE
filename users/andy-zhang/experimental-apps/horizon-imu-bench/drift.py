"""Run python drift.py --seconds 300, or python drift.py --input PATH.jsonl.

Sample the running live viewer around 10 Hz. Optional --save stores observations
under an explicit local path. Report host rate, frame gaps, unwrapped Euler
slopes (deg/min) and residual RMS (deg). Only valid with a stationary fixture
away from pitch +/-90 deg. No absolute reference or sensor-clock timestamps.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import mean
import time
from urllib.request import urlopen


def acquire(seconds, save):
    start = time.monotonic()
    observations = []
    stream = save.open("x", encoding="utf8") if save else None
    try:
        while time.monotonic() - start < seconds:
            with urlopen("http://127.0.0.1:8765/data", timeout=2) as response:
                d = json.load(response)
            if d["demo"] or not d["q"] or d["age"] is None:
                raise RuntimeError("A live sensor is required.")
            d["poll"] = time.monotonic() - start
            observations.append(d)
            if stream:
                print(json.dumps(d), file=stream, flush=True)
            time.sleep(.089)
    finally:
        if stream:
            stream.close()
    return observations


def angles(q):
    x,y,z,w = q
    return tuple(map(math.degrees, (
        math.atan2(2*(w*x+y*z), 1-2*(x*x+y*y)),
        math.asin(max(-1, min(1, 2*(w*y-z*x)))),
        math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z)))))


def fit(t, points):
    unwrapped = [points[0]]
    for angle in points[1:]:
        unwrapped.append(unwrapped[-1] + (angle-unwrapped[-1]+180) % 360-180)
    center, offset = mean(t), mean(unwrapped)
    slope = sum((x-center)*(y-offset) for x,y in zip(t,unwrapped))/sum((x-center)**2 for x in t)
    residual = [y-offset-slope*(x-center) for x,y in zip(t,unwrapped)]
    duration = t[-1]-t[0]
    window = min(5, duration/4)
    delta = mean(y for x,y in zip(t,unwrapped) if x >= t[-1]-window) - mean(
        y for x,y in zip(t,unwrapped) if x <= t[0]+window)
    return dict(deg_min=round(60*slope,5), rms_deg=round(math.sqrt(mean(y*y for y in residual)),5),
                delta_deg=round(delta,5), span_deg=round(max(unwrapped)-min(unwrapped),5))


def analyze(obs):
    if len(obs) < 2 or any(d["demo"] or not d["q"] or d["age"] is None for d in obs):
        raise ValueError("Need live quaternions")
    first,last = obs[0],obs[-1]
    t = [d["poll"] for d in obs]
    elapsed = t[-1]-t[0]
    if elapsed <= 0:
        raise ValueError("No time span")
    jumps = sum((b["seq"]-a["seq"]) % 256 != (b["samples"]-a["samples"]) % 256
                for a,b in zip(obs,obs[1:]))
    max_angle = max(math.degrees(2*math.acos(min(1,abs(sum(x*y for x,y in zip(first["q"],d["q"]))))))
                    for d in obs)
    stats = dict(seconds=round(elapsed,2), frames=last["samples"]-first["samples"], polls=len(t),
                 max_age_ms=round(1000*max(d["age"] for d in obs),2),
                 max_poll_gap_s=round(max(b-a for a,b in zip(t,t[1:])),3),
                 quality=sorted({d["quality"] for d in obs}), seq_discontinuities=jumps,
                 max_angle_deg=round(max_angle,3))
    stats["hz"] = round(stats["frames"]/elapsed,3)
    for key in ("jumps", "errors"):
        if key in first and key in last:
            stats[key] = last[key]-first[key]
    for axis,values in zip(("roll","pitch","yaw"),zip(*(angles(d["q"]) for d in obs))):
        stats[axis] = fit(t,values)
    if jumps or stats["max_age_ms"] >= 500 or max_angle > 5 or stats.get("errors"):
        stats["review"] = "Inspect movement, interruptions and sensor restarts before interpreting slopes."
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path)
    p.add_argument("--save", type=Path)
    p.add_argument("--seconds", type=float, default=300)
    args = p.parse_args()
    data = [json.loads(line) for line in args.input.read_text().splitlines()] if args.input else acquire(args.seconds,args.save)
    print(json.dumps(analyze(data), indent=2))
