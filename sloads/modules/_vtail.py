"""Shared vertical-tail aerodynamic helpers (rational v-tail loads).

These three pure functions are the common aero terms used by both SELECT's static
critical v-tail loads (FAR 23.441/23.443) and ONENGOUT's one-engine-out transient
(FAR 23.367). They were originally private to ``select.py``; lifted here so the two
modules share a single source of truth (SELECT.BAS subroutines 8300 / 10000; the
large-deflection chart is one figure the two listings fit differently, so its
caller names the surface).
"""

from __future__ import annotations

import math


def lift_curve_slope(aspect_ratio: float) -> float:
    """Finite-surface lift-curve slope 2*pi/(1 + 2/AR) (per radian).

    The h-tail's AHT and the v-tail's AVT are the *same* chart evaluated on
    each surface's own aspect ratio (Ref 1 Ch 9); one owner here so the slope
    TAILDIST prints beside a distributed load is arithmetically the one inside
    it (note 35, AS-5 -- rule 3, make it structural)."""
    return 2.0 * math.pi / (1.0 + 2.0 / aspect_ratio)


def rudder_effectiveness(area_ratio: float) -> float:
    """Rudder effectiveness EFFECTV, a cubic in the rudder/tail area ratio SR/SV
    (SELECT.BAS / ONENGOUT.BAS) -- the dalpha/ddelta chart fit (small deflections)."""
    r = area_ratio
    return 0.014844 + 2.7358 * r - 4.4679 * r ** 2 + 3.0306 * r ** 3


#: Coefficients of ``EF = c0 + c1*d + c2*d^2 + c3*d^3`` (``d`` the deflection in
#: degrees) at the chart's four area ratios -- subroutine 10000, a fit of
#: Dommasch, Sherby & Connolly, *Airplane Aerodynamics*, fig 12:3 (p384: lift
#: change against flap deflection, NACA 0009 with plain flap, chord ratios
#: 0.15/0.20/0.30/0.40). The 0.20 and 0.40 curves are the same in both listings.
_EF_20 = (1.003143, -1.521429e-3, -2.757143e-4, 0.0)
_EF_40 = (1.010976, -2.866663e-3, -1.110476e-3, 2.266667e-5)

#: The two listings carry **different** 0.15 and 0.30 curves (#453). ONENGOUT.BAS's
#: ("LARGE DEFLECT OF RUDDER") follow fig 12:3 -- the 0.30 curve within about
#: 1 % in EF (``test_one_engine_out.test_the_rudder_chart_closes_on_dommasch_fig_12_3``).
#: SELECT.BAS's ("LARGE DEFLECT OF ELEV") sit about 15 % low on the 0.30 curve,
#: and are kept for the elevator because the printed Appendix A unchecked
#: manoeuvre loads were computed with them and they give the larger load at
#: the area ratios above 0.40 where the chart is extrapolated (owner's
#: decision, 2026-12-06; ``docs/20_theory/02_approved_corrections.md`` §SELECT-sub10000).
EF_CURVES: dict[str, dict[float, tuple[float, float, float, float]]] = {
    "rudder": {    # ONENGOUT.BAS lines 10040-10070
        0.15: (1.002429, -9.214286e-4, -2.84286e-4, 0.0),
        0.20: _EF_20,
        0.30: (1.009571, -6.05794e-3, -3.19524e-4, 3.555555e-6),
        0.40: _EF_40,
    },
    "elevator": {  # SELECT.BAS lines 10040-10070
        0.15: (1.008576, -5.770396e-3, -3.452382e-4, 7.1777799e-6),
        0.20: _EF_20,
        0.30: (0.991602, -3.329421e-2, 0.001373, -2.595556e-5),
        0.40: _EF_40,
    },
}


def large_deflection_factor(defl: float, area_ratio: float, *, surface: str) -> float:
    """Large-deflection effectiveness factor EF(deflection, control/surface area
    ratio) -- subroutine 10000 of SELECT.BAS (``surface="elevator"``) and
    ONENGOUT.BAS (``surface="rudder"``), each on its own listing's curves
    (:data:`EF_CURVES`). EF is 1 at area ratio 0; between the chart's ratios it is
    interpolated, and above 0.40 extrapolated on the 0.30-0.40 slope, as listed.
    """
    c = EF_CURVES[surface]
    ef00 = 1.0
    ef15, ef20, ef30, ef40 = (
        k[0] + k[1] * defl + k[2] * defl ** 2 + k[3] * defl ** 3
        for k in (c[0.15], c[0.20], c[0.30], c[0.40]))
    s = area_ratio
    if s <= 0:
        return ef00
    if s < 0.15:
        return ef00 + s / 0.15 * (ef15 - ef00)
    if s < 0.2:
        return ef15 + (s - 0.15) / 0.05 * (ef20 - ef15)
    if s < 0.3:
        return ef20 + (s - 0.2) / 0.1 * (ef30 - ef20)
    if s <= 0.4:
        return ef30 + (s - 0.3) / 0.1 * (ef40 - ef30)
    return ef40 + (s - 0.4) / 0.1 * (ef40 - ef30)
