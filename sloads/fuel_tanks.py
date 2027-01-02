"""Where a fuel tank starts and ends, and how the fuel sits in it.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), D-86.14 to
D-86.17. Conventions: ``docs/10_standard/CONVENTIONS.md``.

A tank is geometry (``geometry.tanks``) and a fuel row names one
(``MassItem.tank``), so one tank's trapped, reserve and mission rows share one
extent. The tank then gives the row its ``x`` and ``y``, in the weight and CG as
well as in the loads; the row keeps its own waterline (note 86 Q6, Q9). A fuel row
that names no tank stays a point where it was entered: no extent is ever assumed.

* **Wing tank.** Fuel per inch of span is proportional to the chord squared between
  the tank's ends, at the middle of its chord fractions. The section of a tank of
  constant thickness ratio and chord fractions grows as the chord squared: that is
  geometry, and the constancy of the ratio is an **assumption** (note 86 Q8).
* **Body tank.** Fuel is uniform between its two stations.

Fuel aboard scales the whole tank, so its CG does not move with quantity, and no
dihedral is taken: the first, simple model (Q6, Q7).

It sits below :mod:`sloads.mass_distribution`, whose every reader of a row's
position goes through :func:`weight_rows`.
"""

from __future__ import annotations

import dataclasses
import math
from functools import lru_cache
from typing import List, NamedTuple, Optional, Sequence, Tuple

from .derived_geometry import require_integrable_planform
from .models import REFUSALS, FuelTank, MassComponent, MassItem, Project, SurfaceInput, same_name
from .resolution import resolved

#: Strips along a tank: each at its own centroid, so a tank's weight and CG are exact
#: at any count, and at 24 its spanwise inertia is within 0.2 % of the band's.
TANK_STRIPS = 24


class TankStrip(NamedTuple):
    """One strip of one side's tank: its centroid (``y`` outboard, 0 for a body
    tank), its share of that side's fuel, its length along the tank and its width
    across it (0 for a body tank)."""

    x: float
    y: float
    fraction: float
    length: float
    width: float


def _refuse(tank: FuelTank, why: str) -> ValueError:
    return ValueError(f"fuel tank '{tank.name}' (geometry.tanks): {why}")


def _wing_surface(tank: FuelTank, project: Project) -> SurfaceInput:
    name = project.wing_mass.surface if project.wing_mass is not None else "wing"
    surface = project.geometry.by_name(name) if project.geometry is not None else None
    if surface is None:
        raise _refuse(tank, f"it is a wing tank and the geometry has no '{name}' surface")
    require_integrable_planform(surface)
    return surface


def _wing_strips(tank: FuelTank, project: Project) -> List[TankStrip]:
    surface = _wing_surface(tank, project)
    y0, y1 = tank.inboard_y_in, tank.outboard_y_in
    root, tip = surface.leading_edge[0][1], surface.leading_edge[-1][1]
    if not y0 < y1:
        raise _refuse(tank, "its inboard butt line is not inside its outboard one")
    if y0 < root or y1 > tip:
        raise _refuse(tank, "an end is off the wing")
    front, rear = tank.front_chord_frac, tank.rear_chord_frac
    if not 0.0 <= front < rear <= 1.0:
        raise _refuse(tank, "its chord fractions must run front to rear between 0 and 1")

    strips = _chord_squared_strips(tuple((x, y) for x, y in surface.leading_edge),
                                   tuple((x, y) for x, y in surface.trailing_edge),
                                   y0, y1, front, rear)
    if not strips:
        raise _refuse(tank, "the wing has no chord between its ends")
    return list(strips)


@lru_cache(maxsize=64)
def _chord_squared_strips(leading: Tuple[Tuple[float, float], ...],
                          trailing: Tuple[Tuple[float, float], ...], y0: float, y1: float,
                          front: float, rear: float) -> Tuple[TankStrip, ...]:
    """The strips from the numbers alone, so a run that folds the same tank into
    every case works them once. Empty when there is no chord to hold fuel."""
    from .modules.wing_geometry import interp_x

    def chord_and_x(y: float) -> Tuple[float, float]:
        le = interp_x(leading, y)
        chord = interp_x(trailing, y) - le
        return chord, le + 0.5 * (front + rear) * chord

    kinks = sorted({y for _, y in (*leading, *trailing) if y0 < y < y1})
    step = (y1 - y0) / TANK_STRIPS
    raw: List[Tuple[float, float, float, float]] = []
    for i in range(TANK_STRIPS):
        a, b = y0 + i * step, (y1 if i == TANK_STRIPS - 1 else y0 + (i + 1) * step)
        edges = [a, *(k for k in kinks if a < k < b), b]
        w = wx = wy = 0.0
        for lo, hi in zip(edges, edges[1:]):
            # The chord is linear here, so Simpson's rule is exact for all three.
            for y, k in ((lo, 1.0), (0.5 * (lo + hi), 4.0), (hi, 1.0)):
                chord, x = chord_and_x(y)
                share = k * (hi - lo) / 6.0 * chord * chord
                w, wx, wy = w + share, wx + share * x, wy + share * y
        if w > 0.0:
            raw.append((wx / w, wy / w, w, b - a))
    total = math.fsum(r[2] for r in raw)
    if total <= 0.0:
        return ()
    return tuple(TankStrip(x, y, w / total, dy, (rear - front) * chord_and_x(y)[0])
                 for x, y, w, dy in raw)


