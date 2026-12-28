"""The distributed mass model on the LRA beam's own grids, as ``CONM2`` cards.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), D-86.3 and
D-86.4. Conventions: ``docs/10_standard/CONVENTIONS.md``.

The companion of the LRA beam model deck: include it and the beam has mass, so
normal modes and flutter can be run on it. Two things make it the mass the loads
were computed with rather than a second mass model:

* the masses are :func:`sloads.mass_points.place_rows`', which the balanced
  cases read;
* each is tied to the node its inertia load is applied at, by the LRA
  transfer's own routing (``_member_key`` and ``nearest_node``), with an exact
  offset. No grid and no ``RBE2`` is added.

The item-CG deck (:mod:`~sloads.export.mass_cards`) stays beside it: one card per
weight row at its own CG, the independent check of the data base. This module
reuses its card forms, its MSC mass combinations (note 81) and its choice of
increments; what differs is the base (the operating empty weight here) and that
one row may be many cards.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, NamedTuple, Sequence, Tuple

from ..fuel_tanks import assumed_tanks, untanked_fuel, weight_rows
from ..mass_distribution import (
    CaseLoading,
    component_of,
    derive_case_loadings,
    is_spread_on_body,
    oew_items,
    reacted_parts,
    wing_parts,
)
from ..mass_points import PlacedMass, mass_properties, panel_strips, place_rows, unspread_tail_rows
from ..models import BalancedLoad, MassComponent, MassItem, Project, WingCarriage
from ..units import DeliverableUnits, UnitSystem
from .bands import band
from .coordinates import to_grid
from .deck_format import comment, fmt, fmt3, solver_units, stamped
from .lra_model import LraModel, LraNode, _member_key, build_lra_model, nearest_node
from .mass_cards import (
    MassIncrement,
    checked_mass_units,
    conm2_lines,
    loading_caption,
    mass_increments,
    massid_line,
    massset_lines,
)

_BASE_BAND = band("lra-mass-base")
_INCREMENT_BAND = band("lra-mass-increment")


@dataclass(frozen=True)
class TiedMass:
    """One ``CONM2``: a placed mass, and the LRA node that carries it."""

    eid: int
    node: LraNode
    mass: PlacedMass

    @property
    def offset(self) -> Tuple[float, float, float]:
        """From the node to the mass, airplane axes (in)."""
        x, y, z = self.node.pos
        return (self.mass.x - x, self.mass.y - y, self.mass.z - z)


class MassSection(NamedTuple):
    """One mass increment: the item, its cards, and its ``MASSID`` -- the EID of
    its first card, so an id in the file still names one thing."""

    increment: MassIncrement
    cards: List[TiedMass]

    @property
    def section_id(self) -> int:
        return self.cards[0].eid


class LraMass(NamedTuple):
    """The deck's content before units and text."""

    base_rows: List[MassItem]
    base: List[TiedMass]
    sections: List[MassSection]
    loadings: List[CaseLoading]

    def sections_of(self, index: int) -> List[MassSection]:
        """The increments the ``index``-th payload case's ``MASSSET`` names."""
        return [s for s in self.sections
                if s.increment.aboard(self.loadings[index], index)]


def tie(mass: PlacedMass, model: LraModel) -> LraNode:
    """The node ``mass``'s inertia load is applied at, asked of the LRA transfer."""
    load = BalancedLoad(x=mass.x, y=mass.y, z=mass.z, weight_lb=mass.weight_lb,
                        source=mass.source, side=mass.side)
    return nearest_node(model.members[_member_key(load, model.members)],
                        (mass.x, mass.y, mass.z))


def _massive(it: MassItem) -> bool:
    """Is there anything on the card? A row of no weight and no inertia is not one."""
    return any((it.weight_lb, it.ixx, it.iyy, it.izz))


