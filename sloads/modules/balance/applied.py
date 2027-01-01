"""The applied sets -- every load an assembled case carries before closure.

Part of :mod:`sloads.modules.balance` (#191); the subsystem docstring is the
package's, and the seam rule it states is what decides membership here: a load a
free-body cut introduces is never applied. Wing air and inertia, the body's
inertia and axial force, the entered hub thrust and the two tail distributions,
plus :func:`_free_moments`, which recovers the section pitching moment AIRLOADS
reports cumulatively.
"""

from __future__ import annotations

import math
from dataclasses import replace
from math import cos, pi, radians, sin
from typing import Collection, List, Sequence, Tuple

from ...constants import POLAR_TRUSTED_ALPHA_DEG, dynamic_pressure_psf
from ...derived_geometry import body_drag_waterline, require_wing_reference, wing_plane
from ...export.coordinates import (
    reflect_force,
    reflect_moment,
    reflect_point,
    reflect_side,
    tail_force_to_airplane,
    tail_station_to_airplane,
    tail_torsion_to_airplane,
)
from ...fuel_tanks import assumed_tanks
from ...mass_distribution import (
    CaseLoading,
    component_of,
    half_span,
    reacted_parts,
    wing_parts,
)
from ...mass_points import PlacedMass, panel_strips, place_rows, starboard_wing, unspread_tail_rows
from ...models import (
    AeroInput,
    BalancedLoad,
    CgCase,
    FlightLoadsInput,
    GeometryInput,
    MassComponent,
    MassItem,
    MissingInputError,
    Project,
    TailSpanResult,
    VnPoint,
    WingCarriage,
    WingLoadResult,
    WingMassInput,
)
from ...tail_geometry import HTAIL, VTAIL, h_tail_waterline, resolve_tail_planform, strip_spans
from ...units import format_value
from ..airloads import aero_at_point, air_load_distribution
from ..wing_inertia import resolve_wing_cases
from .constants import HANDEDNESS_TOL


def _free_moments(result: WingLoadResult) -> List[float]:
    """Per-strip **free** pitching moment (the section ``Cm`` term alone).

    ``AIRLOADS`` accumulates ``myy = tyy + tvyy + trq``: the sweep transfer of
    outboard shear (``tyy``), the dihedral transfer of outboard drag (``tvyy``)
    and the section pitching moment (``trq``). Only the last is a free moment;
    the other two are position transfers that an assembly applies for itself.
    Both are reconstructed here from the station table by the same recurrence
    ``airloads`` builds them with, and subtracted back out.

    On ``ga6_normal`` PHAA the root torsion is -79,003 lb-in, of which -60,474 is
    sweep transfer and -9,594 dihedral -- so the free moment is -8,935, and using
    the -79,003 figure as if it were free is the 20 % error.
    """
    s = result.stations
    h = len(s)
    tyy = [0.0] * h
    tvyy = [0.0] * h
    for i in range(h - 2, -1, -1):
        tyy[i] = tyy[i + 1] - s[i + 1].sz * (s[i + 1].x - s[i].x)
        tvyy[i] = tvyy[i + 1] + s[i + 1].sx * (s[i + 1].z - s[i].z)
    trq = [s[i].myy - tyy[i] - tvyy[i] for i in range(h)]
    return [trq[i] - (trq[i + 1] if i + 1 < h else 0.0) for i in range(h)]


def reflect_load(load: BalancedLoad) -> BalancedLoad:
    """One load's mirror image through the centreline plane (decision B-6).

    Every component goes through the single owner in
    :mod:`sloads.export.coordinates`, including the ones that are zero today, so
    the sign convention lives in exactly one place and the lateral families of
    B8a inherit it already checked.
    """
    x, y, z = reflect_point(load.x, load.y, load.z)
    fx, fy, fz = reflect_force(load.fx, load.fy, load.fz)
    mx, my, mz = reflect_moment(load.mx, load.my, load.mz)
    if load.source in ROTATION_FIXED_SOURCES:
        # A propeller's torque and gyroscopic couples keep their sense: the
        # mirrored airplane's propeller turns the same way (note 21 §4.4,
        # design note 66 D-66.7). Its position mirrors; its couple does not.
        mx, my, mz = load.mx, load.my, load.mz
    return replace(load, x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                   mx=mx, my=my, mz=mz, side=reflect_side(load.side))


#: The ``source`` of an engine-mount case's propeller torque and gyroscopic
#: couples (design note 66, D-66.5), at the engine's mount.
ENGINE_TORQUE_SOURCE = "engine-torque"
ENGINE_GYRO_SOURCE = "engine-gyro"

#: The couple sources :func:`reflect_load` does not mirror (note 21 §4.4, note
#: 66 D-66.7): a mirrored airplane's propeller still turns the same way. The one
#: owner; ``engine_cases`` re-exports it (#321).
ROTATION_FIXED_SOURCES = (ENGINE_TORQUE_SOURCE, ENGINE_GYRO_SOURCE)


