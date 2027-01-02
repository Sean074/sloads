"""What a case *is*: the predicates and labels every surface reads.

Part of :mod:`sloads.modules.balance` (#191); the subsystem docstring is the
package's. These are the single owners `CONVENTIONS.md` §7 names for handedness,
the residual-gate family, the source-case label and what makes a case lateral,
ground or powered -- one reading, so the report, the deck header and the case
table cannot disagree about what a case was.
"""

from __future__ import annotations

import math
from typing import Callable, List, Optional, Sequence, Tuple

from ...mass_distribution import CaseLoading
from ...models import BalancedCaseResult, BalancedLoad, CriticalCondition, Project
from ...power import family_label, is_power_on
from ...rigid_body import SelfInertia
from .applied import ENGINE_GYRO_SOURCE, HUB_THRUST_SOURCE, body_masses, wing_masses
from .closure import PointSelfInertia
from .constants import BALANCED_FUSELAGE_CONDITIONS, BALANCED_WING_CONDITIONS, HANDEDNESS_TOL


def is_htail_condition(case: BalancedCaseResult) -> bool:
    """Does this case carry one of SELECT's own h-tail loads in place of the trim
    load? (D-R8; the symmetric conditions since design note 88.)

    The ``htail-air`` tag has one reader -- here -- so the deck header, the case
    table, the report and the gates all agree on what the family *is*, the same
    single-owner rule :func:`is_lateral` follows for the fin.
    """
    return any(ld.source == "htail-air" for ld in case.loads)


def is_unsymmetrical_htail(case: BalancedCaseResult) -> bool:
    """The h-tail condition with a hand: FAR 23.427(a) (D-R8)."""
    return bool(case.hand) and is_htail_condition(case)


def is_symmetric_htail(case: BalancedCaseResult) -> bool:
    """A balancing, manoeuvre or gust h-tail condition (design note 88)."""
    return not case.hand and is_htail_condition(case)


def is_fuselage_condition(case: BalancedCaseResult) -> bool:
    """One of SELECT's fuselage conditions, at its V-n point (design note 88)."""
    return family_label(case.label) in BALANCED_FUSELAGE_CONDITIONS


def same_flight_condition(cases: Sequence[BalancedCaseResult],
                          vn_case: Optional[int]) -> Optional[BalancedCaseResult]:
    """The symmetric wing or fuselage case at V-n point ``vn_case``: what a fuselage
    condition at that point *is* (design note 88 D-88.4)."""
    return next((c for c in cases if c.vn_case == vn_case and not c.hand
                 and c.case_ref is not None
                 and c.case_ref.component in ("wing", "fuselage")), None)


def carried_name(case: Optional[BalancedCaseResult]) -> str:
    """``"W-02 PLAA"``, or ``""`` for no case."""
    return f"{case.case_ref.case_id} {case.label}" if case is not None and case.case_ref else ""


def substitute_carrier(cases: Sequence[BalancedCaseResult],
                       alt: CriticalCondition) -> str:
    """The deck case that carries substitute ``alt`` when it is not a case itself."""
    if alt.component != "fuselage" or any(
            c.case_ref == alt.case_ref for c in cases if c.case_ref is not None):
        return ""
    return carried_name(same_flight_condition(cases, alt.case))


def htail_load(case: BalancedCaseResult) -> float:
    """The **net** applied horizontal-tail load; ``0.0`` when there is no set.

    Equal to SELECT's ``RH + LH`` for a 23.427(a) case, which is the identity the
    composition gate asserts. Use :func:`is_htail_condition` to ask whether
    the case *has* the set: a tail load that happened to sum to zero would still
    be one, because it is the distribution that is handed.
    """
    return math.fsum(ld.fz for ld in case.loads if ld.source == "htail-air")


def htail_side_loads(case: BalancedCaseResult) -> Tuple[float, float]:
    """``(starboard, port)`` halves of the applied h-tail load -- SELECT's own
    ``RH``/``LH`` on the computed case, and swapped on its port twin.

    Split by the strip's side of the centreline rather than by its ``side`` tag,
    so the two agree only because the tag is right -- a reflection that failed to
    swap the tags would show up here rather than being echoed back.
    """
    rh = math.fsum(ld.fz for ld in case.loads if ld.source == "htail-air" and ld.y > 0)
    lh = math.fsum(ld.fz for ld in case.loads if ld.source == "htail-air" and ld.y < 0)
    return rh, lh


