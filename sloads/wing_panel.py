"""The wing panel's mass shape: WINGINER's tapered area density, integrated once.

The half of WINGINER.BAS (lines 690-880, Appendix C p455-458) that says how the
outboard panel's weight is spread along the span. It sits at package level, and
not in :mod:`sloads.modules.wing_inertia`, because :mod:`sloads.mass_points`
reads it and that module is read upstream of SELECT, which ``wing_inertia``
imports (design note 86, D-86.2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List

from .basic import basic_trunc3
from .constants import DEG_PER_RAD, IN2_PER_FT2
from .convergence import solver_failure
from .derived_geometry import require_integrable_planform
from .models import SurfaceInput, WingMassInput

# Trip bound on the root-density iteration (WINGINER.BAS spun it unbounded). At
# 1e-5 per trip this is a density excursion of 1.0 from a 0.02 start: exhausting
# it is a defect, not a tuning knob.
_DENSITY_TRIPS = 100000


def _root_density(dA, ye, c, dy, ytip, wm: WingMassInput, ii: int,
                  target: float):
    """Iterate the root area density until the panel mass equals ``target``.

    Mirrors WINGINER.BAS lines 730-880 (a partial first-strip correction at the
    inboard rib, ±1% tolerance, 1e-5 density steps).

    A **non-positive target** short-circuits to an empty panel. The iteration has
    no fixed point there -- its ±1% band is empty at zero, so it walks the density
    down past zero and returns *negative* strip masses (-0.108 lb on ``ga6_normal``
    with the panel weight cleared), which is not a lighter wing but a sign-flipped
    one. Reported with review F-C5, whose partition gate in :mod:`sloads.modules.balance`
    is what turns an empty panel into an error where it is one.

    Exhausting the trips **raises** (#33, :mod:`sloads.convergence`): the density
    would have walked 1.0 from its 0.02 start without the panel mass ever entering
    the ±1 % band, and the last density is then a value the loop was passing
    through, not the answer."""
    dr = wm.tip_root_density_ratio
    rsta = wm.inboard_rib_y
    if target <= 0.0:
        return [0.0] * len(ye), 0.0
    span_out = ytip - rsta
    densr = 0.02
    w = [0.0] * len(ye)
    tw = 0.0
    for _ in range(_DENSITY_TRIPS):
        tw = 0.0
        for i in range(ii, len(ye)):
            w[i] = dA[i] * densr * (1.0 - (ye[i] - rsta) * (1.0 - dr) / span_out)
            tw += w[i]
        # Subtract the part of the first strip inboard of the rib.
        d = dy / 2.0 - (ye[ii] - rsta)
        dw = d * c[ii] * densr
        tw -= dw
        w[ii] -= dw
        if 0.99 * target < tw < 1.01 * target:
            break
        if tw >= 1.01 * target:
            densr -= 0.00001
        else:
            densr += 0.00001
    else:  # the density never brought the panel mass into the +-1% band
        raise solver_failure(
            "the wing panel root-density iteration",
            trips=_DENSITY_TRIPS,
            detail=(f"target panel weight {target:.6g} lb, reached {tw:.6g} lb at "
                    f"root density {densr:.6g}, tip/root ratio {dr:.6g}"),
        )
    return w, densr


@dataclass
class PanelShape:
    """The tapered panel, integrated once: strips root->tip at one target weight.

    Design note 63 D-63.6: the *shape* is built once per run, at the project's
    panel weight, and every case scales it (``wing_inertia.fold_units``). ``target`` is the
    weight the iteration was aimed at, so a case whose panel equals it scales by
    exactly 1.0 -- which is what keeps Appendix A bit-for-bit -- and a case with
    less or more panel mass (a PANEL-carriage row not aboard) scales by the
    ratio rather than re-running the ±1 % iteration to a different band.
    """
    ye: List[float]
    c25x: List[float]
    c50x: List[float]
    z: List[float]
    w: List[float]
    chord: List[float]
    dy: float
    target: float
    density_root: float
    density_tip: float


def panel_shape(geom: SurfaceInput, wm: WingMassInput,
                wrp_waterline: float, dihedral_deg: float,
                panel_weight_lb: float) -> PanelShape:
    """The wing-panel mass distribution at ``panel_weight_lb`` per side.

    ``wrp_waterline``/``dihedral_deg`` describe the wing plane and are passed in
    (note 33, DS-4): they belong to the *parametric* wing, which ``geom`` — a
    single ``SurfaceInput`` — does not carry. Resolve them once per run with
    :func:`sloads.derived_geometry.wing_plane`. ``panel_weight_lb`` is passed
    in for the same reason (note 63): it belongs to the item database, read
    through :func:`sloads.mass_distribution.panel_weight`, not to this slice.

    This is the second entry into the WINGGEOM strip sweep, and it had none of
    the precondition ``surface_properties`` enforces: a mid-entry planform
    reached ``leading_edge[-1]`` and ``interp_x``'s ``pts[-2]`` and came back as
    a raw ``IndexError`` (#71, PB-21). Both entries now ask the one owner.
    """
    from .modules.wing_geometry import interp_x

    require_integrable_planform(geom)
    yroot = geom.leading_edge[0][1]
    ytip = geom.leading_edge[-1][1]
    h = geom.elements
    dy = (ytip - yroot) / h
    ye = [yroot + dy / 2 + j * dy for j in range(h)]
    c = [interp_x(geom.trailing_edge, y) - interp_x(geom.leading_edge, y) for y in ye]
    c25x = [interp_x(geom.leading_edge, y) + 0.25 * cc for y, cc in zip(ye, c)]
    c50x = [interp_x(geom.leading_edge, y) + 0.50 * cc for y, cc in zip(ye, c)]
    dA = [cc * dy for cc in c]
    z = [wrp_waterline + math.tan(dihedral_deg / DEG_PER_RAD) * y for y in ye]

    ii = next((i for i, y in enumerate(ye) if y >= wm.inboard_rib_y), 0)
    w, densr = _root_density(dA, ye, c, dy, ytip, wm, ii, panel_weight_lb)
    return PanelShape(ye=ye, c25x=c25x, c50x=c50x, z=z, w=w, chord=c, dy=dy, target=panel_weight_lb,
                       density_root=basic_trunc3(IN2_PER_FT2 * densr),
                       density_tip=basic_trunc3(IN2_PER_FT2 * wm.tip_root_density_ratio * densr))


__all__ = ["PanelShape", "panel_shape"]