def _mirror(loads: Sequence[BalancedLoad]) -> List[BalancedLoad]:
    """The port-side image of a starboard set.

    The *geometric* half of building a full-span airplane out of a half-span
    calculation -- distinct from :func:`reflect_load`'s use in
    :func:`handed_twin`, which mirrors a whole assembled case to get its
    opposite-hand twin. Same operator either way, which is the point of giving it
    one owner.
    """
    return [reflect_load(ld) for ld in loads]


def _wing_slices(project: Project) -> Tuple[WingMassInput, GeometryInput, AeroInput]:
    """The three slices every wing set reads, present -- or the module's refusal.

    :func:`run` checks ``wing_mass`` at entry; the helpers below are also called
    directly (ground cases, tests), so the same refusal lives here once instead
    of an ``AttributeError`` at the first dereference.
    """
    wm, geometry, aero = project.wing_mass, project.geometry, project.aero
    if wm is None or geometry is None or aero is None:
        raise MissingInputError("balance needs 'wing_mass', 'geometry' and 'aero'")
    return wm, geometry, aero


def _flight_loads(project: Project) -> FlightLoadsInput:
    fl = project.flight_loads
    if fl is None:
        raise MissingInputError("balance needs 'flight_loads'")
    return fl


def wing_air_set(project: Project, vn: VnPoint,
              sources=None) -> List[BalancedLoad]:
    """Starboard wing air loads, at ``vn``'s own flight condition.

    The wing's inertia is :func:`wing_inertia`'s.

    ``sources`` is the caller's already-resolved
    :class:`~sloads.modules.wing_inertia.WingCaseSources`; without it the case
    list re-resolves the V-n matrix and SELECT's set, once per call.
    """
    wm, geometry, aero_in = _wing_slices(project)
    geom = geometry.by_name(wm.surface)
    aero = aero_in.by_name(wm.surface)
    base = next((c for c in resolve_wing_cases(project, wm, sources)), None)
    if geom is None or aero is None or base is None:
        raise MissingInputError("balance needs a wing surface, aero set and load case")

    air = air_load_distribution(geom, aero_at_point(project, aero, vn), vn.cl, vn.v_eas_kt,
                                *wing_plane(project, wm.surface))
    ml = _free_moments(air)
    return [
        BalancedLoad(x=s.x, y=s.y, z=s.z, fx=s.fx, fz=s.fz, my=ml[i],
                     source="wing-air", side="R")
        for i, s in enumerate(air.stations)
    ]


def wing_inertia(loading: CaseLoading, project: Project,
                 nz: float) -> Tuple[List[BalancedLoad], List[str]]:
    """The loading's starboard wing masses as inertia loads at ``nz``, and notes.

    The masses are :func:`~sloads.mass_points.starboard_wing`'s -- ``PANEL`` rows
    spread over WINGINER's strips, ``POINT`` rows at their own stations -- and
    the caller mirrors the set. A load carries its ``weight_lb`` whatever ``nz``
    is, which is what lets a ground case work: at ``nz = 0`` the masses apply no
    force and the closure field accelerates them (decision G-6), so the wing's
    mass is in the model exactly once either way.

    A scale that is not 1.0 means WINGINER's integrated panel and the item data
    base disagree, and the note says by how much (decision B-2).
    """
    notes: List[str] = []
    shape = panel_strips(project)
    panel_lb = math.fsum(it.weight_lb for it in
                         wing_parts(loading.items, project, WingCarriage.PANEL))
    if not panel_lb:
        notes.append("the loading carries no WING-tagged PANEL item mass -- "
                     "no distributed wing inertia")
    elif shape.both_sides_lb and abs(panel_lb / shape.both_sides_lb - 1.0) > 1e-6:
        notes.append(
            f"wing inertia scaled x{format_value(panel_lb / shape.both_sides_lb)} onto the "
            f"loading's WING PANEL items ({format_value(panel_lb, 'lb')} lb); WINGINER's "
            f"integrated panel mass is {format_value(shape.both_sides_lb, 'lb')} lb")
    points = half_span(loading.items, project).points
    tanked = [p for p in points if p.tank.strip()]
    points = [p for p in points if not p.tank.strip()]
    if points:
        notes.append(
            f"{len(points)} wing POINT mass(es) applied at their own stations, "
            f"{format_value(2.0 * math.fsum(p.weight_lb for p in points), 'lb')} lb both sides "
            "(design note 63 D-63.3)")
    if tanked:
        assumed = assumed_tanks(tanked, project)
        notes.append(
            f"{format_value(2.0 * math.fsum(p.weight_lb for p in tanked), 'lb')} lb of fuel (both "
            f"sides) spread along {', '.join(dict.fromkeys(p.tank for p in tanked))}"
            + (f"; tank extents ASSUMED: {', '.join(assumed)}" if assumed else "")
            + " (design note 86 D-86.16)")
    return [_inertia_load(m, nz) for m in
            starboard_wing(loading.items, project, shape)], notes


