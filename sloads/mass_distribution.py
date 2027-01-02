"""The mass single source of truth: ``weight.items`` -> per-component inertia.

Plan 11 decision **B-2**, step **B1**
(``docs/25_notes/11_balanced_airframe_cases_plan.md``). Conventions:
``docs/10_standard/CONVENTIONS.md``.

Why this module exists
----------------------
The suite carried **two independent mass models that never reconciled**:

* ``weight.items`` -- the itemized data base WTONECG/WTENV sum. It closes to the
  airplane weight and CG by construction, and it is the one every mass-property
  deliverable is computed from.
* ``fuselage_mass.stations`` -- a short hand-entered lump table, the only input
  the Ch 15 fuselage beam ever read.
* ``tail_mass`` -- a per-surface panel weight, the only input the spanwise
  empennage distribution ever read. **No shipped fixture ever set one**, so its
  failure mode was quieter and worse than the fuselage's: every h-tail deck in
  the suite was air-only while the item data base carried the tail weight
  correctly the whole time (ga6 42/23 lb, the RJ 520/640). Derived since this
  step -- see :func:`tail_surface_weight`.

Nothing anywhere compared them. Measured 2026-08-08 across the shipped fixtures,
the second is short of the first by:

==========================  ==========  =======  =========  ========
fixture                     item model  entered  shortfall  of beam
==========================  ==========  =======  =========  ========
``ga6_normal``                    3070     2578        492      16 %
``cessna_210``                    3450     3020        430      12 %
ATR fixture                      32751    25210       7541      23 %
``dhc8_dash8``                    28700    25890       2810      10 %
``concept_regional_jet``         30600     18000      12600      41 %
``concept_heavy``                 16200        0      16200     100 %
==========================  ==========  =======  =========  ========

(The item-model column is every item **not** carried by the wing -- see
:func:`fuselage_beam_stations`. Plan 11 §1.3 quoted 427 lb for ga6 because it
also removed the tail items; they belong on the beam, see "What the beam
carries" below.) ``concept_heavy`` has no station table at all, which is why it
is the one fixture with no body deck.

A 12,600 lb shortfall on a 34,800 lb airplane is not a modelling nicety: every
fuselage inertia load, shear, bending moment and exported body card was computed
from a beam carrying three fifths of the mass it should. This module makes the
itemized data base authoritative and derives the beam from it.

What the beam carries
---------------------
Everything **except** the wing. The h-tail and v-tail hang off the aft fuselage,
so their weight is reacted by the fuselage beam as a point load at their own
station -- excluding them would leave the airplane's mass unaccounted for
between the two models. The wing panel is the one component with its own
distribution (WINGINER, tapered root->tip), and it enters the fuselage beam as
the carry-through *reaction*, not as mass; applying both would double-count it
(the seam rule, plan 11 §4).

So, exactly:

    Σ(items tagged WING) + Σ(fuselage beam stations) == Σ(all items) == W

which :func:`partition_closes` asserts.

Derived by default, entered as an explicit override
---------------------------------------------------
:func:`fuselage_beam_stations` returns the derived table whenever the item data
base can produce one. ``FuselageMassInput.stations`` survives as an **explicit**
override, taken only when ``stations_are_override`` is set -- so a hand-entered
table is a deliberate act rather than a stale file silently outranking the SSOT,
and :func:`fuselage_reconciliation` surfaces the difference either way.
:func:`tail_surface_weight` applies the identical rule to the empennage surface
weights, with :func:`tail_reconciliation` as its reporter.

Component tagging
-----------------
``MassItem.component`` is explicit. Plan 11 §3.1 proposed inferring it from
``(x, y, z)``; that cannot work, because every item in every fixture sits at
``y = 0`` -- the rows are lumped airplane totals on the centreline
(``"Engines (2)"``), which carry no side information. :func:`infer_component` is
the documented fallback for an untagged (pre-B1) file: deliberately conservative,
tagging only what the geometry makes unambiguous and defaulting to
``FUSELAGE`` -- the component whose distribution is a lump table, so a
mis-inferred item lands at its own station and is at worst in the right place on
the wrong beam.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .cg_cases import flight_cases
from .fuel_tanks import (
    assumed_tanks,
    part_full,
    tank_of,
    tank_strips,
    untanked_fuel,
    weight_rows,
)
from .fuselage_panel import fuselage_strips
from .models import (
    REFUSALS,
    AnalysisKind,
    CgCase,
    FuselageStation,
    LoadingDefinition,
    MassComponent,
    MassItem,
    MassItemKind,
    MissingInputError,
    Project,
    WingCarriage,
)
from .models.inputs import TAIL_SURFACES, require_surface
from .units import format_value

#: Two stations closer than this (in) are one beam node. Sized so the itemized
#: data base's hand-entered stations (whole inches, occasionally one decimal --
#: ga6's ballast at 103.7) merge only when they are genuinely the same point.
STATION_MERGE_TOL = 0.05

#: Relative tolerance for the reconciliation checks. Wider than the export
#: gate's because these compare an itemized sum against a separately *entered*
#: quantity, where the disagreement is data entry, not float error.
RECONCILE_REL_TOL = 1e-6

#: Fractional gap at which :func:`fuselage_reconciliation` calls an entered
#: station table materially wrong. 1 % of the beam total: below it the entered
#: table is a rounding of the item model, above it the two disagree about what
#: is aboard the airplane.
FUSELAGE_GAP_WARN_FRACTION = 0.01

#: Fractional gap at which :func:`tail_reconciliation` calls an entered surface
#: weight materially different from the tagged items. 1 %, the fuselage gate's
#: value and for the same reason -- below it the two are the same airplane
#: rounded differently; above it they disagree about what the surface is.
TAIL_GAP_WARN_FRACTION = 0.01


# --------------------------------------------------------------------------- #
# Component assignment
# --------------------------------------------------------------------------- #
def infer_component(item: MassItem, project: Project) -> MassComponent:  # noqa: ARG001  -- deliberate refusal to guess; the signature is the contract
    """The component for an **untagged** item: always :attr:`MassComponent.FUSELAGE`.

    Not a stub — a deliberate refusal to guess, and the honest reading of what
    the data supports. An item's component is a question about *which beam
    reacts its weight*, and the only geometric signal that could answer it is
    the item's spanwise station. **Every item in every shipped fixture sits at
    ``y = 0``**: the rows are lumped airplane totals on the centreline
    (``"Engines (2)"`` is both engines of a wing-mounted twin, entered at
    ``y = 0`` because that is where their combined CG is). Station ``x`` cannot
    separate a wing-mounted engine from a fuselage-mounted one — on
    ``atr42_300`` the wing is at x = 384 and the engines at x = 354, inside the
    fuselage's own x range either way — and a name-based rule would be a
    heuristic dressed as data.

    So the fallback guarantees the **one** thing it can: that the fuselage beam
    is *complete*. Every untagged pound lands on the beam, which is where all
    but the wing belongs anyway, so an untagged file gets a fuselage that is
    right in total and in station — heavier than the truth by the wing panel,
    never lighter, and never silently mis-attributed to a surface.

    What it deliberately does **not** do is let an untagged file pass as
    tagged: :func:`wing_mass_tie` fails loudly on one (nothing is tagged
    ``WING``, so the tie reads 0 against ``2 x panel_weight_lb``), which is the
    correct signal — *tag the items*. See
    :class:`~sloads.models.enums.MassComponent`.
    """
    return MassComponent.FUSELAGE


def component_of(item: MassItem, project: Project) -> MassComponent:
    """The component carrying ``item``: its explicit tag, else the inference.

    Valid for a **part** (see :func:`reacted_parts`) or a row with
    ``wing_fraction == 0``: a row that is partly wing-carried has *two*
    components, and asking for one would put the whole row on one beam -- the
    defect design note 29 closed. Sum by component through :func:`reacted_parts`.
    """
    return item.component if item.component is not None \
        else infer_component(item, project)


def reacted_parts(items: Sequence[MassItem], project: Project) -> List[MassItem]:
    """``items`` with every partly-wing-carried row split into its reacted parts.

    Design note 29 decision **WF-3** -- the one place a database row becomes the
    masses the beams actually react. A row with ``0 < wing_fraction < 1`` yields
    two parts at the row's own position: ``weight_lb`` and the own inertias
    scaled by ``1 - f`` on the row's ``component`` (``"<name> [<component>]"``)
    and by ``f`` tagged ``WING`` (``"<name> [wing]"``); a fraction of exactly 1
    yields the wing part alone. Every returned part carries
    ``wing_fraction == 0.0`` so :func:`component_of` is exact on it. Rows with
    ``wing_fraction == 0`` -- every row on every fixture before this step -- are
    returned **as the same objects**, so identity-keyed consumers (the CONM2
    overlay matching) and the bit-for-bit reduction on the Appendix A airplane
    both hold.

    A fraction on a row already tagged ``WING`` is an entry error (validation
    ``wing_fraction_on_wing_row``); here it is treated as the whole row on the
    wing -- there is nothing else it could mean -- and returned unsplit.
    """
    out: List[MassItem] = []
    for it in items:
        f = it.wing_fraction
        comp = component_of(it, project)
        if f <= 0.0 or comp == MassComponent.WING:
            out.append(it if f == 0.0 else dataclasses.replace(it, wing_fraction=0.0))
            continue
        f = min(f, 1.0)
        if f < 1.0:
            out.append(dataclasses.replace(
                it, name=f"{it.name} [{comp.value}]", weight_lb=it.weight_lb * (1.0 - f),
                ixx=it.ixx * (1.0 - f), iyy=it.iyy * (1.0 - f), izz=it.izz * (1.0 - f),
                wing_fraction=0.0))
        out.append(dataclasses.replace(
            it, name=f"{it.name} [wing]", weight_lb=it.weight_lb * f,
            ixx=it.ixx * f, iyy=it.iyy * f, izz=it.izz * f,
            component=MassComponent.WING, wing_fraction=0.0))
    return out


# --------------------------------------------------------------------------- #
# The distribution
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MassDistribution:
    """``weight.items`` partitioned by the component that carries each item.

    ``by_component`` is the partition itself; ``inferred`` names the items whose
    component was *not* explicitly tagged, so a caller can say so rather than
    presenting a guess as data. All weights are lb and stations inches, as
    entered.
    """

    by_component: Dict[MassComponent, List[MassItem]]
    inferred: Tuple[str, ...] = ()

    @property
    def items(self) -> List[MassItem]:
        """Every item, in component order then entry order."""
        return [it for comp in MassComponent for it in self.by_component.get(comp, [])]

    def weight(self, *components: MassComponent) -> float:
        """Total weight of ``components`` (all of them when none is given)."""
        comps = components or tuple(MassComponent)
        return math.fsum(it.weight_lb for c in comps for it in self.by_component.get(c, []))

    def moment(self, axis: str, *components: MassComponent) -> float:
        """``Σ w·axis`` over ``components``; ``axis`` is ``"x"``/``"y"``/``"z"``."""
        comps = components or tuple(MassComponent)
        return math.fsum(it.weight_lb * getattr(it, axis)
                   for c in comps for it in self.by_component.get(c, []))

    def cg(self, axis: str, *components: MassComponent) -> float:
        """CG of ``components`` along ``axis``; 0.0 for a zero-weight set."""
        w = self.weight(*components)
        # default: a component set with no weight has no centroid
        return self.moment(axis, *components) / w if w else 0.0


def distribution(project: Project) -> MassDistribution:
    """Partition ``project.weight.items`` by carrying component.

    Built from :func:`reacted_parts`, so a partly-wing-carried row lands in two
    components at once (design note 29). Returns an empty distribution for a project with no weight data base -- the
    absence of a mass model is a caller's decision to handle (some fixtures have
    none), not an error to raise from the SSOT.
    """
    by: Dict[MassComponent, List[MassItem]] = {c: [] for c in MassComponent}
    inferred: List[str] = []
    items = weight_rows(project)
    for it in reacted_parts(items, project):
        if it.component is None:
            inferred.append(it.name)
        by[component_of(it, project)].append(it)
    return MassDistribution(by_component=by, inferred=tuple(inferred))


def unplaced_items(project: Project) -> Tuple[str, ...]:
    """Rows that carry weight but say neither where they sit nor what reacts them.

    A row at the datum (``x == 0``) with no ``component`` tag has been *created*
    and not *placed*: WTONECG takes its moment arm as zero and
    :func:`infer_component` lumps it on the fuselage beam, so it moves the CG and
    the body shear without anything on the page having claimed a station for it.
    Two makers produce exactly this row -- the weight-estimate seed
    (:func:`sloads.modules.weight_estimate.seed_plan`, which supplies weights and
    nothing else) and the GUI's row counter -- and the defect #78 reported is
    that neither said so. Named here rather than in the GUI so the seed and the
    row counter say it identically and the rule has one owner (``CLAUDE.md``
    practice 3).

    Zero-weight rows are excluded: they are blanks in progress, not weight in
    the wrong place, and the row counter's own warning already covers them.
    """
    items = project.weight.items if project.weight is not None else []
    return tuple(it.name or "(unnamed)" for it in items
                 if it.weight_lb and it.x == 0.0 and it.component is None)


def unplaced_warning(project: Project) -> str:
    """What :func:`unplaced_items` costs, in one sentence; ``""`` when nothing is owed.

    The sentence lives with the predicate so every renderer says it identically
    and none can drift from what the distribution actually does with such a row.
    """
    owed = unplaced_items(project)
    if not owed:
        return ""
    shown = ", ".join(owed[:6]) + (" \u2026" if len(owed) > 6 else "")
    return (f"{len(owed)} weight item(s) carry weight at station 0 with no component "
            f"tag and are not positioned yet: {shown}. Until each is given an x "
            "station and a component, WTONECG takes its moment arm as zero and the "
            "mass distribution lumps it on the fuselage beam.")


# --------------------------------------------------------------------------- #
# The derived fuselage beam
# --------------------------------------------------------------------------- #
#: The components the Ch 15 fuselage beam carries as *mass* -- everything the
#: wing does not. See the module docstring: the empennage hangs off the aft
#: fuselage, so its weight is reacted by this beam; the wing enters as the
#: carry-through reaction instead, and applying it as mass too would double it.
BEAM_COMPONENTS = (MassComponent.FUSELAGE, MassComponent.HTAIL, MassComponent.VTAIL)


def beam_rows(project: Project, items: Optional[Sequence[MassItem]] = None) -> List[MassItem]:
    """The rows the fuselage beam carries, of ``items`` or of the whole data base."""
    if items is None:
        dist = distribution(project)
        return [it for c in BEAM_COMPONENTS for it in dist.by_component.get(c, [])]
    return [it for it in reacted_parts(items, project)
            if component_of(it, project) in BEAM_COMPONENTS]


def _body_masses(it: MassItem, project: Project) -> List[Tuple[float, float]]:
    """``it`` as ``(x, weight)`` along the body: strips of the shell or of its tank,
    else the one point it is."""
    if is_spread_on_body(it, project):
        return fuselage_strips(it, project)
    tank = tank_of(it, project)
    if tank is not None:
        return [(s.x, s.fraction * it.weight_lb) for s in tank_strips(tank, project)]
    return [(it.x, it.weight_lb)]


def derived_fuselage_stations(project: Project,
                              items: Optional[Sequence[MassItem]] = None
                              ) -> List[FuselageStation]:
    """The Ch 15 beam station table, derived from the item data base.

    Each non-wing item lumps at its own ``x``, except a fuselage row spread along
    the body outline (:func:`is_spread_on_body`), which is its strips
    (:func:`~sloads.fuselage_panel.fuselage_strips`, the same ones the airplane
    model's masses are), and fuel in a body tank, which is the tank's; items within
    :data:`STATION_MERGE_TOL` of each other become one node. Nose->tail. Empty
    when the project has no item data base.

    ``items`` (design note 63, D-63.8) is the **mass state** to derive from --
    a case's loading, :attr:`CaseLoading.items` -- and defaults to the whole
    data base, every row aboard. The whole-database read is what every
    fuselage condition integrated until v67: on ``ga6_normal`` 3,070 lb of body
    mass at a condition whose airplane weighed 2,063 lb. It is kept as the
    reading for a project-level question (the reconciliation against an
    entered table, the partition gate) and as the stated fallback for a case
    whose loading cannot be derived; a condition's beam takes the condition's
    own loading through :func:`fuselage_beam_stations`.

    Node count is a property of the data base, not a modelling choice: ga6 goes
    from 5 hand-entered lumps to 14 derived stations. ``body_loads``' closure is
    node-count independent (tested at 2/3/5/9/33 stations), so the finer table
    changes the distribution's fidelity, not its equilibrium.

    Each station also carries the **weight-weighted centroid** of the items
    lumped into it, as ``y``/``z`` (v62). The station is where the beam takes the
    mass; the centroid is where that mass actually sits, and the two are not the
    same statement -- on ``ga6_normal`` the body masses span waterline 52 to 105.
    Ch 15's vertical solve reads neither, so nothing here moves a load; what they
    give is the mass's position in the exported model, the side view of the body,
    and the arm any later longitudinal load would need. A zero-weight lump
    contributes nothing to the centroid and cannot divide by zero: the station
    keeps ``0.0``, which reads as *not stated* exactly as an unentered one does.
    """
    body = beam_rows(project, items)
    lumps: List[Tuple[float, float, float, float]] = sorted(
        ((x, w, it.y, it.z) for it in body
         for x, w in _body_masses(it, project)),
        key=lambda p: p[0],
    )
    merged: List[List[float]] = []
    for x, w, y, z in lumps:
        if merged and abs(x - merged[-1][0]) <= STATION_MERGE_TOL:
            merged[-1][1] += w
            merged[-1][2] += w * y
            merged[-1][3] += w * z
        else:
            merged.append([x, w, w * y, w * z])
    # default: a set with no weight has no centroid
    return [FuselageStation(x=x, weight_lb=w,
                            y=(my / w if w else 0.0), z=(mz / w if w else 0.0))
            for x, w, my, mz in merged]


def fuselage_beam_stations(project: Project,
                           loading: Optional["CaseLoading"] = None
                           ) -> List[FuselageStation]:
    """The station table the Ch 15 beam should integrate — **the entry point**.

    The derived table (:func:`derived_fuselage_stations`) by default; the
    entered ``fuselage_mass.stations`` when the input is marked an explicit
    override, or when the item data base cannot produce a table at all. Returns
    ``[]`` when neither source has anything, which is the caller's
    ``MissingInputError`` to raise.

    ``loading`` (design note 63, D-63.8) is the condition's mass state: given,
    the derived table lumps **that loading's** body parts, so a 2,063 lb
    airplane's beam carries 1,733 lb of body mass and not the data base's
    3,070. The override table stays one per project -- an override is one
    table, not one per state -- and ``validation`` warns
    (``fuselage_override_varies_by_case``) when the FLIGHT loadings' body mass
    differ by more than the tie tolerance under one. ``None`` keeps the
    whole-database read.
    """
    fm = project.fuselage_mass
    entered = list(fm.stations) if fm is not None else []
    if fm is not None and fm.stations_are_override:
        return entered
    derived = derived_fuselage_stations(
        project, loading.items if loading is not None else None)
    return derived if derived else entered


# --------------------------------------------------------------------------- #
# Drift guards (CLAUDE.md required practice 3: an owner *plus* a guard)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MassCheck:
    """One reconciliation result: what was compared, and by how much it differs.

    ``ok`` is the pass/fail the guard tests assert on; ``detail`` is the sentence
    a warning or a deck header states. Carrying ``got``/``want`` rather than just
    a boolean is deliberate — a mass discrepancy is a number an engineer needs to
    see, not a flag.
    """

    code: str
    ok: bool
    got: float
    want: float
    detail: str
    #: The named addends of ``got``, so a consumer in another unit system can
    #: restate the account through its own units owner instead of quoting the
    #: Imperial ``detail`` sentence verbatim (#232). Empty for checks whose
    #: ``got`` is not a sum.
    parts: Tuple[Tuple[str, float], ...] = ()
    #: The CG case a per-case check is about, so a consumer groups checks by
    #: case without parsing ``detail``, a display string (#321). ``None`` for
    #: a check about the whole airplane.
    case: Optional[str] = None

    @property
    def gap(self) -> float:
        return self.got - self.want


def _close(got: float, want: float, rel_tol: float = RECONCILE_REL_TOL) -> bool:
    return abs(got - want) <= rel_tol * max(abs(want), 1.0)


def partition_closes(project: Project) -> MassCheck:
    """Σ(wing items) + Σ(beam stations) == Σ(all items).

    The structural guard on the partition itself: every item lands in exactly one
    component, and the derived beam loses none of them. Fails if a component is
    added to :class:`MassComponent` without a home in
    :data:`BEAM_COMPONENTS`.
    """
    dist = distribution(project)
    total = dist.weight()
    wing = dist.weight(MassComponent.WING)
    try:
        beam = math.fsum(s.weight_lb for s in derived_fuselage_stations(project))
    except REFUSALS as exc:      # a row that cannot be spread: say so, here too
        return MassCheck(code="mass_partition", ok=False, got=wing, want=total,
                         detail=f"the fuselage beam has no stations: {exc}")
    return MassCheck(
        code="mass_partition",
        ok=_close(wing + beam, total),
        got=wing + beam, want=total,
        detail=(f"wing {format_value(wing, 'lb')} + fuselage beam {format_value(beam, 'lb')} = "
                f"{format_value(wing + beam, 'lb')} lb against {format_value(total, 'lb')} lb of items"),
        parts=(("wing", wing), ("fuselage beam", beam)),
    )


# --------------------------------------------------------------------------- #
# The wing's mass state (design note 63: one mass model)
# --------------------------------------------------------------------------- #
def wing_parts(items: Sequence[MassItem], project: Project,
               carriage: Optional[WingCarriage] = None) -> List[MassItem]:
    """The ``WING``-reacted parts of ``items``, optionally of one ``carriage``.

    Through :func:`reacted_parts`, so a fuel row the wing carries a fraction of
    contributes its wing share here at the row's own ``carriage``
    (:func:`carriage_of`, the one reader of the tag, rule 3): WINGINER's panel and point lists,
    the balanced deck's wing set and the tie below all ask it.
    """
    out = [it for it in reacted_parts(items, project)
           if component_of(it, project) == MassComponent.WING]
    if carriage is not None:
        out = [it for it in out if carriage_of(it, MassComponent.WING) is carriage]
    return out


def carriage_of(it: MassItem, component: MassComponent) -> WingCarriage:
    """How ``component`` carries ``it``: the row's tag, or the component's own rule
    where it is blank -- spread on the wing and tail, a point on the fuselage, whose
    rows are mostly people and equipment (design note 86 D-86.6)."""
    if it.tank.strip():
        return WingCarriage.POINT             # in a tank: spread by the tank, never by the member
    if it.carriage is not None:
        return it.carriage
    return WingCarriage.POINT if component is MassComponent.FUSELAGE else WingCarriage.PANEL


def is_spread_on_body(it: MassItem, project: Project) -> bool:
    """Is ``it`` a fuselage row spread along the body outline (D-86.7)?"""
    component = component_of(it, project)
    return (component is MassComponent.FUSELAGE and bool(it.weight_lb)
            and carriage_of(it, component) is WingCarriage.PANEL)


def derived_panel_weight(project: Project,
                         items: Optional[Sequence[MassItem]] = None) -> float:
    """Half the ``WING``-carried ``PANEL`` parts of ``items`` (lb, **per side**).

    The wing's analogue of :func:`derived_fuselage_stations` (design note 63,
    D-63.2): the panel WINGINER integrates is what the item database says the
    outboard structure weighs, not a second entry of it. ``items`` defaults to
    the whole database -- the project-level panel, which is the shape's target;
    a case's loading gives that case's own panel.
    """
    src = items if items is not None else weight_rows(project)
    return 0.5 * math.fsum(it.weight_lb for it in wing_parts(src, project, WingCarriage.PANEL))


def panel_weight(project: Project) -> float:
    """The per-side panel weight WINGINER integrates -- **the entry point**.

    The derived value (:func:`derived_panel_weight`) unless
    ``wing_mass.panel_weight_override_lb`` is set, exactly the
    :func:`fuselage_beam_stations` / :func:`tail_surface_weight` rule. ``0.0``
    when there is no wing mass input at all.
    """
    wm = project.wing_mass
    # default: no wing mass input at all: the docstring's stated reading
    if wm is None:
        return 0.0
    if wm.panel_weight_override_lb is not None:
        return wm.panel_weight_override_lb
    return derived_panel_weight(project)


@dataclass(frozen=True)
class WingMassState:
    """What WINGINER distributes for one case: the mass state, resolved.

    ``panel_weight_lb`` is the **per-side** panel for this state and
    ``point_masses`` the per-side concentrated masses, both the
    :func:`half_span` projection of ``items`` -- the loading's rows, or the
    database's -- so a state exists only for a laterally symmetric wing.
    ``wing_weight_lb`` is Σ WING parts of the state, both sides, which is what
    :func:`wing_state_tie` holds ``2 x (panel + Σ points)`` to. ``label`` is
    the sentence a result states (``WingLoadResult.mass_state``); ``case`` is
    the CG case name, ``""`` for the database; ``source`` is ``"entered"``,
    ``"searched"`` or ``"database"``.
    """

    case: str
    source: str
    items: List[MassItem]
    panel_weight_lb: float
    point_masses: List[MassItem]
    #: ``point_masses`` before fuel in a tank was spread along it: one per row, for a
    #: table or a count that names rows.
    point_rows: List[MassItem]
    wing_weight_lb: float
    label: str
    #: The loading behind the state, when one was derived (``None`` for the
    #: database), so a consumer can read the body parts of the same state.
    loading: Optional["CaseLoading"] = None
    #: Why a database state is the database when a case asked for its loading:
    #: the search's own note, pounds and all. Kept off ``label`` so the result
    #: string a report prints in either unit system carries no Imperial figure;
    #: ``validation`` (``wing_case_loading_not_derivable``) prints it.
    reason: str = ""


def _state_panel(project: Project, half: "HalfSpan") -> float:
    """The per-side panel for a state: the project panel, scaled by the state's
    PANEL parts against the database's -- so an override scales with the
    loading and ``None`` reduces exactly to half the state's PANEL parts."""
    base = derived_panel_weight(project)
    if base <= 0.0:
        return panel_weight(project)
    return panel_weight(project) * half.panel_lb / base


