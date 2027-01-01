"""Single-source geometry derivations (Step M2-6).

The wing scalars several slices used to carry as independently-editable copies --
``FlightLoadsInput.mac``/``wing_area_sqft``/``xw``/``zw``,
``WingMassInput.dihedral_deg``/``wrp_waterline``, ``LandingInput.wing_area_sqft`` --
and the fuselage ``LayoutInput.fuselage_length``/``_width``/``_height`` are now
**derived** from the single source of truth, ``Project.geometry`` (the WINGGEOM wing
surface + the parametric wing + the fuselage outline).

:func:`wing_reference` computes the wing quantities from geometry; :func:`fuselage_summary`
the fuselage length/width/height from the outline. Nothing is written back onto a
slice: since v77 (design note 69 D-69.3) every reader calls the owner at the point
of use, and the ``sync_geometry_derived`` pass that used to copy the fuselage
summary onto ``LayoutInput`` is gone with the fields it filled.
(Landing gear was a sibling of this pattern until M2R-4 made it pure: `landing.build_landing`
now resolves ``geometry.landing_gear`` onto a local effective-input copy instead of writing
onto ``Project.landing``.) When the wing/parametric/outline
geometry is absent (a directly-constructed test project) each owner answers ``None``, so an
explicitly-set slice value still flows through -- exactly the STRSPEED wing-area fallback.

The derived values are deliberately **not** serialized (see ``io.py``); the GUI shows them
read-only. So there is no independently-editable copy and a save->reload is a no-op.
"""
from __future__ import annotations

import dataclasses
import math
from typing import List, NamedTuple, Optional, Tuple

from . import workflow as wf
from .constants import DEFAULT_FRONT_SPAR_PCT, DEFAULT_REAR_SPAR_PCT, IN2_PER_FT2
from .models import MissingInputError, Project, SurfaceInput, WeightEnvelopeInput
from .models.results import ConditionResult
from .picks import extreme
from .units import NO_TEXT, Quantity, UnitText, unit_text


class CarryThrough(NamedTuple):
    """The wing carry-through the fuselage moment is reacted over (M4-1).

    ``x_f``/``x_r`` are the front and rear spar fuselage stations (in),
    ``d = x_r - x_f`` the carry-through length. ``front_pct``/``rear_pct`` are
    the fractions of the root chord those stations sit at -- derived from the
    stations, not the other way round since v61 (note 50 OR-121), and read only
    where a deliverable states an assumed carry-through in chord terms.

    ``assumed`` is True when either station was not entered and the
    :data:`~sloads.constants.DEFAULT_FRONT_SPAR_PCT` /
    :data:`~sloads.constants.DEFAULT_REAR_SPAR_PCT` estimator supplied it -- the
    provenance flag every deliverable states, so an assumed spar location is
    never reported as input. Two states only: nobody entered a station, or
    somebody did (note 50 OR-126)."""
    surface_name: str
    x_f: float
    x_r: float
    d: float
    front_pct: float
    rear_pct: float
    assumed: bool


def default_spar_station(surf: Optional[SurfaceInput], *, rear: bool = False) -> Optional[float]:
    """The estimator's spar station for ``surf``, or ``None`` when underivable.

    ``x_LE(root) + pct * c_root`` off the inboard-most polyline point, with
    ``pct`` from :data:`~sloads.constants.DEFAULT_FRONT_SPAR_PCT` /
    :data:`~sloads.constants.DEFAULT_REAR_SPAR_PCT`.

    **One owner for the estimator** (`CLAUDE.md` practice 3): this is the value
    :func:`carry_through` falls back to *and* the number the geometry page's
    collapsed-override caption shows, so the caption cannot drift from the
    analysis (note 50 OR-123; ``field_registry.EXTERNAL_VALUES``). A second copy
    of the expression is what the guard
    ``tests/test_derived_geometry.py::test_the_estimator_has_one_owner``
    exists to prevent.
    """
    if surf is None or not surf.leading_edge or not surf.trailing_edge:
        return None
    x_le = surf.leading_edge[0][0]
    c_root = surf.trailing_edge[0][0] - x_le
    if c_root <= 0.0:
        return None
    pct = DEFAULT_REAR_SPAR_PCT if rear else DEFAULT_FRONT_SPAR_PCT
    return x_le + pct * c_root


def carry_through(project: Project, surface_name: str = "wing") -> Optional[CarryThrough]:
    """The front/rear spar stations at the surface root, or ``None`` when absent.

    The stations are ``SurfaceInput.front_spar_x_in``/``.rear_spar_x_in`` as
    entered -- the fuselage station the analyst measures off a drawing. This is
    the support region ``body_loads`` reacts the Ch 15 unbalanced moment over
    (Ref 1 p103, backlog M4-1).

    An unentered station is **derived** rather than refused, on note 36's OV-1
    contract (blank derives, typed overrides): the
    :data:`~sloads.constants.DEFAULT_FRONT_SPAR_PCT` /
    :data:`~sloads.constants.DEFAULT_REAR_SPAR_PCT` estimator is applied to the
    **root chord** -- the inboard-most point of the surface's edge polylines,
    which is the chord the carry-through structure actually spans::

        x_f = x_LE(root) + DEFAULT_FRONT_SPAR_PCT * c_root
        x_r = x_LE(root) + DEFAULT_REAR_SPAR_PCT  * c_root

    and the result is flagged ``assumed``. Each station derives independently,
    so entering one and leaving the other blank is a valid half-entered state --
    still ``assumed``, because one of the two was not stated.

    Returns ``None`` when there is no geometry slice, no matching surface, or
    the root chord is degenerate (empty polylines or ``c_root <= 0``) --
    ``body_loads`` then falls back to its flagged whole-body closure artifact.
    The root chord is required even when both stations are entered, because it
    is what ``front_pct``/``rear_pct`` are stated against. Entered stations are
    used as given (no clamping -- an out-of-order pair is caught by ``d <= 0``)."""
    geom = project.geometry
    if geom is None:
        return None
    surf = geom.by_name(surface_name)
    if surf is None or not surf.leading_edge or not surf.trailing_edge:
        return None
    x_le = surf.leading_edge[0][0]           # polylines run inboard -> outboard
    c_root = surf.trailing_edge[0][0] - x_le
    if c_root <= 0.0:
        return None
    assumed = surf.front_spar_x_in is None or surf.rear_spar_x_in is None
    x_f = (default_spar_station(surf) if surf.front_spar_x_in is None
           else float(surf.front_spar_x_in))
    x_r = (default_spar_station(surf, rear=True) if surf.rear_spar_x_in is None
           else float(surf.rear_spar_x_in))
    if x_f is None or x_r is None:                # unreachable: c_root > 0 above
        return None
    if x_r - x_f <= 0.0:
        return None
    # Reported back as chord fractions, which is how an assumed carry-through is
    # stated in chord terms; an entered station may legitimately fall outside
    # [0, 1] of the root chord and is not clamped to hide that.
    front = (x_f - x_le) / c_root
    rear = (x_r - x_le) / c_root
    return CarryThrough(surface_name, x_f, x_r, x_r - x_f, front, rear, assumed)