def build_lra_mass(project: Project) -> LraMass:
    """Every card of the deck. Raises ``LraRefusal`` where the beam model does,
    and ``ValueError`` when the data base has no operating empty weight."""
    model = build_lra_model(project)
    items = weight_rows(project)
    base_rows = oew_items(project, items).kept
    if not base_rows:
        raise ValueError(
            "Project has no empty or minimum-flight-weight rows in "
            "'weight.items' to export as the operating empty weight")
    loadings = [ld for ld in derive_case_loadings(project, rows=items) if ld.derivable]
    increments = [inc for inc in mass_increments(items, base_rows, loadings)
                  if _massive(inc.item)]
    rows = [*base_rows, *(inc.item for inc in increments)]
    # Built once for the whole deck: the shape is the project's, not a row's.
    shape = (panel_strips(project)
             if any(wing_parts([it], project, WingCarriage.PANEL) for it in rows)
             else None)

    def cards(eid_band, start: int, placed: Sequence[PlacedMass]) -> List[TiedMass]:
        return [TiedMass(eid_band.allocate(start + i), tie(m, model), m)
                for i, m in enumerate(placed)]

    base = cards(_BASE_BAND, 0, place_rows([it for it in base_rows if _massive(it)], project, shape))
    sections: List[MassSection] = []
    used = 0
    for inc in increments:
        tied = cards(_INCREMENT_BAND, used, place_rows([inc.item], project, shape))
        if not tied:
            continue        # a weightless spread row: its inertia is the spread's, so nothing
        used += len(tied)
        sections.append(MassSection(inc, tied))
    return LraMass(base_rows, base, sections, loadings)


def _card_lines(card: TiedMass, u: DeliverableUnits) -> List[str]:
    return conm2_lines(card.eid, card.node.gid, card.mass.weight_lb,
                       card.mass.inertia, card.offset, u)


def _properties_lines(masses: Sequence[PlacedMass], u: DeliverableUnits) -> List[str]:
    """What a reader's own weight recovery should print, in the deck's units."""
    p = mass_properties(masses)
    k = u.mass_inertia.factor
    return [f"$   check: mass {fmt(p.weight_lb * u.mass.factor)}; CG "
            f"{fmt3(*to_grid(*p.cg, units=u))}",
            f"$     about the CG: Ixx {fmt(p.tensor.ixx * k)}, "
            f"Iyy {fmt(p.tensor.iyy * k)}, Izz {fmt(p.tensor.izz * k)}"]


def _names(rows: Sequence[MassItem]) -> str:
    return "; ".join(dict.fromkeys(it.name for it in rows)) or "none"


