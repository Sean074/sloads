"""The applied load set: what a structures model has cards for, and where.

**This is report infrastructure, and note 56 D-56.1 filed it where its
consumers already were.** Until D-56.2 it lived in ``export/sbeam_bridge.py``
and rendered the suite's loads as five families of per-component solver deck
(wing stick BDF, body, tail chordwise, tail spanwise, control surface), each
with its own CSV companion. Those are deleted -- they were parallel model
concepts sharing one id space with the deliverable, none of them the
deliverable, and the deliverable is the full-span balanced free-free airplane
model in :mod:`sloads.export.lra_model`. What was left was never a bridge to
sbeam: it is the record of *what is applied, where*, which the oracle report's
applied appendices are built from directly and which the delivered cards are
written from. The one remaining consumer outside ``report/`` is the CONM2 mass
export's station numbering, and D-56.6 removes that.

Three things live here:

* **The applied load set** (note 44 OR-141) -- :func:`applied_loads`, one row
  shape for all six components of the airframe: what is applied, where, for
  which case, at what factor. Under note 56 D-56.9 it is the authority the
  delivered cards are written from.
* **The station numbering** -- :func:`station_gid`, :func:`beam_station_gid`,
  :func:`body_station_gids`, :func:`tail_span_gid`, :func:`tail_control_gid`.
  Each is a thin view of a band in :mod:`sloads.export.bands`. The decks that
  consumed them are gone; the numbering is not, because an applied-load row
  states which station it is at. It numbers **nothing that ships** as of note
  56 D-56.3 -- the LRA model allocates every grid it writes from its own run,
  rather than taking these -- so these five are the applied-load model's own
  stations and retire at D-56.9, when a row's station becomes the LRA grid the
  card is written at.
* **The side-of-body internal loads** (step 13, note 24 R-3) --
  :func:`sob_internal_loads`, the internal load at the wing-to-fuselage cut,
  which the oracle report states as the wing root design loads.

Everything here is **pure** in this package's sense -- no filesystem, no
subprocess, no Streamlit. It imports three modules from :mod:`sloads.export`
(:mod:`~sloads.export.bands`, :mod:`~sloads.export.coordinates`,
:mod:`~sloads.export.deck_format`) for the same reason
:mod:`sloads.report.tables` does: ids, the CID 0 mapping and the solver unit
set have one owner each, and that owner is on the export side. Nothing in
``export/`` imports this module at import time.

Case identity (M4-2)
--------------------
Every case's ``SID``/``SUBCASE`` number is its own id put through
:func:`sloads.case_ids.subcase_id` (``W-03`` -> ``103``), never its position in
a list, so a filtered export cannot renumber the cases that survive.
:func:`subcase_map_block` renders the ``$`` comment block naming the governing
condition behind each number.

All values are **LIMIT** (note 49 OR-116): the calc's own numbers, unscaled,
with each case's ``safety_factor`` **stated** beside them -- the ``SF`` column
here -- and applied nowhere. Sizing to ultimate is the sizing step's job
(OR-117, gate G-OR-73). The two families the regulation prescribes already
ultimate (23.367(a)(2), 23.561(b)) carry ``SF = 1.0`` and ask for nothing
further. Coordinates and chord fractions are geometry and were never scaled.
The factor is per *case*, so the statement is per case too.

The applied set is applied, never differenced
---------------------------------------------
``WingStationLoad`` stores per-strip forces *and* cumulative shears/moments
(root-first, i.e. ``stations[0]`` carries the integrated total). The applied
load at station ``i`` is the **strip's own** load -- ``fx``, ``fz`` and the free
torsion ``myy_free`` -- at that station's own point. It is never a difference of
a cumulative column.

That distinction is the difference between a load set that works and one that
does not. The cumulative ``Myy`` at a station already contains the sweep and
dihedral transfer of the shear carried outboard of it, so a MOMENT cut from its
increment and applied at a point by a solver -- which generates that transfer
itself, from the geometry -- counts the transfer twice. Measured against the
published cumulative table, accumulating the old cards tip-inboard with the
rigid-body transfer, the torsion was wrong by 151 % / 190 % / 120 % on
``ga6_normal`` (PHAA / TORS / ACRL) and 34 % / 21 % on ``baron_58``, while shear
and both bending columns closed exactly. Rebuilt from the applied set the worst
error over every station of every case of both airplanes is 2.5e-15. Design
note: ``docs/25_notes/46_applied_wing_load_set_note.md`` (OR-67).

Concentrated masses: the offset couples
---------------------------------------
A **concentrated** wing mass (engine, gear, fuel, store) does not sit on a
station: WINGINER adds it to every station inboard of it at its *true* station
``y_c`` (``mxx[i] += w*(y_c - ye[i])``, WINGINER.BAS 1180-1270), and the station
set has no point there. It is therefore reduced to the node inboard of it as its
force plus the **full** three-component offset couple ``r x F`` about that node
-- the exact static equivalent, so nothing moves and the set reproduces the
cumulative shear, bending *and* torsion at every node. The bending members
``mx``/``mz`` are stored in the calc's positive-magnitude convention
(``coordinates.bending_moment_vector`` maps them to CID 0 at the point of use);
the ``my`` member is folded into the node's applied torsion, which is already
body-axis. All three are zero on a wing with no concentrated masses, which is
every fixture the printed oracle covers. Prior design note:
``docs/25_notes/19_concentrated_wing_mass_nodal_split_plan.md``, whose
two-component couple this completes.

Torsion reference axis
----------------------
Every wing torsion states its chordwise reference axis in-band (the ``TorsionAxis``
column). The calc produces torsion about the **25% chord** (oracle-locked); when
the set is built from a ``Project``, the wing results are first transferred to
the surface's **loads reference axis** (LRA, ``SurfaceInput.ref_axis_pct`` --
the beam-model elastic axis, typically 40-50% chord) via
``net_loads.loads_ref_axis_results``. Callers passing bare ``WingLoadResult``
lists are responsible for transferring first (the results' ``torsion_axis``
stamp travels either way, so the axis is always labelled).

Unit systems (M4-20 step 4)
---------------------------
Every public writer takes ``system=UnitSystem.IMPERIAL|SI`` and resolves it to
the **solver** unit set -- ``deck_format.solver_units(system)``, i.e.
N / mm / N*mm / MPa in SI. The solver set is deliberately *not* the one a report
uses (N*m, kPa): a model whose GRIDs are millimetres and whose forces are
newtons is only correct with N*mm moments, and an N*m moment in it is a silent
1000x torsion error in a file that parses cleanly (decision D-19).

No arithmetic here knows about units. Every dimensional value this module emits
goes through :mod:`sloads.export.coordinates`, which is the single scale point.
Imperial is the all-1.0 identity.

Reference: Ref 1 Ch 14 (net loads); note 44 (the applied load set), note 56
(what this module stopped being).
"""

from __future__ import annotations

import io as _io
import math
import textwrap
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .. import csv_text
from ..case_ids import subcase_id
from ..export.bands import band
from ..export.coordinates import (
    Vec3,
    bending_moment_vector,
    tail_axial_to_airplane,
    tail_force_to_airplane,
    tail_station_to_airplane,
    tail_torsion_to_airplane,
    to_force,
    to_grid,
    to_moment,
    ttail_transfer_to_airplane,
)
from ..export.deck_format import (
    CARD_TOL,
    case_sf,
    comment,
    load_label,
    sf_str,
    solver_units,
)
from ..models import (
    BodyLoadResult,
    CaseRef,
    ConcentratedLoad,
    MissingInputError,
    Project,
    TailSpanResult,
    WingLoadResult,
    WingStationLoad,
)

# Single-sourced from the calc that owns the limitation (public symbol, no cycle:
# nothing under sloads/modules imports sloads/report).
from ..modules.net_loads import loads_ref_axis_results
from ..safety_factors import load_type_of, shared_ultimate
from ..units import DeliverableUnits, UnitSystem
from .tables import CASE_INDEX_FILENAME

# --------------------------------------------------------------------------- #
# Wing station GIDs
# --------------------------------------------------------------------------- #
# The band the wing's spanwise stations number from. It kept the ``wing-stick``
# registry name after note 56 D-56.2 deleted the stick deck: the name is the
# band's identity in :mod:`sloads.export.bands`, and renaming a band renumbers
# nothing but breaks every citation of the map. See the registry for the whole
# GID/EID/SID layout and why one owner replaced the per-file constants.
_WING_BAND = band("wing-stick")

def station_gid(i: int) -> int:
    """GRID id of wing station ``i`` (0 = root), past the clamped root node.

    Allocated from the ``wing-stick`` band, so a station count that would have
    walked into the fuselage block at 1001 raises instead (review m5) -- the
    same guard every other family already had.
    """
    return _WING_BAND.allocate(1 + i)


@dataclass
class NodalLoad:
    """One wing station's exported nodal load (the applied FORCE/MOMENT content).

    ``fx``/``fz`` are the applied force components (lb) and ``my`` the applied
    torsion (lb-in) at the torsion-reference-axis point ``(x, y, z)`` (in) --
    the station ``x`` of the source result: 25% chord as computed, or the
    surface LRA after ``net_loads.to_loads_ref_axis`` -- taken from the strip's
    own applied load, never from a difference of a cumulative column (note 46
    OR-67). ``sz``/``mxx``/``myy`` are the cumulative shear / bending / torsion
    at the station, carried through for the span-load CSV's engineering columns.

    ``mx``/``mz`` are the bending members of the applied **offset couple**
    (lb-in) that reduces a concentrated mass sitting between two stations to the
    node inboard of it -- zero at every node of a wing that carries none; the
    couple's torsion member is folded into ``my``. See the module docstring;
    ``mx``/``mz`` are
    stored in the calc's own bending sign (positive-magnitude), and
    :func:`~sloads.export.coordinates.bending_moment_vector` owns the mapping to
    the card's CID-0 components."""
    gid: int
    x: float
    y: float
    z: float
    fx: float
    fz: float
    my: float
    sz: float
    sx: float
    mxx: float
    myy: float
    mzz: float
    mx: float = 0.0
    mz: float = 0.0