class WingAsymmetric(ValueError):
    """A mass state the half-span models cannot carry (#301), naming the wing
    parts that have no mirror image. A ``ValueError``, so every caller that
    already refuses a malformed loading refuses this the same way."""

    def __init__(self, rows: Sequence[str]) -> None:
        self.rows = list(rows)
        super().__init__(
            "the wing mass is not laterally symmetric -- no mirror image for "
            + ", ".join(f"'{r}'" for r in self.rows)
            + "; WINGINER and the balanced deck are half-span models of a "
            "symmetric wing, so the state is refused rather than delivered as "
            "one side doubled (design note 63 §13, #301)")


@dataclass(frozen=True)
class HalfSpan:
    """The starboard half of a symmetric wing mass state: what the half-span
    models are fed. ``panel_lb`` is the per-side PANEL weight; ``points`` are
    the starboard POINT parts at their own stations, a centreline part at
    half its weight (it steps no strip but keeps its mass in the model)."""

    panel_lb: float
    points: List[MassItem]
    #: ``points`` as the masses they are carried as: a row in a tank is its tank's
    #: strips (design note 86 D-86.16), every other row itself.
    masses: List[MassItem]


def _tank_masses(it: MassItem, project: Project) -> List[MassItem]:
    """A starboard POINT part as its masses: its tank's strips, or itself."""
    tank = tank_of(it, project)
    if tank is None:
        return [it]
    return [dataclasses.replace(it, x=s.x, y=s.y, weight_lb=s.fraction * it.weight_lb,
                                ixx=0.0, iyy=0.0, izz=0.0) for s in tank_strips(tank, project)]