def _inertia_load(mass: PlacedMass, nz: float) -> BalancedLoad:
    return BalancedLoad(x=mass.x, y=mass.y, z=mass.z, fz=-mass.weight_lb * nz,
                        weight_lb=mass.weight_lb, source=mass.source, side=mass.side)


def _body_rows(loading: CaseLoading, project: Project) -> List[MassItem]:
    return [it for it in reacted_parts(loading.items, project)
            if component_of(it, project) is not MassComponent.WING]


def body_masses(loading: CaseLoading, project: Project) -> List[PlacedMass]:
    """The loading's masses the wing does not carry: the tail surfaces' and the
    tagged fuselage structure's spread along them, the rest as points.

    One list for both of its readers -- the inertia loads below and the
    self-inertia free moments (:func:`~.queries.point_mass_self_inertia`) -- so
    the two cannot drift apart (decision L-3).
    """
    return place_rows(_body_rows(loading, project), project)


def wing_masses(loading: CaseLoading, project: Project) -> List[PlacedMass]:
    """The loading's wing masses, both sides, starboard first.

    Each side's own rows, not the starboard set mirrored: a left/right pair may be
    entered with different inertias, and the mass deck writes each as entered.
    """
    wing = [it for it in reacted_parts(loading.items, project)
            if component_of(it, project) is MassComponent.WING]
    placed = place_rows(wing, project)
    return [m for side in ("R", "L") for m in placed if m.side == side]


def tail_point_notes(loading: CaseLoading, project: Project) -> List[str]:
    """What a case says of each tail row carried as a point, not along the surface."""
    return [f"tail mass '{it.name}' carried as a point {why}"
            for it, why in unspread_tail_rows(loading.items, project)]


def body_inertia(loading: CaseLoading, project: Project,
                 nz: float) -> List[BalancedLoad]:
    """Inertia of everything the wing does not carry, where each mass is placed.

    The wing enters the fuselage as the carry-through *reaction*, which the
    assembled model's solver recovers -- so no ``carry`` load appears here, and
    none may (plan 11 §4).
    """
    return [_inertia_load(m, nz) for m in body_masses(loading, project)]