class WingReference(NamedTuple):
    """The wing geometry derived from ``Project.geometry`` (Step M2-6)."""
    surface_name: str
    s_sqft: float           # total wing area S (ft^2), WINGGEOM strip integral
    mac: float              # mean aerodynamic chord (in)
    xlemac: float           # fuselage station of the MAC leading edge (in)
    y_mac: float            # butt line of the MAC (in)
    xw: float               # fuselage station of 25% wing MAC (= XLEMAC + 0.25*MAC)
    zw: float               # waterline of 25% wing MAC (wrp + Y_MAC*tan(dihedral))
    dihedral_deg: float     # wing geometric dihedral (parametric)
    wrp_waterline: float    # waterline of the wing reference plane at centreline (parametric)


def wing_reference(project: Project, surface_name: str = "wing") -> Optional[WingReference]:
    """The wing reference geometry from ``project.geometry``, or ``None`` when absent.

    ``mac``/``s_sqft``/``xlemac``/``y_mac`` come from the WINGGEOM surface strip
    integrator (:func:`sloads.modules.wing_geometry.surface_properties`); ``xw`` is the
    25%-MAC station and ``zw`` the 25%-MAC waterline, using the parametric wing's
    ``root_waterline_z`` and ``dihedral_deg`` (both default to 0 when there is no
    parametric slice, so ``zw`` degrades to the centreline waterline). Returns ``None``
    when there is no geometry slice, no matching wing surface, or the surface is
    degenerate (fewer than two strips / points)."""
    try:
        return _wing_reference(project, surface_name)
    # require_wing_reference re-raises this rather than calling the wing absent.
    # refusal: an unintegrable planform has no reference; WINGGEOM's run names why
    except ValueError:
        return None


def _wing_reference(project: Project, surface_name: str) -> Optional[WingReference]:
    """:func:`wing_reference` with its two outcomes kept apart (#361): ``None``
    when the surface is **absent**, and the planform's own ``ValueError`` when it
    is present but cannot be integrated."""
    geom = project.geometry
    if geom is None:
        return None
    surf = geom.by_name(surface_name)
    if surf is None:
        return None
    from .modules.wing_geometry import surface_properties
    try:
        vals = {v.label: v.value for v in surface_properties(surf).values}
    except ZeroDivisionError as exc:
        raise ValueError(f"surface {surface_name!r} cannot be integrated: {exc}") from exc
    mac = vals["MAC"]
    xlemac = vals["XLE(MAC) station of MAC LE"]
    y_mac = vals["YLE(MAC) butt line of MAC"]
    s_sqft = vals["Total area"] / IN2_PER_FT2
    par = geom.parametric
    # default: a wing with no parametric record enters no dihedral and no root height
    dihedral_deg = par.dihedral_deg if par is not None else 0.0
    wrp_waterline = par.root_waterline_z if par is not None else 0.0
    xw = xlemac + 0.25 * mac
    zw = wrp_waterline + y_mac * math.tan(math.radians(dihedral_deg))
    return WingReference(surface_name, s_sqft, mac, xlemac, y_mac, xw, zw,
                         dihedral_deg, wrp_waterline)


def require_integrable_planform(surf: SurfaceInput) -> None:
    """Refuse a surface whose planform cannot be integrated (#71, PB-21).

    The single owner of the WINGGEOM strip integral's precondition: two or more
    points on each edge polyline (a strip needs a chord at both ends) and two or
    more integration elements. Both checks lived inline in
    :func:`sloads.modules.wing_geometry.surface_properties` and nowhere else,
    so ``wing_inertia.inertia_units`` -- the other entry into the same strip
    sweep -- indexed ``leading_edge[-1]`` and ``interp_x``'s ``pts[-2]`` with no
    guard at all. A one-point edge is the state the oracle GUI's curve editor
    persists after the first complete row, so Wing Loads and Net Loads answered
    a half-entered planform with a raw ``IndexError`` traceback while every
    other wing consumer refused by name.

    A **plain** :class:`ValueError`, not :class:`~sloads.models.MissingInputError`,
    and deliberately (#71, ruling of 2026-08-25): a half-entered planform is
    present-but-invalid input, the second row of the error contract in
    ``00_program_overview.md``. ``MissingInputError`` would make it "not my
    turn", and ``run_all_modules`` catches exactly that -- so a run-all or an
    sbeam export over a mid-entry planform would skip the wing and ship a deck
    with no wing in it rather than refuse. The oracle GUI reads it as
    "cannot run yet" either way, because ``_NOT_READY`` is ``(ValueError,)``.

    The strictly-increasing butt lines are the same precondition seen from
    ``interp_x``, which divides by the butt-line difference of the segment it
    lands on: a repeated station (the curve editor's second row before its
    butt line is typed) divided by zero. What cannot be known before the sweep
    -- a planform that integrates to zero or negative area -- is refused by
    name in ``surface_properties`` at the same point, for the same reason.
    """
    if surf.elements < 2:
        raise ValueError(f"surface '{surf.name}' needs >= 2 integration elements")
    if len(surf.leading_edge) < 2 or len(surf.trailing_edge) < 2:
        raise ValueError(f"surface '{surf.name}' needs >= 2 LE and TE points")
    for edge_name, edge in (("leading", surf.leading_edge), ("trailing", surf.trailing_edge)):
        butt_lines = [pt[1] for pt in edge]
        if any(b <= a for a, b in zip(butt_lines, butt_lines[1:])):
            raise ValueError(
                f"surface '{surf.name}' {edge_name} edge must be ordered inboard "
                f"-> outboard with increasing butt lines, got {butt_lines}")


def require_positive_planform_area(surface_name: str, area_per_side: float) -> None:
    """Refuse a planform that integrated to zero or negative area (#71).

    The half of :func:`require_integrable_planform`'s precondition that can only
    be known after the strip sweep, so it is asked for at the point of use --
    but with one message, because the three sweeps (WINGGEOM's
    ``surface_properties``, the Schrenk distribution, the tail polylines) each
    divide by this area on the next line and each produced the same bare
    ``float division by zero``. Coincident edges and a trailing edge entered
    ahead of the leading edge are ordinary states of a planform mid-entry.
    """
    if area_per_side <= 0.0:
        raise ValueError(
            f"surface '{surface_name}' has no planform area to integrate "
            f"({area_per_side:.6g} in^2 per side): check that the trailing edge is "
            "aft of the leading edge and that the two edges span a butt-line range")