def wing_nodal_loads(result: WingLoadResult) -> List[NodalLoad]:
    """Applied nodal loads for one case -- the applied set, put on the deck's nodes.

    Each station node carries the **strip's own** load: ``fx``, ``fz`` and the
    free torsion ``myy_free``. Nothing here is a difference of a cumulative
    column, and that is the whole point (note 46 OR-67). The cumulative ``Myy``
    already contains the sweep and dihedral transfer of the shear carried
    outboard, so a card cut from its increment, applied at a point by a solver
    that generates the transfer itself, counts the transfer twice -- measured at
    21 % to 190 % of the root torsion across the two example airplanes before
    this was fixed.

    A concentrated wing mass has no grid of its own (the LRA beam model's mesh
    is joint-driven and puts no node at a mass's own coordinates), so it is
    reduced to the node inboard of it as its force
    plus the **full** three-component offset couple ``r x F`` about that node --
    the exact static equivalent. ``mx``/``mz`` are that couple's bending
    members, stored in the calc's positive-magnitude convention like the
    cumulative columns they must agree with; the ``my`` member is folded into
    the node's applied torsion, which is in body axes. Both are zero at every
    node of a wing with no concentrated masses, which is every fixture the
    printed oracle covers.

    The result reproduces the published ``Sx``/``Sz``/``Mxx``/``Myy``/``Mzz`` at
    **every** station under rigid-body transfer, not merely at the root
    (note 46 G-OR-37).

    Forces/moments are returned as LIMIT loads -- the calc's own values, with
    the case's ``safety_factor`` stated and applied nowhere (OR-116). Closure is
    therefore exact rather than scaled: ``sum(dFz) == root``.
    """
    s: List[WingStationLoad] = result.stations
    # LIMIT, per note 49 OR-116: nodal loads carry the calc's own values and the
    # 23.303 factor is stated by the deck header that writes them, never here.
    _require_applied_set_matches_cumulative(result)
    out: List[NodalLoad] = [
        NodalLoad(
            gid=station_gid(i), x=st.x, y=st.y, z=st.z,
            fx=st.fx, fz=st.fz, my=st.myy_free,
            sz=st.sz, sx=st.sx,
            mxx=st.mxx, myy=st.myy, mzz=st.mzz,
            mx=0.0, mz=0.0,
        )
        for i, st in enumerate(s)
    ]
    for mass in result.point_loads:
        node = out[_node_inboard_of(s, mass.y)]
        dx, dy, dz = mass.x - node.x, mass.y - node.y, mass.z - node.z
        node.fx += mass.fx
        node.fz += mass.fz
        # Bending members in the calc's positive-magnitude convention, so they
        # add to the cumulative columns as written; the CID-0 map is
        # ``coordinates.bending_moment_vector`` at the card writer.
        node.mx += dy * mass.fz
        node.mz += dy * mass.fx
        # Torsion is already body-axis: (r x F)_y.
        node.my += (dz * mass.fx - dx * mass.fz)
    return out


def _node_inboard_of(s: Sequence[WingStationLoad], y: float) -> int:
    """Index of the last station at or inboard of span ``y``.

    A mass outboard of the tip station reduces to the tip; a mass inboard of the
    root reduces to the root. Both are edge cases the entered geometry permits
    and neither may lose the load.
    """
    index = 0
    for i, st in enumerate(s):
        if st.y <= y:
            index = i
    return index


def _require_applied_set_matches_cumulative(result: WingLoadResult) -> None:
    """Fail loudly when the strips and masses cannot rebuild the root torsion.

    The deck is now assembled from ``myy_free`` and ``point_loads``, both of
    which are *additive* fields on the persisted result: a ``Project`` written
    before either existed loads back with them defaulted to empty, and a deck
    built from it would be short the whole free torsion, or the whole of a
    concentrated mass, and would look exactly like a complete one. Differencing
    the cumulative used to hide that, at the cost of the error this note fixes.

    So it is checked rather than assumed. The test is the root closure the deck
    claims (note 46 G-OR-37) applied to the source result, and it costs one pass
    over the stations.
    """
    s = result.stations
    if not s:
        return
    root = s[0]
    got = math.fsum(st.myy_free for st in s)
    got -= math.fsum(st.fz * (st.x - root.x) - st.fx * (st.z - root.z)
                     for st in s)
    got -= math.fsum(mass.fz * (mass.x - root.x) - mass.fx * (mass.z - root.z)
                     for mass in result.point_loads)
    scale = max(abs(root.myy), abs(got))
    if scale and abs(got - root.myy) > CARD_TOL * scale:
        raise ValueError(
            f"wing case {result.case!r}: the applied set does not rebuild the "
            f"cumulative root torsion ({got:.1f} against {root.myy:.1f} lb-in). "  # note 65 exempt: an error message
            "The stations' free torsion or the concentrated wing masses are "
            "missing from this result -- most likely it was loaded from a "
            "project written before those fields existed. Recompute the loads "
            "(net_loads.build_net_loads) rather than exporting a short deck."
        )


# --------------------------------------------------------------------------- #
# Inputs: accept a Project, a list of results, or a single result
# --------------------------------------------------------------------------- #
ResultsArg = Union[Project, WingLoadResult, Sequence[WingLoadResult]]


def _as_results(arg: ResultsArg) -> List[WingLoadResult]:
    """Coerce the argument to the list of net wing-load results to export."""
    if isinstance(arg, Project):
        if arg.loads is None or not arg.loads.wing_net:
            raise MissingInputError(
                "Project has no net wing loads to export -- run the 'net_loads' "
                "module (build_net_loads) first so Project.loads.wing_net is set."
            )
        # Boundary transfer: exported wing torsion is stated about the surface's
        # loads reference axis (no-op when the LRA is the 25% chord).
        return loads_ref_axis_results(arg, list(arg.loads.wing_net))
    if isinstance(arg, WingLoadResult):
        return [arg]
    results = list(arg)
    if not results:
        raise MissingInputError("no wing-load results to export")
    return results


def _sid(sid_base: int, case_index: int, result=None) -> int:
    """Load-set id (== the ``SUBCASE`` id) for one exported case (M4-2 decisions 8/9).

    Derived from the case's own ``case_ref.case_id`` via
    :func:`sloads.case_ids.subcase_id` -- ``W-03`` -> ``103``, ``VT-31`` -> ``331``
    -- so:

    * a filtered export (:func:`filter_by_selected_case_ids`) cannot renumber the
      cases that survive: before M4-2 the SID/SUBCASE was the case's *position*,
      so deselecting one case silently shifted every deck number after it, and a
      solver result labelled ``SUBCASE 3`` meant a different case in two exports
      of the same project;
    * the per-component blocks keep wing / tail / body / gear sets disjoint, which
      is what an assembled multi-component deck (L-1) needs;
    * ``LOAD = 103`` inside ``SUBCASE 103`` is self-documenting, and the deck's
      ``$`` map block (:func:`subcase_map_block`) and the exported case index name
      the governing condition behind it.

    ``sid_base + case_index`` remains the fallback for a result carrying **no**
    ``CaseRef`` at all -- a bare ``WingLoadResult`` built in a test or a caller
    that never ran SELECT still gets a valid, contiguous deck. ``case_ref`` is a
    typed ``Optional`` field on every exportable result (CH-2: read, not probed).
    """
    ref = result.case_ref if result is not None else None
    if ref is not None:
        return subcase_id(ref.case_id)
    return sid_base + case_index


def subcase_map(results: Sequence) -> List[tuple]:
    """``[(subcase_id, case_id, condition, far_reference), ...]`` for ``results``.

    The deck-side half of the case index: what a consumer needs to trace a
    ``SUBCASE`` back to the governing condition without opening another file.
    A result with no ``CaseRef`` contributes its positional SID and an empty id.
    """
    out: List[tuple] = []
    for idx, r in enumerate(results):
        ref = r.case_ref
        out.append((
            _sid(1, idx, r),
            ref.case_id if ref else "",
            ref.condition if ref else str(r.case),
            ref.far_reference if ref else "",
        ))
    return out


def subcase_map_block(results: Sequence) -> List[str]:
    """The deck's ``$`` subcase-map comment block (M4-2 decision 10).

    One line per exported case::

        $ SUBCASE 103 = W-03 -- PHAA -- FAR 23.333(b)

    ``$`` is a comment to every bulk-data parser, so the block is inert; it exists
    so the deck states its own case identity rather than making the reader join it
    to the case-index CSV by position."""
    rows = subcase_map(results)
    if not rows:
        return []
    lines = ["$ ---------------------------------------------------- SUBCASE MAP",
             "$ SUBCASE/SID = SLOADS case id -- condition -- FAR reference"]
    for sid, case_id, condition, far in rows:
        far_txt = f" -- FAR {far}" if far else ""
        # Through the emitter, not hand-fitted. This block used to build its own
        # line and so carried its own width assumption -- fine while every
        # condition name was as short as ``PHAA``, and an overrun the moment one
        # was not: ``one engine out - VC (ultimate) (engine 0)`` (note 44 OR-172)
        # took the turboprop tail decks past 72 columns in both unit systems.
        # The width is the emitter's property, which is the rule the wing decks
        # were already moved to; this is the last block that had not been.
        lines += comment(
            f"SUBCASE {sid} = {case_id or '(no case id)'} -- {condition}{far_txt}")
    return lines





# --------------------------------------------------------------------------- #
# What each applied file says about itself
#
# Three blocks, in the order a reader needs them: what the file *is*, which of
# its load columns are zero in every row and why, and what its identity columns
# mean. The middle one is **derived from the rows being written** (#242).
#
# It used to be prose, per component, stating which columns were structurally
# zero -- and note 56 D-56.9 then re-aggregated the delivered set onto the LRA
# beam's grids, where each load's offset from the grid it lumps onto is carried
# as an exact lever-arm couple. Moments appeared on three axes the notes had
# declared zero "throughout", and four of the six files shipped for a milestone
# stating a zero the data beside it contradicted -- the 2026-09-08 review's C3
# defect class, arriving from the one direction prose cannot defend against: the
# numbers moved and the sentence did not. So the *claim* is now read off the
# rows and the prose supplies only the *reason*, which is what prose is for.
# --------------------------------------------------------------------------- #
#: The Station cell of the one fuselage row that is a reaction and not a mass
#: (#525): the load the wing puts on the body at the wing station.
WING_REACTION_LABEL = "wing carry-through reaction"

#: What an applied row is beside the deck's card at the same grid (#513). One
#: sentence set for the files and the report's appendices: the two were said to
#: be the same load, and no row of any shipped example equals its card.
APPLIED_VERSUS_DECK = (
    "A row is not the exported deck's card at the same grid and case id. The "
    "row is the component's own applied load: its air load and the inertia of "
    "its own mass at the case's load factors. The deck's card is the load of "
    "the balanced airplane at that grid: it adds the closure field, which is "
    "the inertia of the pitch, roll and yaw acceleration the manoeuvre's "
    "unbalanced load produces, with the body-axial drag load and the engine "
    "thrust. The two generally differ at every grid. Apply the deck's cards to "
    "a model of the whole airplane, and these rows to the component on its own.")

#: The components whose file carries :data:`APPLIED_VERSUS_DECK`. The engine
#: file's rows are the deck's cards and say so; the gear file has no deck grid.
_VERSUS_DECK_COMPONENTS = ("wing", "fuselage", "htail", "vtail")

#: Which wing the wing rows are (#524).
WING_ONE_SIDE = (
    "The rows are the starboard (right) wing only: Y is positive outboard on "
    "that wing. For a symmetric case the port wing carries the mirror image. "
    "For a rolling case the rows are the governing side, the one with the "
    "whole air load. A row on the airplane centre line (Y = 0) holds the "
    "starboard half of the load at that grid: for a symmetric case the "
    "full-span load there, and the deck's card, is twice the row.")

