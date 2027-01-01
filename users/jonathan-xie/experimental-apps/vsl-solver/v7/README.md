# VSL Solver V7 — power-limited fall recovery

V6 is preserved separately. Start Open VSL Solver v7.cmd; the isolated helper
serves http://127.0.0.1:8770/v7/v7-springlab.html. V7 configs retain DP9–12 with
DP9 loaded at startup. V7 now uses springs/v7-spring-solutions.xlsx separately from V6. Startup does
not create or replace spring solutions.

The fall controller uses positive resisting magnitude T=min(Tmax,P/omega2) and
signed applied hip torque tau2=-T. A backward numerical energy integration solves
K'=tauG+tauS-T with K(theta2c)=0. Monotone shooting selects the minimum P reaching
the inherited touchdown energy at theta2e. Angular effective inertia H includes
rod translation/rotation when component masses are enabled. Existing omit and
transfer mass modes remain active. Contact lift and dead centres still reject
trajectories. Positive impact energy is required; h=0 is not an impact catch.
At first rest the capped resistance switches to the existing static holding law.

Motor and power supply are selected independently in a persistent input card
immediately above Fall Recovery. The card remains visible when the fall plots
are collapsed; Motor KV configs and Power supply configs expand independently. Motor
KV_LL profiles retain comments and optional KV_LN/Kt overrides. Supply profiles
store comment, informational bus voltage, switching kHz, Vmax_LN, mechanical
power ceiling, overheat duration, phase-peak current and continuous current.
Explicit library Save buttons persist motor-configs.json and
power-supply-configs.json through the local helper. Existing motor profiles are
preserved; their legacy stored freeSpeedRpm fields are no longer used by the new
supply-based UI. No configuration or shared spring workbook is rewritten.

KV_LN=sqrt(3)*KV_LL; Kt=1.5*60/(2*pi*KV_LN), in Nm/A phase peak.
Free speed=Vmax_LN*effective KV_LN, with an optional live rpm override.
Tmax=effective Kt*I_peak*GR; GR*SF=free speed/initial hip rpm.
Exactly one checked Driving field (torque, GR or SF) determines the other two.
Motor current uses I_peak, not I_cont. Bus voltage and switching frequency are
profile metadata; no additional voltage conversion or loss model is applied.
All selections, effective supply ratings, independent choice, overrides and power
ceiling persist in the complete design snapshot. Loading older snapshots loads
the first supply profile when no supply was specified.

The trajectory is deterministic for fixed inputs and this chosen control law.
Some inputs have no contact-feasible catch. Pure constant power to zero speed
would require unbounded torque; the finite cap is therefore part of the model.
The plateau is constant mechanical resisting power; low-speed capped-torque power
falls to zero. Hip power peaks are computed independently, rather than multiplying
separate torque and speed maxima. Belt power remains a distinct signal.

Numerical validation must cover endpoint rest, power plateau/cap, energy work,
resolution convergence, massless/distributed modes and UI/config persistence.
This experimental calculator does not establish hardware safety or drop survival.

## Validation — 2026-11-16

verify-power.cjs passes 6530 assertions across DP9–12, massless/distributed modes,
0.25/1m heights, positive contact, exact-rest endpoint, torque/power limits,
independent work closure within0.05J and grid refinement within0.3 percent.
Live Chrome checks verify four configs/defaultDP9, motor controls and config
roundtrip; launcher reuse on8770 passes. All V6 file hashes remain unchanged.
Spring library reads the original shared45 records. DP10 currently loads alpha0
despite its Alpha15 title; retained as stored. Historical v6-* verification JSON
files are copied references, not claims that V7 passes constant-torque tests.

## Motor configuration update — 2026-11-16

The exact relation is resolved from touchdown kinematics before power shooting;
no motor/fall iteration is needed because touchdown speed is independent of the
resisting torque cap. The three checkbox states always leave one independent
field. Profiles require positive finite KV/speed and unique IDs. Comments are
editable. Preset changes are shared across sessions via explicit JSON saves;
unsaved editor changes are not written by changing live solver parameters.

Validation: verify-motors.cjs passes54 exact-relation checks over3 motors,
3 independent choices and2 heights; fixed-ceiling numerical regressions still
pass6530 assertions. Live browser tests verify preset binding, two checked
Driven boxes, config roundtrip and explicit save/reload; invalid presets reject
before writing. V6 and existing Excel configuration/spring workbooks are untouched.