def planform_area_sqft(project: Project, surface_name: str = "wing") -> Optional[float]:
    """The WINGGEOM planform area S (ft^2) of ``surface_name``, or ``None``.

    The single owner of "what area does the analysis actually use" (#70, review
    2026-08-22 PB-17). Three call sites computed this integral independently --
    ``structural_speeds._wing_area_sqft``, ``validation._wing_geometry_area_sqft``
    and this module's own :func:`wing_reference` -- and the oracle GUI showed a
    fourth number entirely (``geometry.parametric.wing_area_sqft``, 18 % adrift
    on the ATR fixture) beside a widget claiming to be the one STRSPEED reads.
    A displayed number that is not the governing number is worse than no number,
    so the resolution lives in one place and both the calc and the widget read it.

    ``None`` means *there is no such planform to integrate*: no geometry slice,
    or no surface of that name -- the condition under which
    ``speeds.wing_area_sqft`` stops being an ignored copy and becomes the
    fallback the analysis really uses.

    A surface that exists but cannot be integrated (fewer than two strips, a
    degenerate chord) **raises**, as it always has: it is a half-entered
    planform, and answering ``None`` there would send STRSPEED to a typed
    fallback the user believes is inert -- a wrong number in place of a visible
    error. Callers that only want to display something (the GUI mark,
    ``validation``) catch it themselves; the crash-vs-not-ready reporting of
    that raise is #71's, not this function's.
    """
    geom = project.geometry
    if geom is None:
        return None
    surf = geom.by_name(surface_name)
    if surf is None:
        return None
    from .modules.wing_geometry import surface_properties
    total_in2 = next(v.value for v in surface_properties(surf).values
                     if v.key == "total_area")
    return total_in2 / IN2_PER_FT2


def planform_aspect_ratio(yroot: float, ytip: float, area_per_side: float,
                          symmetric: bool) -> float:
    """``AR = b^2 / S`` from a planform strip integral — **the one spelling** (OV-5).

    ``b`` is the full span (``2*ytip`` for a symmetric surface, ``ytip - yroot``
    for a single-sided one) and ``S`` the matching area (both sides for a
    symmetric surface). Until note 36 this formula lived independently in
    ``wing_geometry.surface_properties`` and ``airloads.schrenk_distribution``;
    both now call here, and the h-tail's ``aspect_ratio_wing`` falsy-derives
    through :func:`wing_aspect_ratio` rather than growing a third spelling.
    """
    if symmetric:
        return (2.0 * ytip) ** 2 / (2.0 * area_per_side)
    return (ytip - yroot) ** 2 / area_per_side


def wing_aspect_ratio(project: Project, surface_name: str = "wing") -> Optional[float]:
    """The project wing's planform aspect ratio, or ``None`` when absent (OV-5).

    The derivation owner ``geometry.empennage.htail.aspect_ratio_wing``
    falsy-derives from (note 36, OV-2): the WINGGEOM strip integral's own AR,
    read from :func:`~sloads.modules.wing_geometry.surface_properties` so it is
    the number the wing analysis itself reports. ``None`` when there is no
    geometry slice, no such surface, or the planform cannot be integrated —
    the consumer then refuses on the still-blank input rather than dividing
    by zero (``select.py``'s downwash divides by ARW).
    """
    geom = project.geometry
    surf = geom.by_name(surface_name) if geom is not None else None
    if surf is None:
        return None
    from .modules.wing_geometry import surface_properties
    try:
        return next(v.value for v in surface_properties(surf).values
                    if v.key == "aspect_ratio")
    # refusal: an unintegrable planform has no AR; the consumer refuses the blank
    except (ValueError, ZeroDivisionError):
        return None


def wing_span_in(project: Project, surface_name: str = "wing") -> Optional[float]:
    """The project wing's full planform span (in), or ``None`` when absent.

    The derivation owner for ``geometry.empennage.vtail.wing_span_in`` (SELECT
    B), which falsy-derives from it (#95, C210-3): the WINGGEOM strip
    integral's own span, read from
    :func:`~sloads.modules.wing_geometry.surface_properties` so it is the
    number the wing analysis itself reports (the C210 build saw the typed
    copy disagree with it, 440 vs 441 in). Same shape and same reasons as
    :func:`wing_aspect_ratio` above.
    """
    geom = project.geometry
    surf = geom.by_name(surface_name) if geom is not None else None
    if surf is None:
        return None
    from .modules.wing_geometry import surface_properties
    try:
        return next(v.value for v in surface_properties(surf).values
                    if v.key == "span")
    # refusal: an unintegrable planform has no span; the typed value stands
    except (ValueError, ZeroDivisionError):
        return None


def _edge_chord(surf: SurfaceInput, y: float) -> float:
    """Local chord (in) at butt line ``y`` from the edge polylines."""
    from .modules.wing_geometry import interp_x
    return interp_x(surf.trailing_edge, y) - interp_x(surf.leading_edge, y)


def taper_ratio_from_planform(surf: SurfaceInput) -> Optional[float]:
    """TAU's taper ratio — tip chord / centreline (root) chord — from the
    surface's own edge polylines (note 36, OV-2; C210-31).

    The derivation owner ``aero.surfaces[].taper_ratio`` falsy-derives from: the
    chords at the polylines' shared inboard-most and outboard-most butt lines.
    ``None`` when the planform is not integrable or the root chord is
    degenerate — the consumer's ``value or derive`` then leaves the typed 0.0
    in place, which is today's (pointed-wing) behaviour on a planform that
    cannot answer. A genuinely pointed wing derives 0.0 from its own polylines,
    so a blank is never load-bearing (OV-1).
    """
    try:
        require_integrable_planform(surf)
    # refusal: an unintegrable planform derives no taper; the typed value stands
    except ValueError:
        return None
    y_root = max(surf.leading_edge[0][1], surf.trailing_edge[0][1])
    y_tip = min(surf.leading_edge[-1][1], surf.trailing_edge[-1][1])
    if y_tip <= y_root:
        return None
    c_root = _edge_chord(surf, y_root)
    c_tip = _edge_chord(surf, y_tip)
    if c_root <= 0.0 or c_tip < 0.0:
        return None
    return c_tip / c_root