#: The point every engine applied row is at, as its Station column names it
#: (#529 item 15): the combined CG ``modules.engine.combined_cg`` states.
ENGINE_POINT = "engine + propeller CG"

def consecutive_id_runs(ids: Sequence[str]) -> List[str]:
    """``ids`` as runs of consecutive case ids: ``EM-06 to EM-09`` (#529 item 15).

    A gyroscopic condition is delivered as its four sign combinations, each its
    own consecutive case id; the sentence that says so names them from the
    rows rather than describing a suffix scheme that retired (note 66).
    """
    runs: List[List[str]] = []
    for cid in ids:
        head, _, num = cid.rpartition("-")
        prev = runs[-1][-1] if runs else None
        if (prev is not None and num.isdigit()
                and prev.rpartition("-")[0] == head
                and prev.rpartition("-")[2].isdigit()
                and int(prev.rpartition("-")[2]) + 1 == int(num)):
            runs[-1].append(cid)
        else:
            runs.append([cid])
    return [r[0] if len(r) == 1 else f"{r[0]} to {r[-1]}" for r in runs]


def gyro_sentence(ids: Sequence[str]) -> str:
    """The sentence naming the gyroscopic sign combinations, or ``""``."""
    if not ids:
        return ""
    return ("Each gyroscopic condition (23.371(b), 25.371) is delivered as its "
            "four sign combinations, each its own case with consecutive case "
            "ids: " + ", ".join(consecutive_id_runs(ids)) + ".")


#: What the fuselage set is, and which of its rows is not a mass (#525).
BODY_FREE_BODY = (
    "The set is a closed free body: the forces of every case sum to zero. The "
    f"row whose Station is '{WING_REACTION_LABEL}' is the load the wing puts "
    "on the body at the wing station, with the couple that closes the set. It "
    "is a reaction and not a mass: its Fx is the reaction to the masses' "
    "longitudinal inertia, not an inertia of its own. Do not apply that row "
    "together with the wing applied-load file of the same flight condition: "
    "the wing's load would be counted twice.")


def _comment_block(text: str) -> str:
    """``text`` as ``#`` comment lines of the applied files' header width."""
    return "".join(f"# {line}\n" for line in textwrap.wrap(
        text, width=72, break_on_hyphens=False))


#: What each file is: its row set, its point, and the rules particular to it.
#: No zero claims here -- see :data:`_APPLIED_ZERO_REASONS`.
_APPLIED_CSV_WHAT = {
    "wing": (
        "# The applied wing load set: one row per delivered grid, summing the\n"
        "# strip loads and concentrated wing masses that lump onto it. Nothing\n"
        "# here is a running total.\n"
        + _comment_block(WING_ONE_SIDE)),
    "fuselage": (
        "# The applied fuselage load set: the body beam's applied loads at the\n"
        "# points on the fuselage loads reference axis the structure is at.\n"
        "# Nothing here is a running total.\n"
        "# Fx is each mass's longitudinal inertia nx*w (design note 21 P-16),\n"
        "# applied on the axis; My carries its couple about the axis from the\n"
        "# mass's own waterline.\n"
        + _comment_block(BODY_FREE_BODY)),
    "htail": (
        "# The applied horizontal tail load set: the strip loads and any\n"
        "# discrete control-surface node, at the grids they are delivered at.\n"
        "# Nothing here is a running total.\n"
        "# Fz is the normal load and My carries the strip torsion about the\n"
        "# surface's span axis, which for this surface is airplane y. A\n"
        "# 'control N' row is a discrete control-surface load, and its force is\n"
        "# that surface's NORMAL load resolved onto the same airplane axis --\n"
        "# Fz here, and Fy on the fin, where the normal is lateral.\n"
        "# This analysis models no chordwise load on either tail surface and no\n"
        "# spanwise acceleration reaches a horizontal tail.\n"),
    "vtail": (
        "# The applied vertical tail load set: the strip loads, any discrete\n"
        "# control-surface node and the T-tail transfer, at the grids they are\n"
        "# delivered at. Nothing here is a running total.\n"
        "# Fy is the normal load and Mz carries the strip torsion about the\n"
        "# surface's span axis, which for a fin is airplane z. TorsionAxis\n"
        "# therefore names the reference of the Mz column on this file, not of\n"
        "# the My column: a lateral load makes no torsion about y.\n"
        "# A 'control N' row is a discrete control-surface load -- rudder or\n"
        "# rudder tab -- and its force is the surface NORMAL load, which on a\n"
        "# vertical surface is lateral and so is carried in Fy, not Fz.\n"
        "# Fz is NOT zero: the fin's span is vertical, so vertical acceleration\n"
        "# on its own mass is an axial column load carried in the same card.\n"
        "# This analysis models no chordwise load on either tail surface.\n"),
    "landing_gear": (
        "# The applied landing gear load set: one row per LANDLOAD case per\n"
        "# loaded wheel, all 33 cases, at the point that case's reaction is\n"
        "# applied at -- the axle or the ground contact point, per FAR 23\n"
        "# Appendix C and the manual's own point-of-load column. The point is\n"
        "# named in the Station column of every row, because it is not the same\n"
        "# point for every case. GID is blank: the point is no grid of the LRA\n"
        "# beam model, which takes the reaction at the gear reference node.\n"
        "# NO CRITICAL-CASE DOWN-SELECT HAS BEEN APPLIED. A ground case sizes a\n"
        "# gear member through a load path this analysis does not model, so\n"
        "# every case is delivered and the ranking is the gear discipline's.\n"
        "# Cases 25-33 are the 23.499 supplementary nose-wheel family: gear\n"
        "# design conditions with no airplane in equilibrium, which is why the\n"
        "# assembled ground deck carries cases 1-24 only.\n"
        "# TorsionAxis is n/a: a point load has no torsion reference axis.\n"),
    "engine": (
        "# The applied engine mount load set: six components at one point, one\n"
        "# row per case, at the combined engine and propeller CG, which the\n"
        f"# Station column names ('{ENGINE_POINT}'). GID is blank: the point\n"
        "# is no grid of the LRA beam model.\n"
        "# Loading is blank by design (#241): an engine-mount condition is\n"
        "# computed at no named CG case. The case index states the mass state\n"
        "# the deck assembles each case at.\n"
        "# Each row is what the engine applies to the airframe, resolved from\n"
        "# its thrust line onto the airplane axes above: thrust forward is a\n"
        "# negative Fx, a downward load a negative Fz, and the torque of a\n"
        "# propeller turning clockwise from the pilot's seat a positive Mx.\n"
        "# These are the loads of the deck's cards for the same case id. The\n"
        "# load-case file engine_mount.csv states the same cases as scalars\n"
        "# about the thrust line, under its own headings and senses.\n"
        "# TorsionAxis is n/a: a point load has no torsion reference axis.\n"),
}

#: Why a load column is zero, per component -- the *reason* half of OR-140.
#:
#: A zero column is published, never dropped, and the reason it is zero is
#: published beside it: dropping the column leaves the reader to decide whether
#: a missing column is a zero or an omission, and printing it bare leaves them
#: reading a *measured* zero. The reason differs per component -- the wing has
#: no lateral condition, the fin no chordwise one, the body beam no producer at
#: all -- which is why this is a table and not a sentence.
#:
#: Whether a column *is* zero is not stated here. It is measured from the rows
#: (:func:`_applied_zero_block`), and ``tests/test_delivered_frame_statement.py``
#: holds the two halves together in both directions: a column that is zero in
#: every row of every example must have a reason here, and a reason here must
#: not name a column the data fills.
_APPLIED_ZERO_REASONS = {
    "wing": {
        "Fy": "the wing carries no spanwise strip load, and no wing condition "
              "in this suite is lateral",
    },
    "fuselage": {
        "Fy": "the body beam has no lateral producer",
        "Mx": "a body station applies a force and no free roll moment",
        "Mz": "a body station applies a force and no free yaw moment",
    },
    "htail": {
        "Fx": "this analysis models no chordwise load on a tail surface",
        "Fy": "no spanwise acceleration reaches a horizontal tail",
        "Mz": "a strip applies forces and a torsion, and the fin-plane bending "
              "the structure carries is those forces through the arms stated "
              "here",
    },
    "vtail": {
        "Fx": "this analysis models no chordwise load on a tail surface",
    },
    "landing_gear": {
        "Mx": "a wheel reaction is a pure force at the point stated here",
        "My": "a wheel reaction is a pure force at the point stated here",
        "Mz": "a wheel reaction is a pure force at the point stated here",
    },
    "engine": {},
}

#: The gear file's second statement about its zeros -- where the couple went.
#: Appended after the derived block, because it answers the question the block
#: raises rather than restating it.
_GEAR_COUPLE_NOTE = (
    "# The couple that carries a wheel reaction to the gear reference point is\n"
    "# in the gear load report (gear_loads.csv), which states both ends of the\n"
    "# leg.\n"
)

#: Why the moment columns of a re-aggregated file are rarely zero (D-56.9).
#:
#: The one sentence that would have prevented this whole class of staleness, and
#: the reason four files could state a zero that had stopped being true: the
#: delivered row is at a beam grid, not at the load's own point, and the offset
#: between them is carried as an exact couple on all three axes. A reader who is
#: not told that reads a fin's Mx as a rolling moment on the fin.
_APPLIED_CSV_GRIDS = (
    "# The rows are at the LRA beam model's grids, not at the load stations:\n"
    "# several stations generally lump onto one grid, and each load is moved\n"
    "# there with the exact lever-arm couple (p - n) x F of its own offset. The\n"
    "# transfer is exact about every reference point, so the set's resultant per\n"
    "# case is unchanged; what it moves is the distribution. This is why the\n"
    "# moment columns are generally non-zero on every axis even where the load\n"
    "# that produced them is a pure force -- those components are lever arms,\n"
    "# not free moments the calc computed. TorsionAxis names the chordwise\n"
    "# reference of the strip torsion inside them.\n"
)

#: What the identity columns are, said once for all six files (#241).
#:
#: Written here rather than into each component's note, because it is the same
#: sentence for every file and a per-file copy is what drifts. ``Case ID`` is the
#: join; ``Case`` is prose and is not unique; ``Loading`` names the CG case the
#: numbers were computed at where the case names one.
_APPLIED_CSV_IDENTITY = (
    "# Case ID is the row's case identity and the key into the load-case index\n"
    f"# (data/{CASE_INDEX_FILENAME} in the issue package), which states that\n"
    "# case's condition, CG, speed, altitude and FAR paragraph. Case is its\n"
    "# description and is NOT\n"
    "# unique -- several cases can and do share one. Loading names the CG case\n"
    "# the numbers were computed at, and is blank where the case names none.\n"
)

#: The load columns, in the order the header states them.
_APPLIED_LOAD_COLUMNS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")


