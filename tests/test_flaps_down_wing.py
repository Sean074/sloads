"""The wing's flaps-down air load (design note 89 step 1, #491).

The oracle is Appendix A's own landing run of AIRLOADS for the reference airplane
([MCMASTER-1996] pp. 173-178): the section data it was given, the basic distribution,
and the section and wing coefficients at three lift coefficients. The physics closures
beside it are independent of Schrenk's method: a Prandtl lifting line on the same wing,
and the fuselage moment the page prints separately from the wing's.
"""

import ast
import copy
import math
import os
import sys
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fixtures import APPENDIX_A_LANDING_SECTION as SECTION
from fixtures import clean_project, example, landing_project

from sloads import FlapsDownSectionInput, MissingInputError, io, validation
from sloads.constants import DEG_PER_RAD, dynamic_pressure_psf
from sloads.derived_geometry import require_wing_reference, wing_plane
from sloads.models import WingLoadCase
from sloads.modules import select
from sloads.modules.airloads import (
    aero_at_point,
    air_load_distribution,
    flaps_down_aero,
    schrenk_distribution,
)
from sloads.modules.balance.applied import wing_air_set
from sloads.modules.flight_envelope import build_envelope
from sloads.modules.net_loads import build_net_loads
from sloads.units import UnitSystem

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_GA = os.path.join(_ROOT, "examples", "ga6_normal.project.json")
REL = 1e-3   # SL-3: +-0.1 % on a printed figure

#: "CC(lb)", p. 173.
BASIC_CCL = (33.71741, 31.31396, 28.96627, 26.67435, 24.43820, 23.29298, 22.31942,
             21.36474, 20.42896, 19.51208, 18.61410, -31.74477, -31.44340, -31.09189,
             -30.69025, -30.23847, -29.73656, -29.18452, -28.58234, -27.93004)
#: Section cl at wing CL 1.91 (p. 175), 1 (p. 176) and 0 (p. 177).
SECTION_CL = {
    1.91: (2.11520, 2.15822, 2.20517, 2.25685, 2.31425, 2.33029, 2.33755, 2.34207, 2.34338,
           2.34089, 2.33387, 1.51021, 1.48313, 1.44760, 1.40126, 1.34070, 1.26058, 1.15174,
           0.99520, 0.73033),
    1.0: (1.27108, 1.29126, 1.31351, 1.33822, 1.36593, 1.37207, 1.37362, 1.37374, 1.37217,
          1.36862, 1.36269, 0.54274, 0.52259, 0.49802, 0.46779, 0.43011, 0.38219, 0.31924,
          0.23131, 0.08666),
    0.0: (0.34348, 0.33857, 0.33366, 0.32874, 0.32383, 0.31908, 0.31436, 0.30963, 0.30491,
          0.30018, 0.29546, -0.52040, -0.53294, -0.54547, -0.55800, -0.57054, -0.58307,
          -0.59560, -0.60813, -0.62067),
}
#: CD(WING), the same three pages; CM(WING) is -0.33265 on all of them (p. 177).
WING_CD = {1.91: 0.2548, 1.0: 0.1126, 0.0: 0.0588}
WING_CM = -0.33265


def _wing(p):
    return p.geometry.by_name("wing"), p.aero.by_name("wing")


# ---- G-89.1: the printed landing run ---------------------------------------------- #
def test_the_landing_basic_distribution_matches_appendix_a():
    geom, aero = _wing(landing_project())
    t = schrenk_distribution(geom, flaps_down_aero(aero))
    assert math.isclose(t.awo, 13.56389, rel_tol=REL)
    assert len(t.ccl_basic) == len(BASIC_CCL)
    for got, printed in zip(t.ccl_basic, BASIC_CCL):
        assert math.isclose(got, printed, rel_tol=REL)


@pytest.mark.parametrize("cl", sorted(SECTION_CL))
def test_the_landing_section_lift_matches_appendix_a(cl):
    geom, aero = _wing(landing_project())
    t = schrenk_distribution(geom, replace(flaps_down_aero(aero), target_cl=cl))
    for got, printed in zip(t.cl_total, SECTION_CL[cl]):
        # half a unit of the page's fifth decimal beside the 0.1 %
        assert math.isclose(got, printed, rel_tol=REL, abs_tol=5e-6)