def is_powered(case: BalancedCaseResult) -> bool:
    """Does this case carry an applied engine thrust? (backlog #10)

    The one reader of :data:`HUB_THRUST_SOURCE`, so the deck header, the case
    table, the report and the gates cannot disagree about what a powered case
    is -- the same single-owner rule :func:`is_ground` follows for the gear and
    :func:`is_unsymmetrical_htail` for the 23.427(a) tail.

    It matters most to the gates. A powered case is **not in longitudinal or
    pitch trim by construction** (:func:`hub_thrust_set`): the V-n point it is
    assembled at is thrust-free, so the applied thrust and its couple are the
    pre-closure ``Fx`` and ``My`` in full, reacted by ``delta_nx`` and
    ``q_dot``. :data:`RESIDUAL_GATE` therefore does not apply to its pitch
    residual, exactly as it does not to a 23.427(a) case's.

    A **power-on** case (``"... -P"``, design note 21 §10) is not one: its
    rated thrust is in the trim -- the V-n point was balanced with it -- so
    its pitch closes like any trimmed case and the gate applies (G10-4).
    """
    return (not is_power_on(case.label)
            and any(ld.source == HUB_THRUST_SOURCE for ld in case.loads))


def hub_thrust(case: BalancedCaseResult) -> float:
    """The net applied thrust, **lb forward**; ``0.0`` on an unpowered case.

    Positive forward, i.e. the negated sum of the hub forces' ``fx`` -- read as
    thrust rather than as the ``x`` force it is applied as, because that is the
    number the user entered and the sense ``n_x = (D - sum T)/W`` reads in.

    **The entered thrust only.** A condition that applies its own thrust -- the
    23.371(b) gyroscopic case's ENGLOADS thrust, the one-engine-out case's
    ONENGOUT pair -- carries it under its own source, in place of that engine's
    entered thrust (#313), and it is not counted here: this is the input, and
    the condition's own thrust is stated with the condition.
    """
    return -math.fsum(ld.fx for ld in case.loads
                      if ld.source == HUB_THRUST_SOURCE)


def is_ground(case: BalancedCaseResult) -> bool:
    """Does this case carry applied gear reactions? (i.e. is it a ground case.)

    The ``gear-*`` tag has one reader -- here -- so the deck header, the case
    table, the report and the gates all agree on what the ground family *is*, the
    same single-owner rule :func:`is_lateral` follows for the fin and
    :func:`is_unsymmetrical_htail` for the 23.427(a) tail.

    It matters most to the gates. A ground case has **nothing to trim against**,
    so :data:`RESIDUAL_GATE` -- which asks "did the aero and inertia that should
    have cancelled actually cancel?" -- has no meaning for it: the pre-closure
    residual is the whole applied gear load by construction, exactly as a rudder
    kick's is the whole fin load. The gate that does apply is G-6's, and it is
    stronger: the solved rigid-body field, rotated back to the ground line, must
    reproduce LANDLOAD's ``NVP``/``NDP``/``NS`` -- which it does exactly.
    """
    return any(ld.source.startswith("gear-") for ld in case.loads)


def is_engine_mount(case: BalancedCaseResult) -> bool:
    """Is this an engine-mount case (design note 66, #286)?

    Read off the case's identity -- the ``EM`` family ENGLOADS mints -- not off
    its loads: an EM case is a scaled flight case plus the engine's own loads,
    and a flight case with entered hub thrust also carries ``engine-thrust``.
    """
    ref = case.case_ref
    return ref is not None and ref.component == "engine_mount"


def is_engine_out(case: BalancedCaseResult) -> bool:
    """Is this a one-engine-out case (design note 66, #285)?

    Read off its applied set: the live-thrust / failed-engine pair only that
    family applies (``engine_out_cases``).
    """
    return any(ld.source.startswith("engine-out-") for ld in case.loads)


