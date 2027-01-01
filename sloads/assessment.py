"""Assessment cases: a flight condition a user states, run through the released
chain (design note 92, D-92.8 to D-92.11, #535).

A project names its wing cases and SELECT picks the points they are computed
at (D-92.7). A user who wants the loads at a condition of their own -- a 1 g
cruise at one weight case, later a fatigue case set -- states it here, in a
**case set**: a JSON file of its own, a list of cases, never a slice of the
project (D-92.11).

A case states eight things and nothing is defaulted (D-92.9): ``name``;
``manoeuvre``, a condition of the project's V-n matrix or ``STEADY``;
``v_eas_kt``; ``altitude_ft``; ``nz``; ``config``; ``power`` (``off``/``on``);
``mass_state``, the name of one of the project's flight weight/CG cases.

* A **matrix manoeuvre** (``STALL +N``, ``MAN C``, ``GUST +C``) is the point the
  V-n matrix already holds for that condition, configuration, mass state,
  altitude and power state. The stated speed, and the load factor when one is
  stated, must be that point's: a case that names a condition and another speed
  is refused, never silently moved.
* ``STEADY`` is balanced here at the stated load factor and speed, by the same
  balance every matrix point is built by
  (:func:`sloads.modules.flight_envelope.balance_point`, FLTLOADS subroutine
  3900, Reference 1 Appendix C).

Each case then goes through what a released wing case goes through: AIRLOADS
and WINGINER for the wing load files (:func:`~sloads.modules.net_loads.build_net_loads`),
the balanced free-free assembly (:func:`~sloads.modules.balance.air.assemble`)
and the LRA deck (:func:`~sloads.export.lra_model.lra_model_bdf`). Nothing is
computed here that an owner already computes.

**An assessment case is never a released case.** Its id is ``ASM-01`` on, in a
band no component mints into (:data:`sloads.case_ids.ASSESSMENT_PREFIX`), its
deck is headed *assessment, not released*, and it enters no case index. Every
load is LIMIT with its factor stated and applied nowhere (SL-1).

Flight cases only, symmetric only: a rolling condition carries an unbalanced
rolling moment and an aileron increment this door does not build, and is
refused by name. Ground cases are a later step.

Pure calculation: no I/O. ``cli.py`` reads the files and writes the folder.
"""

from __future__ import annotations

import io
import math
import textwrap
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from . import csv_text, load_types
from .case_ids import assessment_case_id, balanced_subcase_id
from .cg_cases import flight_cases
from .field_registry import refuse_never_zero
from .mass_distribution import derive_case_loadings
from .models import (
    BalancedCaseResult,
    CaseRef,
    LoadsResult,
    Project,
    VnPoint,
    WingLoadCase,
)
from .power import STATE_ON, is_power_on, power_label, power_on
from .safety_factors import stamp_result
from .units import format_value

__all__ = [
    "FIELDS",
    "NAME_LENGTH",
    "RESIDUAL_CEILING",
    "STEADY",
    "AssessmentCase",
    "AssessmentResult",
    "cases_csv",
    "cases_from_data",
    "deck_text",
    "run_assessment",
    "wing_loads_csv",
]

#: The manoeuvre that is balanced at the stated load factor and speed.
STEADY = "STEADY"

#: What a case states, in the order the files print it. All eight are required.
FIELDS = ("name", "manoeuvre", "v_eas_kt", "altitude_ft", "nz", "config", "power",
          "mass_state")

_POWER = ("off", "on")
_NUMBERS = ("v_eas_kt", "altitude_ft", "nz")

#: How close a stated speed or load factor must sit to the matrix point a named
#: manoeuvre picks: the oracle tolerance (CLAUDE.md SL-3), which is also finer
#: than the figures ``data/vn_conditions.csv`` prints a point to.
_MATCH_REL = 1e-3

