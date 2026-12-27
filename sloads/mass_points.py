"""Where each mass is: weight rows in, the masses the airplane model carries out.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), D-86.1.
Conventions: ``docs/10_standard/CONVENTIONS.md``.

A weight row is one point at its own CG. A wing panel is not a point, and the
balanced cases have always spread it. This module is the one place that spread
is made, so the balanced cases and the LRA mass deck carry the *same* masses:
the loads and the mass model a consumer accelerates cannot drift apart.

What is spread, and how:

* a ``WING`` row (or a row's wing-carried part) of ``PANEL`` carriage: over
  WINGINER's spanwise strips at the 50 % chord, both sides, centred on the
  row's own CG. The item owns *where* the mass is, WINGINER owns *how it is
  spread* (decision B-2). A spread row's ``y`` is not read: a left/right pair
  is two rows, each spread over both sides;
* a ``WING`` row of ``POINT`` carriage: at its own station, a centreline row as
  half on each side (the wing is two beams, and neither owns the centreline);
* everything else: a point at its own CG, with its entered self-inertia.

The spread is computed on every read and never written back to
``weight.items`` (D-86.12): stored strips would be a second source.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, NamedTuple, Optional, Sequence, Tuple

from .derived_geometry import wing_plane
from .mass_distribution import assembly_distributes_mass, component_of, half_span, panel_weight, reacted_parts
from .models import MassItem, MissingInputError, Project, WingCarriage
from .rigid_body import InertiaTensor, PointMass, SelfInertia, inertia_tensor
from .wing_panel import panel_shape

#: The ``source`` a placed mass -- and the inertia load it makes -- is known by.
#: The LRA transfer routes on it, so the deck ties a mass to the node its
#: inertia load is applied at.
WING_INERTIA_SOURCE = "wing-inertia"
BODY_INERTIA_SOURCE = "body-inertia"

_NO_INERTIA = SelfInertia()


@dataclass(frozen=True)
class PlacedMass:
    """One mass where the airplane model carries it, in airplane axes (in, lb).

    ``inertia`` is what the mass resists about its own centre (lb-in^2); a
    spread mass has none, because the spread represents it. ``source`` and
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
    """WINGINER's panel as ``(dx, y, dz, weight)`` per starboard strip, ``dx`` and
    ``dz`` from the panel's own centroid, and the weight of both sides."""

    strips: List[Tuple[float, float, float, float]]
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
    x_c = math.fsum(w * s.c50x[i] for i, w in rows) / panel
    z_c = math.fsum(w * s.z[i] for i, w in rows) / panel
    return PanelStrips([(s.c50x[i] - x_c, s.ye[i], s.z[i] - z_c, w) for i, w in rows],
                       2.0 * panel)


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
                       WING_INERTIA_SOURCE, side, it.name)
            for sign, side in ((1.0, "R"), (-1.0, "L"))
            for dx, y, dz, w in shape.strips]


def _wing_point(it: MassItem) -> List[PlacedMass]:
    # The row's own inertia is not carried, as the balanced cases never have
    # (the component is asked, not the row). Design note 86 step 3 owns that.
    sides = ((it.weight_lb, "R" if it.y > 0.0 else "L"),) if it.y else \
        ((0.5 * it.weight_lb, "R"), (0.5 * it.weight_lb, "L"))
    return [PlacedMass(it.x, it.y, it.z, w, WING_INERTIA_SOURCE, side, it.name)
            for w, side in sides]


def place_rows(items: Sequence[MassItem], project: Project,
               shape: Optional[PanelStrips] = None) -> List[PlacedMass]:
    """``items`` as the masses the model carries, full span, in row order.

    Each row is placed on its own, so a loading's set is the sum of its rows'
    sets -- which is what lets the deck write a row as one mass increment.
    ``shape`` is the caller's already-built :func:`panel_strips`; without it the
    shape is built once here, and only if a row needs it.
    """
    out: List[PlacedMass] = []
    for it in reacted_parts(items, project):
        if not assembly_distributes_mass(component_of(it, project)):
            out.append(PlacedMass(it.x, it.y, it.z, it.weight_lb, BODY_INERTIA_SOURCE,
                                  "C", it.name, SelfInertia(it.ixx, it.iyy, it.izz)))
        elif it.carriage == WingCarriage.POINT:
            out += _wing_point(it)
        elif it.weight_lb:
            shape = shape if shape is not None else panel_strips(project)
            out += _spread_panel(it, shape)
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
    "WING_INERTIA_SOURCE",
    "MassProperties",
    "PanelStrips",
    "PlacedMass",
    "mass_properties",
    "panel_strips",
    "place_rows",
    "starboard_wing",
]