def residual_gate_applies(case: BalancedCaseResult) -> bool:
    """Is this case's pre-closure ``Fz``/``My`` residual a **gate-comparable**
    trim statement? (CR-C-2, #41.)

    THE owner of the :data:`RESIDUAL_GATE` exemption. The families above each
    state their own exemption in prose -- the deck ``$`` header, the case-table
    note, the report and the GUI all repeated it -- and every surface that
    summarises a *worst* residual has to agree on which cases that maximum is
    taken over. It did not: §6 maximised over all cases (143.885 % on
    ``ga6_normal``, which is the 23.427(a) maneuver), the Balanced Cases page
    excluded only the 23.427(a) family (100.000 %, which is a ground case's
    applied gear load), and the gate-applicable family sat at 0.624 %.

    Exempt, because their pre-closure ``Fz``/``My`` **is an applied load in
    full** and no arithmetic makes it comparable to the acceptances:

    * :func:`is_ground` -- the gear reaction; nothing trims against a wheel.
    * :func:`is_htail_condition` -- SELECT's own tail load, which replaces the
      trim load rather than adding to it; the difference is the maneuver or gust.
    * :func:`is_powered` -- the thrust couple about the CG, applied at a
      thrust-free V-n point.

    **A lateral case is not exempt, and that is deliberate.** What 23.441/23.443
    exempts is the ``Fy``/``Mz`` pair -- and neither appears in
    :attr:`~BalancedCaseResult.force_residual_fraction` (``|Fz|/n*W``) or
    :attr:`~BalancedCaseResult.moment_residual_fraction` (``|My|/(n*W*MAC)``).
    Those two measure precisely the *symmetric half* that :func:`is_lateral`'s
    own docstring names as the gate that does apply, so excluding the family here
    would delete a live gate rather than correct one. It passes on every shipped
    fixture (worst 0.614 %), which is the check working, not an argument for
    turning it off.
    """
    return not (is_ground(case) or is_htail_condition(case) or is_powered(case)
                or is_engine_mount(case) or is_engine_out(case))


#: The exempt families in the order :func:`residual_gate_exemptions` states them,
#: as ``(predicate, phrase)``. One row per exemption, so a surface never spells a
#: family name itself and a new exemption reaches all of them at once.
_GATE_EXEMPTIONS = (
    (is_ground, "ground (FAR 23.471-23.499; the applied gear load in full)"),
    (is_unsymmetrical_htail,
     "unsymmetrical h-tail (FAR 23.427(a); the maneuver tail load in full)"),
    (is_symmetric_htail,
     "symmetric h-tail (FAR 23.421-23.425; the condition's own tail load in place of trim)"),
    (is_powered, "powered (the applied thrust couple in full)"),
    (is_engine_mount,
     "engine mount (a scaled flight case plus the engine's own loads; the "
     "flight case it scales is gated as itself)"),
    (is_engine_out,
     "one engine out (the live-thrust / windmill-drag pair's couple in full; "
     "the 1 g case it rides on closes inside the gate without it)"),
)


def residual_gate_family(
    cases: Sequence[BalancedCaseResult],
) -> Tuple[List[BalancedCaseResult], List[BalancedCaseResult]]:
    """``(judged, clamped)`` -- the gated cases split by whether the **flat**
    acceptances (:data:`FORCE_RESIDUAL_ACCEPTANCE`, :data:`RESIDUAL_GATE`) are
    the right thing to judge them against.

    A case whose forward non-wing axial force was **not applied** (design note 20
    D-4: the trim ``alpha`` is outside :data:`POLAR_TRUSTED_ALPHA_DEG` and the
    airplane-less-tail polar less the wing strips came out forward) is out of trim
    by exactly that clamped force and the couple it made about the CG. Its
    residuals are therefore a *known, measured* quantity, not a balance quality:
    they are gated per case, against what was measured when the clamp was decided
    (``tests/test_balance.py::_CLAMPED_BODY_AXIAL``). Judging them against the
    flat acceptance instead reports a modelling decision as a failure -- the
    CR-C-2 defect again, one layer down. Split here rather than at each surface so
    the report and the GUI cannot draw the line differently.

    ``judged``: pitch 0.07-0.84 % and force 0.48-2.36 % across the six fixtures.
    ``clamped``: at most three cases on a fixture, none on ``ga6_normal``.
    """
    gated = [c for c in cases if residual_gate_applies(c)]
    return ([c for c in gated if not c.body_axial_clamped],
            [c for c in gated if c.body_axial_clamped])