def body_axial_set(loads: Sequence[BalancedLoad], project: Project,
                   vn: VnPoint, loading: CaseLoading,
                   ) -> Tuple[float, float, bool, List[BalancedLoad], List[str]]:
    """The airplane's **non-wing** drag: ``(applied, dCD, clamped, loads, notes)``.

    Design note: ``docs/25_notes/24_body_drag_carrier_note.md``.

    The FLTLOADS trim balances the airplane-less-tail drag from the **polar**
    (``aero_curves.drag_cd``, the ``CD(CL)`` polynomial the project enters);
    the assembled model's only ``fx`` is the wing strips' own chordwise force
    (``airloads``: section profile drag plus the lifting-line induced drag,
    resolved with lift through the case ``alpha``). The difference is the
    fuselage, the nacelles and every other non-wing parasite contribution, and
    before this it was simply absent -- ``residual_fx`` *equalled* the wing
    strips' sum, and the couple the missing force left about the CG was the
    whole of the pre-closure pitch residual.

    That it is genuinely parasite drag, and not a bookkeeping artefact, is
    measurable: both the trim and the strips resolve through the same ``alpha``,
    so the body-axis gap splits exactly into wind-axis parts,

        dD = dFx*cos(a) + dFz*sin(a)        dL = dFz*cos(a) - dFx*sin(a)

    and ``dL/L`` comes out <= 0.6 % everywhere while ``dD/(q*S)`` is a near
    constant **-0.018 across all seven** ``ga6_normal`` cases -- a ``CD`` offset
    independent of ``CL``, which is what a missing parasite term looks like and
    what a lift-model disagreement does not.

    ``dCD`` is returned as that **wind-axis** increment rather than the axial one
    (the two differ by the negligible ``dL*sin(a)`` tilt), because the physical
    content of the diagnostic is the drag-coefficient offset.

    **Sign.** ``CONVENTIONS.md`` §1: ``x`` is +aft, so both ``vn.dx`` and the
    strips' ``fx`` are already body-axis ``x`` forces and the correction is a
    subtraction in one frame, needing no rotation. Positive is aft, i.e. drag.

    **A forward value is a defect in one of the two drag models, not a load**
    (D-4 as revised 2026-08-17, backlog Pri 2). Where it appears is what
    decides the treatment, and the deciding quantity is the trim's ``alpha``
    against the polar's trusted window :data:`~sloads.constants.POLAR_TRUSTED_ALPHA_DEG`
    (:func:`polar_alpha_trusted`):

    * **outside the window** the polar is being read where it was never fitted
      -- above it the strip model's induced drag overshoots
      (``concept_regional_jet``, +20/+22 deg), below it the fit is 13 deg under
      zero lift (``NMAA`` on the three crudest-polar fixtures) -- so a forward
      difference is **not applied**: no ``body-axial`` card, ``body_axial`` = 0,
      ``body_axial_clamped`` set, and the raw value in the note. ``dCD`` is
      still computed and reported from the unclamped difference, so the G10
      diagnostic keeps its signal; ``residual_fx`` re-opens by exactly the
      clamped amount on those cases and only those, and the G1/G5 gates read
      the same flag. Revision 1 of D-4 refused to clamp because that would
      "reopen ``residual_fx`` and hide the overshoot"; it hid neither once the
      window is stated and ``dCD`` stays reported, and it put a forward
      "drag" of 1.0-1.4 klb on three ``NMAA`` decks (backlog Pri 2).
    * **inside the window** both models are trusted, so a forward value cannot
      be excused: it is applied as computed **and** noted, and
      ``tests/test_balance.py``'s G10 gate fails on it -- the fixture's aero
      data is wrong, not the assembly.

    **Placement.** The waterline is the single owner
    :func:`~sloads.derived_geometry.body_drag_waterline` and is the only free
    parameter here (decision D-1). The fuselage station reaches no gate -- a pure
    axial force contributes ``my = (z-zcg)*fx`` with no ``x`` term -- so it is
    spread over the body outline by cross-section-area share where one exists,
    and lumped at the body masses' own centroid where it does not. Both are
    stated; neither can move a number.
    """
    wr = require_wing_reference(project)
    wing_fx = math.fsum(ld.fx for ld in loads if ld.source == "wing-air")
    wing_fz = math.fsum(ld.fz for ld in loads if ld.source == "wing-air")
    total = vn.dx - wing_fx
    if not total:
        return 0.0, 0.0, False, [], []

    # The wind-axis drag increment, for the G10 consistency diagnostic.
    a = radians(vn.alpha_deg)
    q_psf = dynamic_pressure_psf(vn.v_eas_kt)
    qs = q_psf * wr.s_sqft
    # default: no dynamic pressure or area: no drag coefficient to add
    delta_cd = ((-total) * cos(a)
                + (wing_fz - vn.lzw) * sin(a)) / qs if qs else 0.0

    wl = body_drag_waterline(project)
    notes: List[str] = []
    if wl.note:
        notes.append(wl.note)
    if total < 0.0:
        lo, hi = POLAR_TRUSTED_ALPHA_DEG
        if not polar_alpha_trusted(vn.alpha_deg):
            side = "above" if vn.alpha_deg > hi else "below"
            notes.append(
                f"the non-wing axial force comes out FORWARD ({format_value(total, 'lb', signed=True)} lb; "
                f"dCD = {format_value(delta_cd, signed=True)}) at alpha "
                f"{format_value(vn.alpha_deg, 'deg', signed=True)} deg, "
                f"{side} the polar's trusted window ({format_value(lo, 'deg', signed=True)}, "
                f"{format_value(hi, 'deg', signed=True)}) deg, "
                f"where the airplane-less-tail polar and the strip model are "
                f"not both trusted: NOT applied (dCD reported unclamped; "
                f"residual_fx re-opens by this amount) -- design note 20 D-4 "
                f"as revised 2026-08-17")
            return 0.0, delta_cd, True, [], notes
        notes.append(
            f"the non-wing axial force is FORWARD ({format_value(total, 'lb', signed=True)} lb; dCD = "
            f"{format_value(delta_cd, signed=True)}) INSIDE the polar's trusted window "
            f"({format_value(lo, 'deg', signed=True)}, {format_value(hi, 'deg', signed=True)}) deg "
            f"-- the fixture's aero data is "
            f"inconsistent where both drag models are trusted; applied as "
            f"computed and flagged (D-4)")

    stations = _body_drag_stations(project, loading)
    if not stations:
        return total, delta_cd, False, [], [
            *notes, "the non-wing drag has no body station to act at and is NOT applied"]
    notes.append(
        f"non-wing drag {format_value(total, 'lb', signed=True)} lb applied at waterline "
        f"{format_value(wl.z, 'in')} ({wl.basis}) over {len(stations)} body station(s); "
        f"dCD = {format_value(delta_cd, signed=True)}")
    return total, delta_cd, False, [
        BalancedLoad(x=x, y=0.0, z=wl.z, fx=total * frac,
                     source="body-axial", side="C")
        for x, frac in stations
    ], notes


def polar_alpha_trusted(alpha_deg: float) -> bool:
    """Is the trim ``alpha`` inside the polar's trusted window?

    The one predicate on :data:`~sloads.constants.POLAR_TRUSTED_ALPHA_DEG`,
    read by :func:`body_axial_set` and by the G10 gate in ``tests/test_balance.py``
    so the code and the test cannot disagree about where a forward non-wing
    force is a defect (inside) and where it is an untrusted difference that
    is not applied (outside).
    """
    lo, hi = POLAR_TRUSTED_ALPHA_DEG
    return lo <= alpha_deg <= hi


