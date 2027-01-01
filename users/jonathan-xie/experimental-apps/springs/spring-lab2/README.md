# Spring Lab 2 — fixed-rate 2:1 design

Jonathan Xie with Codex, 2026-12-11. Local analytical V7 addition. No hardware
qualification, catalogue update, Git commit or publication.

## Open and save

Run [the V7 launcher](../../vsl-solver/v7/Open%20VSL%20Solver%20v7.cmd), or visit
[the existing preview](http://127.0.0.1:8770/v7/v7-springlab.html).
**Spring Lab 2** is immediately below the master controls. The original Spring Lab
and the sidebar's ideal spring/fall calculators retain their independent inputs.

Both new calculators follow the master theta2 pose and working bounds. The
180-degree button changes only the live master compression bound. It does not
rewrite an existing saved DP. Use the DP row's **Save**, followed by **Save Excel**,
to persist the new inputs; loading that DP restores both calculator settings.
Legacy DPs initialize the new panel from that DP's horn/vertical offset, with
300 lb/in, 20 mm finite pulley, right routing and fixed ideal preload.

New assets and tests live in this springs folder. V7's HTML has small capture,
apply and live-update hooks. Its existing server exposes only model.js, ui.js
and style.css at the exact /springs/spring-lab2 asset paths. The original localhost
host, port, route, launch command and config/solution workbook locations remain.

## Ideal model

All calculations use mm, N, N/mm, kg, deg and Nm. The entered k is the **physical
spring rate**: 1 lbf/in = 4.4482216152605/25.4 N/mm. Two parallel rope legs give
n=2, physical spring travel x=c/2, rope tension T=k*x/2, and cable stiffness k/4.

For the point guide S=(0,s), horn radius r, nu=0, s>r and theta measured from +u:

```text
lambda = theta - 90 deg
c(theta)^2 = r^2 + s^2 - 2*r*s*sin(theta)
x(theta) = c(theta)/2
x0 = (s-r)/2                 physical spring preload displacement at 90 deg
p0 = k*x0                   physical spring preload force
mass_per_leg = k*r*s / [4*g*(L2+L3)]
mass_total_chassis = 4*mass_per_leg
```

This is exact for massless legs, q_ab=2 and alpha=phi0=0. Link lengths and g
come from the sidebar; the result is a four-leg chassis mass, including any
mass a designer subsequently treats as chassis payload. The ideal readout
continues to state these assumptions when actual sidebar angles/ratios differ.

At the 270-degree opposing pose, rope draw-in reaches s+r: an additional 2r
from its 90-degree reference. The **spring** has half that displacement, reaching
(s+r)/2: an additional r from its own reference. The panel keeps these two
perspectives separate. l0/lc/lmax are compression / equivalent rope draw-in,
not the physical free or compressed spring lengths. Delta-l is max-min over
the normal master theta2e..theta2c range, excluding preload by definition.

## Finite pulley model

Geometry is the existing independently verified VSLSpring tangent/wrap model.
The new panel fixes nu=0 and supports right/CW or left/CCW incoming tangents.
By default |Su|=rs: right routing uses positive Su, left routing negative Su.
Uncheck that option to enter any signed Su. k, rh and Sv have separate Pull
buttons, copying only the corresponding ideal-case input.

```text
x(theta) = p0/k + [c(theta)-c(90)]/2
T(theta) = k*max(0,x(theta))/2
tau_motor(theta) = T(theta)*c'(theta)/1000 - tau_gravity(theta)
d_clear = hypot(Su,Sv) - rh - rs
```

The residual uses actual sidebar masses and kinematics under static vertical
1G support, including uniform-link component gravity. It is independent of
prescribed lateral loads, wheel contact modes and dynamic fall inputs. The
complex chassis headline uses 4*m1, which includes sidebar payload/transferred
mass under the active mass mode; an additional note reports active leg mass
and all-in vehicle mass. Signed minimum and maximum residual torques for the
normal master range appear beside the chassis mass headline.

The complex headline table's Spring p0 cell is editable in N (Enter or blur to
apply). A manual value overrides either selected calculator and remains fixed
until **Reset preload** is clicked or the preload selector changes. Reset
reapplies the selected ideal or fitted force. The override is part of the DP
snapshot; legacy snapshots have no override.

**Keep ideal preload** retains the simple calculator's physical p0 force even
when complex geometry or k changes. **Refit to sidebar mass** fits only that
force, minimizing sampled peak absolute motor torque over the normal master
range (721 poses plus exact geometric critical angles). An affine minimax
interval intersection is solved by bisection. Nonnegative compression is
required from 90 degrees through theta2c. Tension loss with fixed preload is
reported, and force clamps to zero. Circle overlap is invalid; positive gaps
below the earlier 15 mm target get a warning rather than being silently changed.

