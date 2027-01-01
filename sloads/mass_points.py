"""Where each mass is: weight rows in, the masses the airplane model carries out.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), D-86.1.
Conventions: ``docs/10_standard/CONVENTIONS.md``.

A weight row is one point at its own CG. A wing panel, a tail surface or a body
shell is not a point. This module is the one place that spread is made, so the
balanced cases and the LRA mass deck carry the *same* masses: the loads and the
mass model a consumer accelerates cannot drift apart.

What is spread, and how:

* a ``WING`` row (or a row's wing-carried part) of ``PANEL`` carriage: over
  WINGINER's spanwise strips at the 50 % chord, both sides, centred on the
  row's own CG. The item owns *where* the mass is, WINGINER owns *how it is
  spread* (decision B-2). A spread row's ``y`` is not read: a left/right pair
  is two rows, each spread over both sides;
* a ``WING`` row of ``POINT`` carriage: at its own station with its entered
  self-inertia, a centreline row as half on each side (the wing is two beams, and
  neither owns the centreline);
* an ``HTAIL`` or ``VTAIL`` row: over the surface's own load strips
  (:func:`~sloads.tail_geometry.strip_spans`) by strip area, at the 50 % chord,
  centred on the row's own CG. A horizontal tail row on the centreline covers both
  sides; one entered more than 0.5 in off it is one side's, and covers that side.
  A row too far along the span from the surface's centroid to be the surface
  (:data:`SPREAD_BAND`: a fitting, a tip balance) stays a point on the tail, as does
  an inertia with no weight; both are named by :func:`unspread_tail_rows`. The strips lie at
  the row's waterline: tail dihedral moves no strip, here or in the tail loads. A
  surface with no planform has no shape, so its row stays a point on the body and
  :func:`unspread_tail_rows` names it;
* a ``FUSELAGE`` row of ``PANEL`` carriage: along the body outline
  (:mod:`sloads.fuselage_panel`), at the row's own ``y`` and waterline, centred on
  its own CG. Only a row tagged so: a blank carriage is a point here, because most
  fuselage rows are people and equipment (D-86.6);
* a row whose fuel is in a tank (``MassItem.tank``): along the tank
  (:mod:`sloads.fuel_tanks`), at the row's own waterline. A row at a positive butt
  line is the right tank, at a negative one the left, on the centreline both;
* everything else: a point at its own CG, with its entered self-inertia.

A spread strip carries ``w c^2/12`` about its own centre in pitch and in yaw: a
uniform chordwise line of mass, which is what a 50 % chord CG says it is. The
row's entered inertia is dropped, because the spread represents it, and keeping
both would count it twice (plan 13 decision L-3, design note 86 D-86.8). A
fuselage strip carries only its share of the row's entered **roll** inertia: the
spread along the body is the row's pitch and yaw inertia, and says nothing of roll.
A wing tank's strip is a line of fuel as wide as the tank, so its ``c`` is the tank's
width there; a body tank's strip is treated as the body shell's is.

The spread is computed on every read and never written back to
``weight.items`` (D-86.12): stored strips would be a second source.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from .derived_geometry import wing_plane
from .fuel_tanks import tank_of, tank_strips
from .fuselage_panel import fuselage_strips
from .mass_distribution import (
    MIRROR_POSITION_TOL,
    carriage_of,
    component_of,
    half_span,
    is_spread_on_body,
    panel_weight,
    reacted_parts,
    wing_parts,
)
from .models import (
    FuelTank,
    MassComponent,
    MassItem,
    MissingInputError,
    Project,
    WingCarriage,
)
from .rigid_body import InertiaTensor, PointMass, SelfInertia, inertia_tensor
from .tail_geometry import HTAIL, VTAIL, resolve_tail_planform, strip_spans
from .wing_panel import PanelShape, panel_shape

#: The ``source`` a placed mass -- and the inertia load it makes -- is known by.
#: The LRA transfer routes on it, so the deck ties a mass to the node its
#: inertia load is applied at.
WING_INERTIA_SOURCE = "wing-inertia"
BODY_INERTIA_SOURCE = "body-inertia"
HTAIL_INERTIA_SOURCE = "htail-inertia"
VTAIL_INERTIA_SOURCE = "vtail-inertia"

#: The mass load sources, one per carrying member: together, the airplane.
INERTIA_SOURCES = (WING_INERTIA_SOURCE, BODY_INERTIA_SOURCE,
                   HTAIL_INERTIA_SOURCE, VTAIL_INERTIA_SOURCE)

_TAIL_SURFACES = {MassComponent.HTAIL: (HTAIL, HTAIL_INERTIA_SOURCE),
                  MassComponent.VTAIL: (VTAIL, VTAIL_INERTIA_SOURCE)}

_NO_INERTIA = SelfInertia()


@dataclass(frozen=True)
class PlacedMass:
    """One mass where the airplane model carries it, in airplane axes (in, lb).

    ``inertia`` is what the mass resists about its own centre (lb-in^2): the
    row's own for a point, the strip's ``w c^2/12`` for a spread mass. ``source`` and
    ``side`` are the member that carries it.
    """

    x: float
    y: float
    z: float
    weight_lb: float
    source: str
    side: str
    name: str
    inertia: SelfInertia = _NO_INERTIA


class PanelStrips(NamedTuple):
    """WINGINER's panel as ``(dx, y, dz, weight, chord)`` per starboard strip, ``dx``
    and ``dz`` from the panel's own centroid, and the weight of both sides."""

    strips: List[Tuple[float, float, float, float, float]]
    both_sides_lb: float