def _mirrors(a: MassItem, b: MassItem) -> bool:
    """``b`` is ``a``'s image through the centreline plane: the same weight,
    station and waterline and the opposite butt line."""
    return (abs(a.weight_lb - b.weight_lb)
            <= RECONCILE_REL_TOL * max(a.weight_lb, b.weight_lb, 1.0)
            and abs(a.x - b.x) <= MIRROR_POSITION_TOL
            and abs(a.y + b.y) <= MIRROR_POSITION_TOL
            and abs(a.z - b.z) <= MIRROR_POSITION_TOL)


#: How near two WING parts' stations, |butt lines| and waterlines must sit to
#: be one mirror pair. A pair is entered by hand, side by side, to the
#: drawing's half-inch, so the band is that entry resolution -- not the CG
#: search's ``_CG_MATCH_TOL``, which answers whether a loading is a case and
#: only happens to share the value (#321).
MIRROR_POSITION_TOL = 0.5   # in


def _unmirrored(items: Sequence[MassItem], project: Project) -> List[str]:
    """The off-centreline WING parts of ``items`` with no mirror image, PANEL
    and POINT alike -- each pair is matched once, so two starboard rows cannot
    share one port row."""
    out: List[str] = []
    for carriage in (WingCarriage.PANEL, WingCarriage.POINT):
        parts = [it for it in wing_parts(items, project, carriage) if it.y != 0.0]
        port = [it for it in parts if it.y < 0.0]
        for it in parts:
            if it.y < 0.0:
                continue
            mate = next((q for q in port if _mirrors(it, q)), None)
            if mate is None:
                out.append(it.name)
            else:
                port.remove(mate)
        out += [q.name for q in port]
    return out


def wing_symmetric(items: Sequence[MassItem], project: Project) -> bool:
    """Would :func:`half_span` accept ``items``? The search's candidate test."""
    return not _unmirrored(items, project)


def half_span(items: Sequence[MassItem], project: Project) -> HalfSpan:
    """The one route from a full-span mass state to the half-span models (#301).

    The item database is full span -- every row at its own butt line -- while
    WINGINER (whose BASIC hangs every concentrated weight at a positive butt
    line) and the balanced deck's wing set (the starboard half, mirrored) are
    half-span. This is the projection between them, and the one place lateral
    symmetry is asked: every off-centreline WING part, PANEL or POINT, must
    have its mirror image (:func:`_mirrors`), or the state is refused with
    those parts named (:class:`WingAsymmetric`). A state that passes is an
    exact starboard half, so mirroring it reproduces the whole.

    The subset search and the seed search test candidates through
    :func:`wing_symmetric`, an entered loading that fails is not derivable
    (:func:`derive_case_loadings`), and ``validation`` names a database that
    fails -- so no caller carries a second copy of the rule.
    """
    rows = _unmirrored(items, project)
    if rows:
        raise WingAsymmetric(rows)
    points: List[MassItem] = []
    for it in wing_parts(items, project, WingCarriage.POINT):
        if it.y > 0.0:
            points.append(it)
        elif it.y == 0.0:
            points.append(dataclasses.replace(it, weight_lb=0.5 * it.weight_lb))
    return HalfSpan(panel_lb=derived_panel_weight(project, items), points=points,
                    masses=[m for it in points for m in _tank_masses(it, project)])


class OewPartition(NamedTuple):
    """The operating empty weight as rows: what is in it, and what was left out.

    ``kept`` is the OEW itself. ``fuel`` is the ``MINIMUM`` rows tagged
    ``usable_fuel`` that it leaves out. Both are stated -- the mass set's header
    and the Beam Model page name every ``MINIMUM`` row on either side -- because
    the partition reads a tag a migrated project has not set yet, and an
    untagged fuel row must show up *by name* in the OEW rather than ride in
    unseen.
    """

    kept: List[MassItem]
    fuel: List[MassItem]


def oew_items(project: Project,
              rows: Optional[Sequence[MassItem]] = None) -> OewPartition:
    """The operating empty weight's rows -- the one partition (note 67 D-67.11).

    OEW is the ``EMPTY`` rows plus the ``MINIMUM`` rows (crew, unusable fuel and
    oil) **less usable fuel**, which ``MassItem.usable_fuel`` marks. No payload
    and no fuel, the owner's ruling for the mass set the Beam Model page writes
    beside the deck. Kind and tag only, never a name: which rows are fuel is an
    input (note 63 OV-1). A ``DISCRETIONARY`` row is never in it, tagged or not.
    An ``EMPTY`` row tagged as usable fuel is left out too -- the tag means
    "drawable fuel" wherever it sits -- and listed in ``fuel`` with the rest.
    Returns two empty lists for a project with no weight database.
    """
    items = list(rows) if rows is not None else weight_rows(project)
    operating = [it for it in items if it.kind != MassItemKind.DISCRETIONARY]
    return OewPartition(kept=[it for it in operating if not it.usable_fuel],
                        fuel=[it for it in operating if it.usable_fuel])


class FuelBasis(NamedTuple):
    """The fuel assumptions an analysis runs on, stated (design note 75 D-75.11).

    ``minimum_fuel`` names the ``MINIMUM`` rows tagged ``usable_fuel`` -- the
    23.25(b)(3) half-hour fuel inside the minimum flight weight, kept on the
    Appendix A airplane because McMaster's oracle prints it -- and
    ``zero_fuel_cases`` the FLIGHT cases whose loading carries no usable fuel.
    ``lines`` is the statement every stamped artifact carries: those two, the reserve
    fuel, and where the fuel sits (note 86 D-86.15, Q7).
    Names only, never a number, so the statement reads the same in either unit
    system.
    """

    minimum_fuel: List[str]
    zero_fuel_cases: List[str]
    lines: List[str]


def fuel_basis(project: Project) -> FuelBasis:
    """The minimum-weight rule, the structural-reserve choice and the zero-fuel
    coverage of ``project`` -- the one owner (design note 75 D-75.11).

    Derived from the typed tags and the cases, never entered prose:

    * **minimum weight** -- 14 CFR 23.25(b) puts it at *not more than* empty +
      minimum crew + half an hour of fuel; 25.25(b) leaves it to the applicant.
      The ``MINIMUM`` usable-fuel rows are named when there are any; otherwise
      no fuel is credited, the lowest weight 23.25(b) allows.
    * **structural reserve fuel** -- 23.343(c) / 25.343(a) let an applicant
      select one, at the price of a reduced-factor zero-wing-fuel case. sloads
      never selects it (owner, 2026-11-03), so a zero-fuel weight carries no
      usable fuel (Lomax §14.1 p233).
    * **zero-fuel case** -- 23.343(a) / 25.343(a) span the fuel range from zero.
      The FLIGHT cases that fly with none are named; when none does (the
      Appendix A airplane, whose program has no zero-fuel condition), the
      statement says the case is not run and is assumed not critical.
    * **where the fuel is** -- the tanks whose ends are marked assumed, and the
      usable fuel that names no tank and is carried as a point.
    """
    minimum_fuel = [it.name for it in oew_items(project).fuel]
    zero = []
    if project.weight is not None and project.weight.items:
        for ld in derive_case_loadings(project):
            if ld.derivable and not any(it.usable_fuel for it in ld.items):
                zero.append(ld.name)
    if minimum_fuel:
        rule = ("Minimum flight weight: empty weight + minimum crew + the usable "
                f"fuel in {', '.join(minimum_fuel)} (14 CFR 23.25(b)(3), half an "
                "hour at maximum continuous power).")
    else:
        rule = ("Minimum flight weight: empty weight + minimum crew; no fuel is "
                "credited (23.25(b) sets a ceiling, 25.25(b) the applicant's "
                "choice).")
    reserve = ("Structural reserve fuel: not selected (23.343(c), 25.343(a)), so "
               "no zero-fuel weight carries usable fuel and no reduced-factor "
               "zero-wing-fuel case is required (23.343(c)(1), 25.343(b)(1)).")
    if zero:
        coverage = f"Zero-fuel case: run -- {', '.join(zero)}."
    else:
        coverage = ("Zero-fuel case: not run; assumed not critical. The zero-fuel "
                    "end of the fuel range (23.343(a), 25.343(a)) is not "
                    "analysed.")
    rows = project.weight.items if project.weight is not None else []
    assumed, points = assumed_tanks(rows, project), untanked_fuel(rows)
    where = "Fuel position: " + ("; ".join(
        ([f"tank extents ASSUMED, not the airplane's own data, for {', '.join(assumed)}"]
         if assumed else [])
        + ([f"carried as a point, with no tank entered, for {', '.join(dict.fromkeys(it.name for it in points))}"]
           if points else [])) or ("every usable-fuel row lies in an entered tank"
            if any(it.usable_fuel and it.weight_lb for it in rows) else "no usable fuel is entered")) + "."
    return FuelBasis(minimum_fuel=minimum_fuel, zero_fuel_cases=zero,
                     lines=[rule, reserve, coverage, where])


def _assumed_tanks_clause(items: Sequence[MassItem], project: Project) -> str:
    """What a result says of the fuel tanks whose ends nobody measured (note 86 Q7)."""
    names = assumed_tanks(items, project)
    return f"; fuel tank extents ASSUMED: {', '.join(names)}" if names else ""


def database_mass_state(project: Project, reason: str = "",
                        detail: str = "") -> WingMassState:
    """The mass state with **every row aboard** -- the whole item database.

    The reading every consumer had before v67, kept as the stated fallback: a
    wing case that names no CG case, or one whose loading cannot be derived.
    ``reason`` is written into the label so the result says why; ``detail``
    (the search's note, with its pounds) goes on ``WingMassState.reason`` for
    the validator, never into the label.
    """
    items = list(weight_rows(project))
    half = half_span(items, project)
    label = "item database (every row aboard)" + (f"; {reason}" if reason else "")
    return WingMassState(
        case="", source="database", items=items,
        panel_weight_lb=_state_panel(project, half), point_masses=half.masses,
        point_rows=half.points,
        wing_weight_lb=math.fsum(it.weight_lb for it in wing_parts(items, project)),
        label=label + _assumed_tanks_clause(items, project), reason=detail)


def loading_mass_state(project: Project, loading: "CaseLoading") -> WingMassState:
    """The mass state of one derived :class:`CaseLoading` (D-63.1)."""
    items = list(loading.items)
    half = half_span(items, project)
    return WingMassState(
        case=loading.name, source="entered" if loading.entered else "searched",
        items=items, panel_weight_lb=_state_panel(project, half),
        point_masses=half.masses, point_rows=half.points,
        wing_weight_lb=math.fsum(it.weight_lb for it in wing_parts(items, project)),
        label=f"loading '{loading.name}' ({'entered' if loading.entered else 'searched'})"
        + _assumed_tanks_clause(items, project),
        loading=loading)