def zero_columns(rows: Sequence["AppliedLoad"]) -> List[str]:
    """Which load columns are zero in **every** row of ``rows`` (#242).

    Measured, not declared. The six components are read the way the file writes
    them -- forces as stored, moments through :func:`applied_body_moments` --
    so this answers the question a reader of the file asks, not the question the
    producer meant to answer.

    An empty row set has no zero columns rather than all six: a file with no rows
    states nothing about its columns.
    """
    if not rows:
        return []
    out: List[str] = []
    for i, name in enumerate(_APPLIED_LOAD_COLUMNS):
        values = ([(r.fx, r.fy, r.fz)[i] for r in rows] if i < 3
                  else [applied_body_moments(r)[i - 3] for r in rows])
        if not any(values):
            out.append(name)
    return out


def _wrapped_comment(text: str, indent: str = "") -> str:
    """``text`` as ``#``-prefixed lines at the width the hand-written blocks use."""
    import textwrap

    return "".join(f"# {indent}{ln}\n"
                   for ln in textwrap.wrap(text, width=70 - len(indent)))


def _applied_zero_block(component: str, rows: Sequence["AppliedLoad"]) -> str:
    """The structural-zero paragraph for ``component``'s delivered ``rows``.

    Two statements, and the difference between them is the whole point. A
    **structural** zero is a column the model cannot fill -- the wing has no
    lateral condition, a wheel reaction is a pure force -- and it is published
    with its reason, per OR-140, so that a consumer writing cards cannot read a
    printed zero as an omission. An **incidental** zero is a column this
    project's configuration happens to leave empty: the ga6's single tractor
    engine fills neither My nor Mz, and a twin's does. Printing the second with
    the first's words would tell a reader that a column can never be filled when
    the next airplane fills it.

    Which columns are zero is measured (:func:`zero_columns`); which of them are
    zero *structurally* is the component's entry in
    :data:`_APPLIED_ZERO_REASONS`. A column named there that the rows fill is a
    stale reason, and the guard fails on it rather than this function papering
    over it -- that is the failure this whole block exists to make impossible.
    """
    reasons = _APPLIED_ZERO_REASONS[component]
    zeros = zero_columns(rows)
    out = ""
    structural = [n for n in zeros if n in reasons]
    if structural:
        out += ("# STRUCTURAL ZEROS -- published, never dropped, so that a zero\n"
                "# here is not read as an omission:\n")
        for name in structural:
            out += _wrapped_comment(
                f"{name} is zero in every row: {reasons[name]}.", indent="  ")
    incidental = [n for n in zeros if n not in reasons]
    if incidental:
        out += _wrapped_comment(
            "ALSO ZERO, but not structurally -- this project's configuration "
            "does not fill "
            f"{'them' if len(incidental) > 1 else 'it'}, and another's may:")
        for name in incidental:
            out += _wrapped_comment(f"{name} is zero in every row.", indent="  ")
    return out




# --------------------------------------------------------------------------- #
# The applied load set -- what a structures model has cards for
# --------------------------------------------------------------------------- #
#: The applied set's spanwise force component. Structurally zero for the wing:
#: no producer exists in the AIRLOADS/WINGINER chain and no delivered wing
#: condition is lateral. Named rather than written ``0.0`` inline so the day a
#: lateral wing condition arrives, the compiler's own search finds every place
#: that assumed it away.
_NO_SPANWISE_STRIP_LOAD = 0.0

#: The applied set's free bending. Structurally zero by strip theory: all of
#: ``Mxx``/``Mzz`` is the applied forces acting through the spanwise arms these
#: coordinates already state.
_NO_FREE_BENDING = 0.0
#: The body beam's structurally absent components, named rather than written
#: ``0.0`` three times: the fuselage stations carry vertical and axial load only
#: (the axial since design note 21 P-16, #218 -- each row's ``fx`` and, as its
#: free ``Myy``, the couple of that load about the beam line). Each is a
#: statement about the load set, and OR-140 prints the column either way.
_NO_BODY_LATERAL_LOAD = 0.0
_NO_BODY_FREE_TORSION = 0.0
#: What the body beam's ``Myy`` is stated about. ``BodyLoadResult`` carries no
#: ``torsion_axis`` of its own -- the beam has exactly one, it is the fuselage
#: loads reference axis, and it is named here so the row's in-band statement
#: reads the same as every other component's.
_BODY_TORSION_AXIS = "fuselage loads reference axis"


#: The components an applied set can be produced for (note 44 OR-141).
#:
#: One row shape for the whole airframe. Until 2026-09-07 this record was the
#: wing's alone and the other three appendices each assembled their own, which
#: is how Appendices D and E came to omit applied load the deck emits (OR-143):
#: four assemblers of one load set, three of them with no gate tying them to a
#: card. The component is carried on the row because the beam-frame -> body-axis
#: moment map depends on it -- a surface's torsion is about its **span** axis,
#: and the fin's span is not the wing's.
APPLIED_COMPONENTS = ("wing", "fuselage", "htail", "vtail",
                      "landing_gear", "engine")

#: The two components whose applied set is a **point load**, not a beam.
#:
#: A gear leg and an engine mount deliver a force (and, for the mount, a couple)
#: at a named point rather than a distribution along a station axis, so they have
#: no torsion reference axis and their free moments are already right-handed
#: about CID 0. They join the applied set anyway because the question a reader
#: asks of every element is the same one -- what do I apply, where, for which
#: case, at what factor -- and answering it in one shape for four components and
#: a different shape for two is what left the load-case index carrying no load on
#: 344 of ``ga6_normal``'s 347 rows (note 44 OR-186).
_POINT_LOAD_COMPONENTS = ("landing_gear", "engine")

#: What a point-load row states instead of a torsion reference axis.
_NO_TORSION_AXIS = "n/a (point load)"


def case_identity(ref: Optional[CaseRef]) -> Tuple[str, str]:
    """``(case_id, loading)`` -- what an applied row states about its case (#241).

    One owner for the two identity strings every producer below copies onto its
    rows, so a set cannot come to carry the minted id of one case and the loading
    of another. Both are read off the :class:`~sloads.models.results.CaseRef` the
    module that named the condition minted, never re-derived: the id is the one
    the load-case index is keyed by (``LG-07``, ``EM-04``) and the loading is the
    named CG the case was computed at (``fwd light``), which is what separates
    LANDLOAD's 33 cases from the eight *descriptions* they share.

    A result carrying no ``CaseRef`` yields two empty strings, which is what the
    file then prints: a row whose case was never named states so, rather than
    borrowing an identity from its neighbour.
    """
    if ref is None:
        return ("", "")
    return (ref.case_id, ref.cg)


@dataclass(frozen=True)
class AppliedLoad:
    """One applied load of an airframe component's set.

    A wing strip or concentrated wing mass, a fuselage beam station, or a tail
    strip / control-surface node / T-tail transfer node -- one shape for all of
    them, keyed by ``component`` (:data:`APPLIED_COMPONENTS`).

    The **applied** set, not the carried one: ``fz``/``fx`` are the load the
    strip or the mass exerts and ``myy_free`` the section moment that is not
    already a force acting through an arm. A model that puts ``fz``/``fx`` at
    ``(x, y, z)`` generates every transfer term itself from its own geometry,
    so re-applying them would count them twice -- which is why this record
    carries ``myy_free`` and not the increment of the cumulative ``myy``. The
    two are different quantities and can differ in sign (``ga6_normal`` PHAA,
    inboard strips).

    A concentrated mass is a pure force: ``myy_free`` is zero and ``gid`` is
    ``None``, because the exported deck has no grid at its coordinates (the
    LRA beam model's mesh is joint-driven and puts no node at a mass's own
    coordinates). Its ``label`` is the mass's entered name.

    **All six components are carried, three of them structurally zero.** A
    consumer building FORCE/MOMENT cards needs the whole vector, and a set that
    published only its non-zero half would leave the reader to decide whether a
    missing column is zero or merely unstated. So:

    * ``fy`` is ``0.0``. The wing chain has no producer for a spanwise strip
      load (``WingStationLoad.f_span`` is the fin's, whose span is airplane
      ``z``), and every delivered wing condition is symmetric or rolling -- no
      lateral condition exists for the wing -- so the zero is a property of the
      load set, not only of the model.
    * ``mxx_free`` and ``mzz_free`` are ``0.0``. A strip applies forces and a
      section moment about the span axis and nothing else; the whole of the
      cumulative ``Mxx`` and ``Mzz`` is those forces acting through spanwise
      arms, which a model regenerates from these coordinates. Publishing a free
      bending here would double count it.

    Moments are stored in the **calc's** sign convention (positive-magnitude
    beam integrals for ``mxx_free``/``mzz_free``), the same as
    :class:`~sloads.models.results.WingStationLoad`; the map to right-handed
    CID-0 body components is :func:`applied_body_moments`, which is the one
    place the ``Mzz -> -z`` asymmetry is applied.

    Values are LIMIT, Imperial (lb, lb-in, in) -- raw calc units, as everywhere
    else in this package; ``safety_factor`` is the case's own limit->ultimate
    factor, and each consumer scales at its own boundary.
    """

    case: str
    case_id: str
    label: str
    gid: Optional[int]
    x: float
    y: float
    z: float
    fx: float
    fy: float
    fz: float
    mxx_free: float
    myy_free: float
    mzz_free: float
    safety_factor: float
    torsion_axis: str
    #: The named loading (CG) this case was computed at, off its own ``CaseRef``
    #: (:func:`case_identity`). Empty when the case names none -- an engine-mount
    #: condition is not a weight-and-balance case -- and never guessed. It is the
    #: whole of what separates LANDLOAD's cases 1, 2 and 3 from each other: one
    #: description, three loadings, three sets of wheel reactions (#241).
    loading: str = ""
    #: The case's load type (``safety_factors.load_type_of``), carried beside the
    #: factor because it owns the LIMIT or ULTIMATE class the file's header
    #: states (#516). Every builder sets it; a row without one is refused by
    #: ``safety_factors.is_ultimate``.
    load_type: str = ""
    #: Which component's set this row belongs to. Defaulted to ``"wing"`` so the
    #: field is additive to every existing construction site, and read by
    #: :func:`applied_body_moments` -- the whole reason it is on the row.
    component: str = "wing"
    #: Whether this row's moments are **already** right-handed about CID 0.
    #:
    #: False for every row a beam produces, which is the rule: moments are
    #: stored in the calc's own convention and mapped once, by component. The
    #: exception is the T-tail transfer node -- the one load on a fin deck that
    #: is not in the fin's frame at all, but the horizontal tail above it
    #: handing down a vertical force and a pitching moment about *its* span
    #: axis. Mapping that through the fin's rule would put the h-tail's pitching
    #: moment on the fin's torsion axis. The deck already treats it as its own
    #: case (``coordinates.ttail_transfer_to_airplane``); this is the same
    #: exception, declared on the row rather than left to a reader to infer.
    body_moments: bool = False
    #: Whether this row is stated at an **LRA beam grid** rather than at the
    #: load's own point (note 56 D-56.9, #242).
    #:
    #: True only on what :func:`aggregate_to_lra` returns. It is the difference
    #: between a row whose moments are the calc's free moments and a row whose
    #: moments also carry the lever-arm couple of the offset to its grid, and the
    #: delivered file has to say which it is holding -- a fin row's Mx is a
    #: rolling moment in the first reading and an arm in the second. Carried on
    #: the row because it is per-set and not per-component: the two components
    #: that are never re-aggregated say so, and a project whose geometry builds
    #: no beam falls back to the station-level rows, which are not at grids
    #: either.
    at_grid: bool = False