@pytest.mark.parametrize("cl", sorted(WING_CD))
def test_the_landing_wing_drag_and_moment_match_appendix_a(cl):
    """The strip forces themselves, resolved back to the wind and summed."""
    p = landing_project()
    geom, aero = _wing(p)
    row = flaps_down_aero(aero)
    t = schrenk_distribution(geom, row)
    air = air_load_distribution(geom, row, cl, 100.0, *wing_plane(p, "wing"))
    qs = dynamic_pressure_psf(100.0) * t.area_total / 144.0
    an = (cl / t.m_wing - t.awo) / DEG_PER_RAD
    cd = 2.0 * math.fsum(s.fx * math.cos(an) + s.fz * math.sin(an) for s in air.stations) / qs
    cm = 2.0 * math.fsum(s.myy_free for s in air.stations) / (qs * t.mac)
    assert math.isclose(cd, WING_CD[cl], rel_tol=REL, abs_tol=5e-5)   # printed to 4 decimals
    assert math.isclose(cm, WING_CM, rel_tol=REL)


# ---- G-89.2: exact reduction ------------------------------------------------------- #
def test_landing_data_equal_to_the_clean_data_gives_the_clean_load():
    geom, aero = _wing(io.load_project(_GA))
    same = replace(aero, flaps_down=FlapsDownSectionInput(
        twist=list(aero.twist), profile_drag=list(aero.profile_drag),
        section_cm=list(aero.section_cm)))
    clean = air_load_distribution(geom, aero, 0.9, 105.5, 80.0, 6.0)
    assert air_load_distribution(geom, flaps_down_aero(same), 0.9, 105.5, 80.0, 6.0) == clean


def test_a_step_entered_as_one_butt_line_twice_is_the_printed_step():
    geom, aero = _wing(landing_project())
    twice = replace(aero, flaps_down=replace(aero.flaps_down, twist=[
        (0.0, 20.0), (46.5, 19.577), (109.279, 19.028), (109.279, 4.028), (201.0, 1.9)]))
    for got, printed in zip(schrenk_distribution(geom, flaps_down_aero(twice)).ccl_basic, BASIC_CCL):
        assert math.isclose(got, printed, rel_tol=REL)


# ---- G-89.3: a lifting line, independent of Schrenk's averaging --------------------- #
def _lifting_line_basic(geom, twist_at, ys, slope_per_deg, terms=60):
    """``c*cl`` at zero wing lift from Prandtl's equation, symmetric Fourier terms.

    Theory: circulation as a sine series, ``mu*(n + sin)`` collocation (Glauert's
    form). It shares only the planform and the section slope with the code under test.
    """
    from sloads.modules.wing_geometry import interp_x

    b = geom.leading_edge[-1][1]
    mo = slope_per_deg * DEG_PER_RAD

    def chord(y):
        return interp_x(geom.trailing_edge, y) - interp_x(geom.leading_edge, y)

    rows = []
    for i in range(1, terms + 1):
        th = math.pi / 2 * (2 * i - 1) / (2 * terms)
        mu = chord(b * math.cos(th)) * mo / (8 * b)
        rows.append([math.sin((2 * n - 1) * th) * (mu * (2 * n - 1) + math.sin(th))
                     for n in range(1, terms + 1)]
                    + [mu * math.sin(th) / DEG_PER_RAD,
                       mu * math.sin(th) * twist_at(b * math.cos(th)) / DEG_PER_RAD])
    for c in range(terms):                               # Gauss-Jordan, partial pivoting
        k = max(range(c, terms), key=lambda r: abs(rows[r][c]))
        rows[c], rows[k] = rows[k], rows[c]
        pivot = rows[c][c]
        rows[c] = [v / pivot for v in rows[c]]
        for r in range(terms):
            if r != c and rows[r][c]:
                f = rows[r][c]
                rows[r] = [v - f * w for v, w in zip(rows[r], rows[c])]

    def ccl(y, col):
        return 8 * b * math.fsum(rows[n][col] * math.sin((2 * n + 1) * math.acos(y / b))
                                 for n in range(terms))

    unit = [ccl(y, terms) for y in ys]
    twisted = [ccl(y, terms + 1) for y in ys]
    k = math.fsum(twisted) / math.fsum(unit)
    return k, [w - k * u for w, u in zip(twisted, unit)]