def wing_mass_state(project: Project, cg_name: Optional[str]) -> WingMassState:
    """The mass state a case runs at, by CG case name (D-63.1 / D-63.6).

    ``None`` is the database. A named FLIGHT case resolves to its loading --
    entered (D-25) or searched (:func:`derive_case_loadings`, bit-for-bit the
    pre-v67 fallback for a case without one). A name the project does not
    carry, or a loading the search cannot produce, falls back to the database
    **with the reason in the label**, never silently: the result states what it
    ran on, and ``validation`` names the case.
    """
    if cg_name is None:
        return database_mass_state(project)
    case = next((c for c in flight_cases(project) if c.name == cg_name), None)
    if case is None:
        return database_mass_state(
            project, f"'{cg_name}' is not a FLIGHT weight/CG case of this project")
    loadings = derive_case_loadings(project, [case])
    if not loadings or not loadings[0].derivable:
        note = loadings[0].note if loadings else "no item data base"
        return database_mass_state(
            project, f"the loading for '{cg_name}' is not derivable", note)
    return loading_mass_state(project, loadings[0])


def wing_mass_tie(project: Project) -> Optional[MassCheck]:
    """The entered panel override against the derived panel weight (D-63.2).

    What is left of the pre-v67 tie once the wing has one mass model: the item
    database *is* WINGINER's mass, so the only second opinion a project can
    still hold is ``panel_weight_override_lb``. Reported the way
    :func:`fuselage_reconciliation` reports an entered station table -- the
    override is what the distribution uses, the derived value is what the items
    say, and the gap is the user's to judge. ``None`` when no override is set.
    """
    wm = project.wing_mass
    if wm is None or wm.panel_weight_override_lb is None:
        return None
    got, want = wm.panel_weight_override_lb, derived_panel_weight(project)
    return MassCheck(
        code="mass_wing_tie",
        ok=abs(got - want) <= FUSELAGE_GAP_WARN_FRACTION * max(abs(want), 1.0),
        got=got, want=want,
        detail=(f"entered wing panel override {format_value(got, 'lb')} lb per side against "
                f"{format_value(want, 'lb')} lb derived from the WING-tagged PANEL items "
                f"({format_value(got - want, 'lb', signed=True)} lb); the override is what WINGINER integrates"),
    )


def wing_state_tie(state: WingMassState) -> MassCheck:
    """Σ WING parts of the state == 2 × (panel used + Σ point masses used) (G-63.1).

    The one-model gate, per case: what the case's loading tags to the wing is
    what WINGINER distributes for it, both sides together. Exact by
    construction with no panel override, since a state exists only through
    :func:`half_span` (an asymmetric one is refused, #301); open by the
    override's gap, named in ``detail``.
    """
    points = math.fsum(it.weight_lb for it in state.point_masses)
    want = 2.0 * (state.panel_weight_lb + points)
    got = state.wing_weight_lb
    return MassCheck(
        code="mass_wing_tie_case", ok=_close(got, want), got=got, want=want,
        detail=(f"{state.label}: WING parts sum to {format_value(got, 'lb')} lb against 2 x "
                f"(panel {format_value(state.panel_weight_lb, 'lb')} + points {format_value(points, 'lb')}) = "
                f"{format_value(want, 'lb')} lb distributed"),
        parts=(("panel per side", state.panel_weight_lb), ("points per side", points)),
    )


#: The mass component each empennage surface's distributed inertia is built from.
#: Keyed by the ``tail_span``/``tail_geometry`` component name so a caller never
#: has to map the two vocabularies itself.
TAIL_COMPONENTS = {"htail": MassComponent.HTAIL, "vtail": MassComponent.VTAIL}


def derived_tail_surface_weight(project: Project, component: str) -> float:
    """``Σ weight_lb`` of the items tagged as carried by one empennage surface.

    The tail's half of the same move B1 made for the fuselage beam: the surface
    weight the spanwise empennage distribution smears is **derived from the item
    data base**, not entered a second time. ``component`` is ``"htail"`` or
    ``"vtail"``; anything else is 0.0 rather than an error, because a caller
    asking about a surface this suite does not model is asking a well-formed
    question with the answer "no mass".

    Placement is *not* read from the items. Plan 09 decision T-3 distributes the
    surface weight as a **uniform area density** over the planform, so an item's
    own ``x``/``z`` says nothing here; it is used by
    :func:`tail_reconciliation` to report a mistagged item, and by the fuselage
    beam, which does lump each item at its own station.
    """
    tag = TAIL_COMPONENTS.get(component)
    # default: a component that is no tail surface has no tail weight
    if tag is None:
        return 0.0
    return distribution(project).weight(tag)


def tail_surface_weight(project: Project, component: str) -> float:
    """The surface weight one empennage distribution should use — **the entry point**.

    The derived weight (:func:`derived_tail_surface_weight`) by default; the
    entered ``TailMassInput.panel_weight_lb`` when that input is marked an
    explicit override. Exactly :func:`fuselage_beam_stations`' rule, for the same
    reason: before this, ``tail_span`` read only the entered value, no fixture
    ever set one, and **every h-tail deck in the suite was air-only** while the
    item data base carried the tail mass correctly all along.

    Returns 0.0 when neither source has anything — a surface with no tagged item
    and no override. That is reported in-band by the caller (the deck says it
    carries no inertia), never silently taken for "weightless".
    """
    # An unknown surface name is refused here, at the SSOT reader, rather than
    # leaving the row silently inert and this surface on its derived weight
    # with nothing said (#98; the C210-21 refuse-by-name pattern).
    for tm in project.tail_mass or []:
        require_surface(tm.surface, TAIL_SURFACES, "tail_mass surface")
    for tm in project.tail_mass or []:
        if tm.surface == component and tm.weight_is_override:
            return tm.panel_weight_lb
    derived = derived_tail_surface_weight(project, component)
    if derived:
        return derived
    for tm in project.tail_mass or []:
        if tm.surface == component:
            return tm.panel_weight_lb
    return 0.0


def tail_reconciliation(project: Project, component: str) -> Optional[MassCheck]:
    """One surface's **entered** panel weight against the derived one.

    The tail analogue of :func:`fuselage_reconciliation`, and surfaced for the
    same reason: an entered weight that disagrees with the tagged items is
    somebody's statement about the airplane, and which of the two is wrong is the
    user's call, not this module's. ``None`` when nothing is entered to compare.
    """
    entered = next((tm for tm in project.tail_mass or []
                    if tm.surface == component), None)
    if entered is None or not entered.panel_weight_lb:
        return None
    derived = derived_tail_surface_weight(project, component)
    if not derived:
        return None
    got, want = entered.panel_weight_lb, derived
    return MassCheck(
        code=f"mass_{component}_reconcile",
        ok=abs(got - want) <= TAIL_GAP_WARN_FRACTION * abs(want),
        got=got, want=want,
        detail=(f"entered {component} weight {format_value(got, 'lb')} lb against "
                f"{format_value(want, 'lb')} lb of {component}-tagged items "
                f"({format_value(got - want, 'lb', signed=True)} lb)"
                + ("; the entered value is the explicit override and is what the "
                   "distribution uses" if entered.weight_is_override else
                   "; the derived value is what the distribution uses")),
    )


def untagged_tail_surfaces(project: Project) -> List[str]:
    """The modelled empennage surfaces with **no** tagged mass item at all.

    A zero here is an omission, not a weightless fin: it means the data base
    never said which items the surface carries. Named so the caller can say
    which surface, rather than shipping a deck whose inertia is quietly absent.
    """
    return [c for c in TAIL_COMPONENTS
            if not derived_tail_surface_weight(project, c)]


def fuselage_reconciliation(project: Project) -> Optional[MassCheck]:
    """The **entered** station table against the derived one.

    Surfaced rather than silently discarded: an entered table that disagrees with
    the item database is a statement about the airplane that somebody made, and
    which of the two is wrong is a user's call. ``ok`` is the
    :data:`FUSELAGE_GAP_WARN_FRACTION` gate; the gap itself is the useful number.
    ``None`` when there is nothing entered to compare.
    """
    fm = project.fuselage_mass
    if fm is None or not fm.stations:
        return None
    rows = beam_rows(project)
    if not rows:
        return None
    got = math.fsum(s.weight_lb for s in fm.stations)
    want = math.fsum(it.weight_lb for it in rows)
    try:
        against = f"{len(derived_fuselage_stations(project))} derived"
    except REFUSALS as exc:
        against = f"none derived: {exc}"
    return MassCheck(
        code="mass_fuselage_reconcile",
        ok=abs(got - want) <= FUSELAGE_GAP_WARN_FRACTION * abs(want),
        got=got, want=want,
        detail=(f"entered fuselage stations total {format_value(got, 'lb')} lb against "
                f"{format_value(want, 'lb')} lb of non-wing items ({format_value(got - want, 'lb', signed=True)} lb; "
                f"{len(fm.stations)} entered stations vs {against})"),
    )


# --------------------------------------------------------------------------- #
# Per-payload-case itemization (step C1, plan 12 decision C-1)
# --------------------------------------------------------------------------- #
#: Ballast above this fraction of the case weight is not ballast -- it is a
#: statement that the loading is not one the item database can produce. The
#: derivation still reports the number; it just refuses to present it as a mass
#: model. 10 % is the gate: real stress/flight-test ballast on the Appendix A
#: airplane runs 2-7 % (ga6's four cases: 2.3 / 7.3 / 5.6 / 0 %), and the
#: implausible ones on the other fixtures start at 12 % and reach 31 %.
BALLAST_CREDIBLE_FRACTION = 0.10


@dataclass(frozen=True)
class CaseLoading:
    """One payload case's itemization, derived from the weight database.

    ``weight_lb``/``cg_x``/``cg_z`` are the **loading's own** properties, not the
    case's nominal numbers -- what gets exported is a real loading, never one
    fudged to hit a target.

    When a ballast row is needed it is *solved* from the case's weight, xcg and
    zcg, so those three match exactly by construction. When the loading already
    weighs the case weight, no ballast exists to move it and the match is only
    within :data:`_CG_MATCH_TOL`, on station and waterline alike (#300): ga6's
    CG4 is the minimum-flight-weight loading at station 73.0924 against a case
    entered as 73.09. That difference is real and is exported as it stands.

    What is *not* guaranteed at all is that the ballast is physically credible,
    and that is what ``derivable`` and ``note`` carry: a case needing 31 % of the
    airplane as ballast is reported, not exported.

    **When the case carries an entered loading** (``CgCase.loading``, D-25) none
    of the above applies: the items are the entered ones, no ballast is solved,
    ``weight_lb``/``cg_x``/``cg_z`` are that loading's own properties, and
    ``derivable`` is ``True`` unconditionally -- an entered ballast row is an
    engineering statement, so its fraction is *reported* (in ``note``) and never
    gates the case (D-25d). ``entered`` says which of the two routes produced
    this loading.
    """

    name: str
    items: List[MassItem]
    weight_lb: float
    cg_x: float
    cg_z: float
    ballast: Optional[MassItem]
    derivable: bool
    note: str
    #: ``True`` when the loading was **entered** on the case (D-25), ``False``
    #: when it was searched for. Consumers state which they are looking at rather
    #: than inferring it.
    entered: bool = False

    @property
    def ballast_fraction(self) -> float:
        return (self.ballast.weight_lb / self.weight_lb
                if self.ballast is not None and self.weight_lb else 0.0)


def _wx(items: Sequence[MassItem]) -> Tuple[float, float, float]:
    """``(Σw, Σw·x/Σw, Σw·z/Σw)`` over ``items``."""
    w = math.fsum(it.weight_lb for it in items)
    # default: an empty item set has no weight and no centroid
    if not w:
        return 0.0, 0.0, 0.0
    return (w,
            math.fsum(it.weight_lb * it.x for it in items) / w,
            math.fsum(it.weight_lb * it.z for it in items) / w)


def _cg_matches(x: float, z: float, case: CgCase,
                waterline: bool = True) -> bool:
    """A loading with no ballast to move it counts as ``case`` only if its CG
    sits within :data:`_CG_MATCH_TOL` of the case's on **both** coordinates.

    One rule for station and waterline (#300): the search once tested the
    station alone, so ``baron_58``'s ``aft gross`` was accepted at a waterline
    4.12 in below the case's -- and every module reading ``case.zcg`` balanced
    a mass model that was not there.
    """
    return (abs(x - case.xcg) <= _CG_MATCH_TOL
            and (not waterline or abs(z - case.zcg) <= _CG_MATCH_TOL))