#: The V-n conditions this door refuses: each carries an unbalanced rolling
#: moment or an aileron increment (FAR 23.349; design note 52) the symmetric
#: assembly here does not build.
_ROLLING = ("AC ROLL", "ST ROL")

_HEADER = "ASSESSMENT, NOT RELEASED"

#: The longest case name: it is printed in the deck's TITLE line.
NAME_LENGTH = 48

#: The out-of-balance force an assessment case may carry, as a fraction of
#: n*W: the released deck's residual ceiling (design note 92 G-92.7). A case
#: past it is not delivered.
RESIDUAL_CEILING = 0.025


@dataclass(frozen=True)
class AssessmentCase:
    """One stated flight case (D-92.9). ``nz`` is ``None`` on a matrix manoeuvre
    that leaves the load factor to the condition."""
    name: str
    manoeuvre: str
    v_eas_kt: float
    altitude_ft: float
    nz: Optional[float]
    config: str
    power: str
    mass_state: str

    @property
    def power_on(self) -> bool:
        return self.power == "on"


@dataclass(frozen=True)
class AssessmentResult:
    """A case set, run: each case with its id, its balanced flight point, its
    wing loads and its balanced free-free case, in the set's order."""
    project: Project
    cases: Sequence[AssessmentCase]
    ids: Sequence[str]
    points: Sequence[VnPoint]
    #: ``True`` where the point is a row of the V-n matrix (its ``case`` is the
    #: key of ``data/vn_conditions.csv``), ``False`` where it was balanced here.
    in_matrix: Sequence[bool]
    loads: LoadsResult
    balanced: Sequence[BalancedCaseResult]


# --------------------------------------------------------------------------- #
# Reading a case set
# --------------------------------------------------------------------------- #
def cases_from_data(data: Any) -> List[AssessmentCase]:
    """The cases of a parsed case-set file, each field checked by name (G-92.8).

    Refused, naming ``cases[i].field``: a set that is not a list, or is empty;
    a case that is not an object; a field that is missing, or one this door does
    not know; a number that is not one; a blank name or a name used twice; a
    power state that is not ``off`` or ``on``; a ``STEADY`` case with no load
    factor.
    """
    if not isinstance(data, list):
        raise ValueError("a case set is a JSON list of cases, "
                         f"not {type(data).__name__}")
    if not data:
        raise ValueError("the case set holds no case")
    out: List[AssessmentCase] = []
    seen: Dict[str, int] = {}
    for i, raw in enumerate(data):
        where = f"cases[{i}]"
        if not isinstance(raw, dict):
            raise ValueError(f"{where}: a case is a JSON object, not {type(raw).__name__}")
        missing = [f for f in FIELDS if f not in raw]
        if missing:
            raise ValueError(f"{where}.{missing[0]}: not stated. A case states "
                             + ", ".join(FIELDS) + "; nothing is defaulted")
        unknown = [k for k in raw if k not in FIELDS]
        if unknown:
            raise ValueError(f"{where}.{unknown[0]}: not a field of an assessment case "
                             f"(a case states: {', '.join(FIELDS)})")
        for key in ("name", "manoeuvre", "config", "power", "mass_state"):
            text = raw[key]
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{where}.{key}: {text!r} is not a name")
            # A name is printed on a line of the deck: one line, printable.
            if not text.isprintable():
                raise ValueError(f"{where}.{key}: {text!r} holds a line break or a "
                                 "control character")
        if len(raw["name"].strip()) > NAME_LENGTH:
            raise ValueError(f"{where}.name: longer than {NAME_LENGTH} characters, "
                             "the room the deck's title line gives it")
        numbers: Dict[str, float] = {}
        for key in _NUMBERS:
            value = raw[key]
            if key == "nz" and value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{where}.{key}: {value!r} is not a number")
            try:
                number = float(value)
            except OverflowError:
                number = math.inf
            if not math.isfinite(number):
                raise ValueError(f"{where}.{key}: {value!r} is not a finite number")
            numbers[key] = number
        if numbers["altitude_ft"] < 0.0:
            raise ValueError(f"{where}.altitude_ft: {raw['altitude_ft']!r} is below sea "
                             "level, where the standard atmosphere is not stated")
        if raw["power"] not in _POWER:
            raise ValueError(f"{where}.power: {raw['power']!r} is not one of "
                             + ", ".join(_POWER))
        if raw["manoeuvre"] == STEADY and raw["nz"] is None:
            raise ValueError(f"{where}.nz: a {STEADY} case states its load factor")
        if raw["v_eas_kt"] <= 0.0:
            raise ValueError(f"{where}.v_eas_kt: {raw['v_eas_kt']!r} is not a speed")
        name = raw["name"].strip()
        if name in seen:
            raise ValueError(f"{where}.name: {name!r} is also cases[{seen[name]}]'s; "
                             "a name is the case's key in the set")
        seen[name] = i
        out.append(AssessmentCase(
            name=name, manoeuvre=raw["manoeuvre"].strip(),
            v_eas_kt=numbers["v_eas_kt"], altitude_ft=numbers["altitude_ft"],
            nz=numbers.get("nz"),
            config=raw["config"].strip(), power=raw["power"],
            mass_state=raw["mass_state"].strip()))
    return out