def applied_load_rows(arg: ResultsArg) -> List[AppliedLoad]:
    """The applied wing load set, one record per strip and per concentrated mass.

    The single owner of that row shape: the oracle report's Appendix B.1 table
    and :func:`applied_load_csv` are both views of this list. For one project
    they are the same rows; the report gives the table the FAR 23 reduction and
    the file the project as entered (design note 87).

    Sums back to the cumulative NETLOADS distributions exactly -- shear and
    drag by direct summation, bending and torsion once the model applies each
    force through the arm these coordinates state.
    """
    out: List[AppliedLoad] = []
    for result in _as_results(arg):
        sf, load_type = case_sf(result), load_type_of(result)
        # The field is typed on the result (M4-16: no getattr default here).
        case_id, loading = case_identity(result.case_ref)
        for i, s in enumerate(result.stations):
            out.append(AppliedLoad(
                case=result.case, case_id=case_id, loading=loading,
                label=str(i + 1),
                gid=station_gid(i), x=s.x, y=s.y, z=s.z,
                fx=s.fx, fy=_NO_SPANWISE_STRIP_LOAD, fz=s.fz,
                mxx_free=_NO_FREE_BENDING, myy_free=s.myy_free,
                mzz_free=_NO_FREE_BENDING,
                safety_factor=sf, load_type=load_type, torsion_axis=result.torsion_axis))
        for mass in result.point_loads:
            out.append(_applied_point_load(result, mass, sf, case_id, loading, load_type))
    return out


def _applied_point_load(result: WingLoadResult, mass: ConcentratedLoad,
                        sf: float, case_id: str,
                        loading: str, load_type: str) -> AppliedLoad:
    """One concentrated wing mass as its applied point load (zero free moment)."""
    return AppliedLoad(
        case=result.case, case_id=case_id, loading=loading,
        label=mass.name or "point mass",
        gid=None, x=mass.x, y=mass.y, z=mass.z,
        fx=mass.fx, fy=_NO_SPANWISE_STRIP_LOAD, fz=mass.fz,
        mxx_free=_NO_FREE_BENDING, myy_free=0.0,
        mzz_free=_NO_FREE_BENDING,
        safety_factor=sf, load_type=load_type, torsion_axis=result.torsion_axis)


def fuselage_applied_load_rows(arg, project: Optional[Project] = None
                               ) -> List[AppliedLoad]:
    """The applied fuselage load set, one record per station of the body beam.

    ``Fz`` is the whole of the force: the body beam carries the station
    inertia, the balancing tail load and the wing reaction, all vertical. There
    is no producer for a fore-aft or lateral applied load on the beam, so
    ``Fx``/``Fy`` and the free torsion are structurally zero and are published
    as such (note 44 OR-140). One row carries a free moment: the wing reaction
    at the wing station (note 64 D-64.5) is a force **and** the closing couple
    the wing post transmits, ``My`` right-handed about the airplane's +y, and
    it rides on the row as the station's own free moment. A spar station
    (``source == "root"``) applies nothing and is not a row of this set.

    The point is where the *structure* is, not where the mass is: the beam runs
    down the centre plane on the fuselage loads reference axis, so ``y`` is zero
    by construction and ``z`` is that axis's waterline at the station. ``project``
    supplies the axis; without it the waterline is unknown and is published as
    zero rather than guessed.
    """
    from ..derived_geometry import fuselage_lra

    # ``fuselage_lra`` is total: an airplane with no body geometry entered
    # comes back as the "none" source, so nothing here is caught (#316).
    lra = fuselage_lra(project) if project is not None else None
    out: List[AppliedLoad] = []
    for result in _body_results(arg):
        sf, load_type = case_sf(result), load_type_of(result)
        case_id, loading = case_identity(result.case_ref)
        for gid, s in zip(body_station_gids(result), result.stations):
            if s.source == "root":
                continue
            out.append(AppliedLoad(
                case=result.case, case_id=case_id, loading=loading,
                label=(WING_REACTION_LABEL if s.source == "reaction"
                       else str(gid)), gid=gid,
                x=s.x, y=0.0, z=(lra.z_at(s.x) if lra is not None else 0.0),
                fx=s.fx, fy=_NO_BODY_LATERAL_LOAD, fz=s.fz,
                mxx_free=_NO_FREE_BENDING, myy_free=s.couple,
                mzz_free=_NO_FREE_BENDING,
                safety_factor=sf, load_type=load_type, torsion_axis=_BODY_TORSION_AXIS,
                component="fuselage", body_moments=True))
    return out


def tail_applied_load_rows(arg, component: str) -> List[AppliedLoad]:
    """The applied load set of one tail surface, in the deck's own terms.

    **Every load the spanwise deck emits for this surface, and nothing else**
    (note 44 OR-143). Until 2026-09-07 the report assembled this itself from the
    strip normal force alone, so the strip torsion and the fin's span-axis
    axial -- both on cards the deck writes -- were absent from an appendix that
    stated it was the same load. Three rows per case were missing entirely: the
    discrete control-surface nodes and the T-tail transfer.

    Each row's point comes from the same mapper the deck's ``GRID`` cards use,
    and each row's forces are already in airplane axes, because the maps that
    put them there are the surface's own and belong beside the geometry rather
    than at four call sites. The moments stay in the beam's convention and are
    mapped by :func:`applied_body_moments`, except the T-tail transfer, which
    says so on the row.
    """
    if component not in ("htail", "vtail"):
        raise ValueError(
            f"tail_applied_load_rows: component {component!r} is not "
            "'htail' or 'vtail'")
    out: List[AppliedLoad] = []
    for r in _tail_span_results(arg, component):
        sf, load_type = case_sf(r), load_type_of(r)
        case_id, loading = case_identity(r.case_ref)
        stations = list(r.stations)
        for i, st in enumerate(stations):
            x, y, z = tail_station_to_airplane(st.x, st.y, component, st.z)
            # Normal and span-axis loads are two components of one applied
            # force -- the deck puts them on one card, and so does this row.
            nx, ny, nz = tail_force_to_airplane(st.fz, component)
            ax, ay, az = tail_axial_to_airplane(st.f_span, component)
            out.append(AppliedLoad(
                case=r.case, case_id=case_id, loading=loading,
                label=str(i + 1),
                gid=tail_span_gid(component, i), x=x, y=y, z=z,
                fx=nx + ax, fy=ny + ay, fz=nz + az,
                mxx_free=_NO_FREE_BENDING, myy_free=st.myy_free,
                mzz_free=_NO_FREE_BENDING,
                safety_factor=sf, load_type=load_type, torsion_axis=r.torsion_axis,
                component=component))
        for i, cp in enumerate(r.control_loads):
            x, y, z = tail_station_to_airplane(cp.x, cp.y, component, cp.z)
            fx, fy, fz = tail_force_to_airplane(cp.f_normal, component)
            out.append(AppliedLoad(
                case=r.case, case_id=case_id, loading=loading,
                label=f"control {i + 1}", gid=tail_control_gid(component, i),
                x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                mxx_free=_NO_FREE_BENDING, myy_free=cp.m_torsion,
                mzz_free=_NO_FREE_BENDING,
                safety_factor=sf, load_type=load_type, torsion_axis=r.torsion_axis,
                component=component))
        transfer = r.tip_transfer
        if transfer is not None and stations:
            tip = stations[-1]
            x, y, z = tail_station_to_airplane(tip.x, tip.y, component, tip.z)
            fvec, mvec = ttail_transfer_to_airplane(transfer.fz, transfer.myy,
                                                    transfer.mxx)
            out.append(AppliedLoad(
                case=r.case, case_id=case_id, loading=loading,
                label="T-tail transfer",
                gid=tail_span_gid(component, len(stations) - 1),
                x=x, y=y, z=z, fx=fvec[0], fy=fvec[1], fz=fvec[2],
                mxx_free=mvec[0], myy_free=mvec[1], mzz_free=mvec[2],
                safety_factor=sf, load_type=load_type, torsion_axis=r.torsion_axis,
                component=component, body_moments=True))
    return out


def gear_applied_load_rows(project: Project) -> List[AppliedLoad]:
    """The landing gear's applied load set: one row per case per loaded wheel.

    **All 33 LANDLOAD cases** (note 44 OR-184/OR-188), against the assembled
    ground deck's 24. No critical-case down-select survives into this set: a
    ground case sizes a gear member through a load path the loads analysis cannot
    see -- a drag brace, a side brace, a trunnion -- so ranking 33 conditions on
    one scalar removes the case a reader needs. Cases 25-33 are the 23.499
    supplementary-nose family, which has no airplane in equilibrium to assemble;
    they are carried here and flagged in the document rather than dropped.

    **The point is not re-decided here.** Each row states the point
    :func:`sloads.gear_loads.application_point_of` names for its case -- the axle
    or the ground contact point, Appendix A's own printed point-of-load column
    (design note 39 AP-1/AP-2) -- and :attr:`~sloads.gear_loads.DeliveredLeg.
    point_name` names it in the row's label. That is what "the one that is
    applicable for the case" means operationally, and it has one owner.

    A wheel reaction is a **pure force**: the free moments are zero, and they are
    published as zeros rather than blanked, on the rule that a reader may not be
    left to decide whether an absent column is a zero or an omission. The
    *delivery* of that force to the gear reference point -- the second point, and
    the couple the lever arm makes there -- is :func:`gear_report_rows`, which is
    where a load applied at one point and received at another is one statement.

    A leg carrying nothing in a case is skipped, matching the free-body report
    beside it; which gears a family lifts clear is stated by the module's own
    condition values, where all three wheels appear and the unloaded ones are
    zero.
    """
    from ..gear_loads import delivered_gear_legs, gear_case_loads
    from ..safety_factors import table_for

    table = table_for(project)
    out: List[AppliedLoad] = []
    cases = gear_case_loads(project)
    legs_by_case = delivered_gear_legs(cases)
    for case in cases:
        sf, load_type = table.required_factor_for(case), load_type_of(case)
        case_id, loading = case_identity(case.case_ref)
        for leg in legs_by_case.get(case.case, ()):
            if not leg.carries_load:
                continue
            x, y, z = leg.point
            fx, fy, fz = leg.force
            out.append(AppliedLoad(
                case=case.description, case_id=case_id, loading=loading,
                label=f"{leg.name} at {leg.point_name}",
                # No grid: the exported ground deck applies the reaction at the
                # gear reference node, not at the point it acts, so naming a
                # grid here would point a consumer at a node these coordinates
                # are not.
                gid=None,
                x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                mxx_free=0.0, myy_free=0.0, mzz_free=0.0,
                safety_factor=sf, load_type=load_type, torsion_axis=_NO_TORSION_AXIS,
                component="landing_gear", body_moments=True))
    return out