## Phase-KV correction — 2026-11-16

Motor KV is the line-to-line peak rating. Phase KV_LN=sqrt(3)*KV_LL;
Kt=(3/2)*60/(2*pi*KV_LN), in Nm per phase-peak ampere. The automatic
110/140/170 values are0.075181213/0.059070953/0.048646667 Nm/A. This corrects
previous Kt values by a factor of1/3, affecting driven torque ceilings and catch
feasibility. Imax is interpreted as phase-peak current, matching the supplied sheet.

Live phase-KV and Kt controls have explicit Override checkboxes. Phase override
changes calculated Kt; Kt override takes precedence. Clearing an override returns
to the formula. Motor Configs also supports optional phase/Kt override columns;
blank means automatic. Profile overrides persist with Save motor configs; live
overrides persist in design snapshots. Changing motors loads that profile's
saved overrides. Existing manually phase-converted preset KV edits were migrated
from kv into kvLNOverride with LL ratings retained, and the old JSON is backed up.

Checks cover screenshot values, all motor/independent-field equations, override
precedence, profile-save behavior and design config roundtrip. A low derived
ceiling remains an infeasible fall rather than being replaced by the old value.

## Two fall solve modes — 2026-11-16

Minimize power remains the default and solves the smallest constant mechanical
power budget (with the resolved torque ceiling) reaching first rest at theta2c.
Its prior behavior is retained; the maximum-mode ceiling does not constrain it.

Maximize power applies pointwise maximum resisting magnitude
T=min(Tmax,Pceiling/omega2), with Pceiling initially2000W. If the torque limit
binds, actual power is below the ceiling; constant Tmax throughout is recovered
when the power limit never binds. Forward energy integration locates the first
zero-speed event, then switches to holding at that angle. theta2c is the travel
limit. Reaching it with positive kinetic energy is infeasible; trajectories
requiring tensile ground contact are also rejected. This is a maximum-resistance
comparison, not a general optimal-control or hardware-safe recovery policy.

All dedicated fall curves end at actual first rest. Displacement peaks in alpha
and height sweeps use actual stopping travel in maximum mode. Fall Analysis Mode
rejects queries beyond the stop; headline sweeps only evaluate the caught stroke.
Solve-mode and power ceiling are saved in the complete parameter snapshot.

Numerical checks cover force/torque/power bounds, first-rest events, energy work,
mode ordering, mass modes, alpha sweeps, sampling limits and grid refinement.

## Recovery totals — 2026-11-16

The third fall-headline row reports hip-motor mechanical energy absorbed,
recovery duration and average absorbed power for the current fall. Energy is
trapezoidal integration of signed resisting power -tau2*omega2 against the
sampled time curve, from touchdown to first rest. Holding is excluded. The
belt/motor max-power-point selector does not change these hip-motor totals.
Duration is the actual caught stroke in both solve modes, and average power is
energy/duration. Infeasible catches show unavailable values. Totals are included
in the full design snapshot outputs without altering saved input workbooks.

## Supply capacity study — 2026-11-16

The six supplied 42V rows (15/20/30/40/48/60kHz) initialize Vmax_LN, power,
overheat and continuous current from the user's table. I_peak=120A for every
row, explicitly confirmed by the user. Profile comments are dropdown names.
Free speed, phase KV and Kt have live Override checkboxes; blank profile
KV_LN/Kt override cells use the calculated values shown as placeholders.

Calculate max fall height launches a cancellable background study (about10s
for the reference DP9 geometry on the verification machine), leaving the current
fall plots unchanged. The three independent rows enforce: torque only; torque
and specified power ceiling; torque, power and specified overheat duration.
All use the existing maximum-resistance law, stop at first rest at/before
 theta2c and choose GR anew at each trial height with SF=1. The reported rpm is
Link2 rpm, not geared rotor rpm. Full-stroke rotor speed, nonnegative ground
contact and valid spring geometry are required. Changing inputs marks old
results stale and cancels an active study. This is not the later motor/supply
permutation sweep.