def panel_strips(project: Project) -> PanelStrips:
    """The wing panel's strips at the project panel weight, centred on themselves.

    At the 50 % chord, where WINGINER models the panel mass CG. Centred, because
    the shape and the item data base disagree about the station (ga6's wing row
    sits at x 97.87 while the 50 % chord line runs 78-95) and the item is right.
    """
    wm, geometry = project.wing_mass, project.geometry
    geom = geometry.by_name(wm.surface) if wm is not None and geometry is not None else None
    if wm is None or geom is None:
        raise MissingInputError(
            "spreading the wing panel mass needs 'wing_mass' and its surface in 'geometry'")
    s = panel_shape(geom, wm, *wing_plane(project, wm.surface), panel_weight(project))
    panel = math.fsum(s.w)
    rows = [(i, w) for i, w in enumerate(s.w) if w]
    if not rows or not panel:
        return PanelStrips([], 0.0)
    x_c, z_c = panel_centroid(s)
    return PanelStrips([(s.c50x[i] - x_c, s.ye[i], s.z[i] - z_c, w, s.chord[i])
                        for i, w in rows], 2.0 * panel)


def panel_centroid(s: PanelShape) -> Tuple[float, float]:
    """``(x, z)`` of the panel shape's own mass centre, on its 50 % chord line."""
    panel = math.fsum(s.w)
    if not panel:
        raise MissingInputError(
            "the wing mass model integrates no panel mass "
            "(wing_mass.panel_weight_override_lb = 0), so its panel has no centre")
    return (math.fsum(w * x for w, x in zip(s.w, s.c50x)) / panel,
            math.fsum(w * z for w, z in zip(s.w, s.z)) / panel)


def panel_mass_offset(items: Sequence[MassItem], project: Project,
                      s: PanelShape) -> Tuple[float, float]:
    """``(dx, dz)`` from WINGINER's 50 % chord line to where ``items`` put the panel.

    The balanced set centres each ``WING`` ``PANEL`` row's strips on the row's own
    CG (:func:`_spread_panel`), because the item owns where the mass is (design
    note 86 D-86.5). The wing chain carries one panel per mass state, so its line
    is the same strips moved to the rows' common CG, which is statically the same
    set: every row has the one shape. This is the one owner of that move, so the
    wing files and the deck's cards put the panel in one place (#508).

    ``(0, 0)`` -- the manual's line, Reference 1 Ch 13 p. 91 -- when the state
    carries no panel row to state a position, or the shape has no mass to move.
    """
    rows = [it for it in wing_parts(items, project, WingCarriage.PANEL) if it.weight_lb]
    weight = math.fsum(it.weight_lb for it in rows)
    if not weight or not math.fsum(s.w):
        return (0.0, 0.0)
    x_c, z_c = panel_centroid(s)
    return (math.fsum(it.weight_lb * it.x for it in rows) / weight - x_c,
            math.fsum(it.weight_lb * it.z for it in rows) / weight - z_c)