def residual_gate_exemptions(cases: Sequence[BalancedCaseResult]) -> List[str]:
    """``["27 ground (…)", "2 unsymmetrical h-tail (…)"]`` -- the exempt families
    actually present in ``cases``, counted, for a surface to state beside the
    worst gated residual.

    Stating the standing beside the number is the point: a reader who is shown
    "0.624 % over 7 cases" and not told that 27 ground cases sit at 100 % by
    construction has been given a true number and a false impression.
    """
    out = []
    for predicate, phrase in _GATE_EXEMPTIONS:
        n = sum(1 for c in cases if predicate(c))
        if n:
            out.append(f"{n} {phrase}")
    return out


def inertia_nz(case: BalancedCaseResult) -> float:
    """The load factor the case's inertia set **with its closure field** carries:
    ``-(sum Fz of the inertia and closure loads) / W`` (#529 items 2-3).

    A flight case applies its inertia at :attr:`~BalancedCaseResult.nz` and the
    closure field adds ``delta_n``, so the net is ``nz + delta_n``: 2.2 % below the
    stated Nz on the ATR's W-01, and on a symmetric h-tail condition the pitch
    acceleration its tail load produces (ATR HT-03 1.00284 stated, 0.618 net). A
    ground case has no inertia set of its own: its closure field *is* the inertia,
    so the net is ``delta_n`` alone.
    """
    return case.delta_n if is_ground(case) else case.nz + case.delta_n


def nz_statement(case: BalancedCaseResult) -> str:
    """``"Nz 2.60862 stated, 2.55048 in the inertia set"`` -- the case's stated Nz
    and the one its inertia set carries, where they differ (#529 items 2-3). The
    one wording for the deck's case map and case header.

    On an h-tail condition the stated Nz is the V-n point's, before the pitch
    acceleration the tail load produces, and the sentence says so.
    """
    net = inertia_nz(case)
    stated = f"Nz {case.nz:g}"  # note 65 exempt: solver channel
    if math.isclose(net, case.nz, rel_tol=1e-6, abs_tol=1e-9):
        return stated
    if is_htail_condition(case):
        return f"{stated} before the pitch acceleration, {net:g} net"  # note 65 exempt: solver channel
    return f"{stated} stated, {net:g} in the inertia set"  # note 65 exempt: solver channel


def _load_key(case: BalancedCaseResult) -> Tuple[Tuple[float, ...], ...]:
    return tuple(sorted((ld.x, ld.y, ld.z, ld.fx, ld.fy, ld.fz, ld.mx, ld.my, ld.mz)
                        for ld in case.loads))


def identical_load_sets(
    cases: Sequence[BalancedCaseResult],
) -> List[List[BalancedCaseResult]]:
    """The groups of two or more cases whose load sets are **identical** -- every
    load at the same point with the same six components, bit for bit (#529 item 6).

    A gyroscopic case loads every engine at one airplane yaw and pitch rate
    (design note 66 D-66.4a), so when the engines spin the same way the case
    built for each mount, and under each FAR reference that states the rates, is
    one airplane state. Each is delivered under the id of the mount it sizes;
    this is the owner that says which are one load set, in the deck and the
    case index alike. In case order.
    """
    groups: dict = {}
    for case in cases:
        groups.setdefault(_load_key(case), []).append(case)
    return [g for g in groups.values() if len(g) > 1]


def handed_id(case: BalancedCaseResult) -> str:
    """``"W-05R"`` -- the case's id with its hand, the name a deck subcase has."""
    from ...case_ids import handed_case_id

    cid = case.case_ref.case_id if case.case_ref else case.label
    return handed_case_id(cid, case.hand) if case.hand else cid


def identical_load_set_statement(group: Sequence[BalancedCaseResult]) -> str:
    """The one sentence for a group of :func:`identical_load_sets` (#529 item 6)."""
    from ...case_ids import balanced_subcase_id

    named = ", ".join(f"{handed_id(c)} (SUBCASE {balanced_subcase_id(handed_id(c))})"
                      for c in group)
    why = ("the same airplane state (every engine's gyroscopic couples at one yaw "
           "and pitch rate, design note 66 D-66.4a), delivered under the id of "
           "each mount and FAR reference it sizes"
           if all(any(ld.source == ENGINE_GYRO_SOURCE for ld in c.loads) for c in group)
           else "each delivered under its own id")
    return (f"IDENTICAL LOAD SET: {named} carry one load set, card for card -- "
            f"{why}. Solving one of them solves all.")