def _body_drag_stations(project: Project,
                        loading: CaseLoading) -> List[Tuple[float, float]]:
    """``[(x, fraction)]`` the body-axial load is spread over; sums to 1.0.

    Cross-section-area share over the fuselage outline where there is one -- each
    interior station taking half of each adjoining trapezoidal segment, so the
    ends are not over-weighted -- else a single station at the body masses' own
    centroid. Neither choice can move a gate (see :func:`body_axial_set`); the
    outline branch exists so the deck's axial load path is physical where the
    geometry supports one.
    """
    outline = project.geometry.fuselage if project.geometry is not None else None
    sections = list(outline.sections) if outline is not None else []
    if len(sections) >= 2:
        area = [pi / 4.0 * s.width * s.height for s in sections]
        w = [0.0] * len(sections)
        for i in range(len(sections) - 1):
            seg = 0.5 * (area[i] + area[i + 1]) * (sections[i + 1].x - sections[i].x)
            w[i] += 0.5 * seg
            w[i + 1] += 0.5 * seg
        total = math.fsum(w)
        if total > 0.0:
            return [(s.x, wi / total) for s, wi in zip(sections, w) if wi]
    body = _body_rows(loading, project)
    weight = math.fsum(it.weight_lb for it in body)
    if weight:
        return [(math.fsum(it.x * it.weight_lb for it in body) / weight, 1.0)]
    return []


#: The ``source`` tag of the per-engine hub thrust force (backlog #10). One
#: reader -- :func:`is_powered` -- so the deck header, the case table, the report
#: and the gates all agree on what a *powered* case is, the same single-owner
#: rule :func:`is_ground` follows for the gear and :func:`is_lateral` for the fin.
HUB_THRUST_SOURCE = "engine-thrust"


def engine_member(index: int) -> str:
    """The LRA member name of engine ``index`` (1-based): its mount and hub.

    Every load an engine carries names it as ``carrier`` (note 66 D-66.6), so
    the LRA router puts it on that engine's pair and a condition can find the
    entered thrust it replaces (#313).
    """
    return f"engine-{index}"