def test_the_flap_load_is_low_on_a_slender_wing():
    """The deck states the ATR's figure beside Appendix A's, so no reader takes 5 %
    as the method's bound: 13 % low on the strips, 17 % with a fine integral."""
    from sloads.modules.airloads import _twist_angle

    geom, aero = _wing(example("atr42_300"))
    row = flaps_down_aero(aero)
    t = schrenk_distribution(geom, row)
    _, line = _lifting_line_basic(geom, lambda y: _twist_angle(row.twist, y), t.ye,
                                  row.section_slope, terms=120)
    arm = [y - t.ye[0] for y in t.ye]
    ratio = (math.fsum(v * a for v, a in zip(t.ccl_basic, arm))
             / math.fsum(v * a for v, a in zip(line, arm)))
    assert 0.82 < ratio < 0.90


def test_the_flap_load_agrees_with_a_lifting_line():
    from sloads.modules.airloads import _twist_angle

    geom, aero = _wing(landing_project())
    row = flaps_down_aero(aero)
    t = schrenk_distribution(geom, row)
    dy = t.ye[1] - t.ye[0]
    awo, line = _lifting_line_basic(geom, lambda y: _twist_angle(row.twist, y), t.ye,
                                    row.section_slope)

    def root_bending(ccl):
        return math.fsum(v * (y - t.ye[0]) * dy for v, y in zip(ccl, t.ye))

    assert abs(t.awo - awo) < 0.3                       # 13.56 against 13.75 deg
    ratio = root_bending(t.ccl_basic) / root_bending(line)
    assert 1.0 < ratio < 1.06                           # note 89: 4.8 % over the lifting line


# ---- G-89.4: what the wing leaves is the fuselage's own moment ---------------------- #
def _remainder(p, vn, loads):
    ref = require_wing_reference(p)
    wing = 2.0 * math.fsum(ld.my + (ld.z - ref.zw) * ld.fx - (ld.x - ref.xw) * ld.fz for ld in loads)
    return (vn.m_wf - wing) / (dynamic_pressure_psf(vn.v_eas_kt) * ref.s_sqft * ref.mac)


def test_the_moment_left_to_the_fuselage_is_the_printed_fuselage_moment():
    """Appendix A prints CM(FUS) as a line in CL: -0.00379 at 0, +0.04758 at 1.00061
    (pp. 177-178). With the flaps-up wing under the same points the fuselage would
    carry the flap's own moment, about -0.30."""
    p = landing_project()
    clean = copy.deepcopy(p)
    _g, aero = _wing(clean)
    aero.flaps_down = replace(aero.flaps_down, twist=aero.twist, section_cm=aero.section_cm,
                              profile_drag=aero.profile_drag)
    points = [v for v in build_envelope(p).vn if v.config == "LANDING"]
    assert len(points) == 9 * len({v.cg for v in points})
    for vn in points:
        printed = -0.00379 + (0.04758 + 0.00379) / 1.00061 * vn.cl
        assert abs(_remainder(p, vn, wing_air_set(p, vn)) - printed) < 0.003, vn.condition
        assert -0.32 < _remainder(clean, vn, wing_air_set(clean, vn)) - printed < -0.28, vn.condition


# ---- G-89.5: the printed flaps-extended tail loads ---------------------------------- #
def test_the_flaps_extended_tail_loads_match_appendix_a():
    """Pages 196-197. The band is the balance's own on the load factor (0.4 %, note 89)."""
    got = {c.label: c.loads[0].value for c in select.default_critical(landing_project()).conditions
           if c.component == "htail"}
    for label, printed in (("BAL DN EXTENDED", -1030.1), ("GUST UP EXTENDED", -473.6),
                           ("GUST DN EXTENDED", -1249.8)):
        assert math.isclose(got[label], printed, rel_tol=4e-3), label  # band: the balance's NZ tolerance


# ---- D-89.2: one owner, and never a guess -------------------------------------------- #
def test_a_flaps_down_point_without_landing_data_is_refused_by_name():
    p = landing_project()
    vn = next(v for v in build_envelope(p).vn if v.config == "LANDING")
    p.aero.by_name("wing").flaps_down = None
    with pytest.raises(MissingInputError, match=r"flaps_down\.twist.*profile_drag.*section_cm"):
        wing_air_set(p, vn)
    p.aero.by_name("wing").flaps_down = replace(SECTION, section_cm=[])
    with pytest.raises(MissingInputError, match=r"enter aero\.surfaces\['wing'\]\.flaps_down\.section_cm\."):
        wing_air_set(p, vn)


def test_a_point_of_no_known_configuration_is_refused():
    p = landing_project()
    vn = replace(build_envelope(p).vn[0], config="ENROUTE")
    with pytest.raises(MissingInputError, match="ENROUTE"):
        aero_at_point(p, p.aero.by_name("wing"), vn)


