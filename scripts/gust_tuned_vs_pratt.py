#!/usr/bin/env python3
"""The 25.341(a) tuned discrete gust against the Pratt gust sloads delivers (#432).

**Why this exists.** sloads delivers the gust as Pratt's quasi-static load
factor (14 CFR 23.341(c), ``sloads.constants.gust_alleviation_factor``). Part 25
since Amdt 25-86 asks for the dynamic response to a tuned 1-cos gust
(``reference/14CFR_25_341_gust_and_turbulence.md``). Rule 6 ranks that
omission by its size, and no cited comparison for an ATR-class airframe was
found, so this script estimates it on the ``atr42_300`` fixture. The numbers
are quoted in ``docs/30_future/04_far25_gap_analysis.md`` (rows 25.341(a)/(b))
and ``docs/20_theory/04_scope_and_applicability.md`` (the gust row);
``tests/test_gust_tuned_vs_pratt.py`` checks them and the model's invariants.
It changes no delivered number.

**Two rigid estimates, one above and one below the truth.**

*Rigid airplane, plunge only, quasi-steady lift.* Newton for the airplane
with lift ``q S a alpha`` (no other equation is used)::

    m w'' = q S a (U/V - w'/V)   ->   v' = (u - v) / (mu cbar),   s = V t

with ``v = w'/V`` the plunge angle, ``u`` the gust shape of 25.341(a)(2) and
``mu = 2 (W/S) / (rho cbar a g)`` the mass ratio of 25.335(d) (both verbatim
in ``reference/``). ``u - v`` is then the load factor as a fraction of the
sharp-edge one, ``rho V a Uds / (2 W/S)``. For ``0 <= s <= 2H`` the lag has
the closed form used in :func:`plunge_factor`; after the gust the response
only decays, so the peak is inside it. Quasi-steady lift has no Kussner or
Wagner lag, so it over-states the rigid response. Pratt's ``Kg`` is the
same airplane with unsteady lift on a 1-cos gust of gradient 12.5 chords
(61 FR 5218, the Amdt 25-86 preamble): the ratio of the two at that gradient,
:data:`LAG`, sizes the lag, and applying it at the tuned gradient under-states
the rigid response (the lag matters less on a longer gust).

*The flexible response is not estimated.* It depends on the component and needs
a stiffness and mass model (sbeam's, when it has one); a one-mode bound was tried
and dropped as saying nothing about any one load (#432, owner, 2027-01-01).

Run::

    .venv/bin/python scripts/gust_tuned_vs_pratt.py
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np

from sloads.constants import KT_TO_FPS, RHO_SL, G, gust_alleviation_factor

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.join(_ROOT, "examples", "atr42_300.project.json")

#: 25.341(a)(5)(i): Uref at sea level (ft/s EAS); (a)(3): the gradient range (ft).
UREF_SL_FPS = 56.0
H_MIN_FT, H_MAX_FT = 30.0, 350.0
#: The Pratt gust at VC below 20,000 ft (23.333(c); ``sloads.constants.gust_ude_fps``).
UDE_VC_FPS = 50.0
#: Pratt's gust gradient in chords (61 FR 5218).
PRATT_GRADIENT_CHORDS = 12.5
#: Published maximum landing weight, examples/atr42_300.sources.md ("16,400 kg (36,155 lb)", [A]).
MLW_LB = 36155.0


@dataclass(frozen=True)
class Airplane:
    """What the estimate reads off the fixture, at VC and sea level."""
    name: str
    wing_loading: float     # lb/ft^2
    cbar_ft: float
    a_per_rad: float        # Glauert-corrected at VC, as flight_envelope forms it
    v_fps: float            # VC, sea level
    v_kt: float
    fg: float               # 25.341(a)(6) at sea level
    pratt_dn: float         # the delivered GUST +C increment (flight_envelope)

    @property
    def mu(self) -> float:
        rho, g = RHO_SL, G
        return 2.0 * self.wing_loading / (rho * self.cbar_ft * self.a_per_rad * g)

    @property
    def sharp_edge_dn_per_fps(self) -> float:
        return RHO_SL * self.v_fps * self.a_per_rad / (2.0 * self.wing_loading)


def flight_profile_factor(r1: float, r2: float, zmo_ft: float) -> float:
    """Fg at sea level, 14 CFR 25.341(a)(6) (verbatim in ``reference/``)."""
    fgz = 1.0 - zmo_ft / 250000.0
    fgm = math.sqrt(r2 * math.tan(math.pi * r1 / 4.0))
    return 0.5 * (fgz + fgm)


def design_gust_fps(h_ft: float, fg: float) -> float:
    """Uds = Uref Fg (H/350)^(1/6), 25.341(a)(4), at sea level between VB and VC."""
    return UREF_SL_FPS * fg * (h_ft / 350.0) ** (1.0 / 6.0)


def fixture_cases() -> List[Airplane]:
    """The flaps-up gust cases of the ATR fixture at VC, sea level."""
    from sloads import io
    from sloads.constants import DEG_PER_RAD, standard_atmosphere
    from sloads.modules import flight_envelope as fe

    project = io.load_project(PROJECT)
    wr = fe.require_wing_reference(project)
    config = next(c for c in fe.balance_configs(project.aero_coeffs) if not c.flaps_down)
    env = fe.build_envelope(project)
    vc = fe.design_inputs(project).vc
    sp = project.speeds
    assert sp is not None and sp.mach_limit is not None
    gross = max(c.weight_lb for c in fe.flight_cases(project))
    mzfw = min(c.weight_lb for c in fe.flight_cases(project) if c.name.startswith("mzfw"))
    fg = flight_profile_factor(MLW_LB / gross, mzfw / gross, sp.mach_limit.max_operating_altitude_ft)
    a_sound_kt = standard_atmosphere(0.0)[0]
    v_fps = vc * KT_TO_FPS
    mach = vc / a_sound_kt
    glauert = math.sqrt(1.0 - project.flight_loads.mn ** 2) / math.sqrt(1.0 - mach ** 2)
    a_rad = config.lift[1] * glauert * DEG_PER_RAD
    out = []
    for cg in fe.flight_cases(project):
        point = next(p for p in env.vn if p.cg == cg.name and p.condition == "GUST +C"
                     and p.altitude_ft == 0.0)
        out.append(Airplane(cg.name, cg.weight_lb / wr.s_sqft, wr.mac / 12.0, a_rad,
                            v_fps, vc, fg, point.nz - 1.0))
    return out


def plunge_history(h_ft: float, lag_ft: float, n: int = 2001) -> Tuple[np.ndarray, np.ndarray]:
    """``(s, u - v)`` over the gust, closed form of ``v' = (u - v)/L``, ``v(0) = 0``."""
    s = np.linspace(0.0, 2.0 * h_ft, n)
    om = math.pi / h_ft
    d = 1.0 + (om * lag_ft) ** 2
    e = np.exp(-s / lag_ft)
    u = 0.5 * (1.0 - np.cos(om * s))
    v = 0.5 * (1.0 - e) - 0.5 * (np.cos(om * s) + om * lag_ft * np.sin(om * s) - e) / d
    return s, u - v