def hub_thrust_set(project: Project, cg: CgCase, replaced: Collection[str] = ()
                   ) -> Tuple[List[BalancedLoad], List[str]]:
    """The user-entered engine thrust: one hub force per engine, ``(loads, notes)``.

    Carved out of design note 21 (``docs/25_notes/21_power_effects_wing_note.md``),
    whose seven-step wake plan stays parked. What ships here is the one piece
    that needs no estimator: the user enters ``EngineInput.thrust_lb`` and it
    becomes a ``FORCE`` at that engine's hub -- the node the LRA skeleton has
    carried since R-9 and has never had a load on
    (:mod:`sloads.export.lra_model`).

    **Sign and station.** ``CONVENTIONS.md`` §1: ``x`` is +aft, so thrust is
    ``fx = -T``. It acts at ``prop_cg`` -- ``XPROP/YPROP/ZPROP``, the hub -- and
    falls back to ``engine_cg`` only when no hub is entered; thrust with neither
    raises rather than being placed on a guess, the refusal rule the LRA
    exporter already follows for its missing datums.

    **The thrust line is axial.** The P-6 incidence/toe angles (``i_T``, ``tau``)
    have no fields and no estimator, and inventing them would put a lateral and
    a vertical component into every case on an assumed geometry. So this is a
    pure ``-x`` force, said in-band, and note 21 keeps the rest.

    **Nothing balances it, and that is the point.** The V-n trim this case is
    assembled at is thrust-free -- ``fltloads`` balances the airplane's drag from
    the polar and knows nothing about power -- so the applied thrust is a genuine
    unbalance in two degrees of freedom: ``Fx`` in full, and its couple
    ``-T*(z_hub - z_cg)`` in pitch. Both are reacted by the closure, which is
    exactly where they belong:

        ``n_x = (D - sum T) / W``

    -- the suite's ``x`` being +aft, so a thrust that exactly cancels the drag
    gives ``n_x = 0`` and thrust in excess of it gives a forward (negative)
    ``n_x``. That is FAR 23's longitudinal load factor, and the carrier this module's
    docstring records the suite as lacking (**"the suite has no distributed
    thrust"**, :func:`_closure`). ``q_dot`` reacts the couple. A powered case is
    therefore *not* in longitudinal or pitch trim by construction, and
    :data:`RESIDUAL_GATE` does not apply to its ``My`` -- the same standing as
    the 23.427(a) maneuver tail load and the lateral families' ``Fy``/``Mz``.
    The gate that does apply is the six-DOF closure itself, and the closed form
    :func:`hub_thrust` states: a constructed case whose thrust equals its drag
    closes at ``n_x = 0``.

    **Flight only.** A ground case gets no thrust: rating it per family is note
    21's parked ``power_policy`` table, and a landing case has no thrust rating
    here to give. :func:`assemble_ground` says so in-band rather than dropping
    the input in silence.

    ``thrust_lb`` of ``None`` or ``0`` applies nothing at all, which is every
    shipped fixture: today's cases are exactly zero-thrust and stay bit-for-bit
    identical (``test_hub_thrust.py`` G-1).

    **A condition that prescribes its own thrust replaces the entered one**
    (#313). ``replaced`` names the engines (:func:`engine_member`) whose thrust
    the case applies itself -- a 23.371(b) gyroscopic case every engine's
    gyro thrust (note 66 D-66.4a, #319), a one-engine-out case
    ONENGOUT's pair -- and their
    entered thrust is left out, and said to be, so no hub carries two.
    """
    loads: List[BalancedLoad] = []
    applied: List[str] = []
    skipped: List[str] = []
    from ..engine import resolved_engines
    for i, eng in enumerate(resolved_engines(project) if project.engines else []):
        thrust = eng.thrust_lb
        if not thrust:
            continue
        if engine_member(i + 1) in replaced:
            skipped.append(f"engine {i + 1}")
            continue
        hub = tuple(eng.prop_cg) if any(eng.prop_cg) else tuple(eng.engine_cg)
        if not any(hub):
            raise MissingInputError(
                f"engine {i + 1} enters thrust_lb = {thrust:,.0f} lb but has "
                "neither a hub (prop_cg) nor an engine_cg to apply it at -- a "
                "thrust force needs a station, and this suite does not guess one")
        x, y, z = hub
        loads.append(BalancedLoad(x=x, y=y, z=z, fx=-thrust,
                                  source=HUB_THRUST_SOURCE,
                                  side="R" if y > 0 else "L" if y < 0 else "C",
                                  carrier=engine_member(i + 1)))
        applied.append(f"engine {i + 1} {format_value(thrust, 'lb', signed=True)} lb at "
                       f"({format_value(x, 'in')}, {format_value(y, 'in')}, {format_value(z, 'in')})")
    replaced_note = ([
        f"the entered thrust of {', '.join(skipped)} is NOT applied: this "
        f"condition prescribes the thrust itself, and one hub carries one "
        f"thrust (#313)"] if skipped else [])
    if not loads:
        return [], replaced_note

    total = math.fsum(-ld.fx for ld in loads)
    couple = math.fsum((ld.z - cg.zcg) * ld.fx for ld in loads)
    # An asymmetric installation (different thrust per engine, or one engine of
    # a pair) yaws the airplane -- and :func:`is_handed` cannot see it, because
    # it measures lateral force and rolling moment and a pure axial force at
    # ``y != 0`` makes neither. Rather than change that frozen predicate for
    # this step, the yaw is measured and stated: the case is emitted UNHANDED,
    # the closure's ``r_dot`` carries the moment in full, and the note names
    # both consequences -- no twin from the asymmetry, and a twin got from
    # anywhere else mirrors the installation with everything else (note 21
    # section 4.4's parked decision) -- so neither is discovered from a number.
    yaw = math.fsum(-ld.y * ld.fx for ld in loads)
    arm = max(abs(ld.y) for ld in loads)
    notes = []
    if abs(yaw) > HANDEDNESS_TOL * max(abs(total) * arm, 1.0):
        notes.append(
            f"the entered thrust is ASYMMETRIC: it yaws the airplane "
            f"{format_value(yaw, 'lb-in', signed=True)} lb-in about the CG, carried in full by the closure's "
            f"yaw acceleration. Two consequences are stated rather than "
            f"handled, both owned by design note 21 section 4.4 (reflection "
            f"with engine loads): the asymmetry mints NO port twin of its own "
            f"-- is_handed measures lateral force and rolling moment (decision "
            f"L-6) and an axial force off the centreline makes neither -- and "
            f"where the case has a hand from something else, the twin operator "
            f"mirrors the installation with everything else, so that twin is "
            f"the mirror-image airplane's case, not this one's. Enter the "
            f"mirror installation as its own project if that is the case "
            f"wanted")
    return loads, [
        f"engine thrust APPLIED at the hub: {'; '.join(applied)} -- "
        f"{format_value(total, 'lb', signed=True)} lb forward in total "
        f"(fx = {format_value(-total, 'lb', signed=True)} lb; "
        f"CONVENTIONS.md section 1, x is +aft), taken axial (the thrust-line "
        f"incidence and toe angles stay parked with design note 21). The V-n "
        f"trim this case is assembled at is thrust-free, so NOTHING balances "
        f"it: the pre-closure Fx and its couple about the CG "
        f"({format_value(couple, 'lb-in', signed=True)} lb-in) are carried in full by the closure's "
        f"longitudinal and pitch degrees of freedom -- nx = (D - sum T)/W is "
        f"the carrier the assembled model has always lacked -- and the 1 % "
        f"residual gate does not apply to a powered case's My, the same "
        f"standing as the 23.427(a) maneuver tail load"] + notes + replaced_note


