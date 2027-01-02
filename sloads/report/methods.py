"""The methods & limitations statement — one source, every export channel.

A loads deliverable that leaves this tool must carry its own basis. A CSV of
span loads forwarded to a stress engineer, a BDF handed to sbeam, a PDF filed in
a design review — each one has to say, *in band*, that the numbers are LIMIT
and which factor they do not carry, what category they were computed under, how
the tool is verified, and what it does not do. An on-page caption does not
travel with a downloaded file.

So the statement is built **once**, here, and wrapped for each channel
(decision G8-3):

* :func:`methods_statement` -- the full prose block (report §5, ``METHODS.txt``).
* :func:`csv_comment_block` -- the same, ``#``-prefixed, for a CSV header.
* :func:`bdf_comment_block` -- the same, ``$``-prefixed, for a NASTRAN deck.

**Units (M4-20 step 5).** The block states the bundle's unit system in band, so a
forwarded file never needs its units inferred from the magnitude of its numbers.
The statement is *bundle*-wide, not per-channel: one stamp is wrapped for every
channel, and the same block lands on both the human-readable CSVs (N*m, kPa) and
the sbeam decks (N*mm, MPa), so it names both sets and says which files use
which. Pass the same ``system`` the writers were given.

**Determinism.** Nothing here reads the clock. ``generated`` is a caller-supplied
string, omitted when ``None`` -- the GUI passes one, the tests do not. Two runs
of the same project must produce byte-identical output, or the ``.tex`` diff
between two revisions becomes unreadable and the tests turn flaky.

Pure: no I/O, no Streamlit. See ``docs/25_notes/13_step_g8_summary_report_plan.md``
§5 for the content specification this implements.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ..airplane_inertia import basis_statement as inertia_basis_statement
from ..applicability import Exceedance, far23_applicability
from ..basis import OVER_LIMIT_ADVICE, OVER_LIMIT_SENTENCE, basis_lines, over_limit
from ..constants import ULTIMATE_FACTOR
from ..mass_distribution import fuel_basis
from ..models import SCHEMA_VERSION, Project
from ..power import power_basis
from ..safety_factors import ENGINE_FAILURE_NOUN, GoverningTable, factor_paragraph
from ..units import (
    Channel,
    UnitSystem,
    deliverable_units,
    system_name,
    units_statement,
)
from .render import format_value, ultimate_units

#: Bumped with the tool, not the schema; stamped into every channel so a stray
#: CSV can be traced back to the build that produced it.
TOOL_NAME = "sloads"

#: Errors a defensive block tolerates -- the same set the report content model
#: catches. A half-filled project must still get its methods statement.
_CALC_ERRORS = (ValueError, ZeroDivisionError, KeyError, IndexError, TypeError,
                AttributeError)

#: The standing disclaimer (SUMMARY_REPORT.md §4.6 item 9), and the **one**
#: wording of it. It used to live on the report's title page alone (review
#: **F-R3**) — a page that does not travel with a forwarded CSV, deck or
#: METHODS.txt, which are exactly the files that reach a reader who never sees
#: the cover. It now leads the statement, so it is in band on every channel, and
#: ``latex.py``'s title page quotes this constant rather than restating it (the
#: title page adds its own pointer to the methods section; the disclaimer itself
#: is this text).
STANDING_DISCLAIMER = (
    "This is an initial-concept loads analysis. It is not a certification "
    "document, not a stress report, and not a substitute for the analyst's own "
    "judgement."
)

#: The approved deviations from McMaster's manual, with their citations.
#: The authoritative register is ``docs/20_theory/02_approved_corrections.md``;
#: this is its one-line-per-entry export form. Keep the two in step -- a
#: correction that is not declared here is invisible to the analyst reading the
#: deliverable, which is the whole point of declaring it. Kept in the register's
#: own order, which is chronological by approval.
#:
#: ``(register_heading, key, label, text)``. The first field is the register entry's
#: ``###`` heading, verbatim and up to the ``*(approved ...)*`` suffix; it never
#: prints. It exists so ``tests/test_methods_stamp.py`` can check this tuple
#: against the register **itself** rather than against the statement rendered
#: from it -- the guard was previously circular and could not see four missing
#: entries (2026-09-04 review R-3, issue #174).
#:
#: ``key`` is what the code cites the correction by, where it departs from the
#: source: a comment or docstring naming the register and then the key,
#: ``02_approved_corrections.md`` ``§<key>`` (design note 91, D-91.9). It never
#: prints. ``tests/test_approved_corrections.py`` holds the register and the code
#: to each other through it, both ways: every entry cited, every citation an entry.
#:
#: ``label`` opens the printed line. It is the **FAR reference where a single
#: regulation governs the deviation, and the source program otherwise** (owner
#: ruling 2026-09-05): three of the seven entries deviate from the manual's own
#: arithmetic rather than from a regulation, and the LANDLOAD pair each span
#: several, so a FAR-shaped label there would assert a scope narrower than the
#: correction. The FAR range is stated inside the text, where it can be a range.
APPROVED_CORRECTIONS = (
    ("23.361(a)(1) takeoff-torque factor",
     "23.361(a)(1)",
     "23.361(a)(1)",
     "Takeoff-torque factor: the mean-torque factor is applied to the "
     "takeoff case too, per AC 23-19A / Amdt 23-45; the manual prints "
     "the pre-amendment unfactored value."),
    ("23.361(a)(3) turboprop-malfunction mean-torque factor",
     "23.361(a)(3)",
     "23.361(a)(3)",
     "Turboprop-malfunction case uses the mean-torque factor rather "
     "than the manual's unfactored torque."),
    ("23.427(a) unsymmetrical-tail candidate set",
     "23.427(a)",
     "23.427(a)",
     "Unsymmetrical-tail search restores the full SELECT.BAS candidate "
     "set, including the two conditions the printed listing omits."),
    ("Truncated `.BAS` constants go exact; the surviving `*_SUITE` twin",
     "BAS-constants",
     "CONSTANTS",
     "Shared constants the source truncated -- 57.3 deg/rad, 32.2 for g, "
     "the V^2/295 dynamic-pressure divisor, 1.15*88/60 for kt->ft/s and "
     "FLTLOADS' private speed of sound -- read their exact owners. q "
     "falls 0.08% uniformly; the printed figures this carries outside "
     "0.1% are listed in the corrections register. One survivor: "
     "the suite kt->ft/s factor is kept for VSF alone, because the "
     "ENGLOADS gyro-thrust oracle prints its truncated form."),
    ("LANDLOAD's `BETA` carries the wrong sign on attitudes 2 and 3",
     "LANDLOAD-beta-sign",
     "LANDLOAD",
     "The landing-gear resultant angle BETA is (GAMMA - ground angle) on "
     "every attitude, per the manual's own construction figures; the "
     "source writes +ground angle on attitudes 2 and 3, which moves the "
     "lever arms and the reaction directions of the level-landing and "
     "braked-roll cases (23.479(a), 23.493)."),
    ("LANDLOAD's airplane-datum lift term and moment transform carry the same "
     "wrong sign",
     "LANDLOAD-datum",
     "LANDLOAD",
     "The airplane-datum wing-lift term and the roll/yaw moment transform "
     "are rotated through the case's own measured ground angle rather "
     "than the source's longhand +ground angle, which put the lift's body "
     "drag component aft and rotated moments opposite to the forces they "
     "act with (23.479-23.483)."),
    ("WINGGEOM's strip sum goes closed-form",
     "WINGGEOM-strip-sum",
     "WINGGEOM",
     "Surface area, MAC and the two first moments are integrated in "
     "closed form from the entered leading- and trailing-edge polylines, "
     "not summed over a strip count the manual never prints. Every "
     "Appendix A surface lands within 0.084%; the printed wing figures "
     "are matched less closely than by the manual's own 20-strip sum, "
     "because the entered planform is the input and the printed derived "
     "values carry WINGGEOM's own discretisation error."),
    ("`FS 50 PERCENT HORIZ TAIL` prints the real station, not zero",
     "SELECT-fs50-htail",
     "SELECT",
     "The fuselage-loads summary states the entered fuselage station of "
     "the 50 per cent horizontal-tail MAC; the source prints zero there "
     "while computing with the real station, which the unbalanced "
     "pitching moment printed beside it closes only against. Nothing "
     "computed is affected: the printed cell is read by no calculation."),
    ("23.349(a)(2) other-side percentage — 75 % flat, not the manual's 70→75 %",
     "23.349(a)(2)",
     "23.349(a)(2)",
     "Accelerated roll: the other wing carries 75 per cent of the semispan "
     "airload at every weight, per 23.349(a)(2) as amended by Amdt 23-48; "
     "the manual's linear 70-to-75 per cent rule is the pre-1996 wording "
     "(71.03 per cent on its worked example). The airplane load factor at "
     "the roll point becomes 0.875 n1 and the unbalanced rolling moment "
     "falls to a quarter of condition A's root bending; the governing "
     "side's air load, condition A's, is unchanged."),
    ("LGFACTOR's energy ratio is the gear factor, not the airplane load factor",
     "23.473(e)",
     "23.473(e)",
     "Landing load factor: LGFACTOR's drop-test energy ratio is the peak "
     "gear force over the weight -- the ground reaction factor NLG -- and "
     "the airplane inertia factor is NLG + L, per 23.473(e) and LANDLOAD's "
     "own NAP = NLG + LF. The source prints the ratio as N and N - L as the "
     "gear factor, subtracting the wing lift twice; Appendix A p236's "
     "printed N is locked as NLG, and the gear reactions rise wherever the "
     "energy value governs."),
    ("Subroutine 10000: two fits of one figure, one per surface",
     "SELECT-sub10000",
     "23.367 / 23.423",
     "Large-deflection control effectiveness: the source lists two fits "
     "of the same published chart. The one-engine-out rudder uses "
     "ONENGOUT's, which follows the chart; the elevator keeps SELECT's, "
     "which the printed unchecked-manoeuvre loads were computed from and "
     "which gives the larger load. The static rudder conditions take no "
     "large-deflection reduction."),
    ("The airplane's inertia comes from its distributed masses",
     "inertia-distributed",
     "23.423(b) / 23.443(c) / 23.367",
     "Airplane inertia: on the distributed inertia basis the checked-"
     "manoeuvre, side-gust and engine-out loads use the pitch and yaw "
     "inertia of the payload case's own masses, and the engine failure is "
     "run at every flight payload case; the manual estimates both from "
     "weight and length as slender rods. The INERTIA BASIS line says which "
     "basis this project is on."),
    ("The wing panel mass acts where the wing item is entered",
     "WINGINER-panel-mass",
     "WINGINER",
     "Wing panel mass: the panel's strips keep the manual's spanwise shape "
     "and are centred on the entered wing item's own station and waterline, "
     "as the balanced deck has them; the manual puts them on the 50% chord "
     "line whatever the weight data says. Wing torsion moves with the "
     "difference; shear and bending do not."),
    ("The side gust's lateral mass ratio follows 23.443(c)",
     "23.443(c)",
     "23.443(c)",
     "Side gust: the lateral mass ratio is the regulation's, 2W/(rho c g a S) "
     "multiplied by (K/l)^2; the original program divides by it, which holds "
     "the gust alleviation factor at its 0.88 limit and gives a fin load 3 to "
     "5% higher."),
    ("The body's load on the wing takes off everything the wing carries",
     "SELECT-body-on-wing",
     "SELECT fuselage",
     "Fuselage load on the wing: the wing lift less, at the case's load "
     "factor, everything the wing carries in that payload case (structure, "
     "wing fuel, wing-mounted engines and gear), which is the body beam's "
     "wing reaction; the manual takes off the wing's own weight only. The "
     "maximum down load on the wing is searched on it."),
    ("The checked pull-up's unbalanced moment is nose-up positive",
     "SELECT-pitch-sign",
     "SELECT h-tail",
     "Unbalanced pitching moment about the CG of the 23.423(b) checked "
     "manoeuvres: stated nose-up positive, as the unchecked ones are; the "
     "manual prints the checked pair with the opposite sign."),
)

#: Limitations that hold for every run, regardless of project content, as
#: ``(key, text)``. Each is phrased in engineering terms with no tracking
#: identifier: the statement is read by an analyst, and SUMMARY_REPORT.md 5
#: excludes internal development artifacts (backlog IDs, ticket references,
#: source paths) from the deliverable. The tracking IDs for these gaps stay in
#: the repository's backlog.
#:
#: **The keys are the completeness contract** (review **F-R4**, which found the
#: list was not "every open caveat"): ``tests/test_methods_stamp.py`` pins the
#: key set, so opening or closing a caveat is a visible edit in the same commit
#: rather than a silent omission. Where the caveat also travels **in band** on a
#: case or a deck, the wording is the owning module's constant, not a paraphrase
#: — a caveat that reads differently in the deck and in the controlling document
#: is two caveats. Project-dependent caveats are *not* here: they are the
#: conditional blocks below (closure fallback, assumed spars, assumed tail
#: planforms), which state themselves only when they apply.
def _standing_limitations() -> tuple:
    """``((key, text), ...)`` — deferred so the owning modules import lazily."""
    from ..modules.balance import AILERON_COUPLE_NOTE, LATERAL_AERO_NOTE
    from ..modules.one_engine_out import PROPELLER_ONLY_NOTE

    return (
        ("control-surface-distributions",
         "Control-surface distributions are the *standard simplified* forms (not "
         "a measured or CFD chordwise distribution)."),
        # `export-case-filter`, `flight-only-body-deck` and `centerline-clamp`
        # were RETIRED by note 56 D-56.2, not reworded. Each stated a limitation
        # of a PER-COMPONENT deck -- that the wing and control-surface exports
        # escaped the governing-set filter, that the fuselage view was
        # flight-only, that the wing stick model's SPC sat at BL 0 and so
        # reported a half-span total rather than a root load. Those decks no
        # longer exist. The assembled full-span deck each caveat pointed the
        # reader TOWARD is now the only view there is, so the sentences have no
        # subject left; keeping them would describe the deliverable as having a
        # limitation it cannot have. Retiring a caveat is the one edit that can
        # quietly widen a claim, so it is recorded here and in the same commit
        # as the deletion, against the key set in `tests/test_methods_stamp.py`.
        # Decisions G-9 and D-28. Stated as a standing limitation rather than
        # left to be inferred from the absence of a comparison: a reader who
        # finds two governing tables and no envelope over them should be told
        # that this is a decision, and why, not left to assume an oversight.
        # D-28 (2026-08-18) made it permanent and gave it the reason that does
        # not depend on how the tables are read -- the pressure companion below.
        # G-9's original safety-factor argument is deliberately absent: G-10
        # retracted it (both families are limit x 1.5).
        ("ground-flight-separate-families",
         "Ground and flight cases are SEPARATE GOVERNING FAMILIES and no single "
         "envelope over both is claimed — a permanent decision, not work "
         "pending. They are never compared for a maximum: the two load "
         "different structure by different paths, and the value of a governing "
         "table is naming WHICH case governs, which a cross-family max() "
         "destroys. On the fuselage the families are also assessed with "
         "DIFFERENT INTERNAL-PRESSURE COMPANION CASES, so their station "
         "extremes belong to different total load states and are not "
         "comparable quantities; this tool excludes pressurization permanently "
         "(see below), so it cannot form the correct combined state from its "
         "own outputs at all. Wing and empennage carry no such companion, but "
         "the deliverable stays per family uniformly. A consumer sizing "
         "structure that sees both (a fuselage frame, a wing carry-through) "
         "must therefore take the worst of the two families themselves, per "
         "station, with their own pressure cases in hand, keeping each "
         "extreme's case identity."),
        ("pressurization",
         "Pressurization is OUT OF SCOPE for this tool — a permanent exclusion, "
         "not a gap awaiting work. No cabin differential-pressure case (14 CFR "
         "23.365 / 25.365) is computed, and no pressure load is combined with any "
         "flight or ground case. For a pressurized fuselage the stress team adds "
         "the pressurization cases (the operating differential and the relief-"
         "valve over- and under-pressure conditions) and their combination with "
         "these loads; the loads in this deliverable must not be read as the "
         "complete set for one. (The unrelated `pressurized` flag on the "
         "weight estimate is a structural-weight allowance in the WTESTIMA "
         "regression, not a load case.)"),
        ("lateral-aero",
         "Lateral aerodynamics: " + LATERAL_AERO_NOTE + "."),
        ("engine-failure-propeller-only",
         "Engine failure: " + PROPELLER_ONLY_NOTE[0].upper() + PROPELLER_ONLY_NOTE[1:]
         + "."),
        ("aileron-couple",
         "The aileron rolling moment (23.349) is applied as a lumped free couple "
         "at the wing aerodynamic centre: " + AILERON_COUPLE_NOTE + "."),
        # The deck says the same sentence after a "CAVEAT:" lead-in; here it opens
        # a bullet, so only its first letter differs.
    )


def _ult_markers(system: UnitSystem) -> str:
    """The ``-ULT`` markers a bundle in ``system`` can actually contain.

    Derived from the unit sets rather than listed by hand, so it cannot fall out
    of step with what the writers emit -- the hard-coded list this replaced still
    named the pre-M4-20 set and would have advertised markers no file carried.
    Both channels contribute: in SI the solver deck adds ``Nmm-ULT``/``MPa-ULT``
    to the human channel's ``Nm-ULT``/``kPa-ULT``.
    """
    seen: Dict[str, None] = {}  # ordered set
    for channel in (Channel.HUMAN, Channel.SOLVER):
        u = deliverable_units(system, channel)
        for dim in (u.force, u.torque, u.moment, u.pressure):
            seen[ultimate_units(dim.label)] = None
    return ", ".join(seen)


def _units_block(system: UnitSystem) -> List[str]:
    """The bundle's UNITS statement -- one system, and the channels it splits into.

    This is bundle-wide prose, not a per-file line: one stamp is wrapped for every
    channel (decision G8-3), and the Export page puts the *same* block on the
    human load-case CSVs and on the sbeam CSVs/decks. A channel-specific statement
    would therefore be wrong on half the files it lands in, so the statement names
    both sets and says which files use which -- the solver set's CSV companions
    by name, because a data/ table written in N-mm under a line that put every
    data/ table in N-m was the statement wrong on those files (#529 item 20).
    """
    human = deliverable_units(system, Channel.HUMAN)
    solver = deliverable_units(system, Channel.SOLVER)
    carve_out = (
        "Airspeed is KEAS and altitude is ft in both systems (aviation standard, "
        "never converted)."
    )
    def dims(u):
        return (u.force, u.length, u.moment, u.pressure)

    if dims(human) == dims(solver):
        # Imperial: one set does both jobs, so do not imply a split that isn't there.
        return [f"UNITS: {units_statement(human)} throughout. {carve_out}"]
    def listed(u):
        # Just the units -- the system is already named once, at the front.
        return f"{u.force.label}, {u.length.label}, {u.moment.label}, {u.pressure.label}"

    return [
        f"UNITS: {system_name(system)}. Human-readable deliverables (report, "
        f"load-case CSVs, the issue package's data/ tables) are in "
        f"{listed(human)}; the sbeam "
        f"solver decks -- the LRA beam model and the mass model -- and their "
        f"companion CSVs -- the applied-load files (*_applied_loads.csv) and "
        f"the gear load report (gear_loads.csv) -- are in "
        f"{listed(solver)}, as each file's column headings state -- a "
        "deck whose GRID coordinates are mm and whose FORCE cards are N is only "
        "correct when its MOMENT cards are N*mm and its stresses MPa. "
        + carve_out,
    ]


def _axes_block() -> List[str]:
    """The bundle's AXES statement -- which way the coordinates point (#242).

    The requirement these files exist to serve is that their contents are in
    airplane global coordinates and are readable without the repository. The
    2026-09-08 CSV review (C2) found the data met it and the self-description did
    not: every per-file block said "right-handed about the airplane axes" and
    named its torsion axes, and no delivered file anywhere said that ``x`` is the
    fuselage station positive aft. A reader who has the sign convention but not
    the frame it is about has nothing.

    One stanza, in the stamp every channel already carries, so it lands on the
    applied-load files, the case index, the gear report, the safety-factor table,
    the per-module CSVs, the V-n conditions, ``METHODS.txt`` and the decks at
    once -- rule 3's single owner, and the reason this is four lines rather than
    a sentence repeated in nine header blocks.

    Takes no project: the frame is the suite's, the same on every airplane, and
    the words are
    :data:`~sloads.export.coordinates.AIRPLANE_AXES`/:data:`~sloads.export.
    coordinates.AXES_NOTES` -- read from the module that owns the map rather
    than respelt here, so an axis that is ever flipped is flipped in one file and
    this statement follows it.
    """
    from ..export.coordinates import AIRPLANE_AXES, AXES_NOTES

    axes = "; ".join(f"{sym} = {name}, {sense}"
                     for sym, name, sense in AIRPLANE_AXES)
    return [f"AXES: Airplane coordinates -- {axes}."] + [
        f"  {note}" for note in AXES_NOTES]


def _safety_factor_block(project: Project) -> List[str]:
    """The governing-table override declaration (M4-8 / G-11), or nothing.

    Silent when the table is the regulation's own values — which is the shipped
    state, and the reason this block cannot make an unmodified bundle differ by a
    single byte. It speaks only when there is a deviation to declare.
    """
    from ..safety_factors import GoverningTable

    table = GoverningTable.for_project(project)
    if not table.has_overrides:
        return []
    out = ["SAFETY FACTOR OVERRIDES: the governing safety-factor table has been "
           "edited for this project. The factors below are NOT the values 14 CFR "
           "23.303/25.303 derives, so the factor stated against every case "
           "under them — and the ultimate load a sizing analysis will derive "
           "from it — reflects the override, not the regulation."]
    for row in table.overrides:
        risk = (" *** BELOW THE REGULATION — CERTIFICATION RISK ***"
                if row.below_regulation else "")
        out.append(f"  - {row.label} ({row.far_reference}): SF = {format_value(row.factor)} "
                   f"(regulation derives {format_value(row.derived_factor)}).{risk} "
                   f"Basis: {row.basis or '(none stated)'}")
    out.append("")
    return out


def _basis_block(project: Project, system: UnitSystem, *,
                 advise_basis: bool = True) -> List[str]:
    """The certification basis, and on Part 23 any applicability limit exceeded.

    Design note 80 D-80.7 and D-80.10: in band on every channel, because a
    reader of a forwarded deck cannot see the GUI banner. The wording is
    :mod:`sloads.basis`'s; the exceedances are worded here, in ``system``.
    ``advise_basis`` is False where the project as entered is already on Part 25
    and ``project`` is its reduction (design note 87 D-87.6).
    """
    out = list(basis_lines(project))
    exceedances = over_limit(project)
    if exceedances:
        out.append("  FAR 23 applicability exceeded on:")
        out.extend(f"    - {e.label}: {exceedance_statement(e, system)}"
                   for e in exceedances)
        out.append(f"  {OVER_LIMIT_SENTENCE}"
                   + (f" {OVER_LIMIT_ADVICE}" if advise_basis else ""))
    return out


def _category_block(project: Project) -> List[str]:
    """The category, or the concept-mode caveat.

    The applicability exceedances moved to :func:`_basis_block` at #441, which
    states them on any category: until then an N, U or A airplane over the
    Part 23 limits was told it was inside the band.
    """
    speeds = project.speeds
    category = (speeds.category if speeds is not None else "") or "(not set)"
    if not project.is_concept:
        inside = ("" if far23_applicability(project) else
                  " The airplane is inside the certificated band this "
                  "replication is calibrated to.")
        return [f"CATEGORY: FAR 23 category '{category}'.{inside}"]

    return [
        "CATEGORY: CONCEPT (C) -- UNVERIFIED EXTRAPOLATION. These loads are a "
        "concept-mode extrapolation above the FAR 23 calibration band, not a "
        "certified analysis, and the load factors are user-declared rather than "
        "capped by 14 CFR 23.337.",
    ]


def exceedance_statement(e: Exceedance, system: UnitSystem) -> str:
    """``"<value> <unit> exceeds the limit of <limit> <unit>"`` in ``system`` --
    the one wording the methods block and the GUI banner both print (#321).

    Until #321 both spelled ``{value:,.0f}`` with no unit at all, so an SI
    file's comment block stated a pound figure as a bare number under a
    "mixed units" exemption from note 65. A count (``dim is None``) prints as
    the integer it is.
    """
    from .content import Units

    if e.dim is None:
        return (f"{format_value(round(e.value))} exceeds the limit of "
                f"{format_value(round(e.limit))}")
    u = Units(system)
    unit = u.label(e.dim)
    return (f"{u.plain(e.value, e.dim)} {unit} exceeds the limit of "
            f"{u.plain(e.limit, e.dim)} {unit}")


def _closure_block(project: Project) -> List[str]:
    """The fuselage closure statement -- one path since note 64 retired the
    whole-body fallback and its caveat."""
    loads = project.loads
    body = getattr(loads, "body_net", None) if loads is not None else None
    if not body:
        return []
    return [
        "  Fuselage closure: the wing reacts the body at the wing station -- "
        "force and couple, what the wing post carries (design note 64 D-64.5); "
        "the forward body is integrated nose to front spar and the aft body "
        "tail to rear spar, positive for an up load, and the two terminals, "
        "the box's applied rows and the reaction close both the vertical "
        "residual and the moment (Ref 1 Ch 15 p103)."
    ]


def _spar_block(project: Project) -> List[str]:
    loads = project.loads
    body = getattr(loads, "body_net", None) if loads is not None else None
    if body and any(getattr(b, "spars_assumed", False) for b in body):
        return [
            "  Wing spar stations were ASSUMED (front/rear spar chord fractions not "
            "entered); the carry-through reaction location is a default, not an input."
        ]
    return []


#: Component key -> the name the deliverable calls it. The planform block below
#: reads this rather than printing ``htail``, because the statement is read by an
#: analyst, not by the code that produced it.
_TAIL_LABELS = {"htail": "Horizontal tail", "vtail": "Vertical tail"}


def _lateral_body_aero_block(project: Project) -> List[str]:
    """Which state the L-7 term is in **for this project** (decision L-7.16).

    The standing limitation states what the term is and which way each lateral
    degree of freedom errs without it; this line says whether *this* bundle
    applied it, and on what basis, so the controlling document and the case
    notes agree without the reader having to open a deck header."""
    aero = project.aero_coeffs
    inp = aero.lateral_body_aero if aero is not None else None
    if inp is None or not inp.enabled:
        return ["  Lateral body aero (L-7) is DISABLED for this project: the lateral "
                "cases carry the fin's sideslip load only, and each states the "
                "estimated wing-body side force and yawing moment it does not carry."]
    basis = ("entered Cy_beta and Cn_beta" if inp.cy_beta is not None and inp.cn_beta is not None
             else "DATCOM 5.2.1.1 / 5.2.3.1 from the fuselage outline, per case"
             if inp.cy_beta is None and inp.cn_beta is None
             else "one derivative entered, the other from DATCOM")
    return [f"  Lateral body aero (L-7) is ENABLED for this project ({basis}): "
            "the lateral cases carry the wing-body side force and yawing moment "
            "in sideslip beside the fin's load, and each states the applied "
            "numbers and the net fin+body Cn_beta."]


def _flaps_down_block(project: Project) -> List[str]:
    """What the flaps-down airplane cases hold and leave out (design note 89), only
    where the project has them: the deck's own sentence."""
    from ..modules.wing_variants import flaps_down_statement

    try:
        statement = flaps_down_statement(project)
    except _CALC_ERRORS:
        return []
    return [f"  {statement}"] if statement else []


def _tail_planform_block(project: Project) -> List[str]:
    """The ASSUMED-planform caveat, per surface, only where it is assumed.

    ``tail_geometry.resolve_tail_planform`` derives a **rectangular** planform
    from the area/span scalars whenever ``geometry.surfaces`` carries no entry for
    the surface, and marks it ``assumed``. That marker reached the page, the CSV
    and the tail-span result and stopped there, so the report — the controlling
    document — described a distribution as if the planform had been entered
    (review **F-R4**). Resolved from the project's own inputs rather than from a
    persisted result, so a headless bundle states it too.
    """
    from ..tail_geometry import resolve_tail_planform

    out: List[str] = []
    for component, label in _TAIL_LABELS.items():
        try:
            planform = resolve_tail_planform(project, component)
        except _CALC_ERRORS:
            # A half-filled project must still produce its statement -- the
            # methods block is how an analyst finds the gaps (SUMMARY_REPORT 3.4).
            continue
        if planform is not None and planform.assumed:
            out.append(
                f"  {label} planform ASSUMED: derived as a rectangle from the "
                f"area and span scalars (no '{component}' entry in the geometry "
                "surfaces). A tapered surface carries its load further inboard, "
                "so root bending here is conservative but the station-by-station "
                "distribution is not the surface's own."
            )
    return out


#: The documents' numbered references, ``(name, entry)`` (#240 R22): the oracle
#: report cited "Reference 1 page 103" and "page 198" with no list saying what
#: Reference 1 is. The one owner; ``tests/test_oracle_report.py`` refuses a
#: "Reference N" in the rendered document that this does not define.
REFERENCES: Tuple[Tuple[str, str], ...] = (
    ("Reference 1",
     "McMaster, H. C., \"FAR 23 Loads\", Aero Science Software, Wichita, KS, "
     "1996: the theory manual and program listings, reference 1 of "
     "Reference 2. Its Appendix A is the printed example this analysis is "
     "checked against, and page numbers cited are its own."),
    ("Reference 2",
     "Miedlar, P., \"User's Guide for FAR23 Loads Program\", "
     "DOT/FAA/AR-96/46, University of Dayton Research Institute for the FAA "
     "under Grant 93-G-051, March 1997 (NTIS). Table 2.2 gives the module "
     "data flow."),
)


def methods_statement(
    project: Project,
    *,
    generated: Optional[str] = None,
    tool_version: str = "",
    scope: str = "",
    deselected_case_ids: Optional[List[str]] = None,
    system: UnitSystem = UnitSystem.IMPERIAL,
    advise_basis: bool = True,
    entered: Optional[Project] = None,
) -> str:
    """The full methods & limitations statement for ``project``.

    ``entered`` is the project as entered, when ``project`` is a reduction of it
    (the oracle report's, #520). The fuel basis is stated for the entered one: the
    reduction drops the usable-fuel tags, and a statement built on it denied fuel
    the project enters and listed zero-fuel cases the case index says were not run.

    One basis (note 49 OR-116): every stamped file -- deck, case index, gear
    report, per-module CSV, text report -- says LIMIT; the ``channel`` argument
    note 48 gave this statement went at #29. A stamped file that
    travels on its own must state **its own** basis -- a bundle-wide sentence
    that was true of the deck and false of the CSV beside it is the F-R1 defect
    class, one level up (G8.3).

    ``generated`` is the caller's timestamp string (omitted when ``None`` -- see
    the module docstring on determinism). ``scope`` describes what this export
    contains ("full case set" / "governing case set"); ``deselected_case_ids``
    lists any case an opt-out filter removed, because an analyst must never
    silently receive a filtered set.

    ``system`` (M4-20 step 5) is the system the *bundle* was written in, and it
    must be the same value the writers were given -- this block is the in-band
    statement that makes a forwarded file self-describing, so a stamp that
    disagrees with its own numbers is worse than no stamp at all. It is the
    bundle's system, not a channel's: see :func:`_units_block`.
    """
    # Every stamped deliverable (deck, CSVs, both reports) carries this
    # statement, so a project whose basis and category cannot run together
    # (design note 80 D-80.3) is refused here by the model's one sentence:
    # no file can leave the tool stamped "Part 25" on Part 23 load factors.
    problem = project.basis_problem()
    if problem:
        raise ValueError(problem)
    L: List[str] = []
    L.append("METHODS AND LIMITATIONS")
    L.append("")

    # 0. Standing disclaimer ------------------------------------------------- #
    # SUMMARY_REPORT.md 4.6 item 9. Stated first rather than last: it governs how
    # much weight everything below can bear, and a reader who skims only the head
    # of a stamped CSV or deck must still meet it (review F-R3).
    L.append(f"STATUS: {STANDING_DISCLAIMER}")
    L.append("")

    # 1. Basis --------------------------------------------------------------- #
    # The paragraphs are those of the project's basis, as each case states (#511).
    table = GoverningTable.for_project(project)
    engine_ultimate = table.row("ENGINE FAILURE VC").paragraph(project.is_part25)
    # A prescribed-ultimate family is named only where this program computes a
    # case of it, under the paragraph of the project's basis (#529 item 12b):
    # the emergency-landing row is NOT COMPUTED, and 23.561 is no Part 25 rule.
    emergency = table.row("EMERGENCY LANDING")
    ultimate_families = f"14 CFR {engine_ultimate} {ENGINE_FAILURE_NOUN}" + (
        f", and {emergency.paragraph(project.is_part25)} emergency-landing inertia"
        if emergency.computed else "")
    L.append(
        f"BASIS: All loads reported here are LIMIT -- the safety factor is "
        f"stated but NOT applied, anywhere in sloads, including the "
        f"exported sbeam deck. APPLY IT IN THE SIZING ANALYSIS. Every case "
        f"states its factor in an 'SF' column or an 'SF=' marker; the "
        f"default is {ULTIMATE_FACTOR} per {factor_paragraph(project.is_part25)}, "
        f"and 'N/A' means no factor applies to that condition because "
        f"it states no load. Load quantities carry plain units. The one "
        f"exception is a load computed ALREADY ULTIMATE -- "
        f"{ultimate_families} -- which the regulation "
        f"prescribes as ultimate and which states its own factor; where "
        f"that factor is the regulation's, apply nothing further to it. "
        f"Where EVERY row of a file is already "
        f"ultimate its load columns carry a '-ULT' marker "
        f"({_ult_markers(system)}). Where a file MIXES bases -- as the "
        f"vertical tail's do, since {engine_ultimate} is an ultimate case among "
        f"limit ones -- the columns stay plain and the per-row 'SF' cell is "
        f"the basis: a column heading must not state a basis true of only "
        f"some of its rows. The "
        f"special factors of Subpart D (23.619 special, 23.621 casting, "
        f"23.623 bearing, 23.625 fitting) are the sizing analysis's and are "
        f"applied by no part of sloads. Load factors (n, Nz) are limit and "
        f"dimensionless, and geometry, weights, inertias, areas, speeds and "
        f"angles are never scaled."
    )
    L.append("")

    # 1a. Safety-factor overrides -------------------------------------------- #
    # G-11 mitigation 1: an override cannot be silent. It is stated here, in the
    # stamp every companion file and deck carries, so a reader of ANY single
    # stamped file learns that a factor is not the regulation's own -- the
    # APPROVED_CORRECTIONS precedent, where an undeclared deviation is invisible
    # to the analyst, which is the whole point of declaring it.
    L.extend(_safety_factor_block(project))

    # 1a'. Fuel basis --------------------------------------------------------- #
    # Design note 75 D-75.11: the minimum-weight rule, the structural reserve
    # not taken and whether a zero-fuel case was run are as much a statement
    # about every load as the factor is, so they travel the same way.
    L.append("FUEL BASIS: " + " ".join(
        fuel_basis(entered if entered is not None else project).lines))
    L.append("")

    # Inertia basis: whose pitch and yaw inertia the tail loads use (design note
    # 86 D-86.9, #487), a statement about those loads as the fuel basis is.
    L.append("INERTIA BASIS: " + inertia_basis_statement(project))
    L.append("")

    # 1a''. Power basis -------------------------------------------------------- #
    # Design note 21 §10 (#226): which end of 25.321(b)'s thrust range the
    # cases carry is a statement about every flight load, so it travels with
    # the fuel basis.
    L.append("POWER BASIS: " + power_basis(project))
    L.append("")

    # 1b. Units -------------------------------------------------------------- #
    L.extend(_units_block(system))
    L.append("")

    # 1c. Axes --------------------------------------------------------------- #
    # Beside the units, because they answer the same question about the same
    # numbers: a column of forces is unusable without both the size of the unit
    # and the direction it acts in, and until #242 a forwarded file carried only
    # the first.
    L.extend(_axes_block())
    L.append("")

    # 2. Certification basis and category ------------------------------------ #
    # Design note 80 D-80.7: which rule set the loads are, stated in band.
    L.extend(_basis_block(project, system, advise_basis=advise_basis))
    L.append("")
    L.extend(_category_block(project))
    L.append("")

    # 3. Verification status ------------------------------------------------- #
    L.append(
        "VERIFICATION: The FAR 23 general-aviation path is oracle-locked to the "
        "printed Appendix A example of Reference 1 (McMaster, FAR 23 LOADS) within "
        "+/-0.1%. Appendix B (the 10-place twin turboprop) is NOT IN the available copy "
        "of the reference (pp 251-372 are missing), so twin-only and turbopropeller-only cases are CLOSURE-LOCKED, "
        "NOT ORACLE-LOCKED: they are validated by sub-formula exactness against the "
        "original .BAS source plus physics/integration closure. Treat twin-specific "
        "results accordingly."
    )
    L.append("")

    # 4. Modernized math ----------------------------------------------------- #
    L.append(
        "MATH: Equations are modernized (math.pi and clean algebra) rather than "
        "reproducing the source program's 3.1416 literal, so agreement with the "
        "manual's printed figures is tolerance-based (+/-0.1%), not exact."
    )
    L.append("")

    # 5. Approved corrections ------------------------------------------------ #
    L.append("APPROVED CORRECTIONS (deliberate, documented deviations from the source manual):")
    L.extend(f"  {label}: {text}" for _, _, label, text in APPROVED_CORRECTIONS)
    L.append("")

    # 6. Known limitations --------------------------------------------------- #
    L.append("KNOWN LIMITATIONS:")
    L.extend(_closure_block(project))
    L.extend(_spar_block(project))
    L.extend(_tail_planform_block(project))
    L.extend(_lateral_body_aero_block(project))
    L.extend(_flaps_down_block(project))
    L.extend(f"  {text}" for _, text in _standing_limitations())
    L.append("")

    # 7. Scope of this export ------------------------------------------------ #
    if scope or deselected_case_ids:
        L.append(f"SCOPE OF THIS EXPORT: {scope or 'full case set'}.")
        if deselected_case_ids:
            L.append(
                "  DESELECTED cases (present in the analysis, EXCLUDED from this "
                f"export): {', '.join(deselected_case_ids)}"
            )
        L.append("")

    # 8. Provenance ---------------------------------------------------------- #
    L.append("PROVENANCE:")
    L.append(f"  Tool: {TOOL_NAME} {tool_version}".rstrip())
    # The tool's current schema, not project.schema_version: io.load_project
    # migrates an older file forward in memory, so the data in this export
    # conforms to SCHEMA_VERSION regardless of what the file on disk said.
    L.append(f"  Project schema version: {SCHEMA_VERSION}")
    if project.schema_version != SCHEMA_VERSION:
        L.append(f"  (loaded from a v{project.schema_version} file and migrated forward)")
    if project.name:
        L.append(f"  Project: {project.name}")
    for label, value in (
        ("Engineer", project.engineer),
        ("Date", project.date),
        ("Revision", getattr(project, "revision", "")),
        ("Checked by", getattr(project, "checked_by", "")),
        ("Approved by", getattr(project, "approved_by", "")),
    ):
        if value:
            L.append(f"  {label}: {value}")
    if generated:
        L.append(f"  Generated: {generated}")

    return "\n".join(L).rstrip() + "\n"


def _prefixed(text: str, marker: str) -> str:
    """Prefix every line with ``marker``, keeping blank lines as a bare marker."""
    lines = text.rstrip("\n").split("\n")
    return "\n".join(f"{marker} {ln}".rstrip() for ln in lines) + "\n"


def csv_comment_block(project: Project, **kwargs) -> str:
    """The statement as ``#``-prefixed CSV header lines.

    A consumer must be told to skip them (``pandas.read_csv(..., comment="#")``);
    every in-repo reader was audited at G8.3. The trade is deliberate: a CSV that
    is forwarded on its own still states its basis (LIMIT, note 49 OR-116) and
    which unit system it is written in (``system=``, M4-20 step 5).
    """
    return _prefixed(methods_statement(project, **kwargs), "#")


def bdf_comment_block(project: Project, **kwargs) -> str:
    """The statement as ``$``-prefixed NASTRAN comment lines.

    ``$`` is a comment to every bulk-data parser, so this is free -- it follows
    the existing ``body_loads`` caveat precedent already stamped into decks.

    Pass the result as every sbeam BDF writer's ``header_comment`` (M4-20 step 5).
    Until then this wrapper had one caller, which built the block and never
    applied it, so the decks were the only channel in a bundle stating neither
    their basis nor their units.
    """
    return _prefixed(methods_statement(project, **kwargs), "$")


def bundle_stamps(project: Project, system: UnitSystem,
                  generated: str = "") -> Tuple[str, str]:
    """``(csv_stamp, bdf_stamp)`` for one export -- the one place a bundle's pair is built.

    Built once per export from the *resolved* unit system and handed to every
    writer, so the files of one export cannot disagree with each other -- or
    with their own numbers -- about their basis or their units (L-8g / review
    F-D3). The CLI and the Beam Model page both call this (note 67 D-67.6); it
    lived in ``cli.py`` as ``_stamps`` until then, where a second front-end
    could only have copied it.

    ``scope`` is always the full case set: no export route filters cases, so
    there is nothing to warn a recipient about. ``generated`` is the caller's
    timestamp and defaults to absent, which keeps two headless runs of one
    project byte-identical (nothing here reads the clock -- see the module
    docstring). Since note 49 OR-116 every delivered file is LIMIT, the deck
    included, and both stamps say so.

    The version is :mod:`sloads._version`'s, the single owner, never
    ``importlib.metadata`` -- which reads an install-time snapshot that goes
    stale in an editable checkout the moment the version is bumped (the reason
    ``report_package.tool_version`` reads the same owner).
    """
    from .._version import __version__

    kwargs: Dict[str, object] = {"tool_version": __version__,
                                 "scope": "full case set", "system": system,
                                 "generated": generated or None}
    return (csv_comment_block(project, **kwargs),
            bdf_comment_block(project, **kwargs))


def strip_comment_lines(csv_text: str) -> str:
    """Drop the leading ``#`` block from a stamped CSV, leaving parseable text.

    The reader-side counterpart of :func:`csv_comment_block`. Any code in this
    repo that parses an exported CSV must go through this (or pandas'
    ``comment="#"``) -- G8.3 made the stamp universal, and a reader that does not
    skip it silently takes the first comment line as its header row.

    **CSV only, deliberately.** There is no ``$`` analogue for a bulk-data deck
    and there must not be one: a deck's ``$`` lines are mostly the deliverable
    itself -- the subcase map, the axis statement, the per-case residuals -- and
    the stamp is not separable from them by line prefix. A reader that wants the
    unstamped deck rebuilds it with ``header_comment=""``; a test that wants to
    check the stamp asserts the deck *ends with* its unstamped form.
    """
    # keepends: ``csv.DictWriter`` emits CRLF, and rejoining on "\n" would
    # silently rewrite every line ending in the payload it is meant to leave alone.
    return "".join(
        ln for ln in csv_text.splitlines(keepends=True)
        if not ln.lstrip().startswith("#")
    )
