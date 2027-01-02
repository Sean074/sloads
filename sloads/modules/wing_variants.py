"""Wing slot x FLIGHT mass-state variants -- design note 63, D-63.7.

Each SELECT wing slot (``case_ids.WING_SLOTS``, note 62) is assessed at
**every** FLIGHT weight/CG case: for slot *s* and case *k* the air load is
that family's own winning V-n point among the points balanced at *k*
(SELECT's per-family criterion applied within *k*), and the inertia is *k*'s
loading (:func:`sloads.mass_distribution.wing_mass_state`). Every variant is
an existing V-n point -- a **run** with its own identity (D-63.11) -- so no
point is re-balanced here; the matrix already holds each manoeuvre at each
CG case.

The governing variant of a slot is the one with the extreme **signed** root
``Mxx`` at the loads reference axis -- largest for the positive-lift slots,
most negative for the negative ones (``select.SLOT_LIFT_SIGN``); root bending
is a signed moment, not a resultant. SELECT re-points the slot's delivered
condition to that run (:func:`sloads.modules.select.select_wing`); the air
pick stays a queryable intermediate (:func:`sloads.modules.select.air_picks`)
and an assessed row here without a W id. Root ``Mxx`` is unchanged by the
25 %-chord to LRA transfer (``net_loads.to_loads_ref_axis`` moves torsion and
station only), so the comparison reads the computed root value directly.

Pure calc, no I/O, no registration: the table is an intermediate SELECT and
the report read (``oracle_sections`` §3.2), never a persisted result -- the
v67 schema carries the run key on every ``CaseRef`` and nothing else of this.
A project that cannot run the wing analysis at all (no ``wing_mass``, no
wing geometry or aero surface) has an empty table with the reason stated,
and SELECT then delivers its air picks unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from operator import attrgetter
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

from ..aero_curves import inertia_drag_factor
from ..case_ids import FLAPS_DOWN_SLOTS
from ..cg_cases import flight_cases
from ..derived_geometry import require_integrable_planform, wing_plane
from ..mass_distribution import WingMassState, panel_weight, wing_mass_state
from ..models import (
    AeroSurfaceInput,
    CgCase,
    CriticalCondition,
    EnvelopeResult,
    MissingInputError,
    Project,
    SurfaceInput,
    VnPoint,
    WingLoadCase,
)
from ..picks import TIE_REL, extreme
from ..power import base_label
from ..wing_panel import PanelShape, panel_shape
from .airloads import aero_at_point, air_load_distribution, is_flaps_down_point
from .rolling import (
    ACCEL_ROLL_SLOTS,
    complete_rolling_case,
    derive_accel_roll,
    entered_rolling_case,
    roll_acceleration,
    roll_other_side_percent,
    steady_roll_aero,
)
from .wing_geometry import chord_fraction_x
from .wing_inertia import (
    _InertiaUnits,
    state_units,
    wing_inertia_distribution,
)

#: Two variants whose signed root ``Mxx`` agree to this are a tie and the air
#: pick keeps the slot. It is the FLTLOADS balance's own resolution: the
#: angle-of-attack iteration converges ``NZ`` to ``constants.NZ_BALANCE_TOL``,
#: so every point's CL -- and the root bending built from it -- carries ~0.5 %
#: of noise, and a smaller difference between two runs is not a finding
#: (``tests/test_select.py`` holds the Appendix A CLs to the same band).
#: ``picks.TIE_REL`` (1e-9) is the platform-stability tie, a different thing.
GOVERNING_TIE_REL = 5e-3

#: The accelerated-roll fields an entered case may state in place of the
#: derivation (``rolling.complete_rolling_case``).
_ROLL_FIELDS: Tuple[str, ...] = ("unbal_moment",)

__all__ = ["GOVERNING_TIE_REL", "Assessor", "FlapsDownPick", "WingVariant", "WingVariantTable", "assessor",
           "flaps_down_picks", "governing_points", "wing_variant_table"]


@dataclass(frozen=True)
class WingVariant:
    """One slot assessed at one FLIGHT case: the run and its net root bending."""
    slot: str                 # "PHAA" ... the note 62 slot the row is assessed for
    far_reference: str
    cg: str                   # the FLIGHT case: the point's CG case and the mass state
    case: int                 # V-n case number of the family's pick within ``cg``
    run: str                  # manoeuvre label (D-63.11)
    config: str
    altitude_ft: float
    v_eas_kt: float
    cl: float
    nz: float                 # WINGINER's sign: the negated flight load factor
    nx: float
    weight_lb: float
    air_root_mxx: float       # lb-in, 25 % chord == LRA for Mxx
    inertia_root_mxx: float
    root_mxx: float           # air + inertia, signed
    mass_state: str           # ``WingMassState.label``
    mass_state_case: str      # ``WingMassState.case`` ("" = database fallback)
    air_pick: bool = False    # SELECT's per-family air pick over the whole matrix
    governing: bool = False   # the variant the slot is delivered as (D-63.7)
    #: The accelerated roll (design note 52, D-52.2/D-52.4/D-52.10), on ``ACRL``
    #: rows only: ``cl``/``v_eas_kt``/``unbal_moment`` are the **resolved** case
    #: the wing chain and the balanced deck fly (``rolling.complete_rolling_case``,
    #: #315) -- condition A's air and the derived couple, unless the project
    #: entered one, named in ``entered`` -- while ``case``/``run``/``nz``/``nx``
    #: stay the AC ROLL point's (the inertia the airplane feels). The ``cond_a_*``
    #: fields are the derivation itself, published beside it either way.
    unbal_moment: float = 0.0       # resolved UNB, lb-in (WINGINER's sign)
    roll_accel: float = 0.0         # theta_ddot = UNB*g/Iwxx, rad/s^2
    other_side_percent: Optional[float] = None
    cond_a_case: Optional[int] = None   # V-n case of condition A (STALL +N)
    cond_a_cl: Optional[float] = None
    cond_a_v_eas_kt: Optional[float] = None
    cond_a_root_mxx: Optional[float] = None   # condition A's air root bending, lb-in
    entered: Tuple[str, ...] = ()   # the ``WingLoadCase`` fields entered, not derived
    #: Net root torsion about the loads reference axis and net root ``Mzz``,
    #: lb-in: what the flaps-down slots are chosen on (design note 89 D-89.5).
    root_myy_lra: float = 0.0
    root_mzz: float = 0.0

    @property
    def run_key(self) -> str:
        """The D-63.11 run key, the same text ``CaseRef.run_key`` prints."""
        return (f"{self.run}, {self.cg or '--'}, {self.altitude_ft:.0f} ft, "  # note 65 exempt: an identifier
                f"{self.config or '--'}")


@dataclass
class WingVariantTable:
    """Every slot x FLIGHT-case variant, with the governing one marked per slot."""
    variants: List[WingVariant] = field(default_factory=list)
    #: Why the table is empty, when it is -- the wing analysis' own refusal.
    reason: str = ""

    def by_slot(self, slot: str) -> List[WingVariant]:
        return [v for v in self.variants if v.slot == slot]

    def governing(self) -> Dict[str, WingVariant]:
        """``{slot: governing variant}`` -- exactly one per assessed slot."""
        return {v.slot: v for v in self.variants if v.governing}

    @property
    def slots(self) -> List[str]:
        seen: List[str] = []
        for v in self.variants:
            if v.slot not in seen:
                seen.append(v.slot)
        return seen


def wing_variant_table(project: Project, envelope: Optional[EnvelopeResult] = None,
                       air_picks: Optional[Sequence[CriticalCondition]] = None,
                       ) -> WingVariantTable:
    """Assess every wing slot at every FLIGHT case (D-63.7).

    ``envelope`` is the caller's resolved V-n matrix (``select.default_envelope``
    when not given); ``air_picks`` SELECT's per-family picks over the whole
    matrix (``select.air_picks`` when not given) -- threaded in by
    ``select_wing`` so the search is not run twice and so this never asks
    ``default_critical`` for a set it is itself being built for.

    Source: each slot's criterion is SELECT.BAS subroutine 3000's wing search
    (Appendix C pp. 433-434; Reference 1 Ch 9 p. 68). Assessing it at every
    FLIGHT case's own loading and delivering the signed root-bending extreme
    is derived by hand (design note 63 D-63.7).
    """
    # Imported here: ``select`` imports this module lazily from ``select_wing``,
    # and ``wing_inertia`` (imported above) imports ``select`` at module level.
    from . import select as _select

    env = _select.power_off_view(
        envelope if envelope is not None else _select.default_envelope(project))
    picks = list(air_picks) if air_picks is not None else _select.air_picks(project, env)
    air_case = {c.label: c.case for c in picks if c.case is not None}
    model = _wing_model(project)
    if isinstance(model, str):
        return WingVariantTable(reason=model)
    vn: List[VnPoint] = list(env.vn)
    by_case = {p.case: p for p in vn}
    rank = Assessor(project, model)
    far_of = {label: far for label, far, _ in _select.wing_slot_picks(project, vn, rank)}
    # The 23.349(a) percentage once per table (D-52.1); FLTLOADS has already
    # refused an acrobatic project through the same owner (D-52.13).
    percent = roll_other_side_percent(project)
    variants: List[WingVariant] = []
    for k in flight_cases(project):
        vn_k = [p for p in vn if p.cg == k.name]
        if not vn_k:
            continue
        state = wing_mass_state(project, k.name)
        units = state_units(project, model.shape, state)
        rows = [(label, far, p) for label, far, p in _select.wing_slot_picks(project, vn_k, rank)
                if p is not None]
        # Every air pick has a row at its own CG case (#294): the whole-matrix
        # pick is normally that case's own family pick, but a tie resolved
        # the other way (or TORS's last-wins reference speeds) can put it
        # elsewhere, and an air-pick slot must be able to keep its air pick.
        assessed = {label for label, _, _ in rows}
        rows += [(label, far_of[label], by_case[case]) for label, case in air_case.items()
                 if label not in assessed and case in by_case and by_case[case].cg == k.name]
        for label, far, p in rows:
            variants.append(_assess(project, model, vn, by_case, k, state, units, percent,
                                    label, far, p, air_pick=(air_case.get(label) == p.case)))
    return WingVariantTable(variants=_mark_governing(variants))


class _WingModel(NamedTuple):
    """The wing the variants are run on: its surfaces, plane and panel mass shape."""
    geom: SurfaceInput
    aero: AeroSurfaceInput
    plane: Tuple[float, float]
    shape: PanelShape


def _wing_model(project: Project) -> Union[_WingModel, str]:
    """The wing model, or the reason the wing analysis cannot run on ``project``."""
    wm = project.wing_mass
    if wm is None:
        return "the project has no 'wing_mass' inputs"
    geom = project.geometry.by_name(wm.surface) if project.geometry is not None else None
    aero = project.aero.by_name(wm.surface) if project.aero is not None else None
    if geom is None or aero is None:
        return f"the project has no '{wm.surface}' geometry and aero surfaces"
    try:
        require_integrable_planform(geom)
    except MissingInputError as exc:
        return str(exc)
    plane = wing_plane(project, wm.surface)
    return _WingModel(geom, aero, plane, panel_shape(geom, wm, *plane, panel_weight(project)))


def _assess(project: Project, model: _WingModel, vn: Sequence[VnPoint],
            by_case: Dict[int, VnPoint], k: CgCase, state: WingMassState,
            units: _InertiaUnits, percent: float, label: str, far: str, p: VnPoint,
            air_pick: bool = False) -> WingVariant:
    """Slot ``label`` run at V-n point ``p`` with FLIGHT case ``k``'s loading --
    one row of the table, and the one quantity SELECT's ACRL tie reads (#320)."""
    nz = -p.nz
    nx = inertia_drag_factor(p.dx, k.weight_lb, p.thrust_fx)
    # The accelerated roll's 100 % side carries condition A's air and
    # the couple derived from it (note 52, D-52.10/D-52.2) -- ranked on
    # the load it delivers, couple included (#295).
    # An entered couple wins here as it does in the wing chain and the
    # balanced deck: the one resolver, so the row SELECT ranks and
    # publishes is the case that is flown (#315).
    roll = (derive_accel_roll(project, vn, p, percent)
            if base_label(label) in ACCEL_ROLL_SLOTS else None)
    entered: Tuple[str, ...] = ()
    if roll is not None:
        typed = entered_rolling_case(project, label)
        entered = tuple(f for f in _ROLL_FIELDS
                        if typed is not None and getattr(typed, f) is not None)
        flown = complete_rolling_case(
            project, WingLoadCase(name=label, case=p.case,
                                  **{f: getattr(typed, f) for f in entered}),
            by_case, roll)
        # ``p`` is in ``by_case``, so the resolver always fills the air point.
        if flown.cl is None or flown.v_eas_kt is None:
            raise LookupError(f"ACRL at V-n case {p.case} was not completed")
        # default: a case that is no rolling case carries no unbalanced moment
        cl, v_eas, unb = flown.cl, flown.v_eas_kt, flown.unbal_moment or 0.0
    else:
        cl, v_eas, unb = p.cl, p.v_eas_kt, 0.0
    inertia = wing_inertia_distribution(
        WingLoadCase(name=label, case=p.case, nz=nz, nx=nx, unbal_moment=unb), units)
    air = air_load_distribution(
        model.geom,
        steady_roll_aero(project, aero_at_point(project, model.aero, p), label, p, vn), cl, v_eas,
        *model.plane)
    a, i = air.stations[0], inertia.stations[0]
    a_mxx, i_mxx = a.mxx, i.mxx
    # ``net_loads.to_loads_ref_axis``'s transfer at the root station alone.
    x_lra = chord_fraction_x(model.geom.leading_edge, model.geom.trailing_edge, a.y,
                             model.geom.ref_axis)
    # default: a variant that is no rolling case has no roll acceleration
    return WingVariant(
        slot=label, far_reference=far, cg=k.name, case=p.case,
        run=p.condition, config=p.config, altitude_ft=p.altitude_ft,
        v_eas_kt=v_eas, cl=cl, nz=nz, nx=nx, weight_lb=k.weight_lb,
        air_root_mxx=a_mxx, inertia_root_mxx=i_mxx, root_mxx=a_mxx + i_mxx,
        root_myy_lra=a.myy + i.myy + (a.sz + i.sz) * (x_lra - a.x), root_mzz=a.mzz + i.mzz,
        mass_state=state.label, mass_state_case=state.case,
        air_pick=air_pick,
        unbal_moment=unb,
        roll_accel=roll_acceleration(unb, units.iwxx) if roll is not None else 0.0,
        other_side_percent=roll.percent if roll is not None else None,
        cond_a_case=roll.cond_a.case if roll is not None else None,
        cond_a_cl=roll.cond_a.cl if roll is not None else None,
        cond_a_v_eas_kt=roll.cond_a.v_eas_kt if roll is not None else None,
        cond_a_root_mxx=roll.root_mxx if roll is not None else None,
        entered=entered)