def _header(project: Project, deck: LraMass, u: DeliverableUnits) -> List[str]:
    rows = [*deck.base_rows, *(s.increment.item for s in deck.sections)]
    # A tank's fuel is a point to WINGINER's panel and spread here: it has its own line.
    wing_points = [it for it in wing_parts(rows, project, WingCarriage.POINT) if not it.tank.strip()]
    bare = unspread_tail_rows(rows, project)
    points = [it for it, _ in bare]
    tail = [it for it in reacted_parts(rows, project)
            if component_of(it, project) in (MassComponent.HTAIL, MassComponent.VTAIL)
            and it not in points]
    skipped = [ld for ld in derive_case_loadings(project) if not ld.derivable]
    lines = ["$ ======================================= SLOADS LRA DISTRIBUTED MASS"]
    lines += comment(
        "CONM2 mass on the grids of the LRA beam model deck (.lra_model.bdf): "
        "these are the masses the balanced cases accelerate, each tied by an "
        "offset to the grid its inertia load is applied at. (A left/right pair "
        "entered up to 0.5 in off its mirror image is kept as entered here; the "
        "balanced cases mirror the right-hand row.) This file defines "
        "no GRID, so it is read only together with that deck, in the same unit "
        "system.")
    lines += comment(
        "The base mass is the OPERATING EMPTY WEIGHT: no payload and no usable "
        "fuel. Everything else is a mass increment in its own BEGIN MASSID "
        "section. A run that names no MASSSET is the empty airplane; put "
        "MASSSET = n in case control for a payload case below (MSC Nastran mass "
        "combinations). Check that your solver honours MASSSET in the solution "
        "you run.")
    lines += comment(
        "INCLUDE THIS FILE LAST, after the beam deck's bulk data and before "
        "ENDDATA: anything after a BEGIN MASSID line belongs to that section.")
    lines += comment(
        "DO NOT accelerate this mass together with the beam deck's FORCE and "
        "MOMENT cards: those are the TOTAL applied load and already contain "
        "inertia. Do not add a material density: the beam's structure is in "
        "these cards.")
    lines += [f"$ Mass in {u.mass.label}; inertia in {u.mass_inertia.label}; "
              f"offsets in {u.length.label}, airplane axes (x aft, y right, z up)."]
    lines += comment(
        "SPREAD along the wing (WINGINER's tapered area density at the 50 % "
        "chord, both sides, centred on the row's own CG): "
        + _names(wing_parts(rows, project, WingCarriage.PANEL)) + ".")
    lines += comment(
        "SPREAD along the tail surfaces (by strip area at the 50 % chord, "
        "centred on the row's own CG): " + _names(tail) + ".")
    lines += comment(
        "SPREAD along the fuselage (by body outline size, tilted fore or aft so the "
        "row's own CG is kept; a modelling assumption, not a cited method): "
        + _names([it for it in reacted_parts(rows, project)
                  if is_spread_on_body(it, project)]) + ".")
    lines += comment(
        "SPREAD along fuel tanks (a wing tank by chord squared between its ends, a body "
        "tank evenly; at the row's waterline): "
        + _names([it for it in rows if it.tank.strip()]) + "."
        + ("" if not assumed_tanks(rows, project) else
           " Tank extents ASSUMED, not the airplane's own data: "
           + ", ".join(assumed_tanks(rows, project)) + ".")
        + " Fuel that names no tank, carried as a point: " + _names(untanked_fuel(rows)) + ".")
    lines += comment(
        "A wing or tail spread card carries w c^2/12 in pitch and in yaw, a uniform chordwise "
        "line of mass; the row's entered inertia is dropped because the spread "
        "represents it. A fuselage spread card carries its share of the row's entered "
        "roll inertia only, for the same reason.")
    lines += comment(
        "POINTS on the wing at their own stations, with their entered inertia: "
        + _names(wing_points) + ".")
    if bare:
        lines += comment(
            "Tail rows carried as POINTS, not spread: "
            + "; ".join(dict.fromkeys(f"{it.name} ({why})" for it, why in bare)) + ".")
    lines += comment(
        "Every other row is a point on the fuselage beam at its own CG with its "
        "entered inertia.")
    lines += comment(
        "A mass with no entered inertia has none here, so the assembled mass "
        "matrix is singular in rotation; the eigensolver must condense that.")
    lines += comment("Minimum-flight-weight and empty rows in the base: "
                     + _names(deck.base_rows) + ".")
    if skipped:
        lines += ["$ Payload cases NOT exported (not loadings this database can produce):"]
        for ld in skipped:
            lines += comment(f"  {ld.name} -- {ld.note}")
    return lines


def lra_mass_fragment(project: Project, *,
                      header_comment: str = "",
                      system: UnitSystem = UnitSystem.IMPERIAL) -> str:
    """``CONM2`` + ``MASSSET`` bulk data on the LRA deck's grids."""
    u = checked_mass_units(solver_units(system))
    deck = build_lra_mass(project)
    out = _header(project, deck, u)
    out += ["$ ----------------------------------- BASE MASS (operating empty weight)",
            *_properties_lines([c.mass for c in deck.base], u)]
    out += [line for c in deck.base for line in _card_lines(c, u)]
    out += ["$ ------------------------------------------ PAYLOAD CASES (combinations)"]
    for i, loading in enumerate(deck.loadings):
        aboard = deck.sections_of(i)
        out += ["$", loading_caption(loading, u.system),
                *_properties_lines([c.mass for c in deck.base]
                                   + [c.mass for s in aboard for c in s.cards], u),
                *massset_lines(i, [s.section_id for s in aboard])]
    out += ["$ ------------------------------------- MASS INCREMENTS (nothing may follow)"]
    for s in deck.sections:
        out += [massid_line(s.section_id, s.increment.item.name)]
        out += [line for c in s.cards for line in _card_lines(c, u)]
    return stamped(header_comment, "\n".join(out) + "\n")


__all__ = ["LraMass", "MassSection", "TiedMass", "build_lra_mass", "lra_mass_fragment", "tie"]