For fixed geometry, touchdown energy=B*h and the SF=1 torque cap=A/sqrt(h).
The necessary work inequality B*h+C <= A*Q/sqrt(h), where C is full-stroke
 gravity work minus added spring energy and Q=(theta2c-theta2e) radians,
gives a finite upper search bound. The study scans linear and logarithmic
heights below that bound, refines the highest detected feasible boundary and
checks it with denser contact/time sampling. Feasible islands narrower than the
sampling may be missed: these are numerical maxima for this control law, not
proofs of globally optimal control or hardware survival. The arbitrary thermal
threshold means total recovery time <= overheat seconds; it does not implement
I-squared-t, temperature integration, cooling or continuous holding thermals.

Continuous payload is an independent static 1G calculation at the **current**
resolved GR. It removes the entered payload from the baseline, retains chassis,
active component gravity and the current ideal calculator spring, then uses
linearity in added per-leg payload to intersect |tau2(theta)|<=Kt*I_cont*GR
at1601 poses throughout the working range. Outputs are maximum total payload
per leg and four-leg robot payload, limiting angle and continuous geared torque.
Both torque signs count. An overcompensated baseline can imply a minimum payload
as well as a maximum; no feasible interval is reported explicitly. No independent
continuous-power or spring-catalogue/structure capacity constraint is inferred.

Validation: verify-supplies.cjs covers all18 KV/supply pairs, exact torque/speed
relations, independently checked static payload limits, the no-spring/massless
closed-form payload result, power/thermal height ordering and an active thermal
boundary. Browser checks exercise profile persistence through mocked explicit
saves, live overrides, single Driving selection, the background study and stale
state. Existing fall regression tests are rerun separately. These are isolated
analytical app checks, not canonical robot or measured motor validation.

The current minimum-power graph still reports the required budget even if it
exceeds the selected supply ceiling, and explicitly warns in that case. Maximum
mode and the restricted height rows enforce the ceiling.

UI placement correction: the complete live motor input card has been restored
to the main column above Fall Recovery, with both selectors visible and the
editable libraries below. Parameters, profile storage and calculations are unchanged.


## Frequency sweep

The new section below capacity runs all in-memory supply profiles against all
motor profiles. It leaves the current single-case section intact. The restriction
selector switches among the three rows without another solve. The compact2x4
grid contains seven graphs and one legend. GR and payload always show all motors;
the other curves share a reference when they overlap. If overrides break that
cancellation, the legend explicitly identifies the reference-only curves.

Each point uses SF=1, the supply's own power/time/current ratings and computed
free speed; live power and free-speed overrides are excluded. Payload is evaluated
at each maximum-height result's GR, as confirmed by the user. Thus Kt*Icont*GR
sets capacity. Under the automatic formulas, Kt*free cancels KV; equivalent cases
reuse one search. Overrides are checked by this product and solved separately.
The same finite height scan and its limitations apply. Inputs mark old results
stale; cancellation is supported. No libraries are written by the sweep.

Read-only verify-frequency.cjs checks reuse and agreement against an independent
solve. Browser verification covers all seven plots, restriction switching and
stale results. This is numerical, not hardware validation.

## DP18 catalogue campaign - 2026-11-22

S0075 retained; S0081-S0090 mixed suppliers and S0091-S0100 single supplier.
V6 workbook untouched. Added MD/RF/DM imports; FOX reserve0.5 mm below its
marked travel, with derived force ratings remaining provisional. See
[ranked evidence](../../springs/research/2026-11-22-dp18-search/README.md).

## DP18 2:1 moving-pulley cartridges - 2026-11-22

S0101-S0105 mixed and S0106-S0110 single supplier retain physical spring k/Fs
while halving payout at the spring and force at the rope. Records carry
springReduction=2 and circleClearanceMm=15; old records default to1:1 and
legacy vertical2rs clearance. Actual circle gap is hypot(Su,Sv)-rh-rs.
The lab explains the route, uses spring travel for limits/table lengths and
plots rope tension. Broader Ideal Spring plots remain independent.
[Ranked evidence](../../springs/research/2026-11-22-dp18-tackle/README.md).


## Fixed-GR frequency sweep — 2026-11-26