def _strip_inertia(weight_lb: float, chord: float) -> SelfInertia:
    """A uniform chordwise line of mass about its own centre: nothing about the
    chord line, ``w c^2/12`` about both axes across it."""
    own = weight_lb * chord * chord / 12.0
    return SelfInertia(0.0, own, own)


def _spread_panel(it: MassItem, shape: PanelStrips) -> List[PlacedMass]:
    if shape.both_sides_lb <= 0.0:
        # The partition gate (review F-C5): the body set leaves this row out
        # because the wing carries it, so an empty shape would delete it.
        raise MissingInputError(
            f"'{it.name}' ({it.weight_lb:.0f} lb) is a WING-tagged PANEL row "
            "but the wing mass model integrates no panel mass "
            "(wing_mass.panel_weight_override_lb = 0): there is no spanwise "
            "shape to distribute it over. Clear the override to derive the "
            "panel from the items, or retag the row POINT or onto a component "
            "the fuselage beam carries")
    scale = it.weight_lb / shape.both_sides_lb
    return [PlacedMass(it.x + dx, sign * y, it.z + dz, w * scale,
                       WING_INERTIA_SOURCE, side, it.name, _strip_inertia(w * scale, chord))
            for sign, side in ((1.0, "R"), (-1.0, "L"))
            for dx, y, dz, w, chord in shape.strips]


def _wing_point(it: MassItem) -> List[PlacedMass]:
    sides = ((1.0, "R" if it.y > 0.0 else "L"),) if it.y else ((0.5, "R"), (0.5, "L"))
    return [PlacedMass(it.x, it.y, it.z, k * it.weight_lb, WING_INERTIA_SOURCE, side, it.name,
                       SelfInertia(k * it.ixx, k * it.iyy, k * it.izz))
            for k, side in sides]


class TailStrips(NamedTuple):
    """One tail surface as ``(dx, ds, fraction, chord)`` per strip of one half (the
    whole fin), ``dx`` and ``ds`` from the half's own centroid; ``s_bar`` is that
    centroid's span station and ``span`` the half's tip. ``root_z`` is the fin root's
    waterline, ``None`` when it is not known (h-tail, or assumed). The fractions sum to 1."""

    strips: List[Tuple[float, float, float, float]]
    s_bar: float
    span: float
    root_z: Optional[float] = None


def tail_strips(project: Project, component: MassComponent) -> Optional[TailStrips]:
    """The surface's mass shape by strip area, or ``None`` with no planform."""
    planform = resolve_tail_planform(project, _TAIL_SURFACES[component][0])
    if planform is None:
        return None
    rows = [(planform.x_at(s, 0.50), s, planform.chord(s) * ds, planform.chord(s))
            for s, ds in strip_spans(planform)]
    area = math.fsum(a for _, _, a, _ in rows)
    if area <= 0.0:
        return None
    x_c = math.fsum(x * a for x, _, a, _ in rows) / area
    s_c = math.fsum(s * a for _, s, a, _ in rows) / area
    return TailStrips([(x - x_c, s - s_c, a / area, c) for x, s, a, c in rows], s_c, planform.span,
                      planform.root_z if component is MassComponent.VTAIL
                      and not planform.root_z_assumed else None)


#: How far along the span a tail row's CG may sit from the surface's centroid of
#: area and still be the surface, as a fraction of its span (one side's, for the
#: h-tail). A modelling limit, not a sourced figure: real surface rows sit within
#: 0.16 (the Baron's fin), and a fitting or tip balance beyond 0.35. Independent of
#: the strip count, so refining the mesh never changes what a row is.
SPREAD_BAND = 0.20


def _one_sided(it: MassItem) -> bool:
    """Off the centreline by more than a hand entry's half-inch: one side's mass."""
    return abs(it.y) > MIRROR_POSITION_TOL


