"""CONM2 / MASSSET mass export -- an *independent* mass model for sbeam.

Plan 12 (``docs/25_notes/32_conm2_mass_export_plan.md``), steps C3/C4,
decisions C-2/C-3/C-6. Conventions: ``docs/10_standard/CONVENTIONS.md``.

Why this exists
---------------
The ``FORCE``/``MOMENT`` deck is the **total** applied load -- aero plus inertia
-- and stays that way; it is the deliverable. But it is also *self-consistent by
construction*: the inertia half is computed by the same code that writes the
cards, so nothing outside sloads can contradict it. There is no printed oracle
for a distributed inertia load, so that half has, until now, been checked only
against itself.

Exporting the mass distribution as ``CONM2`` cards breaks the circularity. sbeam
parses the mass model independently, applies the case acceleration through a
``GRAV`` card, recovers the nodal inertia loads itself, and the two can be
compared. That is a genuine external check on the half of the load set with no
oracle -- and it is precisely the class of error step B1 turned up (two mass
models disagreeing by up to 41 % of the fuselage beam, unnoticed for want of
anything comparing them).

Not double-counting inertia, structurally
-----------------------------------------
The total ``FORCE``/``MOMENT`` set already contains inertia. A deck that applies
those cards *and* accelerates the CONM2 masses counts it twice -- and decision
C-6 is that this is made impossible rather than warned about, because it is the
one error here that produces a *plausible* wrong answer (a heavier airplane, not
a crash). So:

* :func:`conm2_fragment` is the mass model entire -- ``GRID`` + ``CONM2`` +
  ``MASSSET``, self-contained since note 56 D-56.6, every mass on a grid at its
  own CG with a zero offset. Its header says in as many words that it must not
  be applied together with the total load set.
* :func:`mass_check_deck` wraps that fragment in case control and a ``GRAV``
  field, and emits **no** ``FORCE``/``MOMENT`` cards at all. It is read by a
  grid-point weight recovery, **not** by a stiffness solve: the grids are
  unconnected by design, so ``SOL 101`` over them is singular and the header
  says so.

Card syntax is MSC Nastran's (QRG 2024.1; design note 81). A payload case is a
**mass combination**, ``M = S0 * sum(Si * M_IDi)``: the main bulk data is the base
(``ID 0``), each ``BEGIN MASSID`` section is an increment, and a ``MASSSET`` lists
what one case adds. The always-aboard items are the base; every discretionary
item, part-full row and ballast is an increment of its own, numbered by its
``CONM2`` EID.

Units
-----
``CONM2``'s ``M`` is **mass**, and the weight database stores **weight**. The
conversion is the ``mass`` channel added at step C2
(:func:`sloads.units.deliverable_units`), which is the only dimension in the
suite whose Imperial factor is not 1.0 -- see :data:`sloads.units.LB_TO_SLINCH`.
A mass set written with a weight-valued ``M`` is wrong by 386x in a file that
parses cleanly, so :func:`checked_mass_units` refuses a unit set that does not
satisfy ``force / (mass x length) == g``.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

from ..fuel_tanks import weight_rows
from ..mass_distribution import (
    CaseLoading,
    derive_case_loadings,
    oew_items,
)
from ..models import MassItem, MassItemKind, Project
from ..rigid_body import SelfInertia
from ..units import DeliverableUnits, Quantity, UnitSystem, unit_text
from .bands import band
from .coordinates import SBEAM_CID, to_grid
from .deck_format import (
    EXECUTIVE_CONTROL,
    case_text,
    fmt,
    fmt3,
    sf_str,
    solver_units,
    stamped,
)

# --------------------------------------------------------------------------- #
# EID / SID bands -- declared in :mod:`sloads.export.bands`, the single owner of
# every id run in the suite; that module's guard proves them disjoint from every
# GID band, which is what lets a CONM2 set be spliced into a load deck.
# --------------------------------------------------------------------------- #
_BASELINE_BAND = band("mass-baseline")
_DISCRETIONARY_BAND = band("mass-discretionary")
_BALLAST_BAND = band("mass-ballast")
_PART_FULL_BAND = band("mass-part-full")
_MASSSET_BAND = band("massset")
_GRAV_BAND = band("grav")
_MASS_CG_BAND = band("mass-cg")


def mass_cg_gid(index: int) -> int:
    """GRID id of the ``index``-th ``CONM2``'s own CG node (note 56 D-56.6).

    One grid per card, at the item's own centre of gravity, carrying a zero
    offset. Its own band because these grids are **unconnected by design**
    (ruling 9): they are not stations of any beam and nothing ties them to one,
    so numbering them out of a beam run would assert a relationship that does
    not exist.
    """
    return _MASS_CG_BAND.allocate(index)

#: Always-aboard items (empty + minimum weight) -- the **base** mass.
MASS_EID_BASELINE = _BASELINE_BAND.start
#: Discretionary items -- mass increments, named by a case's ``MASSSET``.
MASS_EID_DISCRETIONARY = _DISCRETIONARY_BAND.start
#: Per-case ballast -- one overlay card per derived loading.
MASS_EID_BALLAST = _BALLAST_BAND.start
#: Per-case part-full consumable rows -- one overlay card per (case, scaled row).
MASS_EID_PART_FULL = _PART_FULL_BAND.start
#: MASSSET SIDs, one per payload case.
MASSSET_SID_BASE = _MASSSET_BAND.start
#: GRAV SIDs, one per payload case.
GRAV_SID_BASE = _GRAV_BAND.start


def checked_mass_units(units: DeliverableUnits) -> DeliverableUnits:
    """Reject a unit set whose mass pair is not dimensionally consistent (C-5).

    The mass analogue of ``coordinates._checked``, and needed for the same
    reason: the human channel's mass is a pound (or a kilogram), which is a
    *weight*, and writing it into ``CONM2``'s ``M`` gives a deck that parses
    cleanly and accelerates to 386x the right force.
    """
    if not units.is_mass_consistent:
        raise ValueError(
            f"{units.channel.value} unit set (mass {units.mass.label}) is not "
            "dimensionally consistent -- F = m*a does not hold in it, so it must "
            "not be written to a CONM2 card. Resolve it with "
            "solver_units(system)"
        )
    return units


# --------------------------------------------------------------------------- #
# Item -> (EID, GID) assignment
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MassCard:
    """One ``CONM2``, on its **own** ``GRID`` at the item's own CG.

    **There is no offset** (note 56 D-56.6). The card used to hang on the
    nearest fuselage beam station and carry ``x1/x2/x3`` back to the item's true
    position -- exact in mass, CG and inertia, but it made the attachment node a
    presentational choice (decision C-3) and it made the wing items' node a
    stated limitation, since a wing item on a fuselage station is not where the
    mass is. Each item now gets a grid at its own centre of gravity and the
    offset is identically zero, so the model needs no explaining: a card is one
    mass at one point.

    These grids are **unconnected by design** (ruling 9). sloads ships no tie.
    sbeam's GPWG reads mass and CG from the cards and the grid positions with no
    stiffness matrix, so the check the export exists for is unaffected; a
    stiffness solve over them is singular, and the deck header says so.
    """

    eid: int
    gid: int
    item: MassItem
    overlay: bool
    #: Which loading this card belongs to, for the overlay cards that exist
    #: **per case** rather than per database row -- the solved/entered ballast and
    #: a consumable row carried part-full. ``None`` on a card that is shared, i.e.
    #: one whose item is a database row at its own weight.
    case_index: Optional[int] = None


@dataclass(frozen=True)
class MassIncrement:
    """One item a mass combination may add to the base mass.

    ``case_index`` is ``None`` for a database row at its own weight, which any
    case carrying it names, and the owning case's index for an item that exists
    for one case alone: a row carried part-full, or the case's ballast.
    """

    item: MassItem
    case_index: Optional[int] = None
    ballast: bool = False

    def aboard(self, loading: CaseLoading, index: int) -> bool:
        """Does the ``index``-th loading carry this increment?

        A shared row is matched on object identity, not on name: two rows may
        share a name, and naming an increment twice would add its mass twice.
        """
        if self.case_index is not None:
            return self.case_index == index
        return any(it is self.item for it in loading.items)


def _row_key(it: MassItem) -> Tuple:
    """What a part-full copy shares with its database row: everything but weight
    and inertia."""
    return (it.name, it.kind, it.component, it.usable_fuel, it.x, it.y, it.z)


def mass_increments(items: Sequence[MassItem], base: Sequence[MassItem],
                    loadings: Sequence[CaseLoading]) -> List[MassIncrement]:
    """Everything the loadings carry beyond ``base``: the shared rows in database
    order, then each case's part-full rows, then each case's ballast.

    The one selection both mass decks make (they differ in what is base). An
    item no loading carries is not returned, so an increment no ``MASSSET``
    names cannot be written. Raises when a loading leaves a base row off, or
    carries it at another weight: a combination can only add to the base.
    """
    rows = {id(it) for it in items}
    in_base = {id(it) for it in base}
    # A scaled copy is a new object, so its row is found by what scaling keeps.
    base_rows = {_row_key(it) for it in base}
    carried = {id(it) for ld in loadings for it in ld.items}
    out = [MassIncrement(it) for it in items
           if id(it) not in in_base and id(it) in carried]
    for i, loading in enumerate(loadings):
        aboard = {id(it) for it in loading.items}
        for it in loading.items:
            if id(it) in rows or it is loading.ballast:
                continue        # a database row at its own weight, or the ballast
            if _row_key(it) in base_rows:
                raise ValueError(
                    f"weight/CG case '{loading.name}' carries '{it.name}' "
                    f"part-full, but that row is {it.kind.value} and so sits in "
                    "the base mass, which every case shares, and a mass "
                    "combination can only add to it; a base row may not be "
                    "part-full. Make the row discretionary, or carry it whole.")
            out.append(MassIncrement(it, case_index=i))
        off = [it.name for it in base if id(it) not in aboard]
        if off:
            raise ValueError(
                f"weight/CG case '{loading.name}' leaves off {', '.join(off)}, which "
                "the base mass holds, and a mass combination can only add to it")
    out += [MassIncrement(ld.ballast, case_index=i, ballast=True)
            for i, ld in enumerate(loadings) if ld.ballast is not None]
    return out


def mass_cards(project: Project) -> Tuple[List[MassCard], List[CaseLoading]]:
    """``(cards, loadings)`` -- the baseline + overlay ``CONM2`` set for ``project``.

    Baseline cards are the always-aboard items (empty + minimum weight); overlay
    cards are the discretionary items and each derived loading's ballast. Only
    **derivable** loadings (plan 12 C-1's credibility gate) contribute: a case
    needing 20 % of the airplane as ballast is not a mass model and is reported,
    not exported.
    """
    items = weight_rows(project)
    if not items:
        return [], []
    loadings = [ld for ld in derive_case_loadings(project, rows=items) if ld.derivable]

    # The overlay set is built from what the loadings actually carry, not from
    # "every discretionary item" -- and that is structural, not tidiness.
    #
    # The database's own "Ballast" row is superseded by the per-case ballast this
    # export derives, so no loading carries it and it must not be written: an
    # increment no MASSSET names is mass in the file that is in no payload case.
    #
    # Deriving the overlay list from the loadings makes an unreferenced overlay
    # card impossible to write; :func:`unreferenced_overlay_eids` is the guard
    # that keeps it that way.
    baseline = [it for it in items if it.kind != MassItemKind.DISCRETIONARY]
    increments = mass_increments(items, baseline, loadings)
    discretionary = [inc.item for inc in increments if inc.case_index is None]

    cards: List[MassCard] = []
    for eid_band, group, overlay in ((_BASELINE_BAND, baseline, False),
                                     (_DISCRETIONARY_BAND, discretionary, True)):
        for i, it in enumerate(group):
            cards.append(MassCard(eid=eid_band.allocate(i), gid=0, item=it,
                                  overlay=overlay))
    # A loading may carry a consumable row **part-full** -- a D-25 entered
    # fraction, or the G-5 burn-down a GROUND target runs -- and that item is a
    # scaled copy, not the database row. It therefore cannot share the row's
    # overlay card: one card is one mass, and the same tank at two fuel states is
    # two masses. Each gets its own card, named only by its own case's MASSSET.
    #
    # Found 2026-08-15, when the Pri 5 loadings made part-full fuel the norm: the
    # scaled copy matched no card, so the row left the deck entirely and the
    # exported mass model weighed *less* than the loading it declared (dhc8's MLW
    # case by 4,160 lb). It parsed, and it solved.
    part_full = 0
    for inc in increments:
        if inc.case_index is None:
            continue
        if inc.ballast:
            eid = _BALLAST_BAND.allocate(inc.case_index)
        else:
            eid = _PART_FULL_BAND.allocate(part_full)
            part_full += 1
        cards.append(MassCard(eid=eid, gid=0, item=inc.item, overlay=True,
                              case_index=inc.case_index))
    # Every card gets its own GRID at its own item's CG (note 56 D-56.6),
    # numbered in the order the cards were built so a card's grid is stable for
    # a given database. Assigned here, once, rather than at each construction
    # site: one card is one mass at one point, and one counter is what makes
    # that true by construction rather than by three sites agreeing.
    cards = [replace(c, gid=mass_cg_gid(i)) for i, c in enumerate(cards)]
    return cards, loadings


def unreferenced_overlay_eids(project: Project) -> List[int]:
    """Overlay ``CONM2`` EIDs that no ``MASSSET`` names -- must always be empty.

    An increment no combination names is in the file and in no payload case: a
    reader who sums the cards gets a heavier airplane than any case flies.
    Structural by construction (the overlay list is built from the loadings); this
    is the drift guard.
    """
    cards, loadings = mass_cards(project)
    named = {e for i, ld in enumerate(loadings) for e in _overlay_eids(cards, ld, i)}
    return sorted(c.eid for c in cards if c.overlay and c.eid not in named)


def _overlay_eids(cards: Sequence[MassCard], loading: CaseLoading,
                  index: int) -> List[int]:
    """The increments (overlay EIDs) one case's ``MASSSET`` names.

    Two kinds of card, and the distinction is the whole correctness argument:
    a **shared** card (``case_index is None``) is a database row at its own
    weight, and any case carrying that row names it; a **per-case** card is one
    this case alone owns -- its ballast, or a row it carries part-full -- and is
    named by case index rather than by item.

    Shared cards are matched on object identity, not on name: two items may
    legitimately share a name (``"3rd person"`` / ``"4th person"`` differ only by
    station in some databases), and a MASSSET that named an increment twice would
    add its mass twice.
    """
    aboard = {id(it) for it in loading.items}
    return [c.eid for c in cards if c.overlay
            and (c.case_index == index
                 or (c.case_index is None and id(c.item) in aboard))]


# --------------------------------------------------------------------------- #
# Card text
# --------------------------------------------------------------------------- #
def conm2_lines(eid: int, gid: int, weight_lb: float, inertia: SelfInertia,
                offset: Tuple[float, float, float], u: DeliverableUnits) -> List[str]:
    """One ``CONM2``: the mass on the first line, the inertias on the second.

    Field 9 of the first line is blank and ``I11`` starts the continuation (QRG
    2024.1 PDF p.1449). One free-field line would put ``I11`` in field 9 and read
    every inertia one place off (note 81 M-2).
    """
    k = u.mass_inertia.factor
    # i21/i31/i32 are the products of inertia. ``MassItem`` carries none, and a
    # laterally symmetric airplane has Ixy = Iyz = 0 exactly; Ixz is generally
    # non-zero but the database has no field for it. Emitted as 0 with the
    # header's note rather than silently -- see plan 12 risk R2.
    return [f"CONM2, {eid}, {gid}, {SBEAM_CID}, {fmt(weight_lb * u.mass.factor)}, "
            f"{fmt3(*to_grid(*offset, units=u))}",
            f"+, {fmt(inertia.ixx * k)}, 0.0, {fmt(inertia.iyy * k)}, "
            f"0.0, 0.0, {fmt(inertia.izz * k)}"]


def _conm2_lines(card: MassCard, u: DeliverableUnits) -> List[str]:
    """A card of this deck: zero offset, always -- the grid IS the item's CG
    (note 56 D-56.6)."""
    it = card.item
    return conm2_lines(card.eid, card.gid, it.weight_lb,
                       SelfInertia(it.ixx, it.iyy, it.izz), (0.0, 0.0, 0.0), u)


def massset_lines(index: int, sections: Sequence[int]) -> List[str]:
    """The ``index``-th case's ``MASSSET``: the base plus ``sections``, all at 1.0.

    MASSSET, ID, S0, S1, ID1, S2, ID2 ...: S0 * sum(Si * M_IDi), ID 0 the base
    (QRG 2024.1 PDF p.2018). S0 and Si default to 0.0, so every one is written.
    """
    data = [str(_MASSSET_BAND.allocate(index)), "1.0", "1.0", "0"]
    for sid in sections:
        data += ["1.0", str(sid)]
    rows = [", ".join(data[k:k + 8]) for k in range(0, len(data), 8)]
    return [f"MASSSET, {rows[0]}", *(f"+, {row}" for row in rows[1:])]


def massid_line(section: int, item_name: str) -> str:
    """The delimiter opening one increment's section. Its label is the item's
    name with every character the line could misread replaced by ``_``."""
    name = re.sub(r"[^A-Z0-9]+", "_", item_name.upper()).strip("_")[:32]
    return f"BEGIN MASSID={section} LABEL='{name or section}'"


def loading_caption(loading: CaseLoading, system: UnitSystem) -> str:
    """One case's name, weight, CG and ballast, in the deck's own system."""
    # The caption is prose, so its numbers are stated in the deck's own system
    # (#338) -- the case name before the colon is an identifier and is not.
    caption = unit_text(
        f"{loading.name}: ", Quantity(loading.weight_lb, "lb", "mass"), " at x ",
        Quantity(loading.cg_x, "in"), ", z ", Quantity(loading.cg_z, "in"))
    if loading.ballast is not None:
        caption += unit_text(
            "; ballast ", Quantity(loading.ballast.weight_lb, "lb", "mass"), " (",
            Quantity(loading.ballast_fraction * 100, "%"), ") at x ",
            Quantity(loading.ballast.x, "in"))
    else:
        caption += "; no ballast"
    return "$ " + caption.render(system)


def _combination_block(cards: Sequence[MassCard], loadings: Sequence[CaseLoading],
                       index: int, system: UnitSystem) -> List[str]:
    return [loading_caption(loadings[index], system),
            *massset_lines(index, _overlay_eids(cards, loadings[index], index))]


def _section_lines(card: MassCard, u: DeliverableUnits) -> List[str]:
    """One overlay card in its own ``BEGIN MASSID`` section (note 81 D-81.1),
    numbered by the card's EID."""
    return [massid_line(card.eid, card.item.name), *_conm2_lines(card, u)]


def _header(project: Project, u: DeliverableUnits, cards: Sequence[MassCard]) -> List[str]:
    total = math.fsum(c.item.weight_lb for c in cards if not c.overlay)
    # The wing share used to be totalled here, to caption the standing
    # limitation that wing items hung on a fuselage node. Note 56 D-56.6 retired
    # both: every item is on a grid at its own CG, so a wing mass is at the wing
    # mass's position and there is nothing to caption.
    skipped = [ld for ld in derive_case_loadings(project) if not ld.derivable]
    lines = [
        "$ ==================================================== SLOADS MASS MODEL",
        "$ CONM2 mass from the itemized weight database, one card per weight item",
        "$ at the item's own CG. The INERTIA of this set is the items as points:",
        "$ the wing, tail and fuselage structure are not spread along their",
        "$ members here, so it is lower than the airplane's. The LRA mass deck",
        "$ carries the distributed mass model; take inertia from that. The base is",
        "$ the always-aboard items; each other item is a mass increment in its own",
        "$ BEGIN MASSID section, and one MASSSET per derivable payload case adds",
        "$ the increments that case carries (MSC Nastran mass combinations).",
        "$ INCLUDE THIS FILE LAST: anything after a BEGIN MASSID line belongs to",
        "$ that section, not to the main bulk data.",
        f"$ Mass in {u.mass.label}; inertia in {u.mass_inertia.label}; "
        f"grid coordinates in {u.length.label}.",
        "$ Baseline (empty + minimum flight weight): "
        + unit_text(Quantity(total, "lb", "mass"), ".").render(u.system),
        "$",
        "$ DO NOT apply this set together with the FORCE/MOMENT load deck: those",
        "$ cards are the TOTAL applied load and already contain inertia. Using",
        "$ both counts the inertia twice.",
        "$",
        "$ THESE GRIDS ARE UNCONNECTED, ON PURPOSE (note 56 D-56.6). One GRID per",
        "$ item, at that item's own CG, with a zero CONM2 offset -- so the model",
        "$ needs no beam to be read and states no attachment it does not have.",
        "$ A grid-point weight recovery (GPWG) reads this as it stands: mass and",
        "$ CG come from the cards and the grid positions, with no stiffness",
        "$ matrix. A STIFFNESS SOLVE OVER IT IS SINGULAR and will report exactly",
        "$ that -- it is not a failure of the deck, it is a mass model with no",
        "$ structure. To splice it into one, RBE2 each grid to your own model.",
        "$",
        "$ Products of inertia I21/I31/I32 are 0: the database carries none, and",
        "$ Ixy = Iyz = 0 exactly on a laterally symmetric airplane. Ixz is not",
        "$ generally zero and is not modelled.",
    ]
    if skipped:
        lines += ["$", "$ Payload cases NOT exported (not loadings this database can produce):"]
        for ld in skipped:
            lines.append(f"$   {ld.name} -- {ld.note}")
    lines.append("$ ----------------------------------------------------------------------")
    return lines


def conm2_fragment(project: Project, *,
                   header_comment: str = "",
                   system: UnitSystem = UnitSystem.IMPERIAL) -> str:
    """``GRID`` + ``CONM2`` + ``MASSSET`` bulk data -- the mass model, entire.

    **Self-contained since note 56 D-56.6.** It used to emit no ``GRID`` cards
    and hang each ``CONM2`` on a node the receiving deck already defined, which
    made the mass model's validity depend on a beam it did not own. It now
    carries one grid per card at that item's own CG, with a zero offset, so the
    fragment *is* the mass model and nothing else has to be true for it to be
    read.

    The grids are **unconnected** -- no element, no ``SPC``, no tie -- which is
    the design (ruling 9) and not an omission. sbeam's GPWG recovers mass and CG
    from the cards and grid positions alone; a stiffness solve over them is
    singular. Splice this into a stiffness model only after tying each grid to
    that model with an ``RBE2`` of your own.

    ``header_comment`` is the ``$``-prefixed methods & units block
    (:func:`~sloads.report.bdf_comment_block`), applied through the same
    :func:`~sloads.export.deck_format.stamped` owner the load decks use, so a
    mass model forwarded on its own states its own basis and unit set. A blank
    value leaves the fragment byte-identical -- which is what keeps
    :func:`mass_check_deck` (which embeds this fragment) from carrying two
    stamps.
    """
    u = checked_mass_units(solver_units(system))
    cards, loadings = mass_cards(project)
    if not cards:
        raise ValueError(
            "Project has no 'weight.items' database to export as CONM2 cards")
    out = _header(project, u, cards)
    out += ["$ ------------------------------------------------- GRIDS (one per item CG)"]
    out += [f"GRID, {c.gid}, {SBEAM_CID}, "
            f"{fmt3(*to_grid(c.item.x, c.item.y, c.item.z, units=u))}"
            for c in cards]
    out += ["$ ------------------------------------------------ BASELINE (always aboard)"]
    out += [line for c in cards if not c.overlay for line in _conm2_lines(c, u)]
    out += ["$ ------------------------------------------ PAYLOAD CASES (combinations)"]
    for i in range(len(loadings)):
        out += ["$"] + _combination_block(cards, loadings, i, u.system)
    # Last, always: everything after a BEGIN MASSID belongs to that section.
    out += ["$ ------------------------------------- MASS INCREMENTS (nothing may follow)"]
    out += [line for c in cards if c.overlay for line in _section_lines(c, u)]
    return stamped(header_comment, "\n".join(out) + "\n")


def oew_fragment(project: Project, *,
                 header_comment: str = "",
                 system: UnitSystem = UnitSystem.IMPERIAL) -> str:
    """``GRID`` + ``CONM2`` for the operating empty weight alone -- no payload, no fuel.

    The mass set the Beam Model page writes beside the deck (note 67 D-67.9,
    owner's ruling): the airplane a sizing model is built around, before
    anything is loaded into it. One mass state, so there is no ``MASSSET`` and
    no case control. Every other rule is :func:`conm2_fragment`'s and is reached
    through the same pieces -- the ``mass-cg`` grid per card at the item's own
    CG, :func:`_conm2_lines`, the ``mass-baseline`` EID band, D-56.6's
    unconnected grids -- so this is a second *selection*, not a second writer.

    The rows are :func:`sloads.mass_distribution.oew_items`'. The header names
    every ``MINIMUM`` row on each side of the partition, so a fuel row that
    nobody has tagged ``usable_fuel`` is visible in the file rather than
    silently aboard.
    """
    u = checked_mass_units(solver_units(system))
    oew = oew_items(project)
    if not oew.kept:
        raise ValueError(
            "Project has no empty or minimum-flight-weight rows in "
            "'weight.items' to export as the operating empty weight")
    cards = [MassCard(eid=_BASELINE_BAND.allocate(i), gid=mass_cg_gid(i),
                      item=it, overlay=False)
             for i, it in enumerate(oew.kept)]
    total = math.fsum(it.weight_lb for it in oew.kept)
    minimum = [it.name for it in oew.kept if it.kind == MassItemKind.MINIMUM]
    out = [
        "$ ================================================ SLOADS OEW MASS SET",
        "$ CONM2 mass of the operating empty weight: the EMPTY rows and the",
        "$ MINIMUM rows of the itemized weight database, less every row tagged",
        "$ usable fuel. NO PAYLOAD AND NO FUEL (design note 67 D-67.9). One mass",
        "$ state, so no MASSSET; add payload and fuel in your own model.",
        f"$ Mass in {u.mass.label}; inertia in {u.mass_inertia.label}; "
        f"grid coordinates in {u.length.label}.",
        "$ Operating empty weight: "
        + unit_text(Quantity(total, "lb", "mass"), ".").render(u.system),
        "$ Minimum-flight-weight rows INCLUDED: "
        + ("; ".join(minimum) if minimum else "none"),
        "$ Usable-fuel rows LEFT OUT: "
        + ("; ".join(it.name for it in oew.fuel) if oew.fuel else "none"),
        "$",
        "$ DO NOT apply this set together with the FORCE/MOMENT load deck: those",
        "$ cards are the TOTAL applied load and already contain inertia.",
        "$",
        "$ THESE GRIDS ARE UNCONNECTED, ON PURPOSE (note 56 D-56.6). One GRID per",
        "$ item, at that item's own CG, with a zero CONM2 offset. A stiffness",
        "$ solve over them alone is singular; RBE2 each grid to your own model.",
        "$ Products of inertia I21/I31/I32 are 0: the database carries none.",
        "$ ----------------------------------------------------------------------",
        "$ ------------------------------------------------- GRIDS (one per item CG)",
    ]
    out += [f"GRID, {c.gid}, {SBEAM_CID}, "
            f"{fmt3(*to_grid(c.item.x, c.item.y, c.item.z, units=u))}"
            for c in cards]
    out += ["$ ---------------------------------------------------- OPERATING EMPTY"]
    out += [line for c in cards for line in _conm2_lines(c, u)]
    return stamped(header_comment, "\n".join(out) + "\n")


def mass_properties(project: Project, loading: CaseLoading,  # noqa: ARG001  -- public signature (project reserved for the LRA transfer)
                    system: UnitSystem = UnitSystem.IMPERIAL) -> Dict[str, float]:
    """``{weight/mass/cg_x/cg_z/iyy}`` of one loading, in deck units.

    The numbers a consumer checks the ``CONM2`` set against (plan 12 acceptance
    2). ``iyy`` is the airplane pitch inertia about the loading's own CG --
    parallel-axis transferred, so it is sensitive to *where* each mass sits and
    not only to how much there is, which is the point of checking a distribution
    rather than a total.
    """
    u = checked_mass_units(solver_units(system))
    items = loading.items
    w = math.fsum(it.weight_lb for it in items)
    if not w:
        return {"weight": 0.0, "mass": 0.0, "cg_x": 0.0, "cg_z": 0.0, "iyy": 0.0}
    cx = math.fsum(it.weight_lb * it.x for it in items) / w
    cz = math.fsum(it.weight_lb * it.z for it in items) / w
    iyy = math.fsum(it.iyy + it.weight_lb * ((it.x - cx) ** 2 + (it.z - cz) ** 2)
              for it in items)
    return {
        "weight": w,
        "mass": w * u.mass.factor,
        "cg_x": to_grid(cx, 0.0, 0.0, u)[0],
        "cg_z": to_grid(0.0, 0.0, cz, u)[2],
        "iyy": iyy * u.mass_inertia.factor,
    }


# --------------------------------------------------------------------------- #
# The runnable mass-check deck (C-4) -- MASSSET + GRAV, and no load cards
# --------------------------------------------------------------------------- #
def mass_check_deck(project: Project, *,
                    header_comment: str = "",
                    system: UnitSystem = UnitSystem.IMPERIAL,
                    nz: float = 1.0) -> str:
    """The mass model with case control and a ``GRAV`` field around it.

    One ``SUBCASE`` per derivable payload case, each selecting that case's
    ``MASSSET`` and a ``GRAV`` carrying ``nz x g`` downward.

    **It is checked by a grid-point weight recovery, not by a solve** (note 56
    D-56.6/D-56.7, ruling 16). The ``CONM2`` grids are unconnected by design, so
    a stiffness solve over this deck is singular -- the header says so plainly
    rather than letting a reader discover it by running one, which is the defect
    class #173 was filed for. What replaced the solve is stronger where it
    counts: ``sbeam.gpwg.compute_gpwg`` reads mass and CG off **this deck as
    shipped**, per mass case, because GPWG honours ``MASSSET`` where ``SOL 101``
    does not -- the three solver legs it replaces had to flatten each case into
    a baseline deck to work around that gap.

    **What the retired solve legs used to add**, recorded rather than dropped
    silently: sbeam's own mass-matrix assembly and the ``GRAV`` acceleration
    path stopped being exercised, in both unit systems, and the SI one is what
    caught a 25.4x ``GRAV`` slip in the 2026-08-10 review. GPWG still runs in
    both systems, so the SI channel is still checked -- without the acceleration
    path. ``GRAV`` is also a uniform *translational* field and sbeam has no
    ``RFORCE``, so rotational-acceleration inertia was never recoverable from a
    ``CONM2`` set this way and stays checked by sloads-side closure.

    Carries **no** ``FORCE``/``MOMENT`` cards, by construction (C-6).
    """
    u = checked_mass_units(solver_units(system))
    _, loadings = mass_cards(project)
    if not loadings:
        raise ValueError(
            "no payload case is derivable from this weight database -- nothing "
            "to build a mass-check deck from (see mass_distribution."
            "derive_case_loadings for why each case was rejected)")
    g = u.gravity                       # g in deck units -- single owner, units.py

    head: List[str] = [*EXECUTIVE_CONTROL, "$"]
    for i, loading in enumerate(loadings):
        head += [
            f"SUBCASE {_MASSSET_BAND.allocate(i)}",
            case_text("LABEL", loading.name),
            case_text("TITLE",
                      f"mass check, Nz={nz:g} (SF={sf_str(1.0)}, no load cards)"),  # note 65 exempt: solver channel
            f"  MASSSET = {_MASSSET_BAND.allocate(i)}",
            f"  LOAD = {_GRAV_BAND.allocate(i)}",
            "$",
        ]
    head.append("BEGIN BULK")

    # No nodes, no elements, no constraints. Note 56 D-56.6 deleted the
    # placeholder massless fuselage beam that used to be here: it existed only
    # because the CONM2 cards had to hang on something, and they now carry their
    # own grids. Nothing is left for it to support, and a beam with no purpose
    # in a mass model is the sort of scaffold a reader mistakes for structure.
    # The SPC1 went with it -- there is nothing to constrain.
    bulk: List[str] = [
        "$ The weight table this deck exists for; MSC prints none by default.",
        "PARAM, GRDPNT, 0",
        "$ ------------------------------------------------------ ACCELERATION",
        f"$ GRAV carries Nz x g = {nz:g} x {g:.4f} = {nz * g:.4f} "  # note 65 exempt: solver channel
        f"{u.length.label}/s^2, down (-z).",
        "$ Translational only: sbeam has no RFORCE, so pitch/yaw angular",
        "$ acceleration inertia is NOT recoverable from this set and stays",
        "$ checked by sloads-side closure.",
    ]
    for i, _ in enumerate(loadings):
        bulk.append(f"GRAV, {_GRAV_BAND.allocate(i)}, 0, {fmt(nz * g)}, 0.0, 0.0, -1.0")
    bulk += ["$"] + conm2_fragment(project, system=system).splitlines()
    return stamped(header_comment, "\n".join(head + bulk + ["ENDDATA"]) + "\n")


# --------------------------------------------------------------------------- #
# Retired by note 56 D-56.7: ``inertia_only_cards`` and ``case_station_weights``
# --------------------------------------------------------------------------- #
# Both existed to cross-check sloads' *reduction* of a mass to a beam station
# against sbeam's recovery of it: ``case_station_weights`` gathered a loading's
# items onto their attachment nodes through the very ``_attach_gid`` the cards
# used, and ``inertia_only_cards`` wrote the resulting ``-w x nz`` as FORCE cards
# for the round-trip leg to compare against.
#
# D-56.6 puts every mass on a GRID at its own CG with a zero offset, so there is
# no reduction left to check -- the comparison would be an identity against
# itself. The three solver legs that consumed it retire with it (ruling 16);
# gate 6 is now GPWG, which reads mass and CG off the shipped deck per mass case
# without a stiffness solve, and needs no second card set to compare against.
#
# The ``grav`` SID band survives: ``mass_check_deck`` still writes GRAV.


__all__ = [
    "GRAV_SID_BASE",
    "MASSSET_SID_BASE",
    "MASS_EID_BALLAST",
    "MASS_EID_BASELINE",
    "MASS_EID_DISCRETIONARY",
    "MassCard",
    "conm2_fragment",
    "mass_cards",
    "mass_check_deck",
    "mass_properties",
    "oew_fragment",
    "unreferenced_overlay_eids",
]