class Assessor:
    """Runs a slot at any V-n point with its own CG case's loading, exactly as
    the table's row would be (:func:`_assess`), on one wing model built once.

    SELECT's ACRL tie (#320) ranks the points in its band on the net root
    ``Mxx`` this returns; the table cannot serve it, being built from SELECT's
    picks, so the table hands SELECT its own assessor and every other caller
    gets one from :func:`assessor`.
    """

    def __init__(self, project: Project, model: _WingModel) -> None:
        self._project = project
        self._model = model
        self._cases = {c.name: c for c in flight_cases(project)}
        self._loading: Dict[str, Tuple[WingMassState, _InertiaUnits]] = {}
        self._percent = roll_other_side_percent(project)

    def __call__(self, slot: str, far: str, point: VnPoint,
                 vn: Sequence[VnPoint]) -> WingVariant:
        """``slot`` at ``point``; ``vn`` is the matrix ``point`` was picked from
        (condition A is looked up in it)."""
        k = self._cases.get(point.cg)
        if k is None:
            # SELECT's own refusal (``select._cg_case``, review CR-B-4), worded alike.
            raise ValueError(
                f"V-n case {point.case} ({point.condition}) was balanced at CG case "
                f"{point.cg!r}, which this project does not carry as a FLIGHT case. "
                "Re-run the flight envelope (FLTLOADS) to rebuild the matrix.")
        if k.name not in self._loading:
            state = wing_mass_state(self._project, k.name)
            self._loading[k.name] = (state, state_units(
                self._project, self._model.shape, state))
        state, units = self._loading[k.name]
        return _assess(self._project, self._model, vn, {p.case: p for p in vn}, k,
                       state, units, self._percent, slot, far, point)