def tip_ratio_from_planform(surf: SurfaceInput) -> Optional[float]:
    """TAU's rounded-tip ratio — tip-cap width / semi-span — from geometry
    (note 36, OV-4).

    The polylines end square by construction, so the rounding is carried by the
    surface's own ``tip_cap_width_in`` (entered once with the wing, 0 = square
    tip) and ``aero.surfaces[].tip_ratio`` falsy-derives as that width over the
    semi-span. ``None`` only when the planform has no span to divide by; a
    square tip derives 0.0, which is exactly the blank field's old meaning.
    """
    if len(surf.leading_edge) < 2 or len(surf.trailing_edge) < 2:
        return None
    y_root = max(surf.leading_edge[0][1], surf.trailing_edge[0][1])
    y_tip = min(surf.leading_edge[-1][1], surf.trailing_edge[-1][1])
    semi_span = y_tip if surf.symmetric else y_tip - y_root
    if semi_span <= 0.0:
        return None
    return float(surf.tip_cap_width_in) / semi_span


def require_wing_reference(project: Project, surface_name: str = "wing") -> WingReference:
    """:func:`wing_reference`, or a refusal naming the page — note 33, DS-2/DS-3.

    The wing scalars ``mac``/``s_sqft``/``xw``/``zw`` used to be carried on
    ``FlightLoadsInput`` as an editable second opinion, filled from here on every
    run. With the copies gone (DS-1) there is nothing to fall back to, so an
    absent or degenerate wing is an error at the point of use rather than a
    silent set of zeros propagating into a balance.

    **Absent and broken are different refusals (#361).** A wing that is
    present but cannot be integrated refuses with the planform's own
    ``ValueError`` (for example "needs >= 2 LE and TE points"); only a wing
    that is not there raises :class:`MissingInputError`, which every consumer
    reads as "this chain is absent". The broken wing used to raise the absent
    one's "add the surface", so the report said "not present" for a wing the
    user had entered.
    """
    ref = _wing_reference(project, surface_name)
    if ref is None:
        raise MissingInputError(
            f"this analysis needs the {surface_name!r} wing planform: add the "
            f"surface on the {wf.BY_KEY['configuration_layout'].title} page. The MAC, "
            "area, 25%-MAC station and waterline are read from it, not entered separately.")
    return ref


# --------------------------------------------------------------------------- #
# The %MAC <-> fuselage-station relation (#80, C210-13)
# --------------------------------------------------------------------------- #
# ``X = XLEMAC + (pct/100)*MAC`` (Reference 1 Ch 3) was spelled three times with
# three different answers to the prior question -- *which* XLEMAC and MAC:
# WTENV's private ``_xlemac_mac`` preferred the typed ``envelope.xlemac``/``mac``
# override and fell back to the planform; the report's envelope-corner table
# inverted the relation over :func:`wing_reference`, which reads the planform and
# ignores the override; and the sidebar %MAC tool (#80) would have been a fourth.
# So a project that typed an override got a CG-limit *line* drawn from it and a
# ``% MAC`` *column* drawn from the planform, on the same chart. One resolver and
# one relation now serve all of them; the drift guard is
# ``tests/test_derived_geometry.py``'s scan for a second spelling.
class MacReference(NamedTuple):
    """Where a %MAC is measured from: the MAC leading-edge station and the MAC.

    ``source`` is ``"override"`` when the pair came from the typed
    ``envelope.xlemac``/``mac`` and ``"planform"`` when it came from the WINGGEOM
    surface -- the C210-13 blank-derive fallback, which nothing on the page
    states. It is carried so a display can say which it used rather than leaving
    the reader to guess why a station moved.
    """
    xlemac: float           # fuselage station of the MAC leading edge (in)
    mac: float              # mean aerodynamic chord (in)
    source: str             # "override" | "planform"
    surface_name: str


def mac_reference(project: Project,
                  env: Optional[WeightEnvelopeInput] = None,
                  surface_name: Optional[str] = None) -> Optional[MacReference]:
    """The XLEMAC/MAC a %MAC is measured against, or ``None`` when unresolvable.

    The one resolution chain (C210-13): an explicit ``envelope.xlemac`` *and*
    ``envelope.mac`` win; otherwise the WINGGEOM planform of the envelope's
    ``wing_surface``. ``env`` defaults to ``project.weight.envelope`` so a caller
    that does not hold one still honours the override; pass it explicitly when
    running an envelope input that is not the one on the project (the report's
    figure builder does).
    """
    if env is None:
        weight = project.weight
        env = weight.envelope if weight is not None else None
    if surface_name is None:
        surface_name = env.wing_surface if env is not None else "wing"
    if env is not None and env.xlemac is not None and env.mac is not None:
        return MacReference(env.xlemac, env.mac, "override", surface_name)
    ref = wing_reference(project, surface_name)
    if ref is None:
        return None
    return MacReference(ref.xlemac, ref.mac, "planform", surface_name)


def planform_geometry_condition(project: Project,
                                surface_name: Optional[str] = None,
                                ) -> Optional[ConditionResult]:
    """The stored planform's own WINGGEOM condition, or ``None`` (#234).

    The reference-geometry statement for a document: the
    :func:`~sloads.modules.wing_geometry.surface_properties` condition of the
    stored surface polylines, resolved to the same surface
    :func:`mac_reference` reads (so a printed MAC/XLEMAC and the %MAC
    conversions cannot come from two different wings), trimmed to the
    reference quantities -- MAC, its butt line and leading-edge station,
    aspect ratio and span. The integrated areas are deliberately dropped:
    the governing S is STRSPEED's, which honours the typed override, and a
    raw integral printed beside it would be a second answer to the same
    question. The load-station count is input, not geometry. ``None`` when
    there is no stored surface of that name or it cannot be integrated --
    the same states in which :func:`mac_reference` has no planform leg.
    """
    if surface_name is None:
        ref = mac_reference(project)
        surface_name = ref.surface_name if ref is not None else "wing"
    geom = project.geometry
    surf = geom.by_name(surface_name) if geom is not None else None
    if surf is None:
        return None
    from .modules.wing_geometry import surface_properties
    try:
        condition = surface_properties(surf)
    # refusal: an unintegrable planform has no WINGGEOM statement to print
    except ValueError:
        return None
    keep = ("mac", "yle_mac_butt_line_of_mac", "xle_mac_station_of_mac_le",
            "aspect_ratio", "span")
    return dataclasses.replace(
        condition, values=[v for v in condition.values if v.key in keep])


def require_mac_reference(project: Project,
                          env: Optional[WeightEnvelopeInput] = None,
                          surface_name: Optional[str] = None) -> MacReference:
    """:func:`mac_reference`, or a refusal naming both ways to supply it."""
    ref = mac_reference(project, env, surface_name)
    if ref is None:
        raise MissingInputError(
            "this analysis needs the wing XLEMAC/MAC a %MAC is measured from: add "
            f"the {wf.BY_KEY['configuration_layout'].title} wing surface (they are "
            "read from the planform) or set envelope.xlemac and envelope.mac.")
    return ref