The original section is renamed “Switching frequency sweep, all Kv, SF=1.0”
without changing its control law or plots. The new section immediately above
uses the selected effective motor KV/Kt and one resolved GR from the motor
input panel. Each supply supplies its own Vmax, peak/continuous current,
power and time limits; free speed is recalculated per supply, so a live rpm
or power override does not replace every supply's catalogue rating.

The new2x4 grid is: maximum fall height, initial-speed SF, torque ceiling,
hip speed immediately after touchdown, peak hip speed during recovery, peak
power, recovery time and total static payload. All horizontal axes are switching
frequency (confirmed by the user). Static payload uses the fixed GR and I_cont,
and is plotted even when that supply has no feasible impact catch. Both speed
outputs are hip/output rpm, before multiplying by GR for rotor rpm.

The fixed-GR search uses a finite initial-speed height bound: touchdown angular
speed scales as sqrt(h), hence h<=SF(h=1m)^2 metres. It then retains the existing
trajectory-based torque, full-stroke speed, contact, power and time checks.
A full-stroke work bound is not used to discard earlier stops with nonmonotonic
potential. The numerical scan/refinement limitations of the original study
remain. The restriction selector, calculation/cancel button and stale-state
handling are independent of the all-KV sweep. The restriction input is included
in normal design snapshots; the study does not write libraries or workbooks.

Read-only verify-fixed-frequency.cjs checks an analytic massless speed limit,
fixed gearing/current torque, SF, initial/peak speeds, payload independence from
restriction and independent trajectory recomputation. The prior SF=1 sweep's
verify-frequency.cjs remains active. Browser checks cover both sections,
all eight new graphs, restriction selection, cancellation and input staleness.


## 11/28 POR — S0201 and S0202

Corrected the mass input mapping and labels: m2=femur, m3=tibia. Saved DP9–20
and disabled-mass records are swapped once and carry linkMassConvention
m2-femur-m3-tibia/v1. Legacy imports receive the same one-time migration;
new snapshots are idempotent. Saved outputs affected by the correction are
cleared/marked stale until recalculated. DP20 uses m2=1.98kg, m3=0.92kg.

S0110 is the preserved golden reference, not S0100. Both new fits retain its
r_h=61.95415844870695mm, r_s=20mm, nu=0, FOX803-04-154/300lb-in and
803-04-151/650lb-in pair, 2:1 tackle, one active spring per payload (swap),
payloads0/70kg, DP20 theta2=120–190deg, unloaded inversion to-50deg and
15mm Euclidean circle clearance. Spring catalogue travel reserves remain.

S0201 is right-going/CW: Sv102.8713975, Su19.2265589mm; physical p0
1280.296448/2673.112309N for0/70kg. S0202 is left-going/CCW:
Sv119.2061530, Su-17.4754896mm; physical p0=1269.923963/2651.441086N.
Worst residuals are0.327719 and0.293083Nm respectively. Inversion reaches
-50.0000004 and-53.7705918deg; S0201 lies on the retained travel bound.
These are bounded nominal minimax fits across both payloads, not a global
optimality or hardware rating. FOX force/energy limits remain derived from
marked travel, with the inherited0.5mm travel reserve.

Left routing is a true opposite incoming tangent/wrap branch, not only a
negative Su or drawing change. The browser reflects the existing CW route;
the Python geometry uses the opposite tangent analytically. Payout and lever
agree to<1e-10mm in the independent cross-check. The Spring Lab Cable route
selector records the choice. Both directions retain taut cable throughout the
required inversion/working travel.

DP20's Ideal Spring inputs are the0kg S0201 equivalent: cable k=physical k/4,
cable p0=physical p0/2, with the fitted geometry. The70kg alternative remains
in Spring Lab; changing payload alone does not swap a real spring automatically.
All31 previous spring solutions, including S0110, are retained unchanged.
The new records are grouped under11/28 POR. See the dated spring research record.


## Shaft pretension and six-body FBDs — 2026-12-16