@dataclass(frozen=True)
class FlapsDownPick:
    """One flaps-down slot (design note 89 D-89.5): the point it is and why."""
    slot: str
    criterion: str           # the root load the slot is the extreme of
    value: float             # that load, net, LIMIT, lb-in
    run: WingVariant         # the winning point at its own CG case's loading
    also: Tuple[str, ...] = ()   # later slots the same point wins (D-89.6)


#: ``slot -> (criterion, the variant's field, +1 largest / -1 smallest)``. A
#: nose-down torsion is negative about the axis (``CONVENTIONS.md`` section 1),
#: and drag bends the wing aft with a positive ``Mzz``.
_FLAPS_DOWN_CRITERIA: Dict[str, Tuple[str, str, float]] = {
    "FDUP": ("largest net root Mxx", "root_mxx", +1.0),
    "FDDN": ("smallest net root Mxx", "root_mxx", -1.0),
    "FDTN": ("most nose-down net root torsion about the loads reference axis",
             "root_myy_lra", -1.0),
    "FDAF": ("largest aft net root Mzz", "root_mzz", +1.0),
}

#: The gust and the 0 g and 2 g manoeuvre envelope with the flaps in the landing
#: position (the text in force 2017-01-03; Part 25's is 25.345(a)).
_FLAPS_DOWN_FAR = "23.345(a)"