def _stated_factor(rec: Any) -> float:
    """The factor an engine-mount load row states; refused when there is none.

    An applied row is a load, so its condition is a load case and the table
    gave it a factor. A row without one is a defect upstream, and a substituted
    1.0 would state a limit load as already ultimate (#499, P1 rule 9).
    """
    if rec.safety_factor is None:
        raise ValueError(
            f"engine-mount load {rec.case_id or rec.description!r} states a "
            "load and no safety factor (safety_factor); its condition names "
            "no load type the table could stamp")
    return float(rec.safety_factor)


def _engine_axes(project: Project, conditions: Sequence[Any]) -> List[Tuple[float, float, float]]:
    """Each engine condition's thrust axis, in the module's own order.

    The module concatenates every engine's conditions and ``engine.run`` mints
    their ids in that order, so each engine takes as many as it produces. A
    count that does not consume the list exactly raises: a row resolved about
    another engine's line would be a guess.
    """
    from ..export.coordinates import engine_thrust_axis
    from ..modules.engine import mount_conditions, resolved_engines

    axes: List[Tuple[float, float, float]] = []
    for eng in resolved_engines(project):
        axis, _assumed = engine_thrust_axis(eng)
        axes += [axis] * len(mount_conditions(eng, part25=project.is_part25))
    if len(axes) != len(conditions):
        raise ValueError(
            f"engine applied loads: the engines account for {len(axes)} conditions "
            f"and the engine module delivered {len(conditions)}")
    return axes


def engine_applied_load_rows(project: Project) -> List[AppliedLoad]:
    """The engine mount's applied load set: six components at one point per case.

    The mount takes a point load, which is why it has no appendix of its own
    (note 44 OR-158) -- but it is still an element a reader sizes, so it gets its
    own file in the same shape as every other (OR-186). The rows are the engine
    module's own conditions read through :mod:`sloads.load_keys`, including the
    four sign combinations the 23.371(b) gyroscopic condition expands into, so
    this file and the load-case index cannot come to state different loads for
    the same case.

    Each row is what the engine applies to the airframe, in airplane axes at the
    combined engine and propeller CG: :func:`render.point_load_records` resolves
    the module's thrust-line scalars through ``coordinates.engine_applied_load``,
    the owner the deck and the report's table ask (#505), so the moments are
    right-handed about CID 0 and are not routed through a beam's convention.
    """
    from ..registry import get
    from .render import point_load_records

    conditions = get("engine")(project).conditions
    out: List[AppliedLoad] = []
    for rec in point_load_records(conditions, _engine_axes(project, conditions)):
        out.append(AppliedLoad(
            # No loading: an engine-mount condition is not computed at a named
            # CG, and :func:`case_identity`'s rule is that an absent identity is
            # published empty rather than borrowed (#241). Which engine the row
            # belongs to is in the case id and in the tag on the description --
            # ``modules.engine.engine_tags`` keeps that tag unique.
            # The Station names the point, not the case again (#529 item 15).
            case=rec.description, case_id=rec.case_id, label=ENGINE_POINT,
            gid=None,
            x=rec.x, y=rec.y, z=rec.z, fx=rec.fx, fy=rec.fy, fz=rec.fz,
            mxx_free=rec.mx, myy_free=rec.my, mzz_free=rec.mz,
            safety_factor=_stated_factor(rec), load_type=rec.load_type,
            torsion_axis=_NO_TORSION_AXIS,
            component="engine", body_moments=True))
    return out


# --------------------------------------------------------------------------- #
# Re-aggregation onto the LRA grids (note 56 D-56.9, rulings 13-15)
# --------------------------------------------------------------------------- #
#: Which LRA member each component's load set routes to. A wing row picks its
#: side from its own ``y``, because ``WingLoadResult`` is a half-span set and the
#: beam is full-span. Gear and engine are not re-aggregated: their loads are
#: already point loads at model nodes of their own (note 56 §7b, slice 5's
#: "gear and engine nodes are model nodes"), so lumping them onto a chain would
#: move a load path rather than describe one.
_LRA_MEMBER = {"fuselage": "fuselage", "htail": "htail", "vtail": "vtail"}

#: Components whose rows pass through untouched.
_NOT_RE_AGGREGATED = ("landing_gear", "engine")


def _lra_member_for(component: str, row: "AppliedLoad") -> str:
    """The member key ``row`` lumps onto."""
    if component == "wing":
        return "wing-L" if row.y < 0.0 else "wing-R"
    return _LRA_MEMBER[component]


def aggregate_to_lra(rows: Sequence["AppliedLoad"], model,
                     component: str) -> List["AppliedLoad"]:
    """``rows`` summed onto the LRA grids -- **the** delivered applied set (D-56.9).

    Ruling 13: the LRA grids are the reporting grids, and the loads are summed
    to them. The two grid sets do not align and are not meant to -- D-56.4 makes
    the beam mesh load-blind on purpose (note 56 §1.4) -- so several aero
    stations and several concentrated masses generally land on one grid. Each
    load moves to the nearest node of its member with the exact lever-arm couple
    ``(p - n) x F`` (LM-1, owner
    :func:`sloads.gear_loads.transfer_couple`), which is the same rule
    :func:`sloads.export.lra_model.transferred_case_loads` applies to the
    balanced set: one routing rule for the deck and the report, not a second one
    written for the report and kept in step by hand.

    **What this preserves and what it moves.** The transfer is exact about every
    reference point, so the set's resultant is unchanged -- per case, per
    component, to the last bit (gate 13's gated half). What moves is the
    *distribution*: a load that crosses a cut on its way to its node takes its
    contribution to the internal V/M/T at that cut with it. That is a real
    discretization difference and the report states it rather than absorbing it
    (D-56.10, ruling 14); it is not gated with a tolerance, because the size of
    it is a legitimate function of a user-settable grid count (ruling 15).

    The returned rows are in **body axes already** -- a couple is only definable
    there -- so they carry ``body_moments=True`` and
    :func:`applied_body_moments` passes them through. Row order is the member's
    node order, which is stable for a given mesh, and the label is the grid.
    """
    from ..export.lra_model import nearest_node
    from ..gear_loads import transfer_couple

    if not rows:
        return []
    members = model.members
    # Keyed by **(case, gid)**, never by gid alone: ``rows`` carries every case
    # of the component concatenated, so a gid-only key would sum W-01's load at
    # a grid into W-02's -- one aggregated row per grid for the whole file,
    # carrying an arbitrary case's label and factor. The dict is
    # insertion-ordered, so rows come out in first-touch order, which for a
    # chain walked root to tip is the chain's own order, case by case.
    acc: "Dict[Tuple[str, int, bool], AppliedLoad]" = {}
    for row in rows:
        key = _lra_member_for(component, row)
        member = members.get(key) or members["all"]
        node = nearest_node(member, (row.x, row.y, row.z))
        mx, my, mz = applied_body_moments(row)
        cx, cy, cz = transfer_couple((row.x, row.y, row.z), node.pos,
                                     (row.fx, row.fy, row.fz))
        # The wing reaction stays a row of its own at its grid, named: summed
        # into the masses there it reads as an ordinary load (#525).
        reaction = row.label == WING_REACTION_LABEL
        key_cg = (row.case_id or row.case, node.gid, reaction)
        got = acc.get(key_cg)
        if got is None:
            acc[key_cg] = AppliedLoad(
                case=row.case, case_id=row.case_id, loading=row.loading,
                label=WING_REACTION_LABEL if reaction else str(node.gid),
                gid=node.gid, x=node.pos[0], y=node.pos[1], z=node.pos[2],
                fx=row.fx, fy=row.fy, fz=row.fz,
                mxx_free=mx + cx, myy_free=my + cy, mzz_free=mz + cz,
                safety_factor=row.safety_factor, load_type=row.load_type,
                torsion_axis=row.torsion_axis, component=row.component,
                body_moments=True, at_grid=True)
            continue
        acc[key_cg] = replace(
            got,
            fx=got.fx + row.fx, fy=got.fy + row.fy, fz=got.fz + row.fz,
            mxx_free=got.mxx_free + mx + cx,
            myy_free=got.myy_free + my + cy,
            mzz_free=got.mzz_free + mz + cz)
    return list(acc.values())


def applied_loads(component: str, arg,
                  project: Optional[Project] = None) -> List[AppliedLoad]:
    """The applied load set of ``component`` -- the one entry point (OR-141).

    Every applied appendix and every applied CSV is a view of this call, so for
    one project they are the same rows. The file is given the project as entered,
    like the deck, and the appendix the FAR 23 reduction (design note 87).

    **The rows are at the LRA grids** (note 56 D-56.9, ruling 13): the
    station-level set from :func:`station_applied_loads` is re-aggregated by
    :func:`aggregate_to_lra` onto the beam the deck is written at, so the
    appendix row and the ``FORCE``/``MOMENT`` card are one object at one point.
    Several load stations generally sum onto one grid -- the two sets do not
    align, by design (D-56.4).

    ``project`` is **required** for every component: it is what the LRA model is
    built from, and a caller without one cannot be given the delivered set. It
    is not optional-with-a-fallback on purpose -- silently returning the
    un-aggregated rows would hand back a set at grids no artifact carries, under
    a name that promises the opposite. Ask for :func:`station_applied_loads` by
    name when that is what you want, which is what the VMT comparison does.
    """
    if project is None and isinstance(arg, Project):
        # The caller handed the project as the results argument, which every
        # component's producer already accepts. That is not a fallback -- it is
        # the project, under the other parameter name.
        project = arg
    if project is None:
        raise ValueError(
            f"applied_loads({component!r}) needs a project: the delivered set is "
            "stated at the LRA grids (note 56 D-56.9) and the beam is built from "
            "the project. For the calc's own station-level distribution -- the "
            "set before it is lumped -- call station_applied_loads() instead")
    rows = station_applied_loads(component, arg, project)
    if component in _NOT_RE_AGGREGATED:
        return rows
    from ..export.lra_model import build_lra_model

    try:
        model = build_lra_model(project)
    except ValueError:
        # No beam can be built from this geometry, so there are no grids to
        # state the set at, and the honest answer is the station-level set --
        # not a crash in a report section that has nothing to do with the
        # missing datum. ``gid`` is then a station number, as it was before
        # D-56.9.
        #
        # ``ValueError`` and not ``LraRefusal``, deliberately: ``LraRefusal`` is
        # the *named-datum* refusal (BM-3/LM-4), and it is not the only way the
        # builder declines. ``require_integrable_planform`` raises a plain
        # ValueError for a surface whose planform disagrees with its scalar
        # geometry, which is `oracle_report_vtail`'s deliberately inconsistent
        # fixture -- and catching only the subclass turned that fixture's
        # applied appendix from a rendered table into a crash. Every ValueError
        # out of this builder means the same thing to this caller: no beam.
        return rows
    return aggregate_to_lra(rows, model, component)