def entered_loading(items: Sequence[MassItem], case: CgCase) -> CaseLoading:
    """Assemble the loading a case **states** (D-25), instead of searching for one.

    ``EMPTY`` and ``MINIMUM`` rows are aboard by definition; ``aboard`` selects
    from the ``DISCRETIONARY`` ones; ``fractions`` scales a ``consumable`` row or
    a discretionary one to a partial value (a part-full tank, a part-filled hold
    -- design note 63 D-63.5's seeds trim one payload row onto the envelope
    edge or the design weight). No ballast is ever *solved* -- solving is what the derived
    route does, and an entered loading that needs ballast says so with a ballast
    row of its own.

    Every rejection below is a :class:`ValueError` (an invalid domain input per the
    error contract in ``docs/10_standard/00_program_overview.md``), not a silent
    fallback to the search: a loading that names an item the data base does not
    carry is an entry error, and quietly deriving something else instead would
    hide it behind a plausible answer.
    """
    ld = case.loading
    assert ld is not None                                    # caller-checked
    by_name = {it.name: it for it in items}
    kinds = {it.name: it.kind for it in items}

    def _fail(msg: str) -> None:
        raise ValueError(f"weight/CG case '{case.name}': {msg}")

    for name in list(ld.aboard) + list(ld.fractions):
        if name not in by_name:
            _fail(f"loading names '{name}', which is not a row of weight.items")
    for name in ld.aboard:
        if kinds[name] != MassItemKind.DISCRETIONARY:
            _fail(f"'{name}' is a {kinds[name].value} item, which is aboard by "
                  "definition -- list discretionary items only")
    if len(set(ld.aboard)) != len(ld.aboard):
        _fail("an item is listed twice in 'aboard'")
    for name, frac in ld.fractions.items():
        if kinds[name] != MassItemKind.DISCRETIONARY and not by_name[name].consumable:
            _fail(f"a fraction is given for '{name}', which is a "
                  f"{kinds[name].value} row and not consumable -- only a "
                  "discretionary row (a part-filled hold) or a consumable one "
                  "(a part-full tank) can be partial")
        if not 0.0 < frac <= 1.0:
            _fail(f"fraction {frac} for '{name}' is outside (0, 1]; omit the item "
                  "from 'aboard' to leave it off")
        if kinds[name] == MassItemKind.DISCRETIONARY and name not in ld.aboard:
            _fail(f"a fraction is given for '{name}', which is not aboard")

    loading = [it for it in items
               if it.kind != MassItemKind.DISCRETIONARY or it.name in ld.aboard]
    loading = [part_full(it, ld.fractions[it.name])
               if it.name in ld.fractions else it
               for it in loading]
    ballast = ld.ballast
    if ballast is not None:
        if ballast.kind != MassItemKind.DISCRETIONARY:
            _fail("the entered ballast row must be a discretionary item")
        if ballast.tank.strip():
            _fail(f"the entered ballast names fuel tank '{ballast.tank}'; ballast is not fuel -- "
                  "clear its tank")
        loading = [*loading, ballast]

    w, cx, cz = _wx(loading)
    note = ""
    if ballast is not None and w:
        fraction = ballast.weight_lb / w
        # No weight in the sentence (#338): the loading carries its ballast,
        # and a writer states that weight in its own unit system.
        note = (f"the entered ballast is {format_value(fraction * 100, '%')} % of the "
                "loading weight")
    return CaseLoading(name=case.name, items=loading, weight_lb=w, cg_x=cx, cg_z=cz,
                       ballast=ballast, derivable=True, note=note, entered=True)


def _symmetric_or_refused(loading: CaseLoading, project: Project) -> CaseLoading:
    """An entered loading the half-span models cannot carry is not derivable
    (#301): the one exception to D-25's "an entered loading is derivable
    unconditionally", so the deck, WINGINER and the body beam refuse it by the
    route they already take for a case no loading reaches, with the one-sided
    parts named in ``note``."""
    rows = _unmirrored(loading.items, project)
    if not rows:
        return loading
    return dataclasses.replace(loading, derivable=False,
                               note=str(WingAsymmetric(rows)))


def derive_case_loadings(project: Project,
                         cases: Optional[Sequence[CgCase]] = None, *,
                         match_waterline: bool = True,
                         rows: Optional[Sequence[MassItem]] = None) -> List[CaseLoading]:
    """One :class:`CaseLoading` per weight/CG case.

    ``rows`` is the caller's own :func:`~sloads.fuel_tanks.weight_rows`, for one that
    matches a loading's rows to the data base by identity (the mass decks).

    ``cases`` defaults to the ``FLIGHT``-tagged cases -- what this used to read
    off ``flight_loads.cg_cases``. Decision G-3 generalized it to *any* case list
    so each analysis asks for the cases tagged for it; the ``derivable`` gate and
    the ``SkippedCondition`` record are unchanged, so a ground case whose loading
    the weight database cannot produce is skipped and recorded, never invented,
    exactly as a flight case is.

    **How, and why not the way plan 12 C-1 described.** C-1 proposed deriving
    each loading from WTENV's ballast machinery -- its structural-limit points
    and their reference vertices. Measured 2026-08-08: the fixtures'
    ``cg_cases`` *are* WTENV's structural points on ``ga6_normal`` (the
    Appendix A airplane, built that way) and on **no other fixture** --
    ``concept_regional_jet``'s cases sit at 619/599/595 in against WTENV's
    594/574/569. Worse, WTENV's reference is the forward-loading *sequence*, a
    prefix of the discretionary items sorted by station; targeting the cg cases
    through it derives only 6 of 18 shipped cases, the rest wanting a ballast
    station up to 3800 in off the airplane, or landing on a vertex that already
    weighs the target with the CG 13-60 in away, which no ballast can move.

    So the search is over **discretionary subsets**, not the sorted prefix: any
    combination of the discretionary items may be aboard (dropping aft
    passengers is how a real loading moves its CG forward), plus a ballast row
    solved from the residual. That reaches 16 of 18. The subset count is
    ``2^n`` over 3-7 discretionary items -- 8 to 128 -- so exhaustive search is
    the right algorithm, not an optimisation problem.

    Selection rule, stated so it is not an accident of iteration order: among
    the subsets that reproduce the case within the fuselage extent, take the one
    needing the **least ballast**; ties break toward the larger payload. Least
    ballast is the loading closest to something an operator could actually fly.

    **A loading is laterally symmetric on the wing** (design note 63 §13,
    #301): a candidate -- base and subset together -- whose off-centreline
    ``WING`` parts, PANEL or POINT, are not mirrored pairs (one tank of a
    pair, a one-sided empty row) is not a candidate, and an entered loading
    that is not symmetric is not derivable. WINGINER and the balanced deck are
    half-span models of a symmetric wing and :func:`half_span` is the one
    route into them, so no state they cannot carry reaches them.

    The ballast row's ``x`` **and** ``z`` are both solved (weight from the
    residual, station from the x-moment, waterline from the z-moment), so the
    derived loading matches the case in all three. Its inertias are zero -- a
    point mass, which is what a ballast weight is. A loading carrying **no**
    ballast has nothing to move it, so it counts as the case only within
    :data:`_CG_MATCH_TOL` on station and waterline both (#300).
    ``match_waterline=False`` is for the callers whose case has no waterline
    yet: both seeds (``cg_cases._echo_loading_waterlines``) search on a
    placeholder and write the found loading's waterline back as ``zcg``
    (D-26a), so there the waterline is the search's answer, not its target.
    It drops the waterline half of that test **and** puts a solved ballast on
    the candidate's own waterline rather than solving it from the placeholder,
    so nothing the search chooses depends on the placeholder and a re-seed
    returns the same ``zcg`` (#314).

    **All of that is the fallback since D-25.** A case carrying an explicit
    ``loading`` is assembled by :func:`entered_loading` instead: no search, no
    solved ballast, no credibility gate. The search stays because it is what a
    pre-v50 file (and any case still without a loading) runs on, bit-for-bit.

    Source: the ballast row is Reference 1 Ch 3 p. 20's ``WB = WL - WA`` with
    its station from the moment balance, here solved in waterline as well; the
    empty / minimum / discretionary partition is the weight data base's
    (Ch 3 p. 19); the ground burn-down follows 14 CFR 23.473(b) and (c). The
    subset search and its least-ballast rule are derived by hand (decision
    G-3, design note 63).
    """
    targets = list(cases) if cases is not None else flight_cases(project)
    items = list(rows) if rows is not None else weight_rows(project)
    if not targets or not items:
        return []

    from .modules.weight_envelope import _fuselage_extent, _item_buckets

    empty, minimum, discretionary = _item_buckets(items)
    base = empty + minimum
    env = project.weight.envelope if project.weight is not None else None
    nose_x, tail_x = _fuselage_extent(project, env) if env is not None else (0.0, None)
    # Waterline extent, the z analogue of the fuselage's fore/aft extent. There is
    # no outline input to read it from, so the airframe's own items bound it: a
    # ballast weight has to sit somewhere the airplane exists. Without this,
    # solving the z-moment happily returns a station above the fin -- dhc8's
    # CGmid wants 1500 lb at waterline 373, which is 143 in over the tail.
    z_lo = min(it.z for it in items)
    z_hi = max(it.z for it in items)

    out: List[CaseLoading] = []
    for case in targets:
        if case.loading is not None:
            # D-25: the case states its loading, so there is nothing to search
            # for. The entered set is authoritative and the case's weight/CG
            # become a checked echo of it -- see ``case_loading_checks``.
            out.append(_symmetric_or_refused(entered_loading(items, case), project))
            continue
        burns = AnalysisKind.GROUND in case.analyses
        best: Optional[Tuple[float, int, List[MassItem], Optional[MassItem]]] = None
        for mask in range(1 << len(discretionary)):
            sub = [it for i, it in enumerate(discretionary) if mask >> i & 1]
            if not wing_symmetric(base + sub, project):
                continue                       # one tank of a pair (note 63 §13, #301)
            # G-5: for a GROUND target, burn the consumables in this subset down
            # to a continuous partial value -- proportionally, so a tank layout is
            # preserved -- *before* considering the subset a loading. A design
            # landing weight is fuel burned off (23.473(b)/(c)), not a passenger
            # left behind, and on a wing-fuel airplane the difference is not
            # cosmetic: burning fuel removes wing inertia relief and dropping a
            # passenger does not. The candidate carries no ballast, so it wins the
            # least-ballast rule outright over any subset that dropped payload.
            if burns:
                burnt = _burn_down(base + sub, case.weight_lb)
                if burnt is not None:
                    _, bx, bz = _wx(burnt)
                    if _cg_matches(bx, bz, case, match_waterline):
                        cand: Tuple[float, int, List[MassItem], Optional[MassItem]] = (0.0, -len(sub), burnt, None)
                        if best is None or cand[:2] < best[:2]:
                            best = cand
                        continue
            wa, xa, za = _wx(base + sub)
            wb = case.weight_lb - wa
            if wb < -_BALLAST_EPS:
                continue                       # loading is already heavier than the case
            if abs(wb) <= _BALLAST_EPS:
                if not _cg_matches(xa, za, case, match_waterline):
                    continue                   # right weight, wrong CG -- ballast cannot help
                cand = (0.0, -len(sub), base + sub, None)
            else:
                xb = (case.weight_lb * case.xcg - wa * xa) / wb
                if xb < nose_x or (tail_x is not None and xb > tail_x):
                    continue                   # ballast would sit off the airplane
                # Without a waterline target the ballast sits on the loading's
                # own line (#314): solved from a placeholder, it once chose the
                # loading, and ATR's `aft max landing` seeded 141.56 then flew
                # 1,007 lb of ballast 22.5 in above the rest of its loading.
                zb = ((case.weight_lb * case.zcg - wa * za) / wb
                      if match_waterline else za)
                if not (z_lo <= zb <= z_hi):
                    continue                   # ballast would float above/below the airframe
                ballast = MassItem(
                    name=f"Ballast ({case.name})", weight_lb=wb, x=xb, y=0.0, z=zb,
                    kind=MassItemKind.DISCRETIONARY, component=MassComponent.FUSELAGE)
                cand = (wb, -len(sub), base + sub + [ballast], ballast)
            if best is None or cand[:2] < best[:2]:
                best = cand

        if best is None:
            out.append(CaseLoading(
                name=case.name, items=[], weight_lb=case.weight_lb,
                cg_x=case.xcg, cg_z=case.zcg, ballast=None, derivable=False,
                note=("no combination of discretionary items reaches this weight "
                      "and CG with ballast inside the fuselage -- the case is not "
                      "a loading this weight database can produce"),
            ))
            continue

        wb, _, loading, best_ballast = best
        # default: a case with no weight carries no share
        fraction = wb / case.weight_lb if case.weight_lb else 0.0
        credible = fraction <= BALLAST_CREDIBLE_FRACTION
        note = "" if credible else (
            f"the closing ballast is {format_value(fraction * 100, '%')} % of the case weight "
            f"(gate {format_value(BALLAST_CREDIBLE_FRACTION * 100, '%')} %) -- this is not a "
            "loading, it is a CG point the database cannot reach"
        )
        w, cx, cz = _wx(loading)
        out.append(CaseLoading(
            name=case.name, items=loading, weight_lb=w, cg_x=cx, cg_z=cz,
            ballast=best_ballast, derivable=credible, note=note,
        ))
    return out


def _burn_down(items: List[MassItem], target_lb: float) -> Optional[List[MassItem]]:
    """``items`` with their consumables scaled to reach ``target_lb`` exactly (G-5).

    The scale is one fraction applied to every ``consumable`` row, so the relative
    tank (or tank-group) split is preserved rather than one tank being drained
    first -- a real airplane burns to a schedule, and the loading's *distribution*
    is the whole reason this is not simply a weight subtraction.

    Returns ``None`` when burn-down cannot reach the target: the loading is
    already lighter than the case (nothing to burn *into*), or it carries no
    consumables, or the whole consumable load is not enough. The caller then falls
    back to the generic discretionary-subset search, which is unchanged.

    A row burnt to zero is dropped rather than kept as a 0 lb card.
    """
    total = math.fsum(it.weight_lb for it in items)
    burnable = math.fsum(it.weight_lb for it in items if it.consumable)
    needed = total - target_lb
    if needed < -_BALLAST_EPS or burnable <= 0.0 or needed > burnable + _BALLAST_EPS:
        return None
    if needed <= _BALLAST_EPS:
        return list(items)
    fraction = 1.0 - needed / burnable
    out: List[MassItem] = []
    for it in items:
        if not it.consumable:
            out.append(it)
            continue
        left = it.weight_lb * fraction
        if left <= _BALLAST_EPS:
            continue
        out.append(part_full(it, left / it.weight_lb))
    return out