def also_statement(also: Sequence[str]) -> str:
    """How a condition's note names the later slots its point also wins (D-89.6)."""
    return f"; also the {' and '.join(also)} condition" if also else ""


def also_slots(note: str) -> Tuple[str, ...]:
    """The slots :func:`also_statement` named in ``note``."""
    return tuple(s for s in FLAPS_DOWN_SLOTS
                 if any(s in part.split(" condition")[0].split(" and ")
                        for part in note.split("; also the ")[1:]))


def carries_landing_wing(project: Project) -> bool:
    """Whether a balanced case can be flown at a flaps-down V-n point: the wing
    analysis runs and its wing carries landing section data (note 89 D-89.7)."""
    model = _wing_model(project)
    return not isinstance(model, str) and model.aero.flaps_down is not None


def flaps_down_statement(project: Project) -> str:
    """What the project's flaps-down cases hold and leave out, or which half of the
    landing data is missing; ``""`` where it enters neither half. The one wording the
    deck and the methods statement print."""
    from .airloads import use_airload4
    from .balance.constants import FLAPS_DOWN_NOTE, FLAPS_DOWN_SWEPT_NOTE

    model = _wing_model(project)
    if isinstance(model, str):
        return ""
    sections = model.aero.flaps_down is not None
    if project.aero_coeffs is None or project.aero_coeffs.flaps_down is None:
        return ("Flaps-down cases: none. The wing carries landing section data, but the "
                "project has no flaps-down coefficient set, so no flaps-down flight "
                "condition was balanced.") if sections else ""
    if not sections:
        return ("Flaps-down cases: none. The project carries no landing section data for "
                "its wing, so the critical flaps-down wing conditions were not evaluated.")
    return "Flaps-down cases: " + FLAPS_DOWN_NOTE + (
        "; " + FLAPS_DOWN_SWEPT_NOTE if use_airload4(model.aero) else "") + "."