Tab0/Tcd0/Tef0 now mean zero-transmitted-torque resultant shaft pull (N),
not slack-span tension. For center distance D, h=sqrt(1-((r1-r2)/D)^2),
the baseline span tension is T0=shaftPretension/(2h). Under signed deltaT,
TU=T0+deltaT/2 and TL=T0-deltaT/2. This symmetric redistribution assumes equal
span axial stiffness and fixed center distance. At equal radii, 3000 N means
1500 N in each span at zero torque. With unequal radii the small h correction
makes the actual unloaded resultant equal the entered shaft force.
If a span would go negative, it is set to zero and the tight span carries
|deltaT|. The status explicitly flags exhausted pretension; this fallback is
an equilibrium demand, not a prediction of slack-belt dynamics or tooth engagement.
Existing saved numeric pretensions (including DP23) are interpreted directly
in this new requested convention. Workbooks are not rewritten.

Link 1 isolates fixed pulley a, its mounting force and holding couple. Its
massless FBD excludes chassis weight; the existing whole-frame support includes
chassis and all mount reactions. Six FBDs appear in order 1 through 6. Each
force readout below a diagram shows current magnitude/direction, peak magnitude,
direction at that peak, and the theta2 where it occurs. Peak directions are
not independent direction extrema. Links 1–5 use local u/v; wheel 6 uses global
y/z, all directions CCW from the positive horizontal axis. Couples also show
current and peak absolute magnitude with CW/CCW sign at the peak.

FBD peaks sweep the working [theta2e,theta2c] at current alpha, beta and loads,
or the current fall trajectory when Fall mode is selected. 360 intervals plus
local refinements (including endpoint-adjacent intervals) estimate peaks;
invalid poses are counted and omitted, without a global-optimality certificate.
Cached results refresh when model, loads or fall settings change, but not just
when current theta2 changes. Global T_ab headlines use the new span allocation.

Run `node verify-belt-preloads.cjs` for independent span/shaft checks, six-body
and virtual-work equilibrium and a dense comparison of vector peak readouts.
Optional arguments select an app directory and saved snapshot JSON for read-only
DP-specific checks. These numerical checks do not establish hardware belt ratings.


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


## Joint load decomposition — 2026-12-16

FBD joint reactions now use R_ij for the total radial vector (force from i on j).
Nested F_ij is the transmitted component excluding all prescribed zero-torque
belt pretensions. T_ab,0/T_cd,0/T_ef,0 arrows are their vector contributions at
that interface. Solid R equals the vector sum of dashed F and preload components;
never add the resultant and its components twice. Equilibrium continues to sum
only the original physical resultant once. Actual belt span forces remain at
their pulley tangencies. Preloads passed through interfaces can cancel at an
adjacent interface; magnitudes cannot be added as scalars.

The tibia's C reaction is R_63 = F_63 + T_ef,0-vector. F_63 includes contact,
wheel gravity/inertia, and EF pull caused by transmitted drive torque. F_g denotes
actual ground contact, not that net wheel-to-tibia reaction. The wheel FBD reports
F_g as a reference resultant of F_n and F_t, which are still the forces used in
its balance. R_23/R_32, R_25/R_52 and R_36/R_63 are action/reaction pairs.
The legacy numeric F12/F32/F25/F14/Fw fields remain total-vector compatibility
aliases; new jointLoads and R12/R32/etc are the explicit interface. Internal
force plots now label these total radial loads R. Joint resultants support
first-order radial bearing screening, not allocation among spaced bearings,
shaft bending, axial loads or 3D packaging.

Fixed Link 1 is pulley a alone. tau_mount,1=ra*deltaTab/1000 and the fall
section defines tauAB=-rb*deltaTab/1000, so tau_mount,1=-q_ab*tauAB. The
magnitudes are 2:1 only for q_ab=2 and the same pose/load. Springs act at separate
mounts; total chassis mounting couple remains Mground. Compare peaks against
peaks, not current values or the separate at-max-power row. The Link 1 annotation
states this distinction. Fall-mode reconstruction now uses the same 800-sample
trajectory resolution as the Fall Recovery current study, with stage dimensions
and all pretensions in its cache key. The worker can seed that exact trajectory.

`node verify-joints.cjs APP SNAPSHOT [DEPENDENCIES]` checks additive components,
six-body equilibrium and pointwise 1m fall belt/mount parity without workbook writes.
For saved DP23: peak AB torque at b=162.033678106 Nm, peak mount=324.067356213 Nm;
maximum pointwise tension-difference mismatch <3e-12 N. Current/peak readouts
include each additive component and each resultant. Numerical analytical model
checks do not establish physical bearing ratings or ground-contact fidelity.