# --------------------------------------------------------------------------- #
# The payload corners (design note 76, #422)
# --------------------------------------------------------------------------- #
def _payload_units(rows: Sequence[MassItem]) -> List[List[MassItem]]:
    """The payload rows grouped so a mirrored pair fills as one (note 63 §13):
    an off-centreline row and its image (:func:`_mirrors`) are one unit, every
    other row a unit of its own."""
    units: List[List[MassItem]] = []
    port = [it for it in rows if it.y < 0.0]
    for it in rows:
        if it.y < 0.0:
            continue
        mate = next((q for q in port if _mirrors(it, q)), None) if it.y > 0.0 else None
        if mate is not None:
            port.remove(mate)
            units.append([it, mate])
        else:
            units.append([it])
    units += [[q] for q in port]
    return units


def _corner_rows(project: Project) -> Tuple[List[MassItem], List[MassItem], List[MassItem]]:
    """``(base, tanks, payload)``: the rows aboard by definition, the consumable
    discretionary rows the fuel is spread over (G-5), and the rest of the
    discretionary rows -- the payload the solver places."""
    items = weight_rows(project)
    base = [it for it in items if it.kind != MassItemKind.DISCRETIONARY]
    tanks = [it for it in items if it.kind == MassItemKind.DISCRETIONARY and it.consumable]
    payload = [it for it in items if it.kind == MassItemKind.DISCRETIONARY and not it.consumable]
    return base, tanks, payload


class PayloadPlacement(NamedTuple):
    """A loading the corner solver built (design note 76 D-76.1).

    ``on_target`` says whether the CG sits on the asked station; when it does
    not, ``statement`` names the rows' extreme and the gap, and a weight the
    rows could not reach. ``loading`` is the entered form (D-25) the case
    carries.
    """

    loading: LoadingDefinition
    weight_lb: float
    cg_x: float
    cg_z: float
    on_target: bool
    statement: str


def place_payload(project: Project, weight_lb: float, fuel_lb: float, x_target: float,
                  *, nearest: bool = False) -> Optional[PayloadPlacement]:
    """``weight_lb`` with ``fuel_lb`` aboard and the payload placed so the CG is
    ``x_target`` -- the one solver behind every corner (design note 76 D-76.1).

    The fuel is spread over the tanks in proportion (G-5's rule; note 76 Q3).
    The payload, ``weight - base - fuel``, is placed with **at most two units
    part-filled** -- two equations, weight and moment, need two free units --
    and every other unit whole or off, so the answer is a vertex of the
    feasible set. Among several, the fewest part-filled units win, then the
    most whole ones. Never ballast.

    When no placement reaches ``x_target``: with ``nearest`` the CG is the
    rows' extreme nearest it -- units filled from that end first, the last
    one part-filled, the linear programme's own vertex -- and ``statement``
    gives the gap; without it, ``None``. A payload larger than
    the rows is cut to the rows' total and said so; a negative one, or fuel
    beyond the tanks, is ``None``.
    """
    base, tanks, payload = _corner_rows(project)
    cap_fuel = math.fsum(it.weight_lb for it in tanks)
    if fuel_lb < -_BALLAST_EPS or fuel_lb > cap_fuel + _BALLAST_EPS:
        return None
    fuel_frac = fuel_lb / cap_fuel if cap_fuel > 0.0 else 0.0
    w_base = math.fsum(it.weight_lb for it in base) + fuel_frac * cap_fuel
    m_base = (math.fsum(it.weight_lb * it.x for it in base)
              + fuel_frac * math.fsum(it.weight_lb * it.x for it in tanks))
    units = _payload_units(payload)
    uw = [math.fsum(it.weight_lb for it in u) for u in units]
    um = [math.fsum(it.weight_lb * it.x for it in u) for u in units]
    need = weight_lb - w_base
    if need < -_BALLAST_EPS:
        return None
    notes: List[str] = []
    if need > math.fsum(uw) + _BALLAST_EPS:
        notes.append(f"the payload rows are {format_value(need - math.fsum(uw), 'lb')} lb "
                     "short of the weight")
        need = math.fsum(uw)
    w_total = w_base + need
    moment = w_total * x_target - m_base

    best: Optional[Tuple[Tuple[int, int, int], List[float]]] = None
    n = len(units)
    pairs: List[Tuple[int, Optional[int]]] = [(a, b) for a in range(n) for b in range(a + 1, n)]
    if n == 1:
        pairs = [(0, None)]   # one unit: its fraction is fixed by the weight alone
    for a, b in pairs:
        others = [i for i in range(n) if i not in (a, b)]
        for mask in range(1 << len(others)):
            f = [0.0] * n
            for k, i in enumerate(others):
                f[i] = float(mask >> k & 1)
            w_rest = need - math.fsum(uw[i] * f[i] for i in others)
            m_rest = moment - math.fsum(um[i] * f[i] for i in others)
            if b is None:
                fa = w_rest / uw[a]
                if abs(fa * um[a] - m_rest) > _BALLAST_EPS * max(abs(m_rest), 1.0):
                    continue
                f[a] = fa
            else:
                det = uw[a] * um[b] - uw[b] * um[a]
                if abs(det) < 1e-9:
                    continue
                f[a] = (w_rest * um[b] - uw[b] * m_rest) / det
                f[b] = (uw[a] * m_rest - w_rest * um[a]) / det
            if any(v < -1e-9 or v > 1.0 + 1e-9 for v in f):
                continue
            f = [min(1.0, max(0.0, v)) for v in f]
            partial = sum(1 for v in f if _BALLAST_EPS < v < 1.0 - _BALLAST_EPS)
            whole = sum(1 for v in f if v >= 1.0 - _BALLAST_EPS)
            key = (partial, -whole, len(pairs) * mask + pairs.index((a, b)))
            if best is None or key < best[0]:
                best = (key, f)

    on_target = best is not None
    side = ""
    if best is not None:
        fracs = best[1]
    elif nearest and n:
        def fill(aft_first: bool) -> List[float]:
            out, left = [0.0] * n, need
            for i in sorted(range(n), key=lambda i: um[i] / uw[i], reverse=aft_first):
                out[i] = min(1.0, left / uw[i]) if left > _BALLAST_EPS else 0.0
                left -= out[i] * uw[i]
            return out
        # Every placement lies between the two fills, and the target is
        # outside them, so it is beyond the aft fill or short of the forward.
        aft_fill = fill(True)
        side = "aft" if math.fsum(f * m for f, m in zip(aft_fill, um)) < moment else "fwd"
        fracs = aft_fill if side == "aft" else fill(False)
    else:
        return None

    aboard: List[str] = []
    fractions: Dict[str, float] = {}
    rows: List[MassItem] = list(base)
    for u, frac in zip(units, fracs):
        if frac <= _BALLAST_EPS:
            continue
        for it in u:
            aboard.append(it.name)
            if frac < 1.0 - _BALLAST_EPS:
                fractions[it.name] = frac
            rows.append(part_full(it, frac))
    if fuel_frac > _BALLAST_EPS:
        for it in tanks:
            aboard.append(it.name)
            if fuel_frac < 1.0 - _BALLAST_EPS:
                fractions[it.name] = fuel_frac
            rows.append(part_full(it, fuel_frac))
    w, cx, cz = _wx(rows)
    if not on_target:
        notes.append(f"the rows' {side} extreme, {format_value(abs(cx - x_target), 'in')} in "
                     f"from {format_value(x_target, 'in')}")
    return PayloadPlacement(loading=LoadingDefinition(aboard=aboard, fractions=fractions),
                            weight_lb=w, cg_x=cx, cg_z=cz, on_target=on_target,
                            statement="; ".join(notes))


def payload_corner(project: Project, weight_lb: float, fuel_lb: float, edge: str, *,
                   aft_limit: float, fwd_limit_at: Callable[[float], Optional[float]],
                   ) -> Optional[PayloadPlacement]:
    """A note 75 §2 corner: ``weight_lb`` and ``fuel_lb`` with the CG on the
    ``edge`` limit at the weight the rows reach, else the rows' extreme
    nearest it (design note 76 D-76.1/D-76.2). ``None`` when that extreme is
    outside the envelope: no loading of the rows flies at that weight.

    Derived by hand: sloads' own construction (design notes 75 and 76), with
    no printed source.
    """
    if edge not in ("fwd", "aft"):
        raise ValueError(f"payload_corner: edge={edge!r}")
    base, _, payload = _corner_rows(project)
    reach = (math.fsum(it.weight_lb for it in base) + fuel_lb
             + math.fsum(it.weight_lb for it in payload))
    w = min(weight_lb, reach)
    x = aft_limit if edge == "aft" else fwd_limit_at(w)
    if x is None:
        return None
    found = place_payload(project, weight_lb, fuel_lb, x, nearest=True)
    if found is None or found.on_target:
        return found
    # The rows' nearest extreme is a corner only inside the envelope: one
    # beyond a limit is a loading the airplane may not fly, never a case.
    fwd = fwd_limit_at(found.weight_lb)
    if (found.cg_x > aft_limit + _BALLAST_EPS
            or (fwd is not None and found.cg_x < fwd - _BALLAST_EPS)):
        return None
    return found


def limit_point_loading(project: Project, weight_lb: float, x: float
                        ) -> Optional[Tuple[PayloadPlacement, str]]:
    """The loading an envelope limit point carries (design note 76 D-76.3).

    The point keeps its weight and station; the first of these that lands on
    it is its loading: the MZFW payload plus fuel to the point's weight, then
    full fuel plus the least payload. ``None`` -- no real loading reaches it --
    leaves the point to the D-27 search, its ballast flagged as before. Only
    for a project that states an MZFW; the rule is note 75's, and without one
    (the Appendix A airplane) nothing here runs. The second element names the
    rule that matched.
    """
    from .cg_cases import max_zero_fuel_weight

    mzfw = max_zero_fuel_weight(project, required=False)
    if mzfw <= 0.0:
        return None
    base, tanks, _ = _corner_rows(project)
    w_base = math.fsum(it.weight_lb for it in base)
    cap_fuel = math.fsum(it.weight_lb for it in tanks)
    tries = []
    if weight_lb >= mzfw and weight_lb - mzfw <= cap_fuel + _BALLAST_EPS:
        tries.append((weight_lb - mzfw, "MZFW payload + fuel"))
    tries.append((max(0.0, min(cap_fuel, weight_lb - w_base)), "full fuel + least payload"))
    for fuel, rule in tries:
        found = place_payload(project, weight_lb, fuel, x)
        if found is not None and abs(found.weight_lb - weight_lb) <= _BALLAST_EPS * weight_lb:
            return found, rule
    return None


#: Steps of the fuel vector between the zero-fuel loading and the case.
FUEL_VECTOR_STEPS = 10


def fuel_vector(project: Project, case: CgCase) -> List[Tuple[float, float]]:
    """The CG path from ``case``'s zero-fuel loading to the case, as
    ``[(weight_lb, x)]`` (design note 76 D-76.4, #423, review C5).

    The case's own loading -- entered, or the search's -- with every
    ``usable_fuel`` row scaled together from none to its fraction in the case,
    :data:`FUEL_VECTOR_STEPS` steps: the proportional spread of G-5 (note 76
    Q3). The last point is the loading itself, so the vector ends on the case;
    a case with no usable fuel aboard is its one point. Empty when no loading
    of the database produces the case.

    Derived by hand: sloads' own construction (design note 76 D-76.4), with
    no printed source.
    """
    loading = derive_case_loadings(project, [case])[0]
    if not loading.derivable:
        return []
    fuel = [it for it in loading.items if it.usable_fuel]
    rest = [it for it in loading.items if not it.usable_fuel]
    w0 = math.fsum(it.weight_lb for it in rest)
    m0 = math.fsum(it.weight_lb * it.x for it in rest)
    wf = math.fsum(it.weight_lb for it in fuel)
    mf = math.fsum(it.weight_lb * it.x for it in fuel)
    if wf <= _BALLAST_EPS:
        return [(loading.weight_lb, loading.cg_x)]
    out = []
    for k in range(FUEL_VECTOR_STEPS + 1):
        s = k / FUEL_VECTOR_STEPS
        out.append((w0 + s * wf, (m0 + s * mf) / (w0 + s * wf)))
    return out


#: Weight below which a residual is "no ballast needed" rather than a mass.
_BALLAST_EPS = 1e-6
#: How near a zero-ballast loading's CG must be to the case's to count as it.
_CG_MATCH_TOL = 0.5   # in