def station_applied_loads(component: str, arg,
                          project: Optional[Project] = None) -> List[AppliedLoad]:
    """The applied set **before** it is lumped onto the beam -- one row per station.

    The calc's own distribution, at the load-integration stations: 20 wing
    strips, the fuselage's mass/reaction nodes, each tail's spanwise strips.
    This was ``applied_loads`` until note 56 D-56.9 made the delivered set the
    aggregated one; it stays public and named because it is a real quantity with
    two consumers -- the aggregation's input, and the reference curve of the VMT
    comparison D-56.10 adds, which is the whole point of stating what the
    lumping costs.
    """
    if component == "wing":
        return applied_load_rows(arg)
    if component == "fuselage":
        return fuselage_applied_load_rows(arg, project)
    if component in _POINT_LOAD_COMPONENTS:
        # A point-load set is built from the ``Project``, not from a results
        # argument: its producer is a module run, not a beam whose stations the
        # caller already holds. Refusing rather than defaulting, because a caller
        # that reached here without one asked for a set that cannot be built.
        if project is None:
            raise ValueError(
                f"applied_loads({component!r}) needs a project: a point-load set "
                "is built from the module run, not from a results argument")
        return (gear_applied_load_rows(project) if component == "landing_gear"
                else engine_applied_load_rows(project))
    return tail_applied_load_rows(arg, component)


def applied_body_moments(load: AppliedLoad) -> Vec3:
    """``load``'s free moments as a right-handed CID-0 vector (raw lb-in).

    The applied set stores its moments the way the calc does -- ``mxx``/``mzz``
    as positive-magnitude beam integrals -- and a body-axis consumer needs
    ``r x F`` components, which for ``Mzz`` is the negation
    (``CONVENTIONS.md`` §Wing torsion physical sense). That map has one owner,
    :func:`~sloads.export.coordinates.bending_moment_vector`, so this routes
    through it rather than restating the sign: both views of B.1 -- the report
    table and the CSV -- call this and neither carries sign logic of its own.

    **The map depends on the component**, which is why the row carries one. A
    surface's torsion is about its *span* axis: the wing's and the h-tail's span
    is ``y``, so their free torsion is the body ``My`` unchanged, and the body
    beam's bending is about ``y`` for the same reason. The **fin's span is
    ``z``** -- its torsion is ``Mz``, and negated. Returning ``(mx, myy_free,
    mz)`` for every component was right for three of the four and put 4,561
    lb-in of ``ga6_normal`` fin torsion on an axis a lateral force cannot make a
    moment about at all (note 44 OR-142).

    The fin's sign is not restated here: :func:`~sloads.export.coordinates.
    tail_torsion_to_airplane` derives it and the exported deck already calls it,
    so this routes through that owner rather than growing a second copy of the
    one asymmetry a fin deck can get silently backwards.

    Called with the raw-Imperial unit set, so the return is unscaled lb-in; each
    consumer applies its own safety factor and unit conversion afterwards.
    """
    if load.body_moments:
        return (load.mxx_free, load.myy_free, load.mzz_free)
    if load.component in ("htail", "vtail"):
        return tail_torsion_to_airplane(load.myy_free, load.component)
    mx, _zero, mz = bending_moment_vector(load.mxx_free, load.mzz_free)
    return (mx, load.myy_free, mz)


def _applied_csv_fields(u: DeliverableUnits, ultimate: bool = False) -> List[str]:
    """Applied-load CSV header row for unit set ``u`` (D-21: units in-band)."""
    ln = u.length.label
    fo, mo = (load_label(u.force.label, ultimate),
              load_label(u.moment.label, ultimate))
    return [
        # The identity first, and all of it (#241). ``Case`` alone is a
        # description, and a description is not a case: LANDLOAD's 33 conditions
        # share eight of them and a twin's two mounts share three. ``Case ID`` is
        # the minted id the load-case index is keyed by, so a row in this file
        # joins to the condition, CG, speed and FAR paragraph it was computed at
        # instead of to every row that reads the same.
        "Case ID", "Case", "Loading",
        "Station", "GID", f"X ({ln})", f"Y ({ln})", f"Z ({ln})",
        # The whole applied vector, in body axes and in vector order, so a
        # consumer maps column to FORCE/MOMENT component without deciding
        # whether an absent column is a zero or an omission.
        f"Fx ({fo})", f"Fy ({fo})", f"Fz ({fo})",
        f"Mx ({mo})", f"My ({mo})", f"Mz ({mo})",
        # The axis the row's torsion is taken about, in band like SF. Named
        # ``TorsionAxis`` and not ``MyyAxis`` since #242: the fin's torsion is
        # ``Mz`` -- ``applied_body_moments`` puts it there, because a lateral
        # load can make no moment about ``y`` -- so a column called ``MyyAxis``
        # made, on one of the six files, an axis claim the data beside it did
        # not honour. One name, true on every file.
        "TorsionAxis",
        "SF",                      # the case's limit -> ultimate factor
    ]


#: The applied-load CSV each component is delivered as (note 44 OR-141a).
#:
#: One file per surface rather than one airframe file with a component column: a
#: consumer loads the surface they are sizing, and a single file would have to be
#: filtered before it could be used -- the retyping OR-64 exists to prevent, one
#: step further on.
APPLIED_CSV_NAMES = {
    "wing": "wing_applied_loads.csv",
    "fuselage": "fuselage_applied_loads.csv",
    "htail": "htail_applied_loads.csv",
    "vtail": "vtail_applied_loads.csv",
    "landing_gear": "landing_gear_applied_loads.csv",
    "engine": "engine_applied_loads.csv",
}


def applied_load_csv(arg: ResultsArg, header_comment: str = "", *,
                     system: UnitSystem = UnitSystem.IMPERIAL,
                     component: str = "wing",
                     project: Optional[Project] = None) -> str:
    """One component's applied load set as a CSV -- its appendix, as a file.

    For the wing: one row per strip and one per concentrated wing mass, root to
    tip. For the fuselage: one per beam station. For either tail: one per strip,
    plus the discrete control-surface nodes and the T-tail transfer. LIMIT
    throughout (the case's ``SF`` is stated in the last column and applied
    nowhere). This is the file a structures model is built from: every row is a
    load to apply at the point the row states, and nothing in it is a running
    total.

    The rows are :func:`applied_loads`, which is also what the appendix prints
    from, on the FAR 23 reduction (design note 87). They are the applied loads
    alone: the assembled deck adds the inertia that balances each case.

    Written in the solver unit channel, like the LRA deck it states the input
    to -- a set of applied loads is a solver companion, not a human-readable
    deliverable. Since note 56 D-56.2 deleted the per-component decks and their
    span-load companions, these six files are the only applied-load CSVs the
    bundle carries.
    """
    u = solver_units(system)
    rows = list(applied_loads(component, arg, project))
    fields = _applied_csv_fields(u, shared_ultimate(rows))
    x_h, y_h, z_h, fx_h, fy_h, fz_h, mx_h, my_h, mz_h = fields[5:14]
    buf = _io.StringIO()
    writer = csv_text.dict_writer(buf, fields)
    writer.writeheader()
    for load in rows:
        sf = load.safety_factor
        gx, gy, gz = to_grid(load.x, load.y, load.z, u)
        fx, fy, fz = to_force(load.fx, load.fy, load.fz, u)
        # The record is in the calc's moment convention; the body-axis map has
        # one owner and this is it.
        bmx, bmy, bmz = applied_body_moments(load)
        mx, my, mz = to_moment(bmx, bmy, bmz, u)
        writer.writerow({
            "Case ID": load.case_id, "Case": load.case,
            "Loading": load.loading, "Station": load.label,
            # Blank, not a placeholder id: a concentrated mass has no grid in
            # the exported deck, and inventing one here would read as a node a
            # consumer could reference.
            "GID": "" if load.gid is None else load.gid,
            # note 65 exempt: the solver channel's companion CSV (D-65.8) --
            # its decimals are the deck's, not the report's
            x_h: f"{gx:.3f}", y_h: f"{gy:.3f}", z_h: f"{gz:.3f}",  # note 65 exempt
            fx_h: f"{fx:.1f}", fy_h: f"{fy:.1f}", fz_h: f"{fz:.1f}",  # note 65 exempt
            mx_h: f"{mx:.0f}", my_h: f"{my:.0f}", mz_h: f"{mz:.0f}",  # note 65 exempt
            "TorsionAxis": load.torsion_axis,
            "SF": sf_str(sf),
        })
    # What the file is, which of its columns are zero *in the rows just
    # written*, how to read it if the rows are at grids, and what the identity
    # columns mean -- in that order, because that is the order a reader needs
    # them and because only the second is allowed to be derived (#242).
    zeros = _applied_zero_block(component, rows)
    if component == "landing_gear" and zeros:
        zeros += _GEAR_COUPLE_NOTE
    if component == "engine":
        # Named from the rows, so a project with no gyroscopic case (a
        # reciprocating single) is promised none (#228, #529 item 15).
        gyro = [r.case_id for r in rows if r.load_type.startswith("GYROSCOPIC")]
        if gyro:
            zeros = _comment_block(gyro_sentence(gyro)) + zeros
    grids = _APPLIED_CSV_GRIDS if rows and rows[0].at_grid else ""
    versus = (_comment_block(APPLIED_VERSUS_DECK)
              if component in _VERSUS_DECK_COMPONENTS else "")
    return (header_comment + _APPLIED_CSV_WHAT[component] + versus
            + _withheld_block(component, project)
            + zeros + grids + _APPLIED_CSV_IDENTITY + buf.getvalue())


def _withheld_block(component: str, project: Optional[Project]) -> str:
    """The fuselage conditions this file leaves out and what stands in for each.

    A critical condition whose loading the weight items cannot produce has no
    rows (#507): a reader who looks for its id finds the reason and the id of
    its substitute here, in the file, and not only in the case index."""
    if component != "fuselage" or project is None:
        return ""
    from ..modules.body_loads import tail_entry_notes, withheld_notes

    try:
        notes = withheld_notes(project)
    except MissingInputError:
        # No flight envelope: the builder delivered no fuselage row either, and
        # the file's own refusal says why. There is no selection to leave out.
        return ""
    # Where the tail row is, and what it carries (#509): the row is at the
    # tail's joint with a couple, or on its line of action as an assumption.
    tail = "".join(_comment_block("TAIL LOAD: " + note)
                   for note in tail_entry_notes(project))
    return tail + "".join(f"# NOT IN THIS FILE: {note}\n" for note in notes)


def write_applied_load_csv(arg: ResultsArg, path: str, *,
                           header_comment: str = "",
                           system: UnitSystem = UnitSystem.IMPERIAL,
                           component: str = "wing",
                           project: Optional[Project] = None) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(applied_load_csv(arg, header_comment, system=system,
                                  component=component, project=project))


















# --------------------------------------------------------------------------- #
# Side-of-body internal loads (step 13, note 24 R-3)
# --------------------------------------------------------------------------- #
#: A station this close (in) to the side of body is *at* it -- the existing node
#: becomes the SOB reporting node instead of a coincident duplicate.
_SOB_COINCIDENT_TOL = 1e-9