def identical_load_set_statements(cases: Sequence[BalancedCaseResult]) -> List[str]:
    """One :func:`identical_load_set_statement` per group, for a file header."""
    return [identical_load_set_statement(g) for g in identical_load_sets(cases)]


def over_residual_acceptance(
    cases: Sequence[BalancedCaseResult],
) -> List[BalancedCaseResult]:
    """The gated cases whose force residual exceeds
    :data:`~.constants.FORCE_RESIDUAL_ACCEPTANCE` (#529 item 1).

    THE owner of the delivery refusal. A gated case (:func:`residual_gate_applies`)
    whose pre-closure ``Fz`` is past the acceptance is not "a small correction to a
    balance that nearly held": the weight the case is balanced at and the mass the
    inertia set is built from disagree, and the closure field would spread that
    disagreement over the masses as if it were a trim error. No deliverable carries
    such a case; :func:`refuse_over_residual` says which, by name.
    """
    from .constants import FORCE_RESIDUAL_ACCEPTANCE

    return [c for c in cases if residual_gate_applies(c)
            and abs(c.force_residual_fraction) > FORCE_RESIDUAL_ACCEPTANCE]


def over_residual_sentence(cases: Sequence[BalancedCaseResult]) -> str:
    """The refusal's sentence for the cases :func:`over_residual_acceptance` finds,
    or ``""`` when there are none. One sentence, so the LRA deck and the issue
    package refuse in the same words."""
    from .constants import FORCE_RESIDUAL_ACCEPTANCE

    over = over_residual_acceptance(cases)
    if not over:
        return ""
    named = "; ".join(
        f"{c.case_ref.case_id if c.case_ref else '(no id)'} {c.label}"
        f"{('-' + c.hand) if c.hand else ''} at mass/CG case {c.cg!r}: "
        f"force residual {100.0 * c.force_residual_fraction:.2f} % of n*W"  # note 65 exempt: an error message
        for c in over)
    return (f"{len(over)} balanced case(s) do not balance within the "  # note 65 exempt: an error message
            f"{100.0 * FORCE_RESIDUAL_ACCEPTANCE:.1f} % force-residual acceptance "
            f"(FORCE_RESIDUAL_ACCEPTANCE): {named}. The weight each is balanced at "
            "disagrees with the mass its inertia set is built from; check that "
            "mass/CG case's weight against the weight items. No load is delivered "
            "from it")


def refuse_over_residual(cases: Sequence[BalancedCaseResult]) -> None:
    """Refuse a delivery that would carry a case past the force-residual
    acceptance (#529 item 1): the LRA deck and the issue package call this, as
    they call ``refuse_never_zero`` (design note 93 D-93.3)."""
    sentence = over_residual_sentence(cases)
    if sentence:
        raise ValueError(sentence)


#: What the integer in :attr:`BalancedCaseResult.vn_case` actually names, by
#: family (R6-C3). The field holds the **source case number**: FLTLOADS' V-n
#: point for a flight case, LANDLOAD's case number for a ground one -- two
#: different tables that both number from 1, so a label naming the wrong one
#: sends a reader to a real and unrelated row.
FLIGHT_SOURCE_STEM = "V-n point"
GROUND_SOURCE_STEM = "LANDLOAD case"


def source_case_name(case_number: int, ground: bool, *,
                     short: bool = False) -> str:
    """The source case, named as the family that produced it names it (R6-C3).

    **The one owner of this wording.** Every surface that prints the number --
    the assembled deck's ``$`` header and case map, :func:`run`'s condition
    titles, the balanced-case rows table and :attr:`SkippedCondition.name` --
    goes through here, so none of them can drift into calling a LANDLOAD case a
    V-n point again. Display wording only: the number and the case identity are
    untouched (the join key is the ``CaseRef`` id, not this string).

    ``short`` is the compact form the case map and the parenthesised titles use.
    The ground stem has no short form on purpose -- abbreviating it would invent
    a fourth name for the same number, and it is the family that was being
    mislabelled.
    """
    if ground:
        return f"{GROUND_SOURCE_STEM} {case_number}"
    stem = "V-n" if short else FLIGHT_SOURCE_STEM
    return f"{stem} {case_number}"