#: Echo tolerances for an **entered** loading (D-25a). The case's weight and CG
#: are a rounded engineering statement, not a computation, so the loading is held
#: to them within a stated band rather than to machine precision: the greater of
#: half a pound and 0.1 % on weight, and the search's own ``_CG_MATCH_TOL`` on
#: both CG coordinates -- whose precedent is ga6's CG4, the minimum-flight-weight
#: loading at station 73.0924 against a case entered as 73.09.
_ECHO_WEIGHT_ABS = 0.5    # lb
_ECHO_WEIGHT_REL = 1e-3


def echo_weight_tolerance(weight_lb: float) -> float:
    """The D-25a weight band at ``weight_lb``: the greater of half a pound and
    0.1 % -- the one rule ``case_loading_checks``, ``validation`` and the seed's
    coincidence test share."""
    return max(_ECHO_WEIGHT_ABS, _ECHO_WEIGHT_REL * abs(weight_lb))


def echo_weight_rel() -> float:
    """The relative half of the D-25a weight band (``_ECHO_WEIGHT_REL``), read
    by name -- for a document that states the rule in words (#321)."""
    return _ECHO_WEIGHT_REL


def cg_match_tolerance() -> float:
    """The search's CG match tolerance (``_CG_MATCH_TOL``), read by name."""
    return _CG_MATCH_TOL


def case_loading_checks(project: Project) -> List[MassCheck]:
    """Each loading reproduces its case's weight and CG (plan 12 acc. 1; D-25a).

    Two routes, two meanings, one check:

    * a **derived** loading guards the construction, not the physics: with a
      solved ballast row it matches exactly (the ballast is *solved* from the
      target, held to 1e-9); with none, nothing can move it, and the search
      accepted it within :data:`_CG_MATCH_TOL` on both coordinates -- so that
      is the band it is held to here (#300: ga6's CG4, 0.0024 in off, is the
      precedent the tolerance was written for, not a failure);
    * an **entered** loading (D-25) is authoritative, and the case's
      ``weight_lb``/``xcg``/``zcg`` are the *echo*. Nothing is bent to make them
      agree; instead a disagreement beyond
      :data:`_ECHO_WEIGHT_ABS`/:data:`_ECHO_WEIGHT_REL`/:data:`_CG_MATCH_TOL` is
      reported loudly here, which is the whole mechanism keeping an entered
      loading honest about the case it claims to be.
    """
    out: List[MassCheck] = []
    # Every case, ground as well as flight (#300): ``concept_regional_jet``'s
    # ``fwd max landing`` flew a loading 2.16 in off its waterline unseen
    # while this read the flight cases alone.
    cases = list(project.weight.cg_cases) if project.weight is not None else []
    for case, loading in zip(cases, derive_case_loadings(project, cases)):
        if not loading.derivable:
            continue
        w_tol = echo_weight_tolerance(case.weight_lb)
        for got, want, label, tol in (
                (loading.weight_lb, case.weight_lb, "weight", w_tol),
                (loading.cg_x, case.xcg, "xcg", _CG_MATCH_TOL),
                (loading.cg_z, case.zcg, "zcg", _CG_MATCH_TOL)):
            # A solved ballast row closes weight and CG exactly; without one
            # the weight still closes (the subset or its burn-down weighs the
            # case) and only the CG is held to the band the search accepted.
            banded = loading.entered or (loading.ballast is None
                                         and label != "weight")
            ok = abs(got - want) <= tol if banded else _close(got, want, 1e-9)
            route = "entered loading" if loading.entered else "no ballast"
            unit = "lb" if label == "weight" else "in"
            out.append(MassCheck(
                code=f"mass_case_{label}", ok=ok, got=got, want=want, case=loading.name,
                detail=(f"{loading.name} {label} {format_value(got, unit)} against {format_value(want, unit)}"
                        + (f" ({route}, tolerance {format_value(tol, unit)})" if banded else "")),
            ))
    return out


# --------------------------------------------------------------------------- #
# Envelope-point reachability (#309, owner ruling 2026-09-27)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PointReach:
    """Whether one envelope point is a loading of the weight database (#309).

    **The rule (owner, 2026-09-27):** an envelope point that no loading can
    produce within the database's limits makes the envelope not valid, and it is
    flagged -- never silently dropped, never papered over with ballast. A limit
    is a row's own capacity: every ``DISCRETIONARY`` row may be carried at any
    fraction of its database weight, ``EMPTY`` and ``MINIMUM`` rows are aboard
    whole, and nothing is carried past its row. Ballast counts only inside the
    fuselage and under :data:`BALLAST_CREDIBLE_FRACTION`, the gate the search
    already applies: Appendix A's own CG1..CG3 are reached with 2-5 % of it (its
    gross weight is above its heaviest loading), and McMaster's Ch 3 p22 method
    is that ballast.

    ``kind`` is ``"limit"`` for an entered structural limit
    (``weight_envelope.structural_limit_points``) and ``"case"`` for a
    weight/CG case. ``fwd_x``/``aft_x`` are the most-forward and most-aft CG of
    any loading weighing ``weight_lb`` -- exact, since a part-filled row makes
    the reachable set at one weight an interval whose ends are WTENV's two edges
    filled to that weight -- and ``None`` outside the loadings' weight range.
    ``ballast_lb`` is the least ballast inside the fuselage that closes the
    point (``0.0`` within :data:`_CG_MATCH_TOL` with none), ``None`` when none
    does. ``fractions`` is one no-ballast loading that reaches it, as a
    ``LoadingDefinition``'s rows (name -> fraction, ``1.0`` whole), mirrored
    pairs carried equally; ``None`` when ballast is needed. A case carrying an
    entered loading (D-25) is reachable by definition -- the loading is
    authoritative and D-25a checks its echo -- and ``entered`` says so.
    """

    name: str
    kind: str
    weight_lb: float
    xcg: float
    fwd_x: Optional[float]
    aft_x: Optional[float]
    ballast_lb: Optional[float]
    fractions: Optional[Dict[str, float]]
    entered: bool = False

    @property
    def ballast_fraction(self) -> Optional[float]:
        if self.ballast_lb is None:
            return None
        # default: a loading with no weight carries no ballast share
        return self.ballast_lb / self.weight_lb if self.weight_lb else 0.0

    @property
    def reachable(self) -> bool:
        if self.entered:
            return True
        f = self.ballast_fraction
        return f is not None and f <= BALLAST_CREDIBLE_FRACTION


def _edge_fill(order: Sequence[MassItem], w_base: float,
               target_lb: float) -> Optional[List[float]]:
    """Per-row fractions (in ``order``) filling ``order`` from ``w_base`` to
    ``target_lb``, whole rows first and the last one part-filled; ``None``
    outside ``[w_base, w_base + Σw]``."""
    need = target_lb - w_base
    total = math.fsum(it.weight_lb for it in order)
    if need < -_BALLAST_EPS or need > total + _BALLAST_EPS:
        return None
    out: List[float] = []
    for it in order:
        take = min(max(need, 0.0), it.weight_lb)
        # default: an item with no weight has no fraction aboard
        out.append(take / it.weight_lb if it.weight_lb else 0.0)
        need -= take
    return out


def _fill_moment(order: Sequence[MassItem], fractions: Sequence[float]) -> float:
    return math.fsum(f * it.weight_lb * it.x for it, f in zip(order, fractions))


def _least_ballast(fwd_moment: Callable[[float], Optional[float]],
                   aft_moment: Callable[[float], Optional[float]],
                   breaks: Sequence[float], weight_lb: float, target_m: float,
                   nose_x: float, tail_x: Optional[float]) -> Optional[float]:
    """The least ballast ``b > 0`` inside ``[nose_x, tail_x]`` that closes the
    point, or ``None``.

    With ``b`` aboard the loading weighs ``W - b`` and its moment spans
    ``[Mf(W-b), Ma(W-b)]`` (the two edges); a ballast station in the fuselage
    exists exactly when ``Mf + b nose <= W x <= Ma + b tail``. Both sides are
    piecewise linear in ``b`` between the edges' vertex weights, so each
    segment is solved exactly rather than scanned.
    """
    eps = 1e-9 * max(1.0, abs(target_m))

    def gap(side: str, b: float) -> Optional[float]:
        # How far the side's bound misses the target moment; <= 0 is met.
        if side == "fwd":
            m = fwd_moment(weight_lb - b)
            return None if m is None else m + b * nose_x - target_m
        m = aft_moment(weight_lb - b)
        assert tail_x is not None                 # the aft side is skipped without one
        return None if m is None else target_m - m - b * tail_x

    pts = sorted({b for b in breaks if b >= 0.0})
    for b0, b1 in zip(pts, pts[1:]):
        lo, hi = b0, b1
        ok = True
        for side in ("fwd", "aft"):
            if side == "aft" and tail_x is None:
                continue                          # no tail bound: aft ballast is free
            ga, gb = gap(side, b0), gap(side, b1)
            if ga is None or gb is None:
                ok = False
                break
            if ga <= eps and gb <= eps:
                continue
            if ga > eps and gb > eps:
                ok = False
                break
            bt = b0 + ga / (ga - gb) * (b1 - b0)
            if ga > eps:
                lo = max(lo, bt)
            else:
                hi = min(hi, bt)
        if ok and lo <= hi + 1e-9:
            return lo
    return None


def envelope_point_reach(project: Project) -> List[PointReach]:
    """Every envelope point tested against the loadings the database can hold
    (#309) -- the entered structural limits first, then every weight/CG case.

    Read by ``validation`` (``envelope_point_unreachable``,
    ``case_loading_search_missed``) and by the oracle report's 2.2 case table,
    so the warning and the document cannot disagree. Empty with no item
    database; the limits are left out when the envelope or its MAC cannot
    resolve.
    """
    weight = project.weight
    items = list(weight_rows(project))
    if weight is None or not items:
        return []
    from .modules.weight_envelope import (
        _fuselage_extent,
        _item_buckets,
        structural_limit_points,
        sweep_order,
    )

    empty, minimum, discretionary = _item_buckets(items)
    base = empty + minimum
    w_base = math.fsum(it.weight_lb for it in base)
    m_base = math.fsum(it.weight_lb * it.x for it in base)
    fwd_order = sweep_order(discretionary, aft=False)
    aft_order = sweep_order(discretionary, aft=True)
    env = weight.envelope
    nose_x, tail_x = _fuselage_extent(project, env) if env is not None else (0.0, None)

    def moment(order: Sequence[MassItem]) -> Callable[[float], Optional[float]]:
        def at(w: float) -> Optional[float]:
            f = _edge_fill(order, w_base, w)
            return None if f is None else m_base + _fill_moment(order, f)
        return at

    fwd_m, aft_m = moment(fwd_order), moment(aft_order)
    cum = [w_base]
    for order in (fwd_order, aft_order):
        run = w_base
        for it in order:
            run += it.weight_lb
            cum.append(run)
    w_max = w_base + math.fsum(it.weight_lb for it in discretionary)

    def pairs_equal(fracs: Dict[str, float]) -> Dict[str, float]:
        # A mirrored pair (same weight, station, waterline, |butt line|) is
        # carried equally, so the loading is symmetric (note 63 §13, #301);
        # weight and moment are unchanged by construction.
        groups: Dict[Tuple[float, float, float, float], List[MassItem]] = {}
        for it in discretionary:
            groups.setdefault((it.weight_lb, it.x, it.z, abs(it.y)), []).append(it)
        out = dict(fracs)
        for rows in groups.values():
            if len(rows) > 1:
                # default: a row with no stated fraction is not aboard in this blend
                mean = math.fsum(out.get(r.name, 0.0) for r in rows) / len(rows)
                for r in rows:
                    out[r.name] = mean
        return {k: v for k, v in out.items() if v > 1e-12}

    def test(name: str, kind: str, w: float, x: float) -> PointReach:
        ff = _edge_fill(fwd_order, w_base, w)
        fa = _edge_fill(aft_order, w_base, w)
        fwd_x = aft_x = None
        fractions: Optional[Dict[str, float]] = None
        ballast: Optional[float] = None
        if ff is not None and fa is not None and w > 0.0:
            fwd_x = (m_base + _fill_moment(fwd_order, ff)) / w
            aft_x = (m_base + _fill_moment(aft_order, fa)) / w
            if fwd_x - _CG_MATCH_TOL <= x <= aft_x + _CG_MATCH_TOL:
                lam = (0.0 if aft_x - fwd_x <= 1e-12
                       else min(1.0, max(0.0, (x - fwd_x) / (aft_x - fwd_x))))
                blend: Dict[str, float] = {}
                for order, fr, wt in ((fwd_order, ff, 1.0 - lam), (aft_order, fa, lam)):
                    for it, f in zip(order, fr):
                        # default: a sum not yet started
                        blend[it.name] = blend.get(it.name, 0.0) + wt * f
                fractions = pairs_equal(blend)
                ballast = 0.0
        if ballast is None and w > w_base:
            breaks = [0.0, w - w_base] + [w - c for c in cum if w - w_max <= w - c <= w - w_base]
            breaks += [max(0.0, w - w_max)]
            ballast = _least_ballast(fwd_m, aft_m, breaks, w, w * x, nose_x, tail_x)
        return PointReach(name=name, kind=kind, weight_lb=w, xcg=x, fwd_x=fwd_x,
                          aft_x=aft_x, ballast_lb=ballast, fractions=fractions)

    out: List[PointReach] = []
    if env is not None:
        try:
            limits = structural_limit_points(project, env)
        # refusal: no structural limits to test; WTENV's own run raises the refusal
        except (MissingInputError, ValueError):
            limits = []
        for p in limits:
            if p.weight > 0.0:
                out.append(test(p.name, "limit", p.weight, p.station))
    for case in weight.cg_cases:
        if case.weight_lb <= 0.0:
            continue                  # named by cg_case_without_weight
        r = test(case.name, "case", case.weight_lb, case.xcg)
        if case.loading is not None:
            r = dataclasses.replace(r, entered=True)
        out.append(r)
    return out