Full-wrap values are the exact geometric compression envelope of a complete
revolution using the selected route, with the same preload. They are reported
for comparison only: this task does not solve or qualify inversion. A route
that cannot retain one wrap across that revolution reports an unavailable full
result. No particular spring's travel, force, buckling, fatigue, coating growth,
friction, cable stretch or physical moving-block installation is certified.

## Graphs and schematic

The x axis is lambda2 with theta2 underneath. Both displacement/force plots
start at the 90-degree preload reference and end at the master theta2c. The
pre-working segment is shaded. Left-axis values are spring compression (rope
draw-in); right-axis values are spring force (rope tension). The two curves
use their independently labelled axes. Pointer hover and the master pose
provide values; the schematic and vertical cursors follow the master slider.
The complex motor plot shows signed Nm, with peak/RMS over normal travel.

The schematic draws the true horn trace and pulley pitch circle, current horn,
incoming tangent, selected-direction wrap and outgoing rope. The amber arrow
joins the closest points of the two circles and is labelled d_clear. This gap
is independent of horn pose; rs is the rope-centreline radius.

## FOX rate source

[FOX Standard Steel Springs](https://tech.ridefox.com/bike/general-info/918/spring-calculator--all-rear-shock-spring-information),
checked 2026-12-11. The normal 250–700 lb/in values occur in 50 lb/in increments.
The dropdown also includes standard-steel 150, 200, 225, 275, 325 and 800 lb/in
rates listed in other travel families. These are not SLS rate options. A rate
selection alone does not identify a part or prove its available travel.

## Validation

From this folder: `node verify.cjs`. Uses Node built-ins and reads the adjacent
V7 model; no packages or workbook writes. 6,018 checks pass, including the
mass inversion, independent spring-energy derivative, perfect compensation
through 90–270 deg, equivalence to the original direct-cable k/4 model, both
routing tangents, distributed mass/alpha, minimax preload and state isolation.

Existing V7 checks pass: verify-por1128.cjs (1,602 finite-difference poses plus
POR/migration checks) and verify-spring-lab.py (12,806 assertions). Python server
AST and all integrated/new JavaScript parse; scoped whitespace check passes.

Live in-app browser checks verified both routing directions, both preload modes,
all three Pull buttons, changing k, master-angle following, paired axes, visible
clearance, and temporary DP row Save/Load. Reloading the source library discarded
the test DP; all 12 original rows remain. Legacy DP9 initializes the panel with
fixed ideal preload. Browser warning/error logs were empty. Desktop layout was
visually inspected; 390px structure has no panel overflow and the wide table
scrolls. Temporary viewport overrides were reset.

A disposable copy through V7's real Excel writer/reader retained both calculator
states and left routing across two saves. Original V6/V7 spring books and V7
DP workbook hashes remain unchanged; hashes are in preservation.json. The local
helper was restarted hidden, all three asset routes returned HTTP 200, and
repeated server launch reused the matching listener at the original URL.

During visual QA the initial split plot layout made paired-axis labels small;
container-based stacking corrected it. All tests described are analytical/UI
consistency checks, not canonical robot or physical hardware validation.

## Follow-up controls — 2026-12-11

The linked offset now follows the pulley radius (Su=+rs for right/CW and
Su=-rs for left/CCW), including changes to rs and DP load. The mass headline
includes signed min/max torque. Manual preload validation rejects negative or
nonfinite force; resetting clears the override. 6,018 model checks pass,
including both directions, radius changes, zero/manual forces, signed extrema,
calculator reset and JSON snapshot persistence. Live browser checks verified
manual entry, ideal/fitted reset, invalid-input recovery and changing offset sign.
The manual override also passed live DP row Save/Load (1900.25 N) and a
disposable Excel writer/reader round-trip. The temporary test DP was discarded;
all 12 original rows remain and the original workbook hashes are unchanged.


## Optional ideal-calculator sync — 2026-12-16

The sidebar Ideal spring calculator has a default-off “Sync with Spring Lab 2”
checkbox. When on, the complex case drives the main V7 spring model: physical
k/4 becomes rope-equivalent k, physical p0/2 becomes rope p0, and r_h, S_v,
r_s, S_u, cable routing and nu=0 are transferred. This preserves the 2:1 tackle's
force, travel and energy equivalence. All seven sidebar spring parameters and
the fitter are locked while synced; turn sync off to edit the retained values.
Checking sync enables spring assistance; its Enable checkbox can still disable
assistance independently. Changes to complex geometry, rate, preload or mass-
dependent preload fitting refresh the synced model even when the lab is folded.
Invalid source geometry retains the last valid sidebar values with a visible
status. Sync state is included in DP snapshots and JSON; older DPs default off.
The original Spring Lab remains separate. No saved workbook is rewritten.