def case_source_name(case: BalancedCaseResult, *, short: bool = False) -> str:
    """:func:`source_case_name` for an assembled case, family read off the case."""
    return source_case_name(case.vn_case, is_ground(case), short=short)


def is_lateral(case: BalancedCaseResult) -> bool:
    """Does this case carry an applied fin load? (i.e. is it one of B8a-3's.)

    The ``vtail-air`` tag has exactly one reader -- here and in
    :func:`vtail_load` -- so the deck header, the row table and the gates all agree
    on what a lateral case *is* (``CLAUDE.md`` practice 3). Asked of the tag and
    not of :func:`vtail_load`'s net, because a fin set whose strips happened to sum
    to zero would still be a lateral case: it is the distribution that is
    handed, not the resultant (the same distinction :func:`is_handed` draws).
    """
    return any(ld.source == "vtail-air" for ld in case.loads)



def is_wing_condition(case: BalancedCaseResult) -> bool:
    """Is this one of SELECT's wing conditions, assembled on its V-n point?"""
    return family_label(case.label) in BALANCED_WING_CONDITIONS


#: Every balanced family against the feasibility check (design note 73 D-73.10),
#: as ``(name, predicate, standing)``, first match wins. ``checked`` families
#: carry SELECT's flags (``select.stamp_feasibility``); every other row states
#: why it has no tail state to judge. A case no row claims fails the drift guard
#: (``tests/test_feasibility.py``), so a new family is classified before it ships.
FEASIBILITY_FAMILIES: Tuple[Tuple[str, Callable[[BalancedCaseResult], bool], str], ...] = (
    ("ground", is_ground, "exempt: no aero -- the gear load is applied in full"),
    ("engine mount", is_engine_mount,
     "exempt: a flight V-n point scaled to the mount's load factor, not a balanced tail state "
     "of its own; the delivered conditions it scales from are judged as themselves"),
    ("engine out", is_engine_out, "checked: the fin at the march's peak (D-73.6)"),
    ("unsymmetrical h-tail", is_unsymmetrical_htail, "checked: SELECT's h-tail state (D-73.2)"),
    ("symmetric h-tail", is_symmetric_htail, "checked: SELECT's h-tail state (D-73.2)"),
    ("lateral fin", is_lateral, "checked: the fin angle of the 23.441/23.443 condition (D-73.6)"),
    ("wing", is_wing_condition, "checked: the rational balance at the V-n point (D-73.7)"),
    ("fuselage", is_fuselage_condition, "checked: the rational balance at the V-n point (D-73.7)"),
)


def feasibility_family(case: BalancedCaseResult) -> Tuple[str, str]:
    """``(family, standing)`` of ``case`` from :data:`FEASIBILITY_FAMILIES`."""
    for name, predicate, standing in FEASIBILITY_FAMILIES:
        if predicate(case):
            return name, standing
    raise LookupError(f"balanced case {case.label!r} is in no feasibility family "
                      "(design note 73 D-73.10): classify it in FEASIBILITY_FAMILIES")


def vtail_load(case: BalancedCaseResult) -> float:
    """The **net** applied fin side load; ``0.0`` when there is no fin set.

    The number the deck reports and the gates pin. Use :func:`is_lateral` to ask
    whether the case *has* a fin set.
    """
    return math.fsum(ld.fy for ld in case.loads if ld.source == "vtail-air")