# --------------------------------------------------------------------------- #
# The entered form of a searched loading (design note 63 D-63.9, #290)
# --------------------------------------------------------------------------- #
def loading_definition_of(loading: CaseLoading, items: Sequence[MassItem]
                          ) -> Optional[LoadingDefinition]:
    """The :class:`LoadingDefinition` that re-enters ``loading`` as found.

    The one way a searched loading becomes the state of record (D-25c makes
    the search a fallback, D-63.1 says it is never the state of record): the
    Payload Cases editor's *Add loading* gesture and a fixture that enters its
    cases both call this, so the entered form is one construction. The
    ``DISCRETIONARY`` rows of the loading are ``aboard``; a row carried at a
    weight other than its database weight -- a GROUND burn-down, a D-63.5
    seed's clipped hold -- carries the ratio as its fraction; the solved
    ballast row becomes the entered ballast row, name, station and waterline
    as solved. ``None`` for a loading the search did not produce: there is
    nothing to enter.

    Replaying the result through :func:`entered_loading` reproduces the
    searched item set, weight and CG (gated in ``tests/test_one_mass_model.py``),
    which is what makes the gesture an entry rather than a rewrite.
    """
    if not loading.derivable:
        return None
    by_name = {it.name: it for it in items}
    aboard: List[str] = []
    fractions: Dict[str, float] = {}
    for it in loading.items:
        if it is loading.ballast:
            continue
        row = by_name.get(it.name)
        if row is None:
            continue
        if row.kind == MassItemKind.DISCRETIONARY:
            aboard.append(it.name)
        if row.weight_lb and not math.isclose(it.weight_lb, row.weight_lb,
                                              rel_tol=1e-12, abs_tol=1e-9):
            fractions[it.name] = it.weight_lb / row.weight_lb
    ballast = (dataclasses.replace(loading.ballast)
               if loading.ballast is not None else None)
    return LoadingDefinition(aboard=aboard, fractions=fractions, ballast=ballast)


# --------------------------------------------------------------------------- #
# The Mass cases table and the per-case WING parts (design note 63 D-63.9)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MassCaseSummary:
    """One weight/CG case, read from its owners -- no new calculation.

    The entered scalars come from the :class:`CgCase`; the loading's own
    weight and CG (the D-25a echo), the fuel, payload and ballast aboard from
    :func:`derive_case_loadings` and the item ``consumable`` flag; the wing
    panel and points from :func:`wing_mass_state`, which also names the
    ``source`` (``entered`` / ``searched`` / ``database``) and its ``reason``.
    A case no FLIGHT analysis runs has no wing state: those columns are
    ``None`` and ``source`` is the loading's own route. Raw Imperial; the
    consumer converts.
    """

    case: str
    cg_id: str
    role: str
    analyses: Tuple[str, ...]
    weight_lb: float
    xcg: float
    zcg: float
    pct_mac: Optional[float]
    loading_weight_lb: Optional[float]
    loading_cg_x: Optional[float]
    loading_cg_z: Optional[float]
    echo_ok: Optional[bool]
    fuel_lb: Optional[float]
    payload_lb: Optional[float]
    ballast_lb: float
    ballast_fraction: float
    panel_weight_lb: Optional[float]
    point_weight_lb: Optional[float]
    point_count: Optional[int]
    source: str
    reason: str
    entered: bool


def mass_case_summary(project: Project) -> List[MassCaseSummary]:
    """One :class:`MassCaseSummary` per weight/CG case, in entry order."""
    weight = project.weight
    if weight is None or not weight.cg_cases:
        return []
    from .cg_cases import flight_case_ids
    from .derived_geometry import mac_reference, station_to_pct_mac

    ids = flight_case_ids(project)
    ref = mac_reference(project)
    if ref is not None and not ref.mac:
        ref = None
    loadings: Dict[str, CaseLoading] = {}
    invalid = ""
    if weight.items:
        try:
            loadings = {ld.name: ld for ld
                        in derive_case_loadings(project, weight.cg_cases)}
        except ValueError as exc:
            invalid = str(exc)
    out: List[MassCaseSummary] = []
    for case in weight.cg_cases:
        ld = loadings.get(case.name)
        flight = AnalysisKind.FLIGHT in (case.analyses or ())
        role = case.role.value.replace("_", " ") if case.role is not None else ""
        analyses = tuple(k.value for k in AnalysisKind if k in (case.analyses or ()))
        pct = station_to_pct_mac(case.xcg, ref) if ref is not None else None
        entered = case.loading is not None
        if ld is None or not ld.derivable:
            reason = ld.note if ld is not None else (
                invalid or "no weight item data base")
            out.append(MassCaseSummary(
                case=case.name, cg_id=ids.get(case.name, ""), role=role,
                analyses=analyses, weight_lb=case.weight_lb, xcg=case.xcg,
                zcg=case.zcg, pct_mac=pct, loading_weight_lb=None,
                loading_cg_x=None, loading_cg_z=None, echo_ok=None,
                fuel_lb=None, payload_lb=None, ballast_lb=0.0,
                ballast_fraction=0.0, panel_weight_lb=None,
                point_weight_lb=None, point_count=None,
                source="database" if flight else "not derivable",
                reason=reason, entered=entered))
            continue
        fuel = math.fsum(it.weight_lb for it in ld.items if it.consumable)
        payload = math.fsum(
            it.weight_lb for it in ld.items
            if it.kind == MassItemKind.DISCRETIONARY and not it.consumable
            and it is not ld.ballast)
        echo_ok = (abs(ld.weight_lb - case.weight_lb) <= echo_weight_tolerance(case.weight_lb)
                   and abs(ld.cg_x - case.xcg) <= cg_match_tolerance()
                   and abs(ld.cg_z - case.zcg) <= cg_match_tolerance())
        panel: Optional[float] = None
        points: Optional[float] = None
        count: Optional[int] = None
        source = "entered" if ld.entered else "searched"
        reason = ld.note
        if flight:
            state = wing_mass_state(project, case.name)
            panel = state.panel_weight_lb
            points = math.fsum(it.weight_lb for it in state.point_masses)
            count = len(state.point_rows)
            source = state.source
            reason = state.reason or ld.note
        # default: a loading with no ballast row carries none
        out.append(MassCaseSummary(
            case=case.name, cg_id=ids.get(case.name, ""), role=role,
            analyses=analyses, weight_lb=case.weight_lb, xcg=case.xcg,
            zcg=case.zcg, pct_mac=pct, loading_weight_lb=ld.weight_lb,
            loading_cg_x=ld.cg_x, loading_cg_z=ld.cg_z, echo_ok=echo_ok,
            fuel_lb=fuel, payload_lb=payload,
            ballast_lb=ld.ballast.weight_lb if ld.ballast is not None else 0.0,
            ballast_fraction=ld.ballast_fraction, panel_weight_lb=panel,
            point_weight_lb=points, point_count=count, source=source,
            reason=reason, entered=entered))
    return out


@dataclass(frozen=True)
class WingPartRow:
    """One WING part of one FLIGHT case's mass state, as WINGINER hangs it.

    The panel row carries the per-side panel and no station; a point row is
    one per-side ``POINT`` part at its own station, butt line and waterline
    (a centreline part at half its weight, as :func:`wing_mass_state` lists
    it). Read-only: the Wing Loads page shows these, the loading that made
    them is entered on the Weight & Mass Properties page (D-63.9).
    """

    case: str
    source: str
    part: str
    carriage: str
    weight_lb: float
    x: Optional[float]
    y: Optional[float]
    z: Optional[float]


def wing_parts_summary(project: Project) -> List[WingPartRow]:
    """The per-case WING parts of every FLIGHT case, panel first."""
    out: List[WingPartRow] = []
    if project.weight is None or not project.weight.items:
        return out
    for case in flight_cases(project):
        try:
            state = wing_mass_state(project, case.name)
        # refusal: a malformed loading has no row; cg_case_loading_invalid names it
        except ValueError:
            continue                  # a malformed entered loading: validation names it
        out.append(WingPartRow(
            case=case.name, source=state.source, part="panel (per side)",
            carriage=WingCarriage.PANEL.value, weight_lb=state.panel_weight_lb,
            x=None, y=None, z=None))
        for it in state.point_rows:
            out.append(WingPartRow(
                case=case.name, source=state.source, part=it.name,
                carriage=(f"tank '{it.tank}'" if it.tank.strip() else WingCarriage.POINT.value),
                weight_lb=it.weight_lb,
                x=it.x, y=it.y, z=it.z))
    return out


# --------------------------------------------------------------------------- #
# Reporting helper
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class KindTotal:
    """One loading-kind sum of the weight data base (#386): the rows it
    counts, their weight and their CG -- raw Imperial, the consumer converts."""

    name: str
    rows: int
    weight_lb: float
    xcg: Optional[float]
    zcg: Optional[float]


def loading_kind_totals(project: Project) -> List[KindTotal]:
    """The data base summed by loading kind, in WTONECG's own partition
    (#386, review B1): the EMPTY rows, EMPTY + MINIMUM (the minimum flight
    weight's rows), the DISCRETIONARY rows alone, and every row -- the ceiling
    (G-14), a loading only when the data base equals one. Empty when there is
    no data base."""
    items = list(weight_rows(project))
    if not items:
        return []

    def total(name: str, rows: List[MassItem]) -> KindTotal:
        w = math.fsum(it.weight_lb for it in rows)
        x = math.fsum(it.weight_lb * it.x for it in rows) / w if w else None
        z = math.fsum(it.weight_lb * it.z for it in rows) / w if w else None
        return KindTotal(name, len(rows), w, x, z)

    return [
        total("Empty weight (EMPTY rows)", [it for it in items if it.kind == MassItemKind.EMPTY]),
        total("Minimum flight weight (EMPTY + MINIMUM rows)",
              [it for it in items if it.kind in (MassItemKind.EMPTY, MassItemKind.MINIMUM)]),
        total("Discretionary useful load (DISCRETIONARY rows alone)",
              [it for it in items if it.kind == MassItemKind.DISCRETIONARY]),
        total("Database ceiling (every row aboard)", items),
    ]


def component_summary(project: Project) -> List[Dict[str, str]]:
    """One row per component: item count, weight, and CG — for the Weights page."""
    dist = distribution(project)
    total = dist.weight()
    rows: List[Dict[str, str]] = []
    for comp in MassComponent:
        items = dist.by_component.get(comp, [])
        if not items:
            continue
        w = dist.weight(comp)
        rows.append({
            "Component": comp.value,
            "Items": str(len(items)),
            "Weight (lb)": format_value(w, "lb"),
            "% of W": format_value(100.0 * w / total, "%") if total else "",
            "X cg (in)": format_value(dist.cg('x', comp), "in"),
            "Z cg (in)": format_value(dist.cg('z', comp), "in"),
        })
    return rows


__all__ = [
    "BALLAST_CREDIBLE_FRACTION",
    "BEAM_COMPONENTS",
    "FUEL_VECTOR_STEPS",
    "FUSELAGE_GAP_WARN_FRACTION",
    "RECONCILE_REL_TOL",
    "STATION_MERGE_TOL",
    "TAIL_COMPONENTS",
    "TAIL_GAP_WARN_FRACTION",
    "CaseLoading",
    "FuelBasis",
    "KindTotal",
    "MassCaseSummary",
    "MassCheck",
    "MassDistribution",
    "OewPartition",
    "PayloadPlacement",
    "WingMassState",
    "WingPartRow",
    "beam_rows",
    "carriage_of",
    "case_loading_checks",
    "cg_match_tolerance",
    "component_of",
    "component_summary",
    "database_mass_state",
    "derive_case_loadings",
    "derived_fuselage_stations",
    "derived_panel_weight",
    "derived_tail_surface_weight",
    "distribution",
    "echo_weight_rel",
    "echo_weight_tolerance",
    "entered_loading",
    "fuel_basis",
    "fuel_vector",
    "fuselage_beam_stations",
    "fuselage_reconciliation",
    "infer_component",
    "is_spread_on_body",
    "limit_point_loading",
    "loading_definition_of",
    "loading_kind_totals",
    "loading_mass_state",
    "mass_case_summary",
    "oew_items",
    "panel_weight",
    "partition_closes",
    "payload_corner",
    "place_payload",
    "tail_reconciliation",
    "tail_surface_weight",
    "untagged_tail_surfaces",
    "wing_mass_state",
    "wing_mass_tie",
    "wing_parts",
    "wing_parts_summary",
    "wing_state_tie",
]