def test_a_flaps_up_point_keeps_the_clean_row():
    p = landing_project()
    aero = p.aero.by_name("wing")
    vn = next(v for v in build_envelope(p).vn if v.config != "LANDING")
    assert aero_at_point(p, aero, vn) is aero
    assert aero_at_point(p, aero, None) is aero


def test_a_wing_case_at_a_flaps_down_point_flies_the_landing_wing():
    p = landing_project()
    vn = next(v for v in build_envelope(p).vn if v.condition == "GUST -VF")
    stated = [WingLoadCase(name="FLAP CHECK", case=vn.case)]
    geom, aero = _wing(p)
    expected = air_load_distribution(geom, flaps_down_aero(aero), vn.cl, vn.v_eas_kt,
                                     *wing_plane(p, "wing"))
    air = build_net_loads(p, cases=stated).wing_air[0]
    assert air.stations == expected.stations
    p.aero.by_name("wing").flaps_down = None
    with pytest.raises(MissingInputError, match="landing section data"):
        build_net_loads(p, cases=stated)


#: Calls that are at no V-n point: the shape of a ground case's lift, the
#: consistency check, which passes both rows on purpose, and the owner's own module.
_NOT_AT_A_POINT = {"modules/balance/ground.py", "validation.py", "modules/airloads.py"}


def test_every_wing_air_load_at_a_point_asks_the_owner():
    """Class guard: a new ``air_load_distribution`` caller chooses its section data
    through ``aero_at_point`` or is listed above with its reason."""
    seen, base = set(), os.path.join(_ROOT, "sloads")
    for folder, _dirs, files in os.walk(base):
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, base).replace(os.sep, "/")
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "air_load_distribution"):
                    seen.add(rel)
                    if rel not in _NOT_AT_A_POINT:
                        assert "aero_at_point(" in ast.unparse(node.args[1]), f"{rel}:{node.lineno}"
    assert {"modules/net_loads.py", "modules/wing_variants.py", "modules/rolling.py",
            "modules/balance/applied.py"} <= seen


# ---- D-89.1, D-89.9: the input ------------------------------------------------------- #
def test_the_landing_section_data_round_trips():
    p = landing_project()
    again = io.project_from_dict(io.project_to_dict(p))
    assert again.aero.by_name("wing").flaps_down == SECTION
    blank = io.project_from_dict(io.project_to_dict(clean_project()))
    assert blank.aero.by_name("wing").flaps_down is None


def _codes(p):
    return [w.code for w in validation.consistency_warnings(p)]


def test_landing_data_that_disagrees_with_the_coefficient_set_is_warned():
    code = "landing_section_moment_mismatch"
    p = landing_project()
    assert code not in _codes(p)
    aero = p.aero.by_name("wing")
    aero.flaps_down = replace(aero.flaps_down, section_cm=list(aero.section_cm))
    assert code in _codes(p)


def test_a_coefficient_set_without_the_flap_s_induced_drag_is_warned():
    """#495. The ATR's first landing set held the flap's profile drag and not the induced
    drag of its span load; a review found it. Here the same is done to both airplanes.
    The induced part is scored from the strips: the drag of the landing twist under
    the clean profile drag, less the clean wing's."""
    code = "landing_section_drag_mismatch"
    for p in (landing_project(), example("atr42_300")):
        assert code not in _codes(p)
        aero, geom = p.aero.by_name("wing"), p.geometry.by_name("wing")
        ref = require_wing_reference(p)

        def wing_cd(row, geom=geom, ref=ref, p=p):
            t = schrenk_distribution(geom, row)
            a = math.radians(0.5 / t.m_wing - t.awo)
            air = air_load_distribution(geom, row, 0.5, 100.0, *wing_plane(p, "wing"))
            drag = 2.0 * sum(s.fx * math.cos(a) + s.fz * math.sin(a) for s in air.stations)
            return drag / (dynamic_pressure_psf(100.0) * ref.s_sqft)

        landing = flaps_down_aero(aero)
        induced = wing_cd(replace(landing, profile_drag=aero.profile_drag)) - wing_cd(aero)
        assert induced > 0.02                              # 0.029 and 0.023
        down = p.aero_coeffs.flaps_down
        whole = down.drag
        down.drag = (whole[0] - 0.3 * induced, *whole[1:])
        assert code not in _codes(p)                       # inside the band
        down.drag = (whole[0] - induced, *whole[1:])
        said = next(w for w in validation.consistency_warnings(p) if w.code == code)
        assert "half the induced drag" in said.message.render(UnitSystem.IMPERIAL)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