def _why_a_point(it: MassItem, component: MassComponent, shape: Optional[TailStrips]) -> str:
    """Why a tail row is carried as a point, or ``""`` when it is spread."""
    if shape is None:
        return "on the body: no tail planform is entered"
    if not it.weight_lb:
        return "on the tail: it has an inertia and no weight to spread"
    if carriage_of(it, component) is WingCarriage.POINT:
        return "on the tail: its carriage is POINT"
    if component is MassComponent.VTAIL:
        # default: a fin with no entered root height has no offset to state
        off = 0.0 if shape.root_z is None else it.z - shape.root_z - shape.s_bar
    else:
        off = abs(it.y) - shape.s_bar if _one_sided(it) else 0.0
    if abs(off) > SPREAD_BAND * shape.span:
        return ("on the tail: its CG is too far along the span from the surface's "
                "centroid to be the surface's own mass")
    return ""


def _tail_point(it: MassItem, component: MassComponent) -> PlacedMass:
    side = ("R" if it.y > 0.0 else "L") if component is MassComponent.HTAIL and it.y else "C"
    return PlacedMass(it.x, it.y, it.z, it.weight_lb, _TAIL_SURFACES[component][1], side,
                      it.name, SelfInertia(it.ixx, it.iyy, it.izz))


def _spread_tail(it: MassItem, component: MassComponent, shape: TailStrips) -> List[PlacedMass]:
    source = _TAIL_SURFACES[component][1]
    if component is MassComponent.VTAIL:
        halves = [(0.0, 0.0, 1.0, "C")]                    # the span is z
    elif _one_sided(it):
        halves = [(math.copysign(1.0, it.y), it.y, 1.0, "R" if it.y > 0.0 else "L")]
    else:                                       # both halves, about the row's own y
        halves = [(1.0, it.y + shape.s_bar, 0.5, "R"), (-1.0, it.y - shape.s_bar, 0.5, "L")]
    out: List[PlacedMass] = []
    for sign, y_c, share, side in halves:
        for dx, ds, fraction, chord in shape.strips:
            w = it.weight_lb * share * fraction
            y, z = ((it.y, it.z + ds) if component is MassComponent.VTAIL
                    else (y_c + sign * ds, it.z))
            out.append(PlacedMass(it.x + dx, y, z, w, source, side, it.name,
                                  _strip_inertia(w, chord)))
    return out


def _spread_body(it: MassItem, project: Project) -> List[PlacedMass]:
    return [PlacedMass(x, it.y, it.z, w, BODY_INERTIA_SOURCE, "C", it.name,
                       SelfInertia(it.ixx * w / it.weight_lb, 0.0, 0.0))
            for x, w in fuselage_strips(it, project)]


def _spread_tank(it: MassItem, tank: FuelTank, project: Project) -> List[PlacedMass]:
    strips = tank_strips(tank, project)
    if tank.carrier is MassComponent.FUSELAGE:
        return [PlacedMass(s.x, it.y, it.z, s.fraction * it.weight_lb, BODY_INERTIA_SOURCE, "C",
                           it.name, SelfInertia(it.ixx * s.fraction, 0.0, 0.0)) for s in strips]
    sides = ([(math.copysign(1.0, it.y), 1.0)] if it.y else [(1.0, 0.5), (-1.0, 0.5)])
    return [PlacedMass(s.x, sign * s.y, it.z, share * s.fraction * it.weight_lb,
                       WING_INERTIA_SOURCE, "R" if sign > 0.0 else "L", it.name,
                       _strip_inertia(share * s.fraction * it.weight_lb, s.width))
            for sign, share in sides for s in strips]


def unspread_tail_rows(items: Sequence[MassItem], project: Project) -> List[Tuple[MassItem, str]]:
    """The tail rows carried as points, each with where and why."""
    rows = [(it, component_of(it, project)) for it in reacted_parts(items, project)]
    shapes = {c: tail_strips(project, c) for c in _TAIL_SURFACES
              if any(comp is c for _, comp in rows)}
    whys = [(it, _why_a_point(it, comp, shapes[comp])) for it, comp in rows
            if comp in shapes and (it.weight_lb or it.ixx or it.iyy or it.izz)]
    return [(it, why) for it, why in whys if why]