def rated_thrust_set(project: Project, vn: VnPoint
                     ) -> Tuple[List[BalancedLoad], List[str]]:
    """A power-on case's thrust: every engine at its P-14 rating, along its
    entered line, at its hub -- ``(loads, notes)`` (design note 21 §10, #226).

    Unlike the entered card (:func:`hub_thrust_set`), this thrust is **in the
    trim**: the V-n point was balanced with it (P-13), so its couple about the
    CG is already reacted by the point's tail load and its normal component by
    the point's ``NZ``. What the closure carries is the longitudinal balance,
    ``n_x = (D - sum T)/W`` -- the thrust that exceeds the drag accelerates the
    airplane -- and the 1 % residual gate applies to ``My`` as on any trimmed
    case. The rating replaces every engine's entered ``thrust_lb``: one hub
    carries one thrust (#313).
    """
    from ...power import point_thrusts

    loads: List[BalancedLoad] = []
    parts: List[str] = []
    for t in point_thrusts(project, vn):
        fx, fy, fz = t.force
        x, y, z = t.hub
        loads.append(BalancedLoad(x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                                  source=HUB_THRUST_SOURCE,
                                  side="R" if y > 0 else "L" if y < 0 else "C",
                                  carrier=engine_member(t.engine)))
        parts.append(f"engine {t.engine} {format_value(t.thrust_lb, 'lb')} lb")
    total = math.fsum(t.thrust_lb for t in point_thrusts(project, vn))
    return loads, [
        f"POWER ON (design note 21 P-13/P-14, 14 CFR 25.321(b)): rated "
        f"maximum-continuous thrust at the hubs, {'; '.join(parts)} -- "
        f"{format_value(total, 'lb')} lb in total, along each engine's thrust line. "
        f"The V-n point is balanced WITH it, so its pitch couple is trimmed by "
        f"the tail load; the closure carries nx = (D - sum T)/W. Any entered "
        f"thrust_lb is replaced by the rating (#313)"]


#: The ``source`` of the balancing tail load a V-n point trims with.
TRIM_TAIL_SOURCE = "tail-air"


def trim_tail_set(project: Project, lt: float, xt: float, z_lumped: float) -> List[BalancedLoad]:
    """The balancing tail load ``lt`` (lb), acting at station ``xt``, along the tail.

    By strip area at the 25 % chord line, both sides alike, so a case that carries
    it shows the tail bent by its air load as well as by its inertia (#485). The
    trim put the whole load at ``xt``; where that is not the strips' own centroid
    each strip carries its share of the difference as a free pitching couple, so
    the total force and moment are the trim's exactly.

    With no tail planform there is nothing to spread over: the load stays one
    force on the centreline at ``xt``, at ``z_lumped`` (it has no arm in ``z``).
    """
    planform = resolve_tail_planform(project, HTAIL)
    # default: no tail planform: the load is lumped on the centreline below
    area = planform.strip_area() if planform is not None else 0.0
    if planform is None or area <= 0.0:
        return [BalancedLoad(x=xt, y=0.0, z=z_lumped, fz=lt, source=TRIM_TAIL_SOURCE, side="C")]
    z = h_tail_waterline(project).z
    strips = [(planform.x_at(s, 0.25), s, planform.chord(s) * ds / area)
              for s, ds in strip_spans(planform)]
    x_bar = 2.0 * math.fsum(x * f for x, _, f in strips)
    return [BalancedLoad(x=x, y=sign * s, z=z, fz=lt * f, my=lt * f * (x_bar - xt),
                         source=TRIM_TAIL_SOURCE, side=side)
            for sign, side in ((1.0, "R"), (-1.0, "L")) for x, s, f in strips]