def pct_mac_to_station(pct: float, ref: MacReference) -> float:
    """Fuselage station (in) of a percentage of MAC: ``X = XLEMAC + pct/100*MAC``."""
    return ref.xlemac + pct / 100.0 * ref.mac


def station_to_pct_mac(station_in: float, ref: MacReference) -> float:
    """Percentage of MAC of a fuselage station -- the inverse of
    :func:`pct_mac_to_station`. Undefined on a degenerate (zero) MAC, which
    :func:`mac_reference` cannot return from a planform but a typed override can,
    so a zero MAC yields 0.0 rather than dividing by it."""
    # default: a zero MAC (a typed override) has no percentage: the docstring's stated reading
    if not ref.mac:
        return 0.0
    return (station_in - ref.xlemac) / ref.mac * 100.0


def airplane_length_in(project: Project) -> float:
    """SELECT's LF, the whole-airplane length (inches) -- the one read point.

    A collapsed override on the fuselage outline (design note 69 D-69.4, note
    39 OV-1): a typed ``geometry.fuselage.airplane_length_in`` governs; blank
    derives the outline's own length from :func:`fuselage_summary`; ``0.0``
    when the project has neither. Both tail inertia defaults -- the 23.423(b)
    pitch inertia and the 23.441 default IZZ -- read it from here. Until v55
    each tail carried its own copy (#52); until v77 it lived on the empennage
    record, typed on every example beside an outline that already knew it.
    """
    geom = project.geometry
    outline = geom.fuselage if geom is not None else None
    # default: no fuselage outline: no length is known, and the callers treat 0 as unset
    if outline is None:
        return 0.0
    if outline.airplane_length_in:
        return float(outline.airplane_length_in)
    summary = fuselage_summary(outline)
    # default: no outline summary: no length is known, and the callers treat 0 as unset
    return float(summary[0]) if summary is not None else 0.0


def wing_plane(project: Project, surface_name: str = "wing") -> Tuple[float, float]:
    """``(wrp_waterline, dihedral_deg)`` for a surface's wing plane — note 33, DS-2.

    The **single** owner of these two scalars for every consumer (note 33, DS-1:
    they used to be carried on ``WingMassInput``, where they were a second,
    editable opinion of the parametric wing that nothing persisted). Returns
    ``(0.0, 0.0)`` when the surface or the parametric slice is absent, which is
    exactly what :func:`wing_reference` degrades to and what the removed fields
    defaulted to — so this reproduces the old effective value rather than
    changing it (gate DG-1).

    Two floats rather than the ``WingReference`` itself, matching
    :func:`sloads.modules.airloads.air_load_distribution`'s existing signature:
    the consumers are handed a ``SurfaceInput`` and cannot look the parametric
    wing up, which is the whole reason the copy existed (note 33 §1.3).
    """
    ref = wing_reference(project, surface_name)
    return (0.0, 0.0) if ref is None else (ref.wrp_waterline, ref.dihedral_deg)


def fuselage_summary(outline) -> Optional[tuple]:
    """``(length, max_width, max_height)`` in inches from a fuselage outline.

    Length is the fuselage-station span (last minus first section); width/height are
    the maxima over the sections. Returns ``None`` when the outline is empty."""
    if outline is None or not outline.sections:
        return None
    xs = [s.x for s in outline.sections]
    length = max(xs) - min(xs)
    width = max(s.width for s in outline.sections)
    height = max(s.height for s in outline.sections)
    return length, width, height


#: The three views :func:`fuselage_outline` draws the body in, named by the
#: report's own frame keys so a figure asks for the view it plots.
FUSELAGE_VIEWS: Tuple[str, ...] = ("butt", "water", "front")

#: How many segments the front view's section ellipse is drawn with.
_ELLIPSE_STEPS = 48


class ThrustSegment(NamedTuple):
    """One engine's thrust line as something to draw.

    ``assumed`` is False only where the engine states the line itself; the label
    carries the ASSUMED marker so a figure cannot draw a stated line and an
    assumed one identically.
    """
    label: str
    assumed: bool
    start: Tuple[float, float, float]
    end: Tuple[float, float, float]


#: How long an assumed thrust line is drawn, as a fraction of the body length.
_THRUST_LINE_FRACTION = 0.12

#: ...and how long where there is no body to scale against, in inches. A stated
#: two feet, because an unlabelled line of arbitrary length is worse than a
#: stated default.
_THRUST_LINE_DEFAULT_IN = 24.0


def engine_thrust_segments(project: Project) -> List[ThrustSegment]:
    """Every engine's thrust line, ready to draw (design note 53, D-53.9).

    **One owner for two consumers**: the oracle report's three views of the
    installation and the Configuration & Layout sketch. Written here at the
    second time of asking -- it was briefly a copy in each, which is the drift
    rule 3 exists for, and the two would have disagreed about how long an
    assumed line is drawn the first time either changed.

    An engine that states its line is drawn between the two entered points,
    unaltered. One that states none is drawn from its hub along the airplane's
    forward axis, flagged, and the length is a property of the *airplane* rather
    than of the plot, so the same engine draws the same line in both documents.
    An engine that states **half** a line is drawn not at all: the refusal
    belongs to :func:`sloads.export.coordinates.engine_thrust_axis`, and
    supplying the missing point here would be a figure answering a question the
    owner declined.
    """
    from .export.coordinates import ThrustLineError, engine_thrust_axis

    summary = fuselage_summary(project.geometry.fuselage
                               if project.geometry is not None else None)
    reach = (_THRUST_LINE_FRACTION * summary[0]
             if summary and summary[0] > 0 else _THRUST_LINE_DEFAULT_IN)
    out: List[ThrustSegment] = []
    for index, engine in enumerate(project.engines or [], start=1):
        try:
            axis, assumed = engine_thrust_axis(engine)
        except ThrustLineError:
            continue
        if assumed:
            start = tuple(engine.prop_cg if any(engine.prop_cg) else engine.engine_cg)
            end = tuple(start[a] + axis[a] * reach for a in range(3))
        else:
            start = tuple(engine.thrust_line_aft)
            end = tuple(engine.thrust_line_fwd)
        # Named by number, as its application-point marker is (#256): a
        # designation is long (a 167 pt overfull legend on the ATR) and two
        # engines of one type share it, so it named neither arrow. The figure
        # states each designation once, against its number.
        label = f"Engine {index} thrust line" + (" (ASSUMED)" if assumed else "")
        out.append(ThrustSegment(label, assumed, start, end))  # type: ignore[arg-type]
    return out