def flaps_down_picks(project: Project, vn: Sequence[VnPoint]) -> List[FlapsDownPick]:
    """The critical flaps-down wing conditions: each slot of
    ``case_ids.FLAPS_DOWN_SLOTS`` is the extreme of its own root load over every
    flaps-down point of ``vn`` at that point's own loading (D-89.5).

    One point winning two slots is one condition, under the first slot's id
    (D-89.6). Empty where the matrix has no flaps-down point, the wing carries no
    landing section data, or the wing analysis cannot run; :func:`flaps_down_statement`
    says when the section data is what is missing. Half-entered landing data
    is refused by name (``airloads.flaps_down_aero``).

    Source: the flaps-down envelope is 14 CFR 23.345(a) (quoted, Reference 1
    Ch 17 p. 109). SELECT.BAS searches the wing flaps-up only, so these slots
    and their root-load criteria are derived by hand (design note 89 D-89.5).
    """
    points = [p for p in vn if is_flaps_down_point(project, p)]
    if not points:
        return []
    model = _wing_model(project)
    if isinstance(model, str) or model.aero.flaps_down is None:
        return []
    rank = Assessor(project, model)
    runs = [rank("", _FLAPS_DOWN_FAR, p, vn) for p in points]
    picks: Dict[int, FlapsDownPick] = {}
    for slot in FLAPS_DOWN_SLOTS:
        criterion, name, sign = _FLAPS_DOWN_CRITERIA[slot]
        best = extreme(runs, attrgetter(name), largest=sign > 0)
        first = picks.get(best.case)
        picks[best.case] = (
            FlapsDownPick(slot, criterion, getattr(best, name), replace(best, slot=slot))
            if first is None else replace(first, also=(*first.also, slot)))
    return list(picks.values())


