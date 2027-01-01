# 6. Wing Loads

*Original program(s):* `AIRLOADS+WINGINER+NETLOADS`.

## What this page is for

Three original programs turn the selected wing conditions into spanwise
structural loads. `AIRLOADS` distributes the air load across the span by the
Schrenk approximation from the section data you enter here; `WINGINER`
distributes the wing's own mass the same way, so the inertia relief that
opposes the air load is spanwise too; `NETLOADS` subtracts one from the
other and integrates: net shear, bending and torsion at every strip the
Geometry page divided the wing into. This is the page where the airplane
first gets a beam-loads answer.

## Before this page

[Geometry](01_configuration_layout.md) must carry the wing planform (the
strips come from it), and the load cases this page distributes are
[Flight Envelope](05_flight_envelope.md) selections — each case row can name
the SELECT condition it represents. The section aero inputs below are this
page's own.

## The inputs

The generated field table for this page:
[`_generated/wing_loads.md`](_generated/wing_loads.md).

**Spanwise section data.** Per surface, the quantities `AIRLOADS` needs at
each span station: the section lift-curve slope, the spanwise **twist**
polyline (station, degrees — washout entered as the real distribution, with
as many points as the wing needs), profile drag and section pitching-moment
polylines, taper and tip ratios, and the Schrenk blending parameter. These
come from the airfoil data and the loft; the section `cm` drives torsion
directly, so source it as carefully as the lift.

**Flaps down** (optional). The same twist, profile drag and section `cm`
polylines with the flaps in the landing position. Enter the deflected
section's values over the flap and the clean section's outside it, and enter
a flap end as a step: the same butt line twice, inboard value first. Fill in
all three or leave the group out. A wing case you enter at a flaps-down V-n
point needs them, and is refused by name without them. With them, the program
also picks the critical flaps-down wing conditions itself and balances each one,
and each flaps-extended tail condition, as an airplane case. The entry needs a
flaps-down coefficient set on the [Aerodynamic Data](03_aero_coefficients.md)
page beside it. Both describe one wing: a warning says when their pitching
moments disagree. These cases already hold the flap's air load, so never add the
flap panel load to them.

**Wing panel mass.** `WINGINER`'s smeared structure: the tip-to-root
density ratio that tapers it and the inboard rib station where the panel
starts. The panel weight itself is **not typed here**: it is half the
`WING`-carried `PANEL` rows of the weight database, derived per side, the
same way the fuselage stations are derived from their tagged rows. The
override field exists for the case where you must state a different figure;
when it is set, the page reports the difference against the database rather
than absorbing it.

**Wing parts per mass state** (read-only). Anything on the wing that is
not smeared structure — engines, gear, tip tanks, fuel — is a `POINT`
row of the weight database, and which of those rows are aboard is the
case's loading, entered on the Weight & Mass Properties page. This page
shows, for each flight case, the per-side panel and each point part at its
station, butt line and waterline exactly as the distribution hangs them;
each point is a step in the spanwise inertia diagram, and on a twin the
engine is the largest single relief on the wing. Nothing here is typed:
change the loading, or the item's carriage, on the page that owns it.

**Load cases.** The conditions to distribute: each row carries the
normal and chordwise load factors, the CL, the speed and any unbalanced
rolling moment, either copied from a SELECT condition by name or entered
directly — the sign conventions are the original program's, exactly as
Appendix A prints them. A row that gives only its name is computed at the
V-n point SELECT picked, and every shipped example is entered that way. A
value you type moves the wing load files only: the deck and the critical
loads table keep the V-n point, and the page, the case index and the
deck's case header state each entry and its difference.

## Screenshots

![The Wing Loads page with the Appendix A single loaded: section data,
panel mass and the case table](figures/06_wing_loads__page-ga6-normal.png)

## Worked example — single (`ga6_normal`)

The section data is Appendix A's: slope 0.1075 per degree, a four-point
twist polyline from 5° at the root through the strake kink down to 1.9° at
the tip, flat 0.01 profile drag and −0.03 section moment. The derived panel
is 165 lb per side, the book's figure, tapering at 0.95 with the inboard rib
at butt line 23, and there are **no wing point parts** — the book's single
carries its engine on the nose and its gear on the body, so the wing panel
is all there is. Three cases, the
manual's own: `PHAA` (the positive high-angle-of-attack corner), `TORS` (the
torsion-critical dive-speed case) and `ACRL` (the aileron-roll case with its
unbalanced rolling moment), each with the book's printed factors, CLs and
speeds.

## Worked example — twin (`baron_58`)

The same entry with the twin's estimates: slope 0.107, a straight 3°-to-0°
washout, a derived panel of 280 lb per side at 0.9 taper, inboard rib at the
fuselage side. The difference that matters is the **wing point parts**: per
side, the engine+propeller+nacelle row at the estimated butt line 66, the
main-gear leg at the 57.5-in half-track, the wing fuel at its tank centroid
and a systems row — `POINT`-carriage `WING` rows of the weight database,
aboard when the case's loading says so — together they carry most of what
the wing lifts, and because the distribution reads the same rows the
balanced deck reads, no second list can disagree with the weight page. Two
cases, PHAA and TORS, at the twin's derived corner and dive speeds, each run
at every FLIGHT mass state with the net-governing run delivered.

## Results on this page

Two blocks:

- **Net wing loads per case** (LIMIT, SF stated): the root values — net
  shear, bending and torsion at the side of body — one condition per case.
- **Spanwise wing stations** (LIMIT, SF stated): the full station table —
  running air and inertia loads, integrated shears, bending and torsion at
  every strip, with the torsion axis named (25 % chord unless your reference
  axis says otherwise). This is the printed `NETLOADS` table, and it compares
  with the book as it stands.

Sanity checks: bending grows monotonically root-ward and is maximum at the
side of body; a wing point part shows as a visible step in the shear
curve at its butt line; PHAA governs bending while TORS governs torsion;
and on the single the root bending reproduces Appendix A within the oracle
tolerance.

## Common mistakes

- **Panel weight entered for both sides.** It is per side; doubling it
  doubles the inertia relief and undercuts the net loads.
- **Forgetting the wing-mounted masses.** A twin whose engines are not
  `wing`-tagged `POINT` rows of the database overloads its wing root bending
  by the whole missing relief — the page's mass tie warns, read it.
- **Twist as a single number.** The polyline is the distribution; one point
  makes the wing untwisted from that station outward.
- **Expecting the two blocks to differ by the safety factor.** They do not:
  both are limit, and the per-case root values are the station table's own
  root strip. The `SF` column states the factor neither block applied — that
  is the sizing step's ([Conventions](03_conventions.md)).
- **Case signs.** The case table keeps the original program's sign
  convention — enter cases the way Appendix A prints them, or copy them
  from SELECT by name and do not retype.