def vtail_sets(result: TailSpanResult) -> List[BalancedLoad]:
    """The fin's distributed side load, in airplane axes (decision L-6, plan 13 §2).

    A pure consumer of :mod:`sloads.modules.tail_span`, which is itself a pure
    consumer of SELECT -- so the load a lateral balanced case carries is the
    Appendix-A-locked side load, strip for strip, and no oracle is at risk from
    assembling it. What this function adds is the **frame change**, and it makes
    it through the single owner in :mod:`sloads.export.coordinates` rather than
    by hand:

    * the fin's span is ``z``, so a station at span ``s`` sits at
      ``z = root_waterline + s`` -- the waterline B8a-1 gave it, without which
      the roll moment ``-Fy*(z - z_cg)`` comes out with the wrong **sign** on
      ``ga6_normal`` (plan 13 §3.3);
    * the fin's normal force is a **side** force, ``fy``, not ``fz``;
    * the fin's torsion is about its span axis, so it is ``mz``, and it is the
      **negated** stored value -- the derivation is in
      :func:`~sloads.export.coordinates.tail_torsion_to_airplane`.

    The set is air only, and deliberately: fin **inertia** rides in the closure
    field at the case's own ``n_y``/``omega_dot``, through the ``VTAIL``-tagged
    mass items :func:`body_inertia` already carries (decision L-8).

    Which is why the strip's air load is taken as ``fz - f_inertia`` rather than
    as ``fz``. Since the tail-mass SSOT step the per-condition fin deck carries
    its own lateral inertia, and reading the net here would apply the fin's mass
    **twice** in an assembled case -- once relieving the applied side load, once
    in the closure field. The seam is the same one the wing's carry-through has,
    and it is held the same way: each mass enters exactly one set.
    """
    loads: List[BalancedLoad] = []
    for st in result.stations:
        x, y, z = tail_station_to_airplane(st.x, st.y, VTAIL, root_z=st.z)
        fx, fy, fz = tail_force_to_airplane(st.fz - st.f_inertia, VTAIL)
        mx, my, mz = tail_torsion_to_airplane(st.myy_free, VTAIL)
        loads.append(BalancedLoad(x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                                  mx=mx, my=my, mz=mz,
                                  source="vtail-air", side="C"))
    # On a T-tail, the AC 23-9 induced rolling moment, where the horizontal
    # tail carries it (design note 51 D-51.4b, replacing D-51.4a's fin-tip
    # couple): the induced strips alone, read from the transfer's own record --
    # never ``mxx``, which on HTAIL UNSYM is the h-tail case the deck already
    # carries as strips (D-51.5a). The case already carries the trim tail load
    # (:func:`trim_tail_set`), so no trim or inertia is added. ``Σ fz = 0``, ``Σ fz·x = 0`` and
    # ``Σ fz·y = M_r``: the closure reacts the same roll the couple made, and
    # the h-tail member, rigid to the fin tip, passes it to the fin root.
    t = result.tip_transfer
    if t is not None and t.induced is not None:
        for st in t.induced.stations:
            x, y, z = tail_station_to_airplane(st.x, st.y, HTAIL, root_z=st.z)
            fx, fy, fz = tail_force_to_airplane(st.fz, HTAIL)
            mx, my, mz = tail_torsion_to_airplane(st.myy_free, HTAIL)
            loads.append(BalancedLoad(x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                                      mx=mx, my=my, mz=mz, source=INDUCED_ROLL_SOURCE,
                                      side="R" if y > 0 else "L"))
    return loads


#: The ``source`` of the T-tail induced rolling moment's strips (note 51
#: D-51.4b). Starts ``htail`` so the deck routes it to the horizontal-tail
#: member, and is not ``htail-air``, so it is not counted as the tail's trim
#: load.
INDUCED_ROLL_SOURCE = "htail-induced-roll"

#: The statement a balanced case carrying that couple states in band.
INDUCED_ROLL_NOTE = (
    "T-TAIL (design note 51, 23.427(c)): the horizontal tail's induced rolling "
    "moment, AC 23-9 ¶5a M_r = 0.3 q S_H b_H beta, is applied on the "
    "horizontal tail in the sense of the fin's own root rolling moment (¶5d): "
    "chord-proportional at 25 % chord, upward on one side and downward on the "
    "other, no net lift and half the moment at each root (design note 51 "
    "D-51.4b); the closure's roll acceleration reacts it. Static strength "
    "only, not a flutter input.")


def htail_sets(result: TailSpanResult) -> List[BalancedLoad]:
    """The horizontal tail's distributed load, in airplane axes (D-R8, F-R5).

    :func:`vtail_sets`' sibling, and deliberately built the same way: a pure
    consumer of :mod:`sloads.modules.tail_span`, which is a pure consumer of
    SELECT, so the 23.427(a) load an assembled case carries is SELECT's own
    RH/LH split strip for strip and no oracle is at risk from assembling it.

    The frame change goes through the single owner in
    :mod:`sloads.export.coordinates`, with ``component=HTAIL``: the h-tail's span
    is ``y``, so a station sits at its own span coordinate on both halves of the
    full-span table (plan 09 decision T-8); its normal force is vertical, so it
    is ``fz``; and its torsion is about the ``y`` axis, so it is a free ``my``,
    the stored value unchanged. The strips carry the tail's waterline in ``z``,
    which is where they are, not the trim load's reference plane.

    **Air only**, exactly as the fin set is: the surface's mass items stay in
    :func:`body_inertia` and are accelerated by the closure field, so the tail's
    weight enters the case once. Reading the strips' net ``fz`` instead would
    apply it twice, once as the per-condition deck's own d'Alembert term and once
    in the relief.

    The ``side`` tag is the half of the airplane the strip is on -- which is what
    ``side`` has always meant, the wing being the only carrier of it until now --
    so :func:`reflect_load` swaps the two halves when the port twin is minted.
    """
    loads: List[BalancedLoad] = []
    for st in result.stations:
        x, y, z = tail_station_to_airplane(st.x, st.y, HTAIL, root_z=st.z)
        fx, fy, fz = tail_force_to_airplane(st.fz - st.f_inertia, HTAIL)
        mx, my, mz = tail_torsion_to_airplane(st.myy_free, HTAIL)
        loads.append(BalancedLoad(x=x, y=y, z=z, fx=fx, fy=fy, fz=fz,
                                  mx=mx, my=my, mz=mz,
                                  source="htail-air", side="R" if y > 0 else "L"))
    return loads