def fuselage_outline(project: Project, frame: str,
                     ) -> Optional[Tuple[Tuple[float, float], ...]]:
    """The body's closed outline in one view, or ``None`` where it cannot be drawn.

    The one producer of a drawn fuselage (note 44 §20, OR-169). ``GeometryInput.fuselage`` has carried a
    section table since the schema had a body, and nothing ever drew it -- §2.1
    draws surfaces and §4.1 draws the *beam* -- so this is written at the first
    time of asking rather than inside the figure that asked, on rule 3.

    Points come back as the **entered pair** for the frame, which is what
    ``oracle_sections._oriented`` expects: ``("water", (x, z))`` for the side
    view, ``("butt", (x, y))`` for the plan and ``("front", (y, z))`` for the
    front. The side view's datum is :func:`fuselage_centreline`, so a body whose
    centre line was defaulted carries that function's existing assumption and
    note rather than a second guess made at the figure.

    The front view is the **largest** section, drawn as the ellipse
    :class:`~sloads.models.FuselageSection` already commits to -- the same
    ``pi/4 * width * height`` area ``lateral_body_aero.datcom_body_from_outline``
    reads it as. Nothing here is a load and nothing is scaled.
    """
    if frame not in FUSELAGE_VIEWS:
        raise ValueError(f"unknown fuselage view {frame!r}")
    geom = project.geometry
    outline = geom.fuselage if geom is not None else None
    sections = sorted(getattr(outline, "sections", ()) or (), key=lambda s: s.x)
    if len(sections) < 2 or sections[-1].x - sections[0].x <= 0.0:
        return None
    centreline = fuselage_centreline(project)
    centres = dict(centreline.points) if centreline is not None else {}

    def centre_z(section) -> float:
        if section.x in centres:
            return float(centres[section.x])
        # default: a section with no entered centre sits on the datum waterline
        return 0.0 if section.z_centre is None else float(section.z_centre)

    if frame == "water":
        upper = [(s.x, centre_z(s) + 0.5 * s.height) for s in sections]
        lower = [(s.x, centre_z(s) - 0.5 * s.height) for s in reversed(sections)]
        return tuple(upper + lower)
    if frame == "butt":
        starboard = [(s.x, 0.5 * s.width) for s in sections]
        port = [(s.x, -0.5 * s.width) for s in reversed(sections)]
        return tuple(starboard + port)
    # The largest section, through the tie owner: a body with two equal maximum
    # sections is the ordinary case for a constant-section cabin, and which of
    # them is drawn must not depend on the platform's arithmetic.
    widest = extreme(sections, key=lambda s: s.width * s.height)
    half_w, half_h = 0.5 * widest.width, 0.5 * widest.height
    if half_w <= 0.0 or half_h <= 0.0:
        return None
    z0 = centre_z(widest)
    return tuple(
        (half_w * math.cos(2.0 * math.pi * i / _ELLIPSE_STEPS),
         z0 + half_h * math.sin(2.0 * math.pi * i / _ELLIPSE_STEPS))
        for i in range(_ELLIPSE_STEPS + 1))


def _section_dim_at(outline, x: float, attr: str) -> Optional[float]:
    """A section dimension at fuselage station ``x`` by clamped interpolation.

    Linear interpolation between the bracketing sections of the same station
    table :func:`fuselage_summary` reduces to a maximum; clamped at both ends
    rather than extrapolated -- a station a rounding step outside the table
    must not produce a negative body.
    """
    if outline is None or len(getattr(outline, "sections", ())) < 2:
        return None
    sections = sorted(outline.sections, key=lambda s: s.x)
    if x <= sections[0].x:
        return getattr(sections[0], attr)
    for a, b in zip(sections, sections[1:]):
        if x <= b.x:
            va, vb = getattr(a, attr), getattr(b, attr)
            if b.x == a.x:
                return vb
            return va + (vb - va) * (x - a.x) / (b.x - a.x)
    return getattr(sections[-1], attr)


def fuselage_width_at(outline, x: float) -> Optional[float]:
    """Body width (in) at fuselage station ``x``, or ``None`` without an outline.

    **The single owner of "how wide is the fuselage here".** ``fuselage_summary``
    answers the *maximum*, which is the right number for a three-view summary and
    the wrong one for any load path that attaches somewhere specific: the h-tail
    reacts into the tail cone, not into the widest frame (decision T-8a).
    """
    return _section_dim_at(outline, x, "width")


def fuselage_height_at(outline, x: float) -> Optional[float]:
    """Body height (in) at fuselage station ``x``, or ``None`` without an outline.

    **The single owner of "how tall is the fuselage here"** -- the height sibling
    of :func:`fuselage_width_at`, added for the fin-root datum (backlog Pri 1,
    from T-8a): the fin sits on the tail cone's local top,
    ``z_centre(x_vtail) + height(x_vtail)/2``, not half the *maximum* body height
    above the wing root.
    """
    return _section_dim_at(outline, x, "height")


class SobStation(NamedTuple):
    """The surface's side-of-body butt line, and on whose authority (BM-1).

    ``y`` is the butt line (in) the surface structurally attaches to the fuselage
    at; ``assumed`` is False only when the project entered ``sob_y_in``;
    ``basis`` names the branch that produced the value and ``note`` is the
    in-band sentence a derived value owes its consumer -- the same provenance
    shape as :class:`CarryThrough`, :class:`BodyDragWaterline` and
    ``tail_span.HTailAttachment``."""
    y: float
    assumed: bool
    basis: str
    note: UnitText = NO_TEXT


SOB_ENTERED = "entered sob_y_in"
SOB_HALF_WIDTH = "half the fuselage maximum width -- assumed"


def sob_station(project: Project, surface_name: str = "wing") -> Optional[SobStation]:
    """The surface's side-of-body station, or ``None`` when nothing states one.

    **The single owner of the SOB source** (decision BM-1, note 24 R-3)::

        entered SurfaceInput.sob_y_in      -> its value        (assumed False)
        the outline's maximum width        -> width / 2        (assumed True)
        neither                            -> None

    The fallback is half the fuselage **maximum** width -- for the wing that is
    ordinarily the right frame, because the wing carries through near the widest
    section; it is still marked assumed because nobody entered the joint. It is
    **never** ``wing_mass.inboard_rib_y``: that is the WINGINER mass-panel
    start, a mass-model quantity that sits well inboard of a real fuselage side
    (BL 40 on the regional jet against a 74.5 in body half-width would be a
    different airplane). ``None`` means the project has neither an entered butt
    line nor any fuselage width -- consumers then omit their SOB node and say
    so, rather than inventing a body.
    """
    geom = project.geometry
    if geom is None:
        return None
    surf = geom.by_name(surface_name)
    if surf is not None and surf.sob_y_in is not None:
        return SobStation(
            float(surf.sob_y_in), False, SOB_ENTERED,
            unit_text("side of body at BL ", Quantity(float(surf.sob_y_in), "in"),
                      " (entered sob_y_in)"))
    summary = fuselage_summary(geom.fuselage)
    # default: no outline summary: no width is known, and the callers treat 0 as unset
    width = summary[1] if summary is not None else 0.0
    if width:
        return SobStation(
            0.5 * width, True, SOB_HALF_WIDTH,
            unit_text("side of body ASSUMED at BL ", Quantity(0.5 * width, "in"),
                      " -- half the fuselage maximum width (", Quantity(width, "in"),
                      f"). Enter {surface_name} sob_y_in to state the joint"))
    return None