@dataclass
class SobInternalLoads:
    """The wing internal load at the side-of-body cut, in the calc's columns.

    The **wing root design load** (step 13): shear / bending / torsion carried
    across the wing-to-fuselage joint at butt line ``y`` -- distinct from the
    half-span totals, which include the centre-box strip loads inboard of the
    joint and overstate root bending by ~23 % on the reference GA wing (plan 10
    §1.1). Columns and signs are the span CSV's cumulative set (``Sz``/``Sx``/
    ``Mxx``/``Myy``/``Mzz``), torsion about the case's stated axis; magnitudes
    are LIMIT like every load sloads delivers (OR-116)."""
    y: float
    sz: float
    sx: float
    mxx: float
    myy: float
    mzz: float


def sob_internal_loads(result: WingLoadResult, sob_y: float) -> SobInternalLoads:
    """Closed-form SOB internal load: the applied nodal loads outboard, summed.

    One of the **two ways** the side-of-body load is stated (note 24 R-3), and
    the reference the other -- the solver's CBAR end force in the first element
    outboard of the SOB node -- is gated against in the round-trip harness.
    Each exported nodal load at ``p`` contributes its force plus the lever-arm
    couple about the cut (``fz*(y - sob_y)`` and the concentrated-mass offset
    couples ``mx``/``mz``, which restore lever arms the station table cannot
    carry), so the sum is exactly the static resultant of everything the deck
    applies outboard of the cut. A station coincident with the cut counts as
    outboard: the joint carries the loads applied *at* it.

    The general transfer rule this instantiates -- a load at ``p`` moved to
    node ``n`` carries the couple ``(p - n) x F`` -- has its single owner in
    :func:`sloads.export.coordinates.transfer_couple` (note 24 R-11, shipped
    with the step 12 LRA exporter).
    """
    loads = wing_nodal_loads(result)
    x_cut, _y, z_cut = sob_reference_point(result, sob_y)
    sz = sx = mxx = myy = mzz = 0.0
    for nl in loads:
        if nl.y < sob_y - _SOB_COINCIDENT_TOL:
            continue
        arm = nl.y - sob_y
        sz += nl.fz
        sx += nl.fx
        mxx += nl.fz * arm + nl.mx
        mzz += nl.fx * arm + nl.mz
        # Torsion is a genuine transfer now that the cards carry free moments:
        # the chordwise and vertical arms to the cut, plus the free moment
        # itself. Under the old differenced cards ``my`` already held the
        # transfer and this term would have doubled it (note 46 OR-67).
        myy += (nl.z - z_cut) * nl.fx - (nl.x - x_cut) * nl.fz + nl.my
    return SobInternalLoads(sob_y, sz, sx, mxx, myy, mzz)


def sob_reference_point(result: WingLoadResult,
                        sob_y: float) -> Tuple[float, float, float]:
    """The point the side-of-body loads are stated about: the LRA at ``sob_y``.

    One owner, because a torsion is only defined about a point and the two
    halves of the side-of-body statement -- :func:`sob_internal_loads` outboard
    and :func:`sob_collapsed_load` inboard -- must be about the *same* one or
    their sum is not the half-span total. Before the cards carried free torsion
    the question did not arise: the summed ``my`` had no chordwise dependence,
    so any reference gave the same answer and a caller could pass a placeholder.
    Now it cannot (note 46 OR-67).
    """
    x, z = _lra_point_at(wing_nodal_loads(result), sob_y)
    return (x, sob_y, z)


def _lra_point_at(loads: List[NodalLoad], y: float) -> Tuple[float, float]:
    """The ``(x, z)`` of the loads reference axis at span station ``y``.

    The deck's nodes lie on the LRA, so the axis between them is the straight
    line this interpolates; outside the loaded span it is held at the end node.
    A torsion is only defined about a point, and the side-of-body cut needs one
    that is on the same axis as the stations it is compared against.
    """
    if not loads:
        return (0.0, 0.0)
    if y <= loads[0].y:
        return (loads[0].x, loads[0].z)
    for a, b in zip(loads, loads[1:]):
        if y <= b.y:
            span = b.y - a.y
            f = (y - a.y) / span if span else 0.0
            return (a.x + f * (b.x - a.x), a.z + f * (b.z - a.z))
    return (loads[-1].x, loads[-1].z)












# --------------------------------------------------------------------------- #
# Body (fuselage) station GIDs
# --------------------------------------------------------------------------- #
# The fuselage net distribution (Ch 15) is a longitudinal beam: each station
# carries an applied vertical force (inertia + tail air load + wing reaction)
# that sums to zero in equilibrium. Note 56 D-56.2 deleted the per-component
# deck that wrote those as cards; what stays is the **numbering**, because the
# fuselage applied-load set and the CONM2 mass export both state which station
# they are at, and they have to agree.
#
# GIDs are keyed off each station's provenance (``BodyStationLoad.source``), not
# its index in the merged table: the wing reaction row and the two spar rows
# (note 64 D-64.2/D-64.5) sit in the middle of the beam, and an index-based GID
# would have renumbered every mass station aft of the wing whenever the spar
# stations changed. Mass/tail stations therefore keep the historical
# ``1001 + i`` in nose->tail order and the reaction/spar rows take a disjoint
# block at ``1501 +``.
_BODY_MASS_BAND = band("body-mass")          # 1001-1500
_BODY_CARRY_BAND = band("body-reaction")     # 1501-2000

#: ``BodyStationLoad.source`` values that belong to the reaction-node GID block:
#: the wing reaction at the wing station and the two spar rows (note 64). The
#: two historical names are kept so a result written before note 64 still
#: numbers stably.
_BODY_REACTION_SOURCES = ("reaction", "root", "carry", "correction")


def beam_station_gid(index: int) -> int:
    """GID of the ``index``-th **fuselage mass station**, nose->tail.

    The station table is the mass SSOT's
    (:func:`sloads.mass_distribution.fuselage_beam_stations`), and its stations
    all enter :func:`body_station_gids` with ``source="mass"`` -- so they take
    the ``1001+`` block in order. Exposed so the CONM2 mass export attaches to
    the same nodes the fuselage applied-load set states, rather than re-deriving
    the numbering (``CLAUDE.md`` practice 3).
    """
    return _BODY_MASS_BAND.allocate(index)


def body_station_gids(result: BodyLoadResult) -> List[int]:
    """Stable sbeam GIDs for one body result's stations, in table order.

    Fuselage mass stations and the tail air-load station number from the
    ``body-mass`` band in nose->tail order; the wing reaction row and the two
    spar rows from ``body-reaction``. Keying on ``source`` keeps a mass
    station's GID fixed no matter how many reaction rows are inserted around
    it."""
    gids: List[int] = []
    n_mass = 0
    n_reaction = 0
    try:
        for s in result.stations:
            if s.source in _BODY_REACTION_SOURCES:
                gids.append(_BODY_CARRY_BAND.allocate(n_reaction))
                n_reaction += 1
            else:
                gids.append(_BODY_MASS_BAND.allocate(n_mass))
                n_mass += 1
    except ValueError as exc:
        raise ValueError(
            f"body export: {n_mass} mass and {n_reaction} reaction stations "
            f"exceed their GID band (would collide with the next band) -- {exc}"
        ) from None
    return gids




def _body_results(arg: "Union[Project, BodyLoadResult, Sequence[BodyLoadResult]]") -> List[BodyLoadResult]:
    if isinstance(arg, Project):
        if arg.loads is None or not arg.loads.body_net:
            raise MissingInputError(
                "Project has no net body loads to export -- run the 'body_loads' "
                "module (build_body_loads) first so Project.loads.body_net is set."
            )
        return list(arg.loads.body_net)
    if isinstance(arg, BodyLoadResult):
        return [arg]
    results = list(arg)
    if not results:
        raise MissingInputError("no body-load results to export")
    return results




































# --------------------------------------------------------------------------- #
# Spanwise empennage station GIDs (plan 09 T4)
# --------------------------------------------------------------------------- #
# Note 56 D-56.2 deleted the spanwise tail decks; the **numbering** stays,
# because the h-tail and fin applied-load sets state which station each row is
# at, and the LRA model ties its own chains to the same named points. The two
# surfaces do not share an axis map -- the h-tail spans ``y`` and loads ``fz``,
# the fin spans ``z`` and loads ``fy`` -- but that mapping is **not** written
# here: it comes from ``coordinates.py``, the single owner, which is also where
# the fin's torsion sign is derived (plan 09 §2 axes note).
_TAIL_SPAN_BANDS = {"htail": band("tail-span-htail"),
                    "vtail": band("tail-span-vtail")}


def tail_span_gid(component: str, i: int) -> int:
    """GID of spanwise station ``i`` of ``component``.

    Its own band per surface, registered in :mod:`sloads.export.bands` and
    proved disjoint from every other family there -- so an assembled airframe
    can carry both surfaces at once. The claim used to live in this docstring
    alone, and was false for two months against the balanced deck (review F-C1).
    """
    gid_band = _TAIL_SPAN_BANDS.get(component)
    if gid_band is None:
        raise ValueError(
            f"tail span export: unknown component {component!r} -- expected "
            "'htail' or 'vtail'; it has no GID block")
    return gid_band.allocate(i)


_TAIL_CONTROL_BANDS = {"htail": band("tail-control-htail"),
                       "vtail": band("tail-control-vtail")}


def tail_control_gid(component: str, i: int) -> int:
    """GID of hinge/actuator node ``i`` of ``component``'s control surface (T6).

    Its own band per surface, for the reason the registry states: a hinge station
    is not a strip midpoint, so it is a different point, and a load set that
    gained hinges must not renumber the strips beside them.
    """
    gid_band = _TAIL_CONTROL_BANDS.get(component)
    if gid_band is None:
        raise ValueError(
            f"tail control export: unknown component {component!r} -- expected "
            "'htail' or 'vtail'; it has no GID block")
    return gid_band.allocate(i)


def _tail_span_results(arg, component: str) -> List:
    """The spanwise results to state an applied load set for, one surface."""
    if isinstance(arg, Project):
        loads = arg.loads
        # An explicit map, not an attribute probe: an unknown component is a
        # caller error and says so, instead of reading as "no loads" (CH-2).
        slices = ({"htail": loads.htail_span, "vtail": loads.vtail_span}
                  if loads else {"htail": [], "vtail": []})
        if component not in slices:
            raise ValueError(
                f"tail span export: unknown component {component!r} -- expected "
                "'htail' or 'vtail'")
        slice_ = slices[component]
        if not slice_:
            raise MissingInputError(
                f"Project has no spanwise {component} loads to export -- run the "
                f"'tail_span' module (build_tail_span) first so "
                f"Project.loads.{component}_span is set.")
        return list(slice_)
    results = [arg] if isinstance(arg, TailSpanResult) else list(arg)
    if not results:
        raise MissingInputError(f"no spanwise {component} results to export")
    return results


























