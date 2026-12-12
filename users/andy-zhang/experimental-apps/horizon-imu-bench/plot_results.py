"""Run python plot_results.py PATH_TO_OBSERVATIONS for the 12 Dec 2026 bench run.

Read three private drift.py JSONL logs with seconds, host counts and xyzw
quaternions. Write a PNG summary into the same folder. Requires NumPy and
Matplotlib. Snapshot plots cannot resolve sample-level jitter or absolute error.
"""
from pathlib import Path
import json
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

from drift import angles, analyze


def load(folder, stem):
    obs = [json.loads(line) for line in (folder / (stem + ".jsonl")).read_text().splitlines()]
    stats = analyze(obs)
    if any(b["samples"] < a["samples"] for a, b in zip(obs, obs[1:])):
        raise ValueError("Counter reset inside run")
    t = np.array([o["poll"] for o in obs])
    t -= t[0]
    a = np.unwrap([angles(o["q"]) for o in obs], period=360, axis=0)
    a -= a[t <= 5].mean(axis=0)
    return t, a, stats, obs


def render(folder):
    base, trial, final = [load(folder, name) for name in
                          ("20261212-034658", "rate-200-trial", "rate-200-confirm")]
    ink, sub, grid = "#142B41", "#4D6476", "#DCE5EB"
    palette = ["#086BB4", "#C15B0D", "#008172"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": ink, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False, "axes.spines.bottom": False,
                         "xtick.color": sub, "ytick.color": sub, "axes.labelcolor": sub})
    fig = plt.figure(figsize=(12, 10.7), facecolor="white")
    def txt(x, y, s, size=11, color=ink, bold=False, ha="left"):
        fig.text(x, y, s, fontsize=size, color=color, weight="bold" if bold else "normal", ha=ha)
    def rule(y):
        fig.add_artist(Line2D([.053,.948], [y,y], transform=fig.transFigure, color=grid, lw=1))
    def axes(box):
        ax = fig.add_axes(box)
        ax.tick_params(length=0, pad=6, labelsize=9)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=grid, linewidth=.8)
        return ax
    txt(.053,.956,"HORIZON    /    IMU BENCH                                         BNO086   →   STM32G564RE   →   JETSON",10,sub,True)
    txt(.948,.956,"12 DEC 2026",10,sub,True,"right")
    txt(.053,.908,"Orientation stability at 200 Hz",26,ink,True)
    s = final[2]
    txt(.053,.873,f'{s["frames"]:,} new frames in {s["seconds"]:.2f} s   •   {s["hz"]:.2f} Hz average   •   {s["jumps"]} sequence jumps   •   {s["errors"]} reported errors',13,palette[2],True)
    rule(.849)
    txt(.053,.819,"Change from the first 5 seconds",14,ink,True)
    for i, label in enumerate(("Roll", "Pitch", "Yaw")):
        txt(.67+.102*i,.819,"●  "+label,11,palette[i],True)
    txt(.053,.794,"Lines show one-second means. Faint points show desktop snapshots at about 10 Hz. Both plots use the same angle scale.",10,sub)
    for (t,a,stats,obs), top, title, limit, step in [
        (final,.754,"200 Hz confirmation",120,20), (base,.533,"50 Hz baseline",305,50)]:
        txt(.053,top,title,12,ink,True)
        txt(.948,top,f'{stats["frames"]:,} frames   /   {stats["polls"]:,} snapshots   /   {stats["seconds"]:.2f} s',10,sub,False,"right")
        ax=axes([.103,top-.157,.837,.14])
        ax.set_ylim(-.105,.156)
        ax.set_yticks([-.10,-.05,0,.05,.10,.15], ["−0.10°","−0.05°","0°","+0.05°","+0.10°","+0.15°"])
        ax.set_xlim(0,limit)
        ticks=np.arange(0,limit+1,step)
        ax.set_xticks(ticks,[f"{v} s" for v in ticks])
        ax.axhline(0, color="#95A9B8",lw=1)
        bins = t.astype(int)
        n = np.bincount(bins)
        valid = n > 0
        centers = np.bincount(bins,weights=t)[valid]/n[valid]
        for y,c in zip(a.T,palette):
            ax.scatter(t,y,s=4,color=c,alpha=.15,edgecolors="none")
            ax.plot(centers,np.bincount(bins,weights=y)[valid]/n[valid],color=c,lw=1.65)
    rule(.33)
    txt(.053,.297,"Jetson serial rate",13,ink,True)
    txt(.532,.297,"Desktop time since last frame",13,ink,True)
    t,_,_,obs = final
    rate = np.array([o["remote_hz"] for o in obs])
    age = 1000*np.array([o["age"] for o in obs])
    txt(.053,.273,f"200 Hz run   /   {rate.min():.1f}–{rate.max():.1f} Hz over rolling 400-frame intervals",9.4,sub)
    txt(.532,.273,f"Median {np.median(age):.1f} ms   /   95th percentile {np.percentile(age,95):.1f} ms   /   Max {age.max():.1f} ms",9.4,sub)
    for x, y, c, ticks, unit, bounds in [
        (.114,rate,palette[2],[199.5,200,200.5],"Hz",(199.42,200.58)),
        (.589,age,palette[0],[0,50,100,150],"ms",(-5,155))]:
        ax=axes([x,.145,.35,.109])
        ax.set_xlim(0,120)
        ax.set_ylim(*bounds)
        ax.set_xticks([0,30,60,90,120],["0 s","30 s","60 s","90 s","120 s"])
        ax.set_yticks(ticks,[f"{tick} {unit}" for tick in ticks])
        ax.plot(t,y,color=c,lw=.85)
    rule(.101)
    txt(.053,.074,f'Earlier 200 Hz trial   /   {trial[2]["frames"]:,} frames in {trial[2]["seconds"]:.2f} s at {trial[2]["hz"]:.2f} Hz. The later 10.9 s desktop gap fell outside all test windows.',10,ink,True)
    txt(.053,.05,"Game Rotation Vector has no magnetic heading reference. These short runs show relative changes only. The 50 Hz run included",10,sub)
    txt(.053,.031,"a stale reading. Different run lengths and an unverified fixture limit comparisons. Desktop age excludes delays before receipt.",10,sub)
    target = folder / "Horizon-IMU-results.png"
    fig.savefig(target, dpi=145)
    plt.close(fig)
    print(target)


if __name__ == "__main__":
    render(Path(sys.argv[1]))