# --------------------------------------------------------------------------- #
# A case's flight point
# --------------------------------------------------------------------------- #
def _close(stated: float, point: float) -> bool:
    return abs(stated - point) <= _MATCH_REL * max(abs(point), 1.0)


def _matrix_point(case: AssessmentCase, where: str, vn: Sequence[VnPoint]) -> VnPoint:
    """The V-n matrix point a named manoeuvre picks, or a refusal naming the
    field that picks none."""
    label = power_label(case.manoeuvre) if case.power_on else case.manoeuvre
    if case.power_on and not any(p.power_state == STATE_ON for p in vn):
        raise ValueError(f"{where}.power: this project's V-n matrix holds no power-on "
                         "point (flight_loads.power_cases is off)")

    def narrowed(points: List[VnPoint], field: str, stated: object, key: Any,
                 offered: Any) -> List[VnPoint]:
        kept = [p for p in points if key(p)]
        if not kept:
            have = sorted({str(offered(p)) for p in points})
            raise ValueError(f"{where}.{field}: {stated!r} is not in the V-n matrix "
                             f"for this case (it has: {', '.join(have)})")
        return kept

    points = [p for p in vn if (p.power_state == STATE_ON) == case.power_on]
    points = narrowed(points, "manoeuvre", case.manoeuvre,
                      lambda p: p.condition == label,
                      lambda p: p.condition[:-2] if is_power_on(p.condition) else p.condition)
    points = narrowed(points, "config", case.config,
                      lambda p: p.config == case.config, lambda p: p.config)
    points = narrowed(points, "mass_state", case.mass_state,
                      lambda p: p.cg == case.mass_state, lambda p: p.cg)
    points = narrowed(points, "altitude_ft", case.altitude_ft,
                      lambda p: p.altitude_ft == case.altitude_ft,
                      lambda p: format_value(p.altitude_ft, "ft"))
    point = points[0]
    if not _close(case.v_eas_kt, point.v_eas_kt):
        raise ValueError(
            f"{where}.v_eas_kt: {case.manoeuvre} is at "
            f"{format_value(point.v_eas_kt, 'kt')} KEAS in the V-n matrix (case "
            f"{point.case}), not {format_value(case.v_eas_kt, 'kt')}. State the "
            f"matrix speed, or state the case as {STEADY} with its load factor")
    if case.nz is not None and not _close(case.nz, point.nz):
        raise ValueError(
            f"{where}.nz: {case.manoeuvre} is at {format_value(point.nz, 'g')} g in "
            f"the V-n matrix (case {point.case}), not {format_value(case.nz, 'g')}. "
            f"State null to take the condition's, or state the case as {STEADY}")
    return point