def _body_strips(tank: FuelTank, project: Project) -> List[TankStrip]:
    fwd, aft = tank.forward_x_in, tank.aft_x_in
    if not fwd < aft:
        raise _refuse(tank, "its forward station is not ahead of its aft one")
    fuselage = project.geometry.fuselage if project.geometry is not None else None
    sections = [s.x for s in fuselage.sections] if fuselage is not None else []
    if sections and (fwd < min(sections) or aft > max(sections)):
        raise _refuse(tank, "an end is off the body outline")
    step = (aft - fwd) / TANK_STRIPS
    return [TankStrip(fwd + (i + 0.5) * step, 0.0, 1.0 / TANK_STRIPS, step, 0.0)
            for i in range(TANK_STRIPS)]


def tank_strips(tank: FuelTank, project: Project) -> List[TankStrip]:
    """One side's strips of ``tank`` (all of a body tank). Refuses, naming the tank,
    when its ends or fractions are not on the member that carries it.

    Derived by hand: the ``c^2`` spread along a wing tank is geometry under an
    assumed constant thickness ratio, and the uniform body tank an assumption
    (theory manual chapter 10, *Fuel in its tank*); no printed source.
    """
    if tank.carrier is MassComponent.WING:
        return _wing_strips(tank, project)
    if tank.carrier is MassComponent.FUSELAGE:
        return _body_strips(tank, project)
    raise _refuse(tank, "its carrier must be the wing or the fuselage")


def tank_centroid(tank: FuelTank, project: Project) -> Tuple[float, float]:
    """``(x, y)`` of one side's fuel."""
    strips = tank_strips(tank, project)
    return (math.fsum(s.fraction * s.x for s in strips), math.fsum(s.fraction * s.y for s in strips))


def _own_inertia(tank: FuelTank, it: MassItem, project: Project) -> Tuple[float, float, float]:
    """What the fuel of ``it`` resists about its own CG, lb-in^2, from lying along the tank.

    Without it a row moved to the tank's centroid would weigh right and turn too easily:
    the ATR's wing fuel is 19 % of its own yaw inertia this way. A centreline wing row is
    both sides, so its two halves stand ``y`` off the centre. As every spread row, the
    entered pitch and yaw inertia is dropped for the spread's, and a body tank keeps its
    entered roll (note 86 D-86.8 and the ruling on #486).
    """
    strips = tank_strips(tank, project)
    x, y = tank_centroid(tank, project)
    if tank.carrier is MassComponent.WING and not it.y:
        y = 0.0
    along_x = math.fsum(s.fraction * ((s.x - x) ** 2 + s.width ** 2 / 12.0) for s in strips)
    along_y = math.fsum(s.fraction * (s.y - y) ** 2 for s in strips)
    w = it.weight_lb
    roll = w * along_y if tank.carrier is MassComponent.WING else it.ixx
    return roll, w * along_x, w * (along_x + along_y)


def tank_of(it: MassItem, project: Project) -> Optional[FuelTank]:
    """The tank ``it`` names, or ``None``. Refuses, naming the row, a name no tank has
    and a tank on another member than the row's."""
    if not it.tank.strip():
        return None
    tanks = [t for t in (project.geometry.tanks if project.geometry is not None else [])
             if same_name(t.name, it.tank)]
    if len(tanks) != 1:
        raise ValueError(f"weight row '{it.name}' names tank '{it.tank}', and geometry.tanks has "
                         f"{'no' if not tanks else 'more than one'} tank of that name")
    if it.component is not tanks[0].carrier or it.wing_fraction:
        raise ValueError(
            f"weight row '{it.name}' names tank '{it.tank}', which the {tanks[0].carrier.value} "
            f"carries: tag the row's component '{tanks[0].carrier.value}' and leave its "
            "wing_fraction at 0")
    return tanks[0]