class FuselageCentreline(NamedTuple):
    """The fuselage section-centre line ``(x, 0, z_c(x))`` (note 24 R-4, v52).

    The fuselage **load reference axis** of the LRA beam model: ``points`` are
    ``(x, z_centre)`` in station order, one per outline section, each taken
    from the section's entered ``z_centre`` or defaulted from
    :func:`body_drag_waterline` -- ``assumed`` is True when *any* station was
    defaulted (or the waterline default is itself assumed), and ``note`` is the
    in-band sentence the deck header carries then. Same provenance shape as
    :class:`CarryThrough` / :class:`SobStation`.
    """
    points: tuple
    assumed: bool
    basis: str
    note: UnitText = NO_TEXT

    def z_at(self, x: float) -> float:
        """Centre waterline at station ``x`` -- clamped linear interpolation,
        for the same reason :func:`fuselage_width_at` clamps."""
        pts = self.points
        if x <= pts[0][0]:
            return pts[0][1]
        for (xa, za), (xb, zb) in zip(pts, pts[1:]):
            if x <= xb:
                if xb == xa:
                    return zb
                return za + (zb - za) * (x - xa) / (xb - xa)
        return pts[-1][1]


CENTRELINE_ENTERED = "entered z_centre per section"
CENTRELINE_DEFAULTED = "defaulted from the body-drag waterline -- assumed"


def fuselage_centreline(project: Project) -> Optional[FuselageCentreline]:
    """The section-centre line, or ``None`` when there is no fuselage outline.

    **The single owner of "where is the fuselage centre here"** (decision
    LM-2, implementation note 25). A section that entered ``z_centre`` uses
    it; one that did not takes :func:`body_drag_waterline`'s value -- the
    suite's standing no-body-centreline-datum fallback -- and the whole line
    is marked assumed, because a beam axis with one guessed station is a
    guessed axis.
    """
    geom = project.geometry
    outline = geom.fuselage if geom is not None else None
    if outline is None or not outline.sections:
        return None
    bdw = body_drag_waterline(project)
    sections = sorted(outline.sections, key=lambda s: s.x)
    defaulted = [s for s in sections if s.z_centre is None]
    points = tuple((s.x, bdw.z if s.z_centre is None else float(s.z_centre))
                   for s in sections)
    if not defaulted:
        return FuselageCentreline(points, False, CENTRELINE_ENTERED)
    return FuselageCentreline(
        points, True, CENTRELINE_DEFAULTED,
        unit_text("fuselage centre line ASSUMED at waterline ", Quantity(bdw.z, "in"),
                  f" for {len(defaulted)} of {len(sections)} section(s) -- defaulted "
                  "from the body-drag waterline. Enter FuselageSection.z_centre to "
                  "state it"))


class BodyDragWaterline(NamedTuple):
    """Where the assembled model applies the airplane's non-wing drag (D-1).

    ``z`` is the waterline (in), ``assumed`` False only when the project entered
    it, and ``basis`` names where it came from. ``note`` is the in-band statement
    a derived value carries onto every deliverable -- the same provenance shape
    :class:`CarryThrough` and ``tail_geometry.VtailRoot`` use."""
    z: float
    assumed: bool
    basis: str
    note: str = ""


#: What a derived body-drag waterline says on every deliverable it reaches.
_BODY_DRAG_ASSUMED = (
    "body drag waterline ASSUMED at the wing reference plane -- the suite has no "
    "body-centreline datum, so the non-wing drag is applied where the FLTLOADS "
    "trim itself assumes the whole airplane's drag acts. Enter "
    "body_drag_waterline_z to state it.")


def body_drag_waterline(project: Project) -> BodyDragWaterline:
    """Waterline the ``body-axial`` load acts at (in) -- **the single owner** (D-1).

    Design note: ``docs/25_notes/24_body_drag_carrier_note.md`` §8.1.

    **Why this is worth an owner at all.** The magnitude of the body-axial load is
    fixed by definition (``vn.dx - sum(fx of the wing strips)``) and its fuselage
    station reaches no gate -- a pure axial force contributes ``my = (z-zcg)*fx``,
    with no ``x`` term. So this waterline is the *entire* free parameter of the
    body drag carrier, and it moves the pre-closure pitch residual one-for-one.

    Resolution order -- deliberately **two** branches::

        explicit body_drag_waterline_z -> use it                  (assumed False)
        otherwise                      -> zw, with a loud note    (assumed True)

    There is no geometry branch, and its absence is the decision. The obvious
    candidate, ``root_waterline_z``, is the datum ``tail_geometry.vtail_root_waterline``
    measures "the top of the fuselage" from -- but it is the **wing** root, and
    using it puts ``ga6_normal``'s ``SIDE GUST`` pitch residual at -1.173 %,
    over the 1 % gate, on the Appendix A fixture. It would also be a trap rather
    than merely wrong: ``ga6_normal`` carries ``fuselage_height = 0.0``, so any
    branch conditioned on body geometry would *flip* the first time a fixture
    gained a body outline -- a fixture-data change silently moving a gate.

    ``zw`` is the fallback because it is the trim's own assumption
    (``flight_envelope._balance`` lumps the whole airplane-less-tail force system
    at ``(xw, zw)``), so a project that has not stated where its body is asserts
    nothing this suite cannot support. It is also the most robust point available:
    the residual is zero there and grows linearly either side, so ``zw`` sits at
    the **centre** of the band within which every gated case passes -- +/-10.6 in
    on ``concept_regional_jet``, +/-8.0 in on ``ga6_normal``. A later measured
    waterline can replace it without re-baselining anything.
    """
    outline = project.geometry.fuselage if project.geometry is not None else None
    if outline is not None and outline.body_drag_waterline_z:
        return BodyDragWaterline(outline.body_drag_waterline_z, False, "entered")
    ref = wing_reference(project)
    if ref is not None:
        return BodyDragWaterline(ref.zw, True, "wing-plane", _BODY_DRAG_ASSUMED)
    # The ``flight_loads.zw`` copy that used to sit between the wing plane and this
    # refusal is gone (note 33, DS-1): it was the same number, one edit removed.
    return BodyDragWaterline(0.0, True, "none", (
        "body drag waterline UNKNOWN (no wing reference plane) -- the non-wing "
        "drag is applied at waterline 0. Enter body_drag_waterline_z."))