def _point(project: Project, case: AssessmentCase, index: int, vn: Sequence[VnPoint],
           number: int) -> "tuple[VnPoint, bool]":
    """``(flight point, is it a matrix row)`` of one case."""
    from .modules.flight_envelope import balance_point

    where = f"cases[{index}]"
    if any(case.manoeuvre.startswith(r) for r in _ROLLING):
        raise ValueError(
            f"{where}.manoeuvre: {case.manoeuvre!r} is a rolling condition, which "
            "carries an unbalanced rolling moment and an aileron increment; an "
            "assessment case is symmetric")
    if case.manoeuvre != STEADY:
        return _matrix_point(case, where, vn), True
    if case.nz is None:
        raise ValueError(f"{where}.nz: a {STEADY} case states its load factor")
    if case.power_on and not power_on(project):
        # The matrix route refuses the same request, and every file's stamp
        # states the project's power basis: a case cannot carry thrust under it.
        raise ValueError(f"{where}.power: this project analyses no power-on case "
                         "(flight_loads.power_cases is off)")
    try:
        return balance_point(
            project, case=number, condition=power_label(STEADY) if case.power_on else STEADY,
            n=case.nz, v_eas_kt=case.v_eas_kt,
            altitude_ft=case.altitude_ft, config=case.config, cg=case.mass_state,
            power_on=case.power_on), False
    except ValueError as exc:
        # ``balance_point`` names the field it refuses; the balance itself
        # (an iteration that did not converge) names the condition.
        named = str(exc).split(":", 1)[0] in FIELDS
        raise ValueError(f"{where}{'.' if named else ': '}{exc}") from exc
    except ArithmeticError as exc:
        raise ValueError(
            f"{where}.altitude_ft: the balance has no solution at "
            f"{format_value(case.v_eas_kt, 'kt')} KEAS and "
            f"{format_value(case.altitude_ft, 'ft')} ft ({type(exc).__name__})") from exc