def plunge_factor(h_ft: float, lag_ft: float) -> float:
    """Peak load factor over the sharp-edge one, quasi-steady rigid plunge."""
    return float(np.max(plunge_history(h_ft, lag_ft)[1]))


def tuned_rigid(ac: Airplane, grid: int = 161) -> Tuple[float, float]:
    """``(H*, dn)`` of the tuned rigid quasi-steady gust."""
    lag = ac.mu * ac.cbar_ft
    best = (0.0, -1.0)
    for h in np.linspace(H_MIN_FT, H_MAX_FT, grid):
        dn = plunge_factor(h, lag) * design_gust_fps(h, ac.fg) * ac.sharp_edge_dn_per_fps
        if dn > best[1]:
            best = (float(h), dn)
    return best


def lag_ratio(ac: Airplane) -> float:
    """Pratt's Kg over the quasi-steady factor at Pratt's own gradient."""
    kg = gust_alleviation_factor(ac.mu)
    return kg / plunge_factor(PRATT_GRADIENT_CHORDS * ac.cbar_ft, ac.mu * ac.cbar_ft)


def main() -> None:
    cases = fixture_cases()
    ac0 = cases[0]
    print(f"atr42_300 at VC {ac0.v_kt:.0f} KEAS, sea level: cbar {ac0.cbar_ft:.3f} ft, "
          f"a {ac0.a_per_rad:.3f}/rad, Fg {ac0.fg:.4f}")
    print(f"{'case':16s} {'W/S':>5s} {'mu':>5s} {'Pratt dn':>8s} {'H*':>5s} {'tuned dn':>8s} "
          f"{'qs/Pratt':>8s} {'lag':>6s} {'lagged/Pratt':>12s}")
    seen = set()
    for ac in cases:
        if round(ac.wing_loading, 2) in seen:
            continue
        seen.add(round(ac.wing_loading, 2))
        h, dn = tuned_rigid(ac)
        lag = lag_ratio(ac)
        print(f"{ac.name:16s} {ac.wing_loading:5.1f} {ac.mu:5.1f} {ac.pratt_dn:8.3f} {h:5.0f} "
              f"{dn:8.3f} {dn / ac.pratt_dn:8.3f} {lag:6.3f} {dn * lag / ac.pratt_dn:12.3f}")


if __name__ == "__main__":
    main()