class FuselageLra(NamedTuple):
    """Where the fuselage beam's load reference axis runs (owner, 2026-09-07).

    **The single owner of "what waterline does the body beam sit on".**
    ``FuselageOutline.beam_waterline_z`` (``FuselageMassInput.ref_waterline``
    until v80, design note 71 D-71.7) has always been documented as this --
    *"the fuselage longitudinal mass distribution carried along the body axis at
    waterline ``ref_waterline``"* -- and until this existed nothing read it: the
    component deck put the body beam at ``z = 0`` (the component in isolation)
    and the airplane LRA model ran it on the fuselage section-centre line. On
    ``ga6_normal`` that is 78.5 in against an entered 55.0, so the value the
    project states lost silently by 23.5 in.

    Resolution order::

        entered beam_waterline_z -> a constant waterline     (assumed False)
        fuselage centre line  -> z_centre(x), station by station (assumed True)
        neither               -> 0.0, with a loud note

    The entered value leads because it is a **structural** statement -- where the
    beam is -- while the centre line is a **body geometry** one, where the
    sections' centres are. They coincide on a body whose structure runs down its
    middle and need not in general, so the derived line is the fallback for a
    project that has not said, exactly as note 36's OV-1 contract has it. The
    entered form is a constant: a beam stated by one waterline is a straight one,
    and a project wanting an axis that follows the body says so by leaving the
    scalar blank.

    ``note`` states the centre-line value the entered waterline supersedes where
    the two differ, so a reader of the deck is told the beam is not on the body's
    centre rather than left to notice.
    """

    entered_z: float
    centreline: Optional[FuselageCentreline]
    assumed: bool
    basis: str
    note: UnitText = NO_TEXT

    def z_at(self, x: float) -> float:
        """The LRA waterline at station ``x``."""
        if not self.assumed:
            return self.entered_z
        # default: a body with no centreline sits on the datum waterline
        return self.centreline.z_at(x) if self.centreline is not None else 0.0


#: What a body beam with no stated waterline at all owes its consumer.
_FUSELAGE_LRA_UNKNOWN = (
    "fuselage LRA waterline is 0 -- no geometry.fuselage.beam_waterline_z and no "
    "fuselage outline to take a centre line from, so the body beam is placed on "
    "the airplane centreline. Enter geometry.fuselage.beam_waterline_z.")

#: How far the entered waterline may sit from the derived centre line before the
#: difference is worth a sentence (in). Below this the two are the same beam.
FUSELAGE_LRA_NOTE_TOL = 1.0


def fuselage_lra(project: Project) -> FuselageLra:
    """The body beam's LRA waterline, from the single owner above."""
    outline = project.geometry.fuselage if project.geometry is not None else None
    centreline = fuselage_centreline(project)
    # default: 0 is 'not entered': the derived waterline is used below
    entered = outline.beam_waterline_z if outline is not None else 0.0
    if entered:
        note = UnitText()
        if centreline is not None:
            xs = [x for x, _ in centreline.points]
            # default: a centreline with no point sits on the datum waterline
            mid = centreline.z_at((min(xs) + max(xs)) / 2.0) if xs else 0.0
            height = fuselage_height_at(
                project.geometry.fuselage if project.geometry is not None else None,
                (min(xs) + max(xs)) / 2.0) if xs else 0.0
            # A waterline outside the body it describes is not that body's beam.
            # Guarded rather than trusted because the shipped values were once
            # exactly this wrong: four of six fixtures placed the axis below the
            # fuselage floor -- ATR-42 by 35 in, Dash-8 by 47 -- and three
            # unrelated airplanes all entered the same round 100.0, which is what
            # a placeholder looks like. Dropping a body beam out of its own body
            # made the ATR-42 LRA deck singular, so this is a solve-breaking
            # class, not a cosmetic one.
            if height and abs(entered - mid) > height / 2.0:
                note = unit_text(
                    "fuselage LRA waterline ", Quantity(entered, "in"), " is OUTSIDE "
                    "the fuselage it belongs to (the body spans ",
                    Quantity(mid - height / 2.0, "in"), " to ",
                    Quantity(mid + height / 2.0, "in"), " at mid-body). The value "
                    "is used as entered, but a body beam outside its own body is "
                    "almost certainly a placeholder: check "
                    "geometry.fuselage.beam_waterline_z.")
            elif abs(mid - entered) > FUSELAGE_LRA_NOTE_TOL:
                note = unit_text(
                    "fuselage LRA waterline ", Quantity(entered, "in"), " as entered "
                    "(geometry.fuselage.beam_waterline_z). The body's own section-centre "
                    "line is at ", Quantity(mid, "in"), " mid-body, so the beam is "
                    "modelled ", Quantity(abs(entered - mid), "in"),
                    f" {'below' if entered < mid else 'above'} the body centre.")
        return FuselageLra(entered, centreline, False, "entered", note)
    if centreline is not None:
        return FuselageLra(0.0, centreline, True, "centre-line", centreline.note)
    return FuselageLra(0.0, None, True, "none", unit_text(_FUSELAGE_LRA_UNKNOWN))


def tail_cp_suggestion(project: Project) -> Optional[Tuple[float, float]]:
    """Suggested ``(xtc, xtf)`` tail-CP stations from the empennage record (#94).

    The FLTLOADS tail-CP convention (C210-20 owner directive): flaps up the
    h-tail centre of pressure sits well forward, ~5% of tail MAC; flaps down it
    moves aft to ~25%. The empennage record already holds the 25%-MAC station
    ``xt25``, so ``Xtf = xt25`` and ``Xtc = xt25 - 0.20*MAC`` with the tail MAC
    approximated as the average chord, ``ST/span``. A *suggestion* only -- the
    user still types the value (owner chose this over blank-derives), so
    nothing here writes to the project and no calc reads it.

    ``None`` when the empennage record cannot answer (no ``xt25``, or no
    area/semi-span to make a MAC from).
    """
    ti = project.tail_loads
    if ti is None or ti.xt25 <= 0.0:
        return None
    if ti.htail_area_sqft <= 0.0 or ti.htail_semispan_in <= 0.0:
        return None
    mac_in = ti.htail_area_sqft * IN2_PER_FT2 / (2.0 * ti.htail_semispan_in)
    return ti.xt25 - 0.20 * mac_in, ti.xt25