# --------------------------------------------------------------------------- #
# Running a set
# --------------------------------------------------------------------------- #
def run_assessment(project: Project, cases: Sequence[AssessmentCase]) -> AssessmentResult:
    """Run every case of a set through the wing chain and the balanced assembly.

    The flight points first (a matrix row, or one balanced here and numbered
    after the matrix's last), then the wing loads of all the cases in one build
    and each case's balanced free-free airplane. Refused by name: a mass state
    whose loading the weight items cannot produce (the assembly would integrate
    the whole item database, design note 63 D-63.1, and the released deck does
    not build such a case either); and any case whose free-free airplane is out
    of balance by more than :data:`RESIDUAL_CEILING`.
    """
    from .modules.balance.air import assemble
    from .modules.net_loads import build_net_loads
    from .modules.select import default_critical, default_envelope
    from .modules.wing_inertia import WingCaseSources

    envelope = default_envelope(project)
    matrix = list(envelope.vn)
    number = max((p.case for p in matrix), default=0)
    ids = [assessment_case_id(i) for i in range(len(cases))]
    points: List[VnPoint] = []
    in_matrix: List[bool] = []
    for i, case in enumerate(cases):
        point, known = _point(project, case, i, matrix, number + 1)
        if not known:
            number += 1
        points.append(point)
        in_matrix.append(known)

    cgs = {c.name: c for c in flight_cases(project)}
    loadings = {ld.name: ld for ld in derive_case_loadings(project)}
    refuse_never_zero(project)   # design note 93 D-93.3: an assessment is a delivery
    derivable = [name for name, ld in loadings.items() if ld.derivable and name in cgs]
    for i, case in enumerate(cases):
        # The released deck does not assemble a case on such a loading either
        # (``balance.air``: it ships a substitute, or records the condition).
        if case.mass_state not in derivable:
            raise ValueError(
                f"cases[{i}].mass_state: {case.mass_state!r} has no loading the weight "
                f"items can produce, so no balanced case can be built at it (the "
                f"cases with one: {', '.join(derivable) or 'none'})")

    vn = {p.case: p for p in matrix}
    vn.update({p.case: p for p in points})
    # The released wing conditions ride along: the balanced assembly reads the
    # project's wing case list through the same sources (``applied.wing_air_set``).
    sources = WingCaseSources(vn=vn, wing_conditions=[
        c for c in default_critical(project, envelope).conditions if c.component == "wing"])
    refs = [CaseRef(
        case_id=case_id, component="wing", condition=case.name, cg=case.mass_state,
        speed_kt=point.v_eas_kt, altitude_ft=point.altitude_ft, far_reference="23.301(b)",
        run=point.condition, config=point.config,
        load_type=load_types.ENTERED_WING_CASE)
        for case_id, case, point in zip(ids, cases, points)]
    loads = build_net_loads(
        project,
        cases=[WingLoadCase(name=case_id, case=point.case, cg=case.mass_state)
               for case_id, case, point in zip(ids, cases, points)],
        sources=sources, refs=refs)
    # Past the governing table like every built case (note 90): the factor each
    # file states is the load type's, with any edit the project carries.
    balanced = stamp_result(project, [
        assemble(project, case.name, point, loadings[case.mass_state],
                 cgs[case.mass_state], sources=sources, case_ref=ref)
        for case, point, ref in zip(cases, points, refs)])
    for i, (case, bal) in enumerate(zip(cases, balanced)):
        if abs(bal.force_residual_fraction) > RESIDUAL_CEILING:
            raise ValueError(
                f"cases[{i}]: {case.name!r} does not balance: its out-of-balance force "
                f"is {format_value(100.0 * bal.force_residual_fraction, '%')} % of n*W, "
                f"past the {format_value(100.0 * RESIDUAL_CEILING, '%')} % the deck "
                "allows. No load is delivered from it")
    return AssessmentResult(project=project, cases=list(cases), ids=ids, points=points,
                            in_matrix=in_matrix, loads=loads, balanced=balanced)


# --------------------------------------------------------------------------- #
# The delivered files
# --------------------------------------------------------------------------- #
def _notes(result: AssessmentResult, what: str) -> str:
    lines = [
        f"{_HEADER}. {what}",
        f"Project: {result.project.name}.",
        "Every load is LIMIT. The SF column states the factor of safety of each "
        "case; it is applied nowhere.",
        "An ID of this file is the key of the case in every file of this folder. "
        "It is no case of the released package or its case index.",
    ]
    return "".join(csv_text.note_block(line) for line in lines)


_CASE_FIELDS = (
    "ID", "Name", "Manoeuvre", "Config", "Power", "Mass case", "Weight (lb)",
    "Altitude (ft)", "V (KEAS)", "nz (g)", "Alpha (deg)", "Wing CL",
    "Wing-body lift (lb)", "Tail load (lb)", "V-n case", "Deck SUBCASE",
    "Fz residual / nW", "SF",
)