def place_rows(items: Sequence[MassItem], project: Project,
               shape: Optional[PanelStrips] = None) -> List[PlacedMass]:
    """``items`` as the masses the model carries, full span, in row order.

    Each row is placed on its own, so a loading's set is the sum of its rows'
    sets -- which is what lets the deck write a row as one mass increment.
    ``shape`` is the caller's already-built :func:`panel_strips`; without it the
    shape is built once here, and only if a row needs it.
    """
    out: List[PlacedMass] = []
    tails: Dict[MassComponent, Optional[TailStrips]] = {}
    for it in reacted_parts(items, project):
        component = component_of(it, project)
        tank = tank_of(it, project)
        if tank is not None:
            if it.weight_lb:
                out += _spread_tank(it, tank, project)
            continue
        if component is MassComponent.WING:
            if carriage_of(it, component) is WingCarriage.POINT:
                out += _wing_point(it)
            elif it.weight_lb:
                shape = shape if shape is not None else panel_strips(project)
                out += _spread_panel(it, shape)
            continue
        if is_spread_on_body(it, project):
            out += _spread_body(it, project)
            continue
        if component in _TAIL_SURFACES and component not in tails:
            tails[component] = tail_strips(project, component)
        tail = tails.get(component)
        if tail is None:
            out.append(PlacedMass(it.x, it.y, it.z, it.weight_lb, BODY_INERTIA_SOURCE,
                                  "C", it.name, SelfInertia(it.ixx, it.iyy, it.izz)))
        elif not (it.weight_lb or it.ixx or it.iyy or it.izz):
            continue                                    # a blank row is no mass
        elif _why_a_point(it, component, tail):
            out.append(_tail_point(it, component))
        else:
            out += _spread_tail(it, component, tail)
    return out


def starboard_wing(items: Sequence[MassItem], project: Project,
                   shape: Optional[PanelStrips] = None) -> List[PlacedMass]:
    """The starboard half of the wing's masses, for a caller that mirrors it.

    Refuses a wing that is not laterally symmetric
    (:class:`~sloads.mass_distribution.WingAsymmetric`). A pair entered within
    the mirror tolerance (0.5 in) but not exactly is carried by such a caller at
    the starboard row's station; :func:`place_rows` keeps each where it is
    entered.
    """
    half_span(items, project)
    return [m for m in place_rows(items, project, shape)
            if m.source == WING_INERTIA_SOURCE and m.side == "R"]


class MassProperties(NamedTuple):
    """Weight (lb), CG (in, airplane axes) and the tensor about it (lb-in^2)."""

    weight_lb: float
    cg: Tuple[float, float, float]
    tensor: InertiaTensor


def mass_properties(masses: Sequence[PlacedMass]) -> MassProperties:
    """The rigid-body properties of a placed set, about its own centroid."""
    w = math.fsum(m.weight_lb for m in masses)
    if not w:
        return MassProperties(0.0, (0.0, 0.0, 0.0), InertiaTensor())
    cx = math.fsum(m.weight_lb * m.x for m in masses) / w
    cy = math.fsum(m.weight_lb * m.y for m in masses) / w
    cz = math.fsum(m.weight_lb * m.z for m in masses) / w
    return MassProperties(w, (cx, cy, cz), inertia_tensor(
        [PointMass(m.weight_lb, m.x - cx, m.y - cy, m.z - cz) for m in masses],
        [m.inertia for m in masses]))


__all__ = [
    "BODY_INERTIA_SOURCE",
    "HTAIL_INERTIA_SOURCE",
    "INERTIA_SOURCES",
    "VTAIL_INERTIA_SOURCE",
    "WING_INERTIA_SOURCE",
    "MassProperties",
    "PanelStrips",
    "PlacedMass",
    "TailStrips",
    "mass_properties",
    "panel_centroid",
    "panel_mass_offset",
    "panel_strips",
    "place_rows",
    "starboard_wing",
    "tail_strips",
    "unspread_tail_rows",
]
