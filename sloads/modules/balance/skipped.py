"""The F-C7 record: what the assembled deliverable does *not* cover.

Part of :mod:`sloads.modules.balance` (#191); the subsystem docstring is the
package's. A completeness statement is a deliverable in its own right, so the
reason codes, the record type and the wording every surface states it in have
one owner here. :func:`~sloads.modules.balance.skipped_conditions`, which
re-runs assembly to produce the record alone, is a package entry point and sits
with :func:`~sloads.modules.balance.run`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ...export.deck_format import dollar_lines
from ...gear_loads import GearCaseLoads
from ...models import BalancedCaseResult, MissingInputError
from ...units import UnitSystem, UnitText
from .queries import source_case_name

#: Reason codes :func:`build_balanced_cases` records against a condition it did
#: not assemble. The code is the stable identity (tests and consumers key on it);
#: the sentence beside it is what the reader gets.
#:
#: ``out-of-family`` is a *deliberate* exclusion and the rest are gaps in the
#: project's inputs, but both are recorded: the deliverable's honesty statement
#: is "here is every condition SELECT named and what became of it", and a silent
#: exclusion reads exactly like a condition that was never named.
#:
#: The wording is **reader-facing prose, not diagnostics**: these sentences reach
#: the controlling document (report §4) as well as the deck, and the report's rule
#: is that its reader is an analyst rather than a maintainer -- so no input-slice
#: or constant names appear here.
SKIP_REASONS = {
    "out-of-family": (
        # Reworded at #284: the sentence used to send the reader to the
        # per-component decks note 56 D-56.2 deleted. It now names the artifacts
        # that survive, and states the deck absence as an absence.
        # Re-cut again at #285: the one-engine-out fin conditions assemble; and
        # at #490: so do the fuselage conditions.
        "not one of the balanced families this analysis assembles -- it is "
        "delivered in the report and the case index, and does not reach a "
        "solver deck"),
    "same-condition": (
        # Design note 88 D-88.4 (#490).
        "a fuselage condition that is the same flight condition as a case "
        "already in this deck, which carries the same loads: size on the case "
        "named beside it"),
    "same-point": (
        # Design note 89 D-89.6 (#491): one V-n point, extreme of two root loads.
        "the flight condition named beside it is the extreme of this load too, so "
        "the two are one condition: read that one for both"),
    "substituted": (
        # Design note 88 D-88.5 (#490).
        "its payload loading is not derivable from the itemized weight "
        "database, so it has no honest inertia set -- the case named beside it "
        "stands in for it: the worst condition on a loading the items can "
        "produce, with both loads and the difference stated"),
    "substitute-band-full": (
        # Design note 88 D-88.6 (#490): the band is finite, and says so.
        "its payload loading is not derivable from the itemized weight "
        "database, and the case ids set aside for substitutes are used up, so "
        "none could be made for it -- NO case of this deck covers it: enter a "
        "loading for its CG case"),
    "flaps-extended": (
        # Design note 88 D-88.7 (#490); assembled with landing data since note 89.
        "a flaps-extended condition: the project carries no landing section data "
        "for its wing, so there is no flaps-down wing load to balance it against, "
        "and pairing it with a flaps-up one would be a guess -- so NO case of this "
        "deck covers it until that data is entered. Its tail load is stated beside "
        "it and delivered in the report"),
    "not-recovered": (
        # Design note 66 / ONENGOUT OR-174: never a SELECT condition, recorded
        # here so the deck states it.
        "a one-engine-out case whose yaw transient did not recover within the "
        "simulated time: its fin load is where the integration stopped, not a "
        "design load, so it is not assembled -- each is named with its speed, "
        "altitude and the fin incidence it reached, and the report states it "
        "with its fin load and the uncontrollability finding for "
        "stability and control. A speed below the airplane's minimum control "
        "speed is the usual cause: enter the cited minimum control speed, or "
        "check the rudder power"),
    "mount-local": (
        # Design note 66 Q1 (#286): the engine conditions the regulation does
        # not pair with a flight state of the whole airplane.
        "an engine-mount condition the regulation states without a concurrent "
        "flight load -- the side load is to be taken independently of other "
        "flight conditions, and the sudden-stoppage torque carries no flight "
        "state -- so it is a local mount-design case and there is nothing for "
        "a balanced airplane to balance. It is delivered at the mount in the "
        "report and the engine applied-load file"),
    "no-parent": (
        "the engine case is built on a flight condition of the airplane (the "
        "critical positive-high-angle-of-attack run, or a 1 g or maneuvering "
        "point beside it), and that condition is not available for this "
        "project, so there is no flight state to combine the engine load with"),
    "thrust-line": (
        "the engine's thrust line is entered as one point of two, so the "
        "direction the engine loads act along is not defined"),
    "unscalable": (
        # #321 (note 66 §12 riders): a case scaled by zero shipped as a case of
        # no load, with no record.
        "the engine case is its flight condition scaled to the load factor the "
        "engine mount states, and either the engine carries no weight to state "
        "one or the flight condition is at zero load factor, so there is no "
        "scale to apply"),
    "hub-off-arm": (
        # #321 (note 66 §12 riders): the march's arm is the engine's butt line,
        # the pair lands at the propeller hub.
        "the propeller hub is not on the engine's butt line, and the "
        "one-engine-out transient takes its yawing arm from the engine, so the "
        "engine forces at the hubs would not carry the yaw the fin load was "
        "found against"),
    "gear-design-only": (
        "a supplementary nose-wheel condition (FAR 23.499): it carries nose "
        "reactions only, with no main-gear reaction anywhere in the family, so "
        "it is a local gear-design case rather than an airplane in equilibrium "
        "and there is nothing for a balanced case to balance. It is not "
        "missing from the deliverable -- the gear load report carries it, with "
        "all thirty-three cases"),
    "side-twin-by-reflection": (
        "the opposite drift direction of the side-load case before it (FAR "
        "23.485), which this analysis produces by REFLECTING that case rather "
        "than assembling it a second time -- so it is in the deck, under its "
        "own case id, as the twin. Assembling both would put two handedness "
        "mechanisms in one step; deriving it instead gives the reflection "
        "operator the one independent check it has, against the manual's own "
        "figures for this case"),
    "no-htail-loads": (
        "no horizontal-tail spanwise load distribution is available for it, so "
        "there is no tail load to assemble the case around"),
    "no-fin-loads": (
        "no vertical-tail spanwise load distribution is available for it, so "
        "there is no fin side load to assemble the case around"),
    "no-vn-point": (
        "its V-n point is not in the flight envelope, so the case has no "
        "flight condition to be assembled at"),
    "no-cg-case": (
        # "source case", not "V-n point": this reason is reached by the ground
        # family too, whose case number is LANDLOAD's (R6-C3). The condition's
        # own name, beside it in the record, says which table it numbers into.
        "its source case names a loading this project does not define, so the "
        "case has no weight or CG"),
    "family-input-missing": (
        # #523: an absent input emptied a whole family and the deck said nothing.
        "an input this whole family needs is absent, so NO case of this deck "
        "covers it; the missing input is named after the family. Enter it and "
        "the family returns"),
    "family-refused": (
        # #344: the producing module's refusal was swallowed into an empty
        # family, and the deck shipped without it and said nothing.
        "the module that produces this whole family refused its input, so none "
        "of its cases could be assembled; its refusal is quoted after the name. "
        "Correct that input and the family returns"),
    "surface-only": (
        # #529 item 4: a control-surface load is the surface's, not an airplane's.
        "a control-surface load (aileron 23.455, flap 23.345 / 23.457, tab "
        "23.409): it sizes the surface, its hinges and its attachments, and is "
        "not a flight condition of the whole airplane, so there is nothing for "
        "a balanced case to balance. It is delivered in the report and the "
        "component's applied-load file"),
    "carried-inside": (
        # #529 item 4: the T-tail loads tail_span mints beside SELECT's.
        "a T-tail load carried inside the deck case named beside it: a fin "
        "condition's 23.427(c) induced rolling moment on the horizontal tail is "
        "applied in that fin condition's own case, and the 23.427(a) h-tail case "
        "reacted through the fin is that h-tail case, whose fin path the beam "
        "recovers -- so it has no subcase of its own"),
    "loading-not-derivable": (
        "its payload loading is not derivable from the itemized weight "
        "database -- a CG the items cannot actually produce has no honest "
        "inertia set, and inventing one would put fictitious mass into the "
        "very balance the case exists to demonstrate"),
}


@dataclass(frozen=True)
class SkippedCondition:
    """One condition SELECT named that :func:`build_balanced_cases` did not
    assemble, and why (review F-C7).

    Not persisted and not a schema type: it is a statement *about* a run, minted
    with the cases and travelling beside them onto the ``ModuleResult``, the deck
    ``$`` block and the report. ``code`` is the stable machine identity (a key of
    :data:`SKIP_REASONS`); ``reason`` is the sentence rendered.
    """
    component: str
    label: str
    case: Optional[int]
    code: str
    reason: str
    #: Which table :attr:`case` numbers into -- LANDLOAD's for a ground
    #: condition, FLTLOADS' V-n for a flight one (R6-C3). Carried rather than
    #: inferred from ``component`` so the record states its own family, and
    #: defaulted to the flight family because that is what a skip minted from a
    #: SELECT condition is.
    ground: bool = False
    #: What this one condition reached, stated after its name (#333 ruling 2:
    #: an unrecovered march's speed, altitude and fin incidence). Not identity
    #: -- ``label`` is -- and in units every deck channel may carry (KEAS, ft,
    #: deg), because the record is rendered into the SI deck unchanged.
    detail: str = ""
    #: What the entry says about **loads** (design note 88: a covering case, a
    #: substitute, a tail load). A :class:`UnitText`, so each deck renders it in
    #: its own system.
    stated: Optional[UnitText] = None
    #: The condition's release id, where it has one (#529 item 4): the key the
    #: case index names it under, so the record and the index join.
    case_id: str = ""

    @property
    def name(self) -> str:
        """The condition, named as the family that produced it names it."""
        where = (f" ({source_case_name(self.case, self.ground, short=True)})"
                 if self.case is not None else "")
        cid = f"{self.case_id} " if self.case_id else ""
        return f"{self.component} {cid}{self.label}{where}{self.detail}"

    def text(self, system: UnitSystem = UnitSystem.IMPERIAL) -> str:
        """:attr:`name` and what it states, in ``system``."""
        return self.name + (self.stated.render(system) if self.stated else "")


def _skip(cond, code: str, detail: str = "",
          stated: Optional[UnitText] = None) -> SkippedCondition:
    return SkippedCondition(component=cond.component, label=cond.label,
                            case=cond.case, code=code, reason=SKIP_REASONS[code],
                            ground=isinstance(cond, _GroundCondition), detail=detail,
                            stated=stated, case_id=_release_id(cond))


def _release_id(cond) -> str:
    """The release id of a condition the record names, or ``""``."""
    ref = getattr(cond, "case_ref", None)
    if ref is None:
        inner = getattr(cond, "cond", None) or getattr(cond, "gear", None)
        ref = getattr(inner, "case_ref", None)
    return ref.case_id if ref is not None else ""


def family_refused(component: str, family: str, exc: ValueError) -> SkippedCondition:
    """A whole family the producing module refused, as one record entry (#344):
    a present-but-invalid input stated where the family is missing, not
    swallowed into an empty family. An absent input is
    :func:`family_input_missing`'s."""
    return SkippedCondition(component=component, label=family, case=None,
                            code="family-refused", reason=SKIP_REASONS["family-refused"],
                            detail=f" -- {exc}")


#: The code of a family an absent input emptied (#523); the command line reads it.
FAMILY_INPUT_MISSING = "family-input-missing"


def family_input_missing(component: str, family: str,
                         exc: MissingInputError) -> SkippedCondition:
    """A whole family an **absent** input emptied, as one record entry (#523).

    The landing gear, the landing slice or the one-engine-out slice taken out of
    a project dropped every ground case, or every engine-out case, from the deck
    with no line in its record. The producing module's own message names the
    field, and is quoted. A family that does not apply to the airplane (23.367 on
    one engine) is no entry: there is nothing to enter.
    """
    return SkippedCondition(component=component, label=family, case=None,
                            code=FAMILY_INPUT_MISSING,
                            reason=SKIP_REASONS[FAMILY_INPUT_MISSING],
                            detail=f" -- {exc}")


@dataclass(frozen=True)
class _GroundCondition:
    """A LANDLOAD case wearing the shape :func:`_skip` expects.

    ``SkippedCondition`` was written around SELECT's conditions, which carry
    ``component``/``label``/``case``. A ground case has all three under different
    names, so this adapts rather than duplicating the record type -- the
    deliverable's completeness statement must read as one list, not two.
    """

    gear: GearCaseLoads

    @property
    def component(self) -> str:
        return "landing_gear"

    @property
    def label(self) -> str:
        return self.gear.description

    @property
    def case(self) -> int:
        return self.gear.case


def skipped_condition_lines(skipped: Sequence[SkippedCondition],
                            system: UnitSystem = UnitSystem.IMPERIAL) -> List[str]:
    """The record as text, **one line per reason** -- the single owner of the
    wording every surface states it in (deck ``$`` block, report, UI).

    Grouped rather than one line per condition because the reasons repeat and the
    conditions do not: on ``ga6_normal`` a dozen h-tail, fuselage and ground
    conditions share the one "not a balanced family" sentence, and repeating it
    per condition buried the record it exists to make readable. Reasons appear in
    the order SELECT first hit them; conditions in SELECT's order within each.
    """
    grouped: List[Tuple[str, List[str]]] = []
    index = {}
    for s in skipped:
        if s.code not in index:
            index[s.code] = len(grouped)
            grouped.append((s.reason, []))
        grouped[index[s.code]][1].append(s.text(system))
    return [f"{reason}: {', '.join(names)}" for reason, names in grouped]


def skipped_block(skipped: Sequence[SkippedCondition],
                  system: UnitSystem = UnitSystem.IMPERIAL) -> List[str]:
    """The F-C7 record as deck comment lines, wrapped inside 72 columns.

    Printed whether or not anything was skipped: "every condition assembled" is
    the completeness statement, and a block that appears only on a lossy run
    cannot be told from a deck written before the record existed.

    Owned here, beside the wording, since #284: the LRA deck -- the one solver
    deck that ships (note 56 D-56.8) -- renders it as well as the assembled
    producer, and the shipping deck must not import it from the internal one.
    """
    out = ["$",
           "$ ------------------------------ CONDITIONS NOT ASSEMBLED (SELECT set)"]
    lines = skipped_condition_lines(skipped, system)
    if not lines:
        out.append("$ None -- every condition SELECT named assembled into a case.")
        return out
    for line in lines:
        out += dollar_lines(line, initial_indent="- ", subsequent_indent="    ")
    return out


def carry_sources_absent(result: BalancedCaseResult) -> bool:
    """No cut reaction is applied in an assembled case (plan 11 §4's seam rule).

    The wing carry-through is *internal* to a full-span model -- the solver
    recovers it — so applying it as well would react the wing twice. Structural
    here (``assemble`` never reads ``body_loads``); this is the drift guard.
    """
    return not any(ld.source in ("reaction", "root", "carry", "correction")
                   for ld in result.loads)


#: Title of the F-C7 record row on the ``ModuleResult``. A constant because it is
#: the string the report and the guard test both look the record up by.
SKIPPED_RECORD_TITLE = "Assembly record -- conditions not assembled"


def _skipped_record(skipped: Sequence[SkippedCondition]):
    """The F-C7 record as a :class:`ConditionResult` (review F-C7).

    Emitted **whether or not anything was skipped**: "every condition SELECT
    named assembled" is the statement the deliverable was missing, and a record
    that appears only when something is wrong cannot be told from one that was
    never produced. It carries no ``case_ref`` -- it is a statement about the run,
    not a load case, so it mints no case index row -- and its one value is a
    dimensionless count, which the ULTIMATE boundary passes through unscaled.
    """
    from ...models import ConditionResult, LoadValue

    lines = skipped_condition_lines(skipped)
    note = (" | ".join(lines) if lines else
            "every condition SELECT named was assembled into a balanced case")
    return ConditionResult(
        title=SKIPPED_RECORD_TITLE,
        far_reference="",
        values=[LoadValue("Conditions not assembled", float(len(skipped)), "",
                          key="balanced_skipped_count")],
        note=note,
    )


def not_balanced_conditions(project, assembled: Sequence[BalancedCaseResult]
                            ) -> List[SkippedCondition]:
    """The delivered conditions that are **not SELECT's** and have no subcase of
    their own, each with its reason (#529 item 4).

    THE owner of that statement, read by the LRA deck's CONDITIONS NOT ASSEMBLED
    block and by the case index's header, so the two cannot disagree about a row
    with no ``LOAD/SUBCASE (assembled)``:

    * a control-surface load -- aileron, flap, tab -- sizes the surface
      (``surface-only``);
    * a T-tail load ``tail_span`` mints is carried inside a deck case, named
      (``carried-inside``): a fin condition's 23.427(c) induced roll
      (``INDUCED ROLL -- <fin condition>``) in that fin condition's cases, and the
      23.427(a) case through the fin (``HTAIL UNSYM``) in the h-tail case it is.
      One whose carrier did not assemble is ``out-of-family``.
    """
    from ...models.inputs import REFUSALS
    from ..aileron import build_aileron
    from ..flap import build_flap
    from ..tab import build_tabs
    from ..tail_span import HTAIL_UNSYM_LABEL, INDUCED_ROLL_LABEL, build_tail_span
    from .applied import INDUCED_ROLL_SOURCE
    from .queries import handed_id, is_unsymmetrical_htail

    out: List[SkippedCondition] = []

    def entry(component: str, label: str, code: str, case_id: str,
              detail: str = "") -> SkippedCondition:
        return SkippedCondition(component=component, label=label, case=None,
                                code=code, reason=SKIP_REASONS[code], detail=detail,
                                case_id=case_id)

    for build in (build_aileron, build_flap, build_tabs):
        try:
            results = build(project)
        # refusal: a surface with no input delivers no load, so it has no row either
        except REFUSALS:
            continue
        for r in results:
            ref = r.case_ref
            if ref is not None:
                out.append(entry(ref.component, ref.condition, "surface-only", ref.case_id))

    try:
        spans = build_tail_span(project)
    # refusal: no tail span, no T-tail row in the index to state
    except REFUSALS:
        spans = {}
    prefix = f"{INDUCED_ROLL_LABEL} — "
    for r in spans.get("htail", []):
        ref = r.case_ref
        if ref is None or not r.case.startswith(prefix):
            continue
        vtail_label = r.case[len(prefix):]
        carriers = [c for c in assembled
                    if c.case_ref is not None and c.case_ref.component == "vtail"
                    and c.label == vtail_label
                    and any(ld.source == INDUCED_ROLL_SOURCE for ld in c.loads)]
        out.append(_carried(entry, "htail", r.case, ref.case_id, carriers, handed_id))
    for r in spans.get("vtail", []):
        ref = r.case_ref
        if ref is None or r.case != HTAIL_UNSYM_LABEL:
            continue
        key = (ref.run, ref.config, ref.cg, ref.altitude_ft)
        carriers = [c for c in assembled
                    if is_unsymmetrical_htail(c) and c.case_ref is not None
                    and (c.case_ref.run, c.case_ref.config, c.case_ref.cg,
                         c.case_ref.altitude_ft) == key]
        out.append(_carried(entry, "vtail", r.case, ref.case_id, carriers, handed_id))
    return out


def _carried(entry, component: str, label: str, case_id: str,
             carriers: Sequence[BalancedCaseResult], handed_id) -> SkippedCondition:
    if not carriers:
        return entry(component, label, "out-of-family", case_id)
    return entry(component, label, "carried-inside", case_id,
                 detail=" = " + " and ".join(handed_id(c) for c in carriers))