def assessor(project: Project) -> Union[Assessor, str]:
    """An :class:`Assessor` for ``project``, or the reason the wing analysis
    cannot run on it."""
    model = _wing_model(project)
    return model if isinstance(model, str) else Assessor(project, model)


def _mark_governing(variants: List[WingVariant]) -> List[WingVariant]:
    """Mark one governing variant per slot: the extreme signed root ``Mxx``.

    The air pick keeps the slot when it is within :data:`GOVERNING_TIE_REL`
    of the extreme (the balance's own noise), and always for the
    ``select.AIR_PICK_SLOTS`` -- the torsion and load-factor slots, whose
    criterion is not the bending. A bending slot whose air pick is not in
    the table is governed by its extreme row alone; an air-pick slot without
    its air row is a contract error (#294: ``wing_variant_table`` assesses
    every air pick at its own case, so the slot can never be re-pointed on a
    criterion that is not its own), raised rather than defaulted.
    """
    from .select import AIR_PICK_SLOTS, SLOT_LIFT_SIGN

    out: List[WingVariant] = []
    slots = []
    for v in variants:
        if v.slot not in slots:
            slots.append(v.slot)
    winners: Dict[str, WingVariant] = {}
    for slot in slots:
        rows = [v for v in variants if v.slot == slot]
        # default: a slot with no stated sense is a positive-lift slot
        sign = SLOT_LIFT_SIGN.get(slot, 1.0)
        def signed(v: WingVariant, s: float = sign) -> float:
            return s * v.root_mxx
        best = extreme(rows, signed)
        air = next((v for v in rows if v.air_pick), None)
        if slot in AIR_PICK_SLOTS:
            if air is None:
                raise ValueError(
                    f"wing slot {slot} is delivered at its air pick, and the variant "
                    f"table holds no row for it (rows at {[v.case for v in rows]})")
            best = air
        elif air is not None:
            band = max(GOVERNING_TIE_REL, TIE_REL) * abs(best.root_mxx)
            if sign * air.root_mxx >= sign * best.root_mxx - band:
                best = air
        winners[slot] = best
    for v in variants:
        out.append(WingVariant(**{**v.__dict__, "governing": winners[v.slot] is v}))
    return out


def governing_points(table: WingVariantTable) -> Dict[str, int]:
    """``{slot: V-n case number}`` of each slot's governing run."""
    return {slot: v.case for slot, v in table.governing().items()}