def cases_csv(result: AssessmentResult, header_comment: str = "") -> str:
    """``assessment_cases.csv``: one row per case, the table an id is looked up
    in. What the case stated, then the balanced point it was flown at and the
    out-of-balance force of its free-free case."""
    buf = io.StringIO()
    buf.write(_notes(
        result, "The cases of one assessment set, each as stated and as balanced."))
    buf.write(csv_text.note_block(
        "V-n case is the Case number of the row in data/vn_conditions.csv of the "
        "released package where the case is a condition of the V-n matrix; blank "
        f"where the case was balanced for this set ({STEADY})."))
    buf.write(header_comment)
    writer = csv_text.dict_writer(buf, _CASE_FIELDS)
    writer.writeheader()
    for case_id, case, point, known, bal in zip(
            result.ids, result.cases, result.points, result.in_matrix, result.balanced):
        factor = bal.safety_factor
        writer.writerow({
            "ID": case_id, "Name": case.name, "Manoeuvre": case.manoeuvre,
            "Config": point.config, "Power": case.power, "Mass case": case.mass_state,
            "Weight (lb)": format_value(bal.weight_lb, "lb"),
            "Altitude (ft)": format_value(point.altitude_ft, "ft"),
            "V (KEAS)": format_value(point.v_eas_kt, "kt"),
            "nz (g)": format_value(point.nz, "g"),
            "Alpha (deg)": format_value(point.alpha_deg, "deg"),
            "Wing CL": format_value(point.cl, ""),
            "Wing-body lift (lb)": format_value(point.lzw, "lb"),
            "Tail load (lb)": format_value(point.lt, "lb"),
            "V-n case": point.case if known else "",
            "Deck SUBCASE": balanced_subcase_id(case_id, bal.hand),
            "Fz residual / nW": format_value(bal.force_residual_fraction, ""),
            "SF": "N/A" if factor is None else format_value(factor, ""),
        })
    return buf.getvalue()


_WING_FIELDS = ("ID", "Name", "Family", "X", "Y", "Z", "Fx", "Fz", "Sx", "Sz",
                "Mxx", "Myy", "Mzz", "MyyAxis", "Basis", "SF")


def wing_loads_csv(result: AssessmentResult, header_comment: str = "") -> str:
    """``assessment_wing_loads.csv``: the spanwise air, inertia and net wing
    loads of every case, root to tip, one side, in the wing load files' own
    columns (:func:`sloads.modules.net_loads.wing_load_rows`)."""
    from .modules.net_loads import wing_load_rows

    names = dict(zip(result.ids, (c.name for c in result.cases)))
    buf = io.StringIO()
    buf.write(_notes(result, "Spanwise wing loads, one side, root to tip (lb, in, lb-in)."))
    buf.write(header_comment)
    writer = csv_text.dict_writer(buf, _WING_FIELDS)
    writer.writeheader()
    for family, results in (("air", result.loads.wing_air),
                            ("inertia", result.loads.wing_inertia),
                            ("net", result.loads.wing_net)):
        factors = {r.case: r.safety_factor for r in results}
        for row in wing_load_rows(list(results)):
            case_id = str(row["Case"])
            factor = factors.get(case_id)
            out: Dict[str, object] = {"ID": case_id, "Name": names[case_id], "Family": family}
            for key in ("X", "Y", "Z"):
                out[key] = format_value(float(row[key]), "in")  # type: ignore[arg-type]
            for key in ("Fx", "Fz", "Sx", "Sz"):
                out[key] = format_value(float(row[key]), "lb")  # type: ignore[arg-type]
            for key in ("Mxx", "Myy", "Mzz"):
                out[key] = format_value(float(row[key]), "lb-in")  # type: ignore[arg-type]
            out["MyyAxis"], out["Basis"] = row["MyyAxis"], row["Basis"]
            out["SF"] = "N/A" if factor is None else format_value(factor, "")
            writer.writerow(out)
    return buf.getvalue()


def deck_text(result: AssessmentResult, header_comment: str = "") -> str:
    """``assessment_lra.bdf``: the set's balanced cases on the LRA beam model,
    the released deck's own writer, headed *assessment, not released*.
    ``header_comment`` is the caller's ``$`` stamp (methods, units), as every
    deck writer takes it."""
    from .export.lra_model import lra_model_bdf

    said = (f"{_HEADER}: the cases of an assessment set (sloads assess), not the "
            "critical cases of the released package. Case ids are ASM-nn; "
            "assessment_cases.csv states each.")
    head = "".join(f"$ {line}\n" for line in textwrap.wrap(said, width=70))
    return lra_model_bdf(result.project, header_comment=head + header_comment,
                         cases=list(result.balanced), skipped=[], select_set=False)