def part_full(it: MassItem, fraction: float) -> MassItem:
    """``it`` at ``fraction`` of its weight. Fuel in a tank keeps its shape as it burns
    (D-86.16), so its inertia goes with its weight; any other row's inertia is what was
    entered and is left as entered."""
    k = fraction if it.tank.strip() else 1.0
    return dataclasses.replace(it, weight_lb=it.weight_lb * fraction,
                               ixx=it.ixx * k, iyy=it.iyy * k, izz=it.izz * k)


def placed_rows(items: Sequence[MassItem], project: Project) -> List[MassItem]:
    """``items`` with each row that names a tank at the tank's ``x`` and ``y``, with the
    inertia of fuel lying along it (:func:`_own_inertia`).

    The side is the row's own: a row at a positive butt line is the right tank's, at
    a negative one the left's, and one on the centreline is both, so it stays there.
    Every other row is returned as the same object.
    """
    centroids = {}
    out: List[MassItem] = []
    for it in items:
        tank = tank_of(it, project)
        if tank is None:
            out.append(it)
            continue
        if tank.name not in centroids:
            centroids[tank.name] = tank_centroid(tank, project)
        x, y = centroids[tank.name]
        ixx, iyy, izz = _own_inertia(tank, it, project)
        out.append(dataclasses.replace(it, x=x, y=(math.copysign(y, it.y) if it.y and y else it.y),
                                       ixx=ixx, iyy=iyy, izz=izz))
    return out


def rows_in(tank: FuelTank, items: Sequence[MassItem]) -> List[MassItem]:
    """The rows that name ``tank``. A blank name is no tank's, nor any row's."""
    return [it for it in items if it.tank.strip() and same_name(it.tank, tank.name)]


def weight_rows(project: Project) -> List[MassItem]:
    """The weight data base with every row where its mass is -- **the entry point**.

    ``weight.items`` itself when no row names a tank. Otherwise its tank rows are at
    their tank's CG, and an unusable tank is refused by name: a weight, a CG or a
    load built on the entered station would contradict the tank.
    """
    items = project.weight.items if project.weight is not None else []
    if not any(it.tank.strip() for it in items):
        return items

    def build() -> List[MassItem]:
        require_tanks(project)
        return placed_rows(items, project)
    return list(resolved(project, "fuel_tanks.weight_rows", build))


def tank_faults(project: Project, in_use: bool = False) -> List[str]:
    """Every reason a tank or a row that names one is refused, in words; empty when
    the tanks can be used. ``in_use`` leaves out a tank no row names: no result reads
    it, so a tank still being typed stops nothing."""
    rows = list(project.weight.items) if project.weight is not None else []
    faults: List[str] = []
    for tank in project.geometry.tanks if project.geometry is not None else []:
        if in_use and not rows_in(tank, rows):
            continue
        try:
            tank_strips(tank, project)
        except REFUSALS as exc:
            faults.append(str(exc))
        held = math.fsum(it.weight_lb for it in rows_in(tank, rows))
        if tank.capacity_lb and held > tank.capacity_lb * (1.0 + 1e-9):
            faults.append(str(_refuse(tank, "the weight rows that name it are heavier than its "
                                            "capacity (both sides together)")))
    for it in rows:
        try:
            tank_of(it, project)
        except REFUSALS as exc:
            faults.append(str(exc))
    return faults


def require_tanks(project: Project) -> None:
    """Raise the first of :func:`tank_faults` on a tank in use, if there is one."""
    faults = tank_faults(project, in_use=True)
    if faults:
        raise ValueError(faults[0])


def usable(project: Project) -> Project:
    """``project``, or -- when a tank is refused -- a copy whose rows name no tank.

    For the checks and page tables that must still render while a tank is being
    entered: the fault itself is stated by validation, and every load refuses it.
    """
    if project.weight is None or not tank_faults(project, in_use=True):
        return project
    return dataclasses.replace(project, weight=dataclasses.replace(
        project.weight, items=[dataclasses.replace(it, tank="") for it in project.weight.items]))


def assumed_tanks(items: Sequence[MassItem], project: Project) -> List[str]:
    """The tanks ``items`` name whose ends are marked assumed, once each."""
    tanks = [t for it in items if (t := tank_of(it, project)) is not None and t.extents_assumed]
    return list(dict.fromkeys(t.name for t in tanks))


def untanked_fuel(items: Sequence[MassItem]) -> List[MassItem]:
    """The usable-fuel rows that name no tank, and so are carried as points."""
    return [it for it in items if it.usable_fuel and it.weight_lb and not it.tank.strip()]


__all__ = [
    "TANK_STRIPS", "TankStrip", "assumed_tanks", "part_full", "placed_rows", "require_tanks", "rows_in",
    "tank_centroid",
    "tank_faults", "tank_of", "tank_strips", "untanked_fuel", "usable", "weight_rows",
]