def is_handed(applied: Sequence[BalancedLoad], n_w: float,
              ref_length: float = 0.0) -> bool:
    """Does this **applied** load set have a hand? (decision L-6, D-R8)

    Three sources of handedness, and the third is what D-R8 added: a free
    ``mx``/``mz`` (the aileron couple), lateral force content (a fin load), and a
    **net rolling moment made by the distribution itself** -- which is the only
    thing the 23.427(a) h-tail case has. Its asymmetry is 100 % of half the tail
    load on one side against 72-80 % on the other, all of it in ``fz`` at
    opposite ``y``: no side force, no free moment, and a predicate reading only
    the first two would mint it unhanded and emit one twin where 23.427(a)
    requires both sides considered.

    ``ref_length`` is the semi-span the rolling moment is judged against; with
    none supplied there is no length scale to form a fraction from, so the roll
    test is skipped rather than run against a number whose units decide the
    answer. :func:`assemble` always supplies it.

    Two properties, both deliberate and both lost by the obvious alternatives:

    **It reads the distribution, not the resultant.** ``ga6_normal``'s
    ``YAW TO SIDESLIP`` nets only -97.8 lb of side force out of parts worth
    -683 (yaw) and +586 (rudder), so ``sum|fy| ~ 1270`` while ``|sum fy| ~ 98``.
    A net-based predicate would mint a rudder-kick case *unhanded* on the
    strength of a near-cancellation and assemble it as a symmetric one -- the
    same silent-symmetry failure plan 11 §10 records for ``TORS``, arrived at
    from the opposite direction.

    **It is evaluated pre-closure, so it cannot feed on its own output.** From
    B8a-2 the closure gives any rolling case a lateral relief field, so a
    predicate reading the *final* load set would find lateral content in every
    case that rolls and hand every one of them.

    The threshold is a fraction of ``n*W`` rather than an absolute pound, so it
    means the same thing on a 3,400 lb trainer and a 33,000 lb jet.
    """
    # The free-moment test reads the **net**, not "any load carries one". It was
    # ``any(ld.mx or ld.mz ...)`` until the ground families arrived, which was
    # indistinguishable while the aileron couple was the suite's only free
    # ``mx``: one lumped couple at the centreline is its own net. A ground case
    # transfers every wheel reaction from its contact patch to its trunnion with
    # a lever-arm couple, so *both* main wheels carry an ``mx`` -- equal and
    # opposite, cancelling exactly -- and an "any" test minted every symmetric
    # level-landing case handed, emitting a twin that is the same load set
    # mirrored onto itself. The net is the question that was always meant.
    free = (math.fsum(ld.mx for ld in applied), math.fsum(ld.mz for ld in applied))
    if ref_length <= 0.0:
        if any(free):
            return True
    elif max(abs(v) for v in free) > HANDEDNESS_TOL * n_w * ref_length:
        return True
    if math.fsum(abs(ld.fy) for ld in applied) > HANDEDNESS_TOL * n_w:
        return True
    # The rolling test reads the **net**, unlike the lateral one above, and for
    # the opposite reason: a mirror-symmetric set cancels to exactly zero here
    # (each pair contributes ``y*f + (-y)*f``), so the net is a clean signal
    # rather than a near-cancellation of large parts. Measured, the two
    # populations do not overlap: symmetric wing cases net 1e-17 of ``n*W*b/2``
    # in roll and the 23.427(a) case nets 6e-3 to 1.7e-2.
    if ref_length <= 0.0:
        return False
    roll = math.fsum(ld.mx + ld.y * ld.fz - ld.z * ld.fy for ld in applied)
    return abs(roll) > HANDEDNESS_TOL * n_w * ref_length


def point_mass_self_inertia(loading: CaseLoading,
                            project: Project) -> List[PointSelfInertia]:
    """One :class:`~.closure.PointSelfInertia` for every mass that has an inertia of its own.

    Decision **L-3**: a mass still resists angular acceleration about its own
    centre, and that resistance has no other carrier in the model. It is a point
    row's entered inertia or a spread strip's ``w c^2/12``; which one, and that a
    spread row's entered figure is never added on top, is
    :mod:`sloads.mass_points`' business. Masses with none are dropped rather than
    emitted as zeros.

    Each entry names the member its relief lands on: its mass load's source and
    side. Before #303 the closure recovered the carrier by matching the station
    against the mass loads, which a zero-weight item with an entered inertia never
    matches (its relief fell to the whole skeleton).
    """
    return [PointSelfInertia((m.x, m.y, m.z), m.inertia, carrier=m.source, side=m.side)
            for m in wing_masses(loading, project) + body_masses(loading, project)
            if m.inertia != SelfInertia()]
