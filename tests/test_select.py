"""Critical wing-load selection (Step C6): SELECT.BAS port.

The FAR23 path is oracle-locked against the Appendix A "Critical Wing Loads"
summary in the 6-place loads report. SELECT searches the balanced V-n matrix
(FLTLOADS, cruise, CGs 1-4, altitudes 0 / 12000 / 18000 ft) for the governing
wing condition of each design point:

    CASE  ANGLE   CL       V KEAS   CG    ALT     COND       FAR
     22   PHAA    +1.519   117.40   CG2      0    STALL +N   23.333(b)
    145   PLAA    +0.472   212.40   CG2  12000    MAN D      23.333(b)
    150   PMAA    +0.810   170.00   CG2  12000    GUST +C    23.333(c)or(b)
    173   NMAA    -0.433   170.00   CG3  12000    GUST -C    23.333(c)or(b)
    160   ACRL    +1.328   116.00   CG2  12000    AC ROLL    23.349(a)(2)
    138   TORS    +0.470   170.00   CG1  12000    ST ROL C   23.349(b)

(The 6-place loads report uses full-down aileron = 15 deg and basic-airfoil
cm = -0.03 for the steady-roll torsion search.) Our renumbered envelope assigns
different integer case numbers, so the regression asserts the selected
*condition*, CL and V (the V-n oracle) -- not the manual's case index.

Reference: SELECT.BAS (Appendix C, lines ~2990-3540), Ref 1 Ch 9; Appendix A
loads report "Critical Wing Loads".
"""

import math
import os
import sys
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import Project, SelectInput, TailLoadsInput, VTailLoadsInput, io
from sloads.cg_cases import flight_cases
from sloads.constants import dynamic_pressure_psf
from sloads.derived_geometry import require_wing_reference
from sloads.modules import select
from sloads.modules.flight_envelope import build_envelope

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


#: Appendix A balances the 6-place GA at three altitudes and picks five of its
#: six critical wing conditions at 12,000 ft. Until #164 (2026-09-20) the
#: shipped fixture carried sea level alone and this file patched the set in, so
#: the oracle passed on an envelope the fixture never delivered.
_APPENDIX_A_ALTITUDES_FT = [0.0, 12000.0, 18000.0]


def _ga6_three_altitudes() -> Project:
    """The 6-place GA project as shipped: the Appendix A altitude set
    (0/12000/18000 ft) and the loads-report steady-roll inputs are the
    fixture's own since #164."""
    p = io.load_project(_GA)
    # The wing weight typed as the fixture types it (#385): Appendix A's
    # fuselage conditions are computed with the Ch 9 stand-in 0.09 x 3400 =
    # 306 lb, and a blank would derive the data base's 330 lb wing group.
    p.select_input = SelectInput(full_down_aileron_deg=15.0, basic_airfoil_cm=-0.03,
                                 wing_weight_lb=p.select_input.wing_weight_lb)
    return p


def test_the_shipped_fixture_carries_the_appendix_a_altitude_set():
    """**#164** -- the oracle below runs on the fixture as shipped, so the
    fixture must state the altitudes the manual balances at; a sea-level-only
    list would put `0 ft` on every delivered case again while every number
    here still reproduced."""
    assert io.load_project(_GA).flight_loads.altitudes_ft == _APPENDIX_A_ALTITUDES_FT


# Appendix A "General input for calculation of horiz tail loads" (6-place report).
_TAIL = TailLoadsInput(
    tail_incidence_deg=2.0, wing_zero_lift_cruise_deg=3.988146,
    aspect_ratio_wing=6.095, aspect_ratio_htail=4.017, htail_area_sqft=36.944,
    elevator_effectiveness=0.614, xt25=261.027, xt50=270.357,
    elevator_te_up_deg=30.0, elevator_te_down_deg=20.0, elevator_area_sqft=16.403,
    elevator_fwd_hinge_sqft=1.639, elevator_aft_hinge_sqft=14.792,
    wing_lift_slope_per_rad=4.605,  # LF 26.522 ft lives on geometry.empennage (v55)
)


# Appendix A "Input for vertical tail" (6-place report).
_VTAIL = VTailLoadsInput(
    rudder_deflection_deg=30.0, vtail_area_sqft=14.84, rudder_area_sqft=5.236,
    rudder_fwd_hinge_sqft=0.57, rudder_aft_hinge_sqft=4.63, aspect_ratio_vtail=1.52,
    vtail_mac_in=3.367 * 12.0, xv25=266.83,
    wing_span_in=33.5 * 12.0,  # 3.367/33.5 ft; LF on the empennage; GW is MTOW since v80
)


#: Design note 62's slots above SELECT.BAS (#288): the negative triad's other
#: two members and the load-factor-extreme pair.
_NOTE_62_SLOTS = ("NHAA", "NLAA", "PNZ", "NNZ")

#: **G-62.2** -- the frozen picks of note 62 §4, by name: (source label, nz,
#: V KEAS, CG case, altitude ft, resultant lb) per slot, or ``None`` for an
#: **empty** slot. Named rather than numbered because #164's V-n renumber moves
#: the case numbers and not the points. These are the **air picks**, the
#: search result: since #294 D-62.8's coincidence rule is applied on the
#: delivered set alone, so NNZ on the Baron and the RJ and both slots on the
#: heavy are listed here at the point they share with NMAA / PHAA / NHAA
#: (``_DELIVERED_EMPTY`` says which of them the delivery then leaves out).
_FROZEN_PICKS = {
    # Re-pinned 2026-09-20 (#164): the fixture balances at Appendix A's three
    # altitudes, and every negative slot now governs at 12,000 ft -- the gust
    # factor grows with altitude (Kg through mu), the stall speed shrinks with
    # the compressibility correction. Before: all five at 0 ft (NHAA 113.5 kt
    # R 5,105; NMAA -2.43 g R 6,772; NLAA -1.69 g R 3,226; PNZ +5.25 g
    # R 11,335; NNZ -3.25 g R 6,644). NMAA (CG3) and NNZ (CG4) carry the same
    # wing lift: one gust at one speed, two weights.
    "ga6_normal": {
        "NHAA": ("STALL -N", -1.52, 112.3, "CG2", 12000.0, 5137),
        "NMAA": ("GUST -C", -2.80, 170.0, "CG3", 12000.0, 7834),
        "NLAA": ("GUST -D", -2.08, 212.5, "CG4", 12000.0, 4034),
        "PNZ": ("GUST +C", +5.81, 170.0, "CG4", 12000.0, 12508),
        "NNZ": ("GUST -C", -3.81, 170.0, "CG4", 12000.0, 7834),
    },
    "baron_58": {
        # #309 (2026-09-29): `fwd gross` took its loading's own waterline
        # 95.75 for the unsourced 100.0 -- the trim's drag arm -- and NHAA's
        # resultant fell 8,011 -> 7,978 lb (-0.4 %).
        # #331 (2026-10-03): the POH's 4.2 entered as chosen n, so 23.337's
        # negative factor is -0.4 x 4.2; NHAA 7,978 -> 9,216 lb (+15.5 %).
        "NHAA": ("STALL -N", -1.68, 143.35, "fwd gross", 0.0, 9216),
        "NMAA": ("GUST -C", -2.35, 195.0, "fwd regardless", 10000.0, 9844),
        "NLAA": ("GUST -D", -1.21, 248.0, "fwd regardless", 10000.0, 4884),
        "PNZ": ("GUST +C", +4.34, 195.0, "fwd regardless", 10000.0, 18961),
        # NNZ is NMAA's air pick; NMAA re-points to `mzfw fwd` (D-63.7), so
        # NNZ is delivered at this point under its own id (#294).
        "NNZ": ("GUST -C", -2.35, 195.0, "fwd regardless", 10000.0, 9844),
    },
    # atr42_300 measured 2026-12-07 (#444, the one ATR fixture): VC 250 and
    # VD 312.5, `min weight` 23,550 lb. The picks' conditions and CG cases are
    # the former build's; NHAA's STALL -N tie goes to the sea-level point
    # (12,000 ft before), and the gust slots fly the higher speeds (before:
    # NHAA 153.98 kt R 36964.8; NMAA 183.28 kt R 36932.1; NLAA -0.656 g at 300
    # R 14898.6; PNZ +3.471 g at 240 R 79579.9; NNZ -1.47 g R 32546.6).
    "atr42_300": {
        "NHAA": ("STALL -N", -1.00, 154.51, "fwd gross", 0.0, 37106.7),
        "NMAA": ("MAN -C", -1.00, 190.92, "fwd gross", 25000.0, 36832.2),
        "NLAA": ("GUST -D", -0.694, 312.5, "min weight", 12000.0, 16258.9),
        "PNZ": ("GUST +C", +3.51, 250.0, "min weight", 12000.0, 82780.2),
        "NNZ": ("GUST -C", -1.51, 250.0, "min weight", 12000.0, 34480.0),
    },
    "concept_regional_jet": {
        # #424 (note 75 D-75.8): `min weight` carries no reserve fuel, 1,500 lb
        # lighter (NMAA/NNZ -1.80, NLAA -0.80, PNZ +3.80 before; resultants
        # 35650, 14457, 82102).
        # #422 (design note 76): `fwd gross` carries full fuel and no ballast,
        # and NHAA's tie goes to the sea-level point (20,000 ft, 34454 before).
        "NHAA": ("STALL -N", -1.00, 150.5, "fwd gross", 0.0, 34335.8),
        "NMAA": ("GUST -C", -1.991, 310.0, "min weight", 20000.0, 36607.7),
        "NLAA": ("GUST -D", -0.923, 350.0, "min weight", 20000.0, 15577.0),
        "PNZ": ("GUST +C", +3.996, 310.0, "min weight", 20000.0, 80335.0),
        # NMAA's air pick, delivered under NNZ once NMAA re-points (#294).
        "NNZ": ("GUST -C", -1.991, 310.0, "min weight", 20000.0, 36607.7),
    },
    # Resultants re-pinned 2026-09-20 (#291): the heavy's polar re-entered
    # with its minimum at the zero-alpha CL, so every point's drag moved; the
    # picks, load factors and speeds did not.
    "concept_heavy": {
        "NHAA": ("STALL -N", -2.00, 195.3, "CGmax", 0.0, 32405),
        "NMAA": ("MAN -C", -2.00, 250.0, "CGmax", 0.0, 32273),
        "NLAA": ("GUST -D", -0.02, 312.5, "CGmax", 0.0, 2752),
        # PNZ: MAN A at 4.001 g and GUST +C at 4.002 g are one load factor
        # within the balance's band (``select.NZ_TIE_BAND``, #294), and the
        # tie goes to the larger resultant -- PHAA's point, so PNZ is not
        # delivered. Before #294 the 1e-9 tie never fired and the pick was
        # GUST +C, which coincided with PMAA instead.
        "PNZ": ("MAN A", +4.00, 202.2, "CGmax", 0.0, 69555),
        "NNZ": ("STALL -N", -2.00, 195.3, "CGmax", 0.0, 32405),
    },
}

#: The PNZ/NNZ slots D-62.8's coincidence rule leaves out of the **delivered**
#: set: the air pick above is carried by the named slot at delivery, so the
#: id is a gap in the band. The Baron's and the RJ's NNZ are *not* here:
#: NMAA moves and NNZ stays (#294).
_DELIVERED_EMPTY = {
    "concept_heavy": {"PNZ": "PHAA", "NNZ": "NHAA"},
}

# The candidate pools, restated here from note 62 D-62.1 / D-62.8 so the gate
# reads the note rather than the module's own tables.
_NEGATIVE_POOLS = {
    "NHAA": ("STALL -N", "STALL -1G"),
    "NMAA": ("MAN -C", "GUST -C"),
    "NLAA": ("MAN -D", "GUST -D"),
}
_POSITIVE_FAMILY = ("STALL +N", "MAN A", "MAN D", "GUST D", "GUST +D", "MAN C", "GUST +C")
_NEGATIVE_FAMILY = sum(_NEGATIVE_POOLS.values(), ())


def _fixture(name: str) -> Project:
    return io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))


def _resultant(v) -> float:
    return math.hypot(v.lzw, v.dx)


@pytest.mark.parametrize("name", sorted(_FROZEN_PICKS))
def test_the_negative_triad_and_load_factor_invariants(name):
    """**G-62.1** (design note 62 #288). For every fixture and every negative
    slot: the delivered point is a member of the slot's candidate labels, has
    ``LZW < 0``, and no other V-n point with those labels and ``LZW < 0`` has a
    larger resultant; a slot with no eligible candidate is absent, not filled.
    And D-62.8's invariant: PNZ's point has the largest ``nz`` of every
    eligible positive-family point and NNZ's the most negative of every
    eligible negative-family point (ties within ``select.NZ_TIE_BAND`` to
    the largest resultant); the air pick holds it whatever the other slots
    picked; and no V-n case number carries two wing ids.

    **The loss side (#294):** on the *delivered* set each load-factor extreme
    is carried by some delivered wing case -- under its own id, or, when the
    point is another delivered slot's, under that id with PNZ/NNZ empty. The
    coincidence rule is a delivery rule: it can never drop a 23.337/23.341
    extreme from the deck, which it did while it ran on the air picks and
    NMAA then re-pointed (``baron_58`` case 153, ``concept_regional_jet``
    213).
    """
    from sloads.modules.select import NZ_TIE_BAND

    project = _fixture(name)
    by_label, vn = _by_label(project)
    points = list(vn.values())
    for slot, labels in _NEGATIVE_POOLS.items():
        eligible = [v for v in points if v.condition in labels and v.lzw < 0]
        if not eligible:
            assert slot not in by_label, f"{name} {slot}: filled with no eligible point"
            continue
        assert slot in by_label, f"{name} {slot}: eligible points but the slot is empty"
        picked = vn[by_label[slot].case]
        assert picked.condition in labels and picked.lzw < 0, (name, slot)
        assert _resultant(picked) >= max(_resultant(v) for v in eligible) * (1 - 1e-9)
    delivered = _delivered_by_label(project)
    others_delivered = {lbl: c.case for lbl, c in delivered.items() if lbl not in ("PNZ", "NNZ")}
    for slot, family, sign, pick in (("PNZ", _POSITIVE_FAMILY, +1, max),
                                     ("NNZ", _NEGATIVE_FAMILY, -1, min)):
        eligible = [v for v in points if v.condition in family and sign * v.lzw > 0]
        extreme_nz = pick(v.nz for v in eligible)
        tied = [v for v in eligible if abs(v.nz - extreme_nz) <= NZ_TIE_BAND]
        best = max(tied, key=_resultant)
        # The air pick is the search result, whatever the other slots picked.
        assert slot in by_label and by_label[slot].case == best.case, (name, slot)
        # The loss side: the extreme is in the deck under some wing id.
        carried_by = [lbl for lbl, case in others_delivered.items() if case == best.case]
        if carried_by:
            assert slot not in delivered, f"{name} {slot}: delivered a second time"
            assert _DELIVERED_EMPTY.get(name, {}).get(slot) in carried_by, (name, slot, carried_by)
        else:
            assert slot not in _DELIVERED_EMPTY.get(name, {}), (name, slot)
            assert slot in delivered, f"{name} {slot}: the load-factor extreme is carried by no wing case"
            assert delivered[slot].case == best.case, (name, slot, delivered[slot].case, best.case)
    # The air picks may share a point only between a load-factor slot and a
    # bending slot (that is what the coincidence rule is for); the delivered
    # set never does: re-pointing (D-63.7) may move a slot onto another run,
    # never onto a run another slot already carries.
    others_air = {c.case for lbl, c in by_label.items() if lbl not in ("PNZ", "NNZ")}
    assert len(others_air) == sum(1 for lbl in by_label if lbl not in ("PNZ", "NNZ")), name
    delivered_cases = [c.case for c in delivered.values()]
    assert len(delivered_cases) == len(set(delivered_cases)), f"{name}: one V-n case under two wing ids (delivered)"


@pytest.mark.parametrize("name", sorted(_FROZEN_PICKS))
def test_the_frozen_picks_of_note_62(name):
    """**G-62.2** -- the regression baseline for the slots above the .BAS, by
    name (label, load factor, speed, CG case, altitude, resultant), against
    note 62 §4's table. NMAA is included because its narrowing moves it on the
    ATR (case 128 → 227, STALL −N is NHAA's now) and on the heavy (STALL −N →
    MAN −C, the same two points); every other NMAA is the .BAS's own point.
    """
    by_label, vn = _by_label(_fixture(name))
    for slot, want in _FROZEN_PICKS[name].items():
        assert slot in by_label, f"{name} {slot}: expected {want[0]}"
        v = vn[by_label[slot].case]
        label, nz, speed, cg, alt, resultant = want
        assert v.condition == label, (name, slot, v.condition)
        assert math.isclose(v.nz, nz, abs_tol=0.006), (name, slot, v.nz)
        assert math.isclose(v.v_eas_kt, speed, abs_tol=0.06), (name, slot, v.v_eas_kt)
        assert v.cg == cg and v.altitude_ft == alt, (name, slot, v.cg, v.altitude_ft)
        assert math.isclose(_resultant(v), resultant, abs_tol=0.6), (name, slot, _resultant(v))


def test_the_load_factor_tie_is_the_balances_own_band():
    """**G-62.5** (#294). Two V-n points converged to one target load factor
    differ by up to twice ``constants.NZ_BALANCE_TOL`` and are **one** load
    factor to PNZ/NNZ: the tie goes to the larger resultant (D-62.8), not to
    whichever landed a thousandth higher. The band is derived from the
    tolerance the balance itself iterates to -- ``flight_envelope`` reads the
    same name, and neither module carries the literal -- so the two cannot
    drift apart (rule 3, CLAUDE.md).
    """
    import inspect

    from sloads import constants
    from sloads.models import VnPoint
    from sloads.modules import flight_envelope
    from sloads.modules.select import NZ_TIE_BAND, _pick_load_factor

    assert NZ_TIE_BAND == 2.0 * constants.NZ_BALANCE_TOL
    assert flight_envelope.NZ_BALANCE_TOL is constants.NZ_BALANCE_TOL
    for mod in (flight_envelope, select):
        src = inspect.getsource(mod)
        assert "n - 0.005" not in src and "n + 0.005" not in src, mod.__name__

    def point(case: int, nz: float, lzw: float) -> VnPoint:
        return VnPoint(case=case, condition="GUST +C", config="CRUISE", cg="CG1",
                       altitude_ft=0.0, v_eas_kt=170.0, nz=nz, alpha_deg=0.0,
                       g_corr=1.0, cl=0.5, m_wf=0.0, lzw=lzw, lt=0.0, dx=0.0)

    # Both converged to 3.8 g; the one that landed higher carries less lift.
    higher_nz = point(1, 3.8 + 0.9 * constants.NZ_BALANCE_TOL, 1000.0)
    heavier = point(2, 3.8 - 0.9 * constants.NZ_BALANCE_TOL, 1200.0)
    outside = point(3, 3.8 - 3.0 * constants.NZ_BALANCE_TOL, 5000.0)
    got = _pick_load_factor([higher_nz, heavier, outside], ("GUST +C",), lambda p: p.lzw > 0, largest=True)
    assert got is heavier
    got = _pick_load_factor([outside, heavier], ("GUST +C",), lambda p: p.lzw > 0, largest=True)
    assert got is heavier, "a point outside the band is not a tie"


def _by_label(project: Project):
    """SELECT's **air picks** by slot -- the per-family search over the whole
    matrix, SELECT.BAS 3000's own result and the queryable intermediate of
    design note 63 D-63.7 (``select.air_picks``). The *delivered* set
    (``build_critical``) is each slot's net-governing run since #292 and is
    what ``tests/test_one_mass_model.py`` asserts; the Appendix A and note 62
    pick oracles below are statements about the air search."""
    env = build_envelope(project)
    by_label = {c.label: c for c in select.air_picks(project, env)}
    vn = {v.case: v for v in env.vn}
    return by_label, vn


def _delivered_by_label(project: Project):
    """The delivered wing set (``build_critical``), by slot."""
    cls = select.build_critical(project)
    return {c.label: c for c in cls.conditions if c.component == "wing"}


def _vals(cond):
    return {lv.label: lv.value for lv in cond.loads}


def test_critical_wing_conditions_match_appendix_a():
    p = _ga6_three_altitudes()
    by_label, vn = _by_label(p)
    # (label, source V-n condition, CL, V KEAS) from the Appendix A summary.
    expect = [
        ("PHAA", "STALL +N", 1.519, 117.40),
        ("PLAA", "MAN D", 0.472, 212.40),
        ("PMAA", "GUST +C", 0.810, 170.00),
        ("NMAA", "GUST -C", -0.433, 170.00),
        # Printed: 160 ACRL +1.328 116.00 CG2 12000. Design note 52 (D-52.11,
        # registered at 23.349(a)(2)) balances AC ROLL at 0.875*n1, not the
        # manual's 0.855*n1; the CG2 roll points' LZW then tie across altitude
        # to 0.13 % -- inside the balance's 0.5 % -- and sea level takes the
        # slot (V-n case 40): since #320 on the tie's net root Mxx, 400,817
        # against 400,315 lb-in. The 12,000 ft point is CL 1.361 at 115.9 kt.
        # tests/test_rolling_conditions.py states the full move.
        ("ACRL", "AC ROLL", 1.326, 117.45),
        ("TORS", "ST ROL C", 0.470, 170.00),
    ]
    # The six Appendix A slots, exactly; what else the search names is design
    # note 62's four slots above the .BAS (gate 1: the oracle does not move).
    assert {lbl for lbl, *_ in expect} <= set(by_label)
    assert set(by_label) - {lbl for lbl, *_ in expect} <= set(_NOTE_62_SLOTS)
    for label, cond_name, cl, v in expect:
        c = by_label[label]
        assert vn[c.case].condition == cond_name, (label, vn[c.case].condition)
        vals = _vals(c)
        # SELECT carries the CL/V the FLTLOADS balance produced; the AoA iteration
        # converges NZ only to +-0.005 (flight_envelope.py), so the selected CL
        # inherits ~0.5% noise -- the FLTLOADS oracle tolerance, not 0.1%.
        assert math.isclose(vals["CL"], cl, rel_tol=5e-3, abs_tol=3e-3), (label, vals["CL"], cl)  # band: NZ noise, above
        assert math.isclose(vals["V (EAS)"], v, rel_tol=1e-3), (label, vals["V (EAS)"], v)


def test_phaa_is_positive_high_aoa_at_limit_n():
    # PHAA is the positive-high-angle-of-attack stall corner at the limit load
    # factor (Appendix A: NZ +3.8).
    p = _ga6_three_altitudes()
    by_label, _ = _by_label(p)
    assert math.isclose(_vals(by_label["PHAA"])["Load factor NZ"], 3.80, abs_tol=0.005)
    assert _vals(by_label["NMAA"])["Load factor NZ"] < 0      # down load
    assert _vals(by_label["PMAA"])["CL"] > 0


def test_select_far23_far_references():
    p = _ga6_three_altitudes()
    by_label, _ = _by_label(p)
    assert by_label["PHAA"].far_reference == "23.333(b)"
    assert by_label["ACRL"].far_reference == "23.349(a)(2)"
    assert by_label["TORS"].far_reference == "23.349(b)"
    assert all(c.component == "wing" for c in by_label.values())


def test_run_returns_module_result():
    p = _ga6_three_altitudes()
    result = select.run(p)
    assert result.module == "select"
    assert len(result.conditions) >= 6   # 6 wing + 4 fuselage (no tail_loads)
    assert result.conditions[0].far_reference  # FAR cite rendered


def test_critical_set_round_trips_through_io():
    p = _ga6_three_altitudes()
    p.envelope = build_envelope(p)
    p.envelope.critical = select.build_critical(p)
    # The loader does not read a stored envelope (#514); its own converter is
    # what reads the written form.
    rebuilt = io.envelope_from_dict(io.project_to_dict(p)["envelope"])
    assert rebuilt.critical is not None
    labels = {c.label for c in rebuilt.critical.conditions}
    assert {"PHAA", "PLAA", "PMAA", "NMAA", "ACRL", "TORS"} <= labels


def test_critical_load_set_selected_defaults_to_everything():
    # Step D5: an empty selected_case_ids means "no filter" (backward compat).
    p = _ga6_three_altitudes()
    critical = select.build_critical(p)
    assert critical.selected_case_ids == []
    assert critical.selected() == critical.conditions


def test_critical_load_set_selected_filters_to_case_ids():
    p = _ga6_three_altitudes()
    critical = select.build_critical(p)
    wing_ids = [c.case_ref.case_id for c in critical.conditions
                if c.component == "wing" and c.case_ref]
    assert wing_ids
    critical.selected_case_ids = wing_ids[:1]
    kept = critical.selected()
    assert len(kept) == 1
    assert kept[0].case_ref.case_id == wing_ids[0]


def test_select_uses_persisted_envelope_when_present():
    # When Project.envelope is already populated, SELECT searches it directly
    # rather than rebuilding from flight_loads.
    p = _ga6_three_altitudes()
    p.envelope = build_envelope(p)
    p.flight_loads = None  # force the persisted-envelope path
    cls = select.build_critical(p)
    assert len(cls.conditions) == 6 + len(_NOTE_62_SLOTS) + 3   # FDUP, FDDN, FDAF (#491)


def test_rational_balancing_tail_load_hand_calc():
    # Ch 9 "Hand Calculation of Rational Balanced Tail Load" (case 202): the
    # STALL +N / CG1 / 18000 ft point resolves to LT25 +907.62, camber LT50
    # -387.78, elevator deflection -5.39 deg, total LT 519.845, CP 6.35% tail MAC.
    # Our envelope inherits FLTLOADS' +-0.005-NZ noise, so ~0.2% here.
    p = _ga6_three_altitudes()
    wr = require_wing_reference(p)
    cg1 = next(c for c in flight_cases(p) if c.name == "CG1")
    pt = next(v for v in build_envelope(p).vn
              if v.condition == "STALL +N" and v.cg == "CG1" and v.altitude_ft == 18000)
    b = select.htail_balance(pt, cg1, wr.xw, wr.zw, _TAIL)
    assert math.isclose(b.lt25, 907.62, rel_tol=1e-3), b.lt25
    assert math.isclose(b.lt50, -387.78, rel_tol=5e-3), b.lt50  # band: -0.46 %; wing MAC -0.33 (approved); the rest is the STALL +N point: FLTLOADS stops with CL within 0.005 of stall (1.5705 here, 1.5668 on the page); the balance closes on Ch 9's own inputs (test_case_202_closes_on_the_manuals_own_inputs)
    assert math.isclose(b.at, 7.747, abs_tol=0.03), b.at  # band: the STALL +N point: FLTLOADS stops with CL within 0.005 of stall, alpha 15.170 here against the page's 15.121; on Ch 9's own inputs this is 7.7447
    assert math.isclose(b.delta, -5.39, abs_tol=0.01), b.delta  # band: the exact dynamic-pressure constant (295.237 against the listing's 295): on Ch 9's own inputs with V^2/295 this is -5.3876 (test_case_202_closes_on_the_manuals_own_inputs)
    # DEVIATION, registered: 02_approved_corrections.md, closed-form planform
    # integration (2026-08-30). WINGGEOM's printed figures are its own 20-strip
    # sum; integrating the piecewise-linear planform exactly moves the wing MAC
    # by 0.042 %, which this balance amplifies. The printed value stays the
    # citation and the tolerance carries the registered deviation.
    assert math.isclose(b.lt, 519.845, rel_tol=4e-3), b.lt  # band: +0.34 %; wing MAC +0.22 (approved); the rest is the STALL +N point: FLTLOADS stops with CL within 0.005 of stall (1.5705 here, 1.5668 on the page); the balance closes on Ch 9's own inputs (test_case_202_closes_on_the_manuals_own_inputs)
    # Same registered deviation as the total above: the centre of pressure of
    # case 202 moves 6.35 -> 6.50 % of tail MAC, 0.15 points.
    assert math.isclose(b.cp, 6.35, abs_tol=0.16), b.cp  # band: +0.15 points: CP is (25 LT25 + 50 LT50)/LT, two terms that nearly cancel; 6.360 on Ch 9's own inputs with V^2/295, +0.03 the exact q constant, +0.11 the STALL +N point and the approved wing MAC


def test_case_202_closes_on_the_manuals_own_inputs():
    """**Where case 202's gap is, and is not (#447).** Ch 9's hand calculation
    (manual p72-73) gives its own V-n point and wing reference: V 113.0449,
    alpha 15.12124, CL 1.5668, M(W+F) 25791, LZW 12401, DX -2013, XW 80.953,
    ZW 87.725. On those, the balance here returns the printed 519.845 at
    ±0.1 % (measured -0.009 %) -- so the formula is not the gap. The gap is the
    inputs: the STALL +N point (FLTLOADS' stall-line iteration stops with CL
    within 0.005 of stall) and the approved closed-form wing MAC."""
    from dataclasses import replace

    p = _ga6_three_altitudes()
    cg1 = next(c for c in flight_cases(p) if c.name == "CG1")
    pt = next(v for v in build_envelope(p).vn
              if v.condition == "STALL +N" and v.cg == "CG1" and v.altitude_ft == 18000)
    manual = replace(pt, v_eas_kt=113.0449, alpha_deg=15.12124, cl=1.5668,
                     m_wf=25791.0, lzw=12401.0, dx=-2013.0)
    b = select.htail_balance(manual, cg1, 80.953, 87.725, _TAIL)
    assert math.isclose(b.lt, 519.845, rel_tol=1e-3), b.lt
    # The stall-line iterate itself: inside FLTLOADS' own 0.005 CL band of the page's.
    assert abs(pt.cl - 1.5668) < 0.005


def test_the_unchecked_and_checked_gaps_are_the_point_not_the_method(monkeypatch):
    """**The two manoeuvre gaps, located (#447).**

    * UNCHECKED MAN DN: at the page's own point (BAL A, CG4, 18,000 ft --
      case 274) the total is the printed -1397.8 at ±0.1 %. sloads' pick is
      the sea-level twin of that point, whose balance landed elsewhere inside
      FLTLOADS' ±0.005 NZ band.
    * CHECKED MAN UP: with dynamic pressure and the speed of sound put back on
      FLTLOADS' constants, the +0.51 % falls to +0.31 %; what is left is the
      approved wing MAC (0.14), g (0.04) and the NZ band at 3.8 g (0.13).
    """
    from dataclasses import replace

    import sloads.constants as constants
    import sloads.modules.flight_envelope as fe

    p = _ga6_three_altitudes()
    p.tail_loads = _TAIL
    env = build_envelope(p)
    at_18000 = replace(env, vn=[v for v in env.vn if v.altitude_ft == 18000.0])
    dn = {c.label: c for c in select.select_htail(p, at_18000)}["UNCHECKED MAN DN"]
    assert math.isclose(_vals(dn)["Total tail load"], -1397.8, rel_tol=1e-3)

    monkeypatch.setattr(constants, "DYNAMIC_PRESSURE_DIVISOR", 295.0)
    monkeypatch.setattr(  # FLTLOADS.BAS line 3930
        fe, "_speed_of_sound",
        lambda h: 29.02436 * math.sqrt(518.688 - 0.003566 * min(h, 35332.0)))
    h = {c.label: c for c in select.build_critical(p).conditions if c.component == "htail"}
    assert math.isclose(_vals(h["CHECKED MAN UP"])["Total tail load"], 787.8, rel_tol=3.5e-3)  # band: the approved wing MAC, g and FLTLOADS' NZ band remain (see the docstring)


def test_critical_htail_balancing_match_appendix_a():
    # Appendix A "Critical Horizontal Tail Loads": UP balancing flaps retracted is
    # case 202 STALL +N CG1 18000 (LT +519.85); DOWN is case 165 MAN D CG3 12000
    # (LT -613.92). (Flaps-extended balancing needs the flapped envelope, not built.)
    p = _ga6_three_altitudes()
    p.tail_loads = _TAIL
    cls = select.build_critical(p)
    htail = {c.label: c for c in cls.conditions if c.component == "htail"}
    vn = {v.case: v for v in build_envelope(p).vn}
    assert {"BAL UP RETRACTED", "BAL DN RETRACTED"} <= set(htail)

    up = htail["BAL UP RETRACTED"]
    assert vn[up.case].condition == "STALL +N" and vn[up.case].cg == "CG1"
    assert math.isclose(_vals(up)["Total tail load"], 519.85, rel_tol=4e-3)  # band: as case 202 LT above: the approved wing MAC and FLTLOADS' stall band on the STALL +N point

    dn = htail["BAL DN RETRACTED"]
    assert vn[dn.case].condition == "MAN D" and vn[dn.case].cg == "CG3"
    assert math.isclose(_vals(dn)["Total tail load"], -613.92, rel_tol=2e-3)  # band: -0.19 %, wing MAC (approved)
    assert up.far_reference == "23.421" and dn.far_reference == "23.421"


def test_htail_maneuver_loads_match_appendix_a():
    # Appendix A "Critical Horizontal Tail Loads" (maneuver, flaps retracted):
    # unchecked down -1397.8 (case 274), unchecked up +1227.2 (34), checked down
    # -671.5 (56), checked up +787.8 (204). Values carry FLTLOADS ~0.3% V-n noise;
    # the deflection increments and pitch inertia are exact.
    p = _ga6_three_altitudes()
    p.tail_loads = _TAIL
    h = {c.label: c for c in select.build_critical(p).conditions if c.component == "htail"}
    assert math.isclose(_vals(h["UNCHECKED MAN DN"])["Total tail load"], -1397.8, rel_tol=3e-3)  # band: the page picks the 18,000 ft BAL A point (case 274), where this is -0.04 %; sloads picks its sea-level twin, 0.24 % larger: FLTLOADS' ±0.005 NZ band on a 1 g point orders the three altitudes
    assert math.isclose(_vals(h["UNCHECKED MAN DN"])["Elevator-deflection increment (cp 50%)"],
                        -1346.5, rel_tol=1e-3)
    assert math.isclose(_vals(h["UNCHECKED MAN UP"])["Total tail load"], 1227.2, rel_tol=1e-3)
    assert math.isclose(_vals(h["CHECKED MAN DN"])["Total tail load"], -671.5, rel_tol=1e-3)
    assert math.isclose(_vals(h["CHECKED MAN DN"])["Pitch inertia Iyy"], 2242.8, rel_tol=1e-3)
    # DEVIATION, registered: 02_approved_corrections.md, closed-form planform
    # integration (2026-08-30). WINGGEOM's printed figures are its own 20-strip
    # sum; integrating the piecewise-linear planform exactly moves the wing MAC
    # by 0.042 %, which this balance amplifies. The printed value stays the
    # citation and the tolerance carries the registered deviation.
    assert math.isclose(_vals(h["CHECKED MAN UP"])["Total tail load"], 787.8,
                        rel_tol=6e-3)  # band: +0.51 %; wing MAC +0.14 (approved), the programs' constants +0.21 (q, speed of sound: test below; g +0.04), and FLTLOADS' ±0.005 NZ band at 3.8 g, 0.13


def test_htail_gust_and_unsymmetrical_match_appendix_a():
    # Up gust +908.6, down gust -1292.8 (flaps retracted, 23.425(a)(1)).
    #
    # Unsymmetrical (23.427(a)): APPROVED ORACLE DEVIATION (M1-4, approved
    # 2026-07-20). SELECT.BAS lines 6070-6175 include the unchecked maneuvers in the
    # candidate array (L(5)=U1CK, L(6)=U2CK) and take the max over all 12; 23.427(a)
    # applies to "the loads prescribed in 23.421 through 23.425", spanning the 23.423
    # unchecked case. For the GA6 the DN unchecked maneuver (~-1400.8; Appendix A
    # prints U2CK = -1397.835, case 274 BAL A) governs over the down gust (-1292.8),
    # so the unsymmetrical total is -1204.7 (RH -700.4, LH -504.3, 72%).
    #
    # The Appendix A *sample output* prints -1111.8 (RH -646.4, LH -465.4), governed
    # by GUST -C (case 173) -- inconsistent with its own Appendix C listing (which
    # would select the larger unchecked case). That printout was produced by a
    # superseded SELECT.BAS that excluded the unchecked cases; the listing + the CFR
    # are authoritative. See docs/20_theory/00_theory_sources.md and select.py.
    p = _ga6_three_altitudes()
    p.tail_loads = _TAIL
    h = {c.label: c for c in select.build_critical(p).conditions if c.component == "htail"}
    assert math.isclose(_vals(h["GUST UP RETRACTED"])["Total tail load"], 908.6, rel_tol=2e-3)  # band: the gust increment closes at ±0.1 % (next line); the gap is 1.2 lb in the 1 g BAL C balancing load (-107.2 against the page's -108.4), FLTLOADS' ±0.005 NZ band and the approved wing MAC
    assert math.isclose(_vals(h["GUST UP RETRACTED"])["Gust increment (cp 25%)"], 1017.0, rel_tol=1e-3)
    assert math.isclose(_vals(h["GUST DN RETRACTED"])["Total tail load"], -1292.8, rel_tol=1e-3)

    u = _vals(h["UNSYMMETRICAL"])
    assert math.isclose(u["Total tail load"], -1204.7, rel_tol=1e-3)   # was -1111.8 (stale sample output)
    assert math.isclose(u["RH side load"], -700.4, rel_tol=1e-3)       # was -646.4
    assert math.isclose(u["LH side load"], -504.3, rel_tol=1e-3)       # was -465.4
    assert math.isclose(u["Other-side percent"], 72.0, abs_tol=0.05)


def test_ef_large_deflection_chart():
    # SELECT.BAS subr 10000 reproduces the back-solved oracle factors.
    assert math.isclose(select._ef(30.0, 16.403 / 36.944), 0.5419, abs_tol=5e-5)
    assert math.isclose(select._ef(20.0, 16.403 / 36.944), 0.7011, abs_tol=5e-5)
    assert select._ef(0.0, 0.0) == 1.0


def _ga6_with_landing():
    # GA6 + a synthetic LANDING config (flaps extended). The real landing aero
    # polynomials are not in the repo, so the flaps-extended tail loads are
    # validated by closure (balancing tail balances the flapped condition), not the
    # printed flaps-extended oracle (Appendix A cases 81/106/88/108).
    import copy

    p = _ga6_three_altitudes()
    p.flight_loads.altitudes_ft = [0.0, 12000.0, 18000.0]
    cruise = p.aero_coeffs.cruise
    landing = copy.deepcopy(cruise)
    landing.name, landing.flaps_down = "LANDING", True
    landing.stall_cl, landing.neg_stall_cl = 1.9, -0.8
    p.aero_coeffs.flaps_down = landing
    p.tail_loads = _TAIL
    return p


def test_htail_flaps_extended_balancing_and_gust_present():
    # Step C6 R4: with the flapped envelope, SELECT adds the flaps-extended
    # balancing (23.421) and gust (23.425(a)(2)) tail loads.
    p = _ga6_with_landing()
    h = {c.label: c for c in select.build_critical(p).conditions if c.component == "htail"}
    assert {"BAL UP EXTENDED", "BAL DN EXTENDED",
            "GUST UP EXTENDED", "GUST DN EXTENDED"} <= set(h)
    # The flaps-extended balancing references a LANDING-config V-n point.
    vn = {v.case: v for v in build_envelope(p).vn}
    assert vn[h["BAL UP EXTENDED"].case].config == "LANDING"


def test_htail_extended_balancing_closure():
    # Closure: the rational balancing tail load zeroes the pitching moment about the
    # CG for the selected flaps-extended condition (LT = LT25 + LT50).
    p = _ga6_with_landing()
    h = {c.label: c for c in select.build_critical(p).conditions if c.component == "htail"}
    for label in ("BAL UP EXTENDED", "BAL DN EXTENDED"):
        v = _vals(h[label])
        assert math.isclose(v["Total tail load"],
                            v["AoA load LT25 (cp 25%)"] + v["Camber/elevator load LT50 (cp 50%)"],
                            rel_tol=1e-6)


def test_critical_fuselage_conditions_match_appendix_a():
    # Appendix A "Critical Fuselage Loads": max fuselage down load on wing 13347.6
    # (GUST +C), aft down bending load 12569.6, aft up bending -6390.3 (GUST -C),
    # greatest vertical inertia factor NZ 5.81. ~0.15% FLTLOADS V-n noise.
    #
    # The page's quantity is the manual's ``LZW - NZ*WW`` with the Ch 9 stand-in
    # WW = 0.09 x 3400 = 306 lb (Reference 1 p. 198). Since #519 the delivered load
    # takes off everything the wing carries, so the page is scored on the manual's
    # expression, evaluated here at the points the search picks: the oracle gate.
    p = _ga6_three_altitudes()
    f = {c.label: c for c in select.build_critical(p).conditions if c.component == "fuselage"}
    assert set(f) == {"MAX DOWN LOAD ON WING", "AFT DOWN BENDING", "AFT UP BENDING", "GREATEST NZ"}
    manual = _manual_fuselage_loads(p, f)
    assert math.isclose(manual["MAX DOWN LOAD ON WING"], 13347.6, rel_tol=1e-3)
    assert math.isclose(manual["AFT DOWN BENDING"], 12569.6, rel_tol=1e-3)
    assert math.isclose(manual["AFT UP BENDING"], -6390.3, rel_tol=3e-3)  # band: the program's q = V^2/295 (register: truncated constants, 2026-12-06 amendment); the GUST -C increment scales with q, the 1 g part does not
    assert math.isclose(_vals(f["GREATEST NZ"])["Load factor NZ"], 5.81, rel_tol=1e-3)


def _manual_fuselage_loads(p, conditions, ww=306.0):
    """Reference 1 p. 198's ``LZW - NZ*WW`` at each condition's own V-n point."""
    points = {v.case: v for v in select.default_envelope(p).vn}
    return {label: points[c.case].lzw - points[c.case].nz * ww
            for label, c in conditions.items()}


def test_the_delivered_fuselage_load_leaves_the_page_by_the_wing_group_alone():
    """#519, the delivered side. ``ga6_normal``'s wing carries its own structure and
    nothing else: the data base's one wing row, "Wing, outboard", 330 lb, where the
    page's stand-in is 306 lb. The delivered load on the wing is the page's less that
    24 lb at each point's load factor: 0.7 to 1.0 % on this airplane."""
    p = _ga6_three_altitudes()
    assert select.resolved_wing_weight(p) == 306.0
    assert set(select.wing_carried_weights(p).values()) == {(330.0, select.CARRIED_BY_LOADING)}
    f = {c.label: c for c in select.build_critical(p).conditions
         if c.component == "fuselage" and c.label != "GREATEST NZ"}
    manual = _manual_fuselage_loads(p, f)
    points = {v.case: v for v in select.default_envelope(p).vn}
    for label, c in f.items():
        delivered = _vals(c)["Fuselage load on wing"]
        assert math.isclose(delivered, manual[label] - (330.0 - 306.0) * points[c.case].nz,
                            rel_tol=1e-9), label
    assert math.isclose(_vals(f["MAX DOWN LOAD ON WING"])["Fuselage load on wing"],
                        13254.6, rel_tol=1e-4)


def test_aft_up_bending_closes_on_the_page_with_the_programs_dynamic_pressure(monkeypatch):
    """The cause of the widened band above, shown (#447): with dynamic pressure
    put back on the programs' ``V^2/295`` the printed -6390.3 is met at ±0.1 %
    (measured +0.00 %), as is every other figure on the page."""
    import sloads.constants as constants

    monkeypatch.setattr(constants, "DYNAMIC_PRESSURE_DIVISOR", 295.0)
    p = _ga6_three_altitudes()
    f = {c.label: c for c in select.build_critical(p).conditions
         if c.component == "fuselage" and c.label != "GREATEST NZ"}
    manual = _manual_fuselage_loads(p, f)
    for label, printed in (("MAX DOWN LOAD ON WING", 13347.6), ("AFT DOWN BENDING", 12569.6),
                           ("AFT UP BENDING", -6390.3)):
        assert math.isclose(manual[label], printed, rel_tol=1e-3), label


_FUSELAGE_KEYS = {"fuselage_load_on_wing", "load_factor_nz", "tail_load",
                  "altitude"}   # the point's altitude, on every condition (#529 item 10)


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300", "baron_58",
                                  "concept_regional_jet", "concept_heavy"])
def test_one_quantity_one_key_across_the_critical_set(name):
    """**#222** -- within a component, a ``LoadValue`` label names one key and a
    key carries one label (M4-9: the key is the machine identity, the label its
    display text). Until 2026-09-20 ``select_fuselage`` keyed the wing reaction
    ``fuselage_down_load_on_wing`` on its two down blocks and
    ``fuselage_load_on_wing`` on the up one, and the tail load ``tail_load`` on
    three blocks and ``balancing_tail_load`` on the fourth, so the report folded
    two keys per column (note 44 OR-14). Swept across every component of every
    shipped fixture (rule 4), and the fuselage set's key vocabulary is pinned."""
    conditions = select.build_critical(_fixture(name)).conditions
    for component in sorted({c.component for c in conditions}):
        label_to_keys: dict = {}
        key_to_labels: dict = {}
        for c in conditions:
            if c.component != component:
                continue
            for lv in c.loads:
                label_to_keys.setdefault(lv.label, set()).add(lv.key)
                key_to_labels.setdefault(lv.key, set()).add(lv.label)
        split = {k: v for k, v in label_to_keys.items() if len(v) > 1}
        assert not split, (name, component, "one label, two keys", split)
        split = {k: v for k, v in key_to_labels.items() if len(v) > 1}
        assert not split, (name, component, "one key, two labels", split)
    fuselage_keys = {lv.key for c in conditions if c.component == "fuselage" for lv in c.loads}
    assert fuselage_keys == _FUSELAGE_KEYS, fuselage_keys


def test_wing_and_fuselage_when_no_tail_loads():
    # Without tail_loads/vtail_loads, SELECT still writes the wing + fuselage sets
    # (the fuselage conditions need only the V-n matrix). The GA6 example now ships
    # the tail slices, so clear them to exercise the no-tail-loads path.
    p = _ga6_three_altitudes()
    p.tail_loads = None
    p.vtail_loads = None
    cls = select.build_critical(p)
    assert {c.component for c in cls.conditions} == {"wing", "fuselage"}


def test_critical_vtail_loads_match_appendix_a():
    # Appendix A "Critical Vertical Tail Loads": sudden full rudder +591 (rudder
    # load 167), yaw-to-sideslip 19.5 deg total -92 (yaw -684, rudder 591), yaw 15
    # neutral -526, side gust at VC +604 (IZZ 4169.2 slug-ft^2). The
    # rudder-deflection loads sit -0.91 % low: the large-deflection factor EFV is
    # entered at 1.0 by ruling (#453), and the page corresponds to 1.009
    # (test_vtail_large_deflection_factor_recovers_oracle). SELECT.BAS as listed
    # calls its chart for the rudder with the deflection unset, so no listing
    # value exists to port; 1.0 is conservative against the chart at 30 deg.
    # The AoA/gust loads are exact.
    p = _ga6_three_altitudes()
    p.vtail_loads = _VTAIL
    cls = select.build_critical(p)
    vt = {c.label: c for c in cls.conditions if c.component == "vtail"}
    assert set(vt) == {"SUDDEN RUDDER", "YAW TO SIDESLIP", "YAW 15 NEUTRAL", "SIDE GUST"}

    v1 = _vals(vt["SUDDEN RUDDER"])
    assert math.isclose(v1["Total tail load"], 591, rel_tol=1.5e-2)  # band: -0.91 %: the rudder's large-deflection factor is entered at 1.0 by ruling (#453); the page corresponds to 1.009
    assert math.isclose(v1["Load on rudder"], 167, rel_tol=1.5e-2)  # band: -0.91 %: the rudder's large-deflection factor is entered at 1.0 by ruling (#453); the page corresponds to 1.009

    v2 = _vals(vt["YAW TO SIDESLIP"])
    assert math.isclose(v2["Load due to yaw 19.5deg (cp 25%)"], -684, rel_tol=1e-3)  # exact
    assert math.isclose(v2["Load due to rudder (cp 50%)"], 591, rel_tol=1.5e-2)  # band: -0.91 %: the rudder's large-deflection factor is entered at 1.0 by ruling (#453); the page corresponds to 1.009

    v3 = _vals(vt["YAW 15 NEUTRAL"])
    assert math.isclose(v3["Total tail load (cp 25%)"], -526, rel_tol=1e-3)  # exact

    # The side gust is an approved correction (#510): the delivered load uses the
    # lateral mass ratio of 14 CFR 23.443(c), and the page's +604 is SELECT.BAS's
    # form of it. Both are scored below.
    v4 = _vals(vt["SIDE GUST"])
    assert math.isclose(v4["Yaw inertia IZZ"], 4169.164, rel_tol=1e-3)


def _side_gust_inputs():
    p = _ga6_three_altitudes()
    p.vtail_loads = _VTAIL
    gust = next(c for c in select.build_critical(p).conditions if c.label == "SIDE GUST")
    return p, gust, _vals(gust)["Yaw inertia IZZ"]


def test_the_programmed_side_gust_reproduces_appendix_a():
    """The oracle gate (#510). SELECT.BAS (Reference 1 Appendix C p. 447, near line
    8910) divides the lateral mass ratio by ``(K/l)^2``; with that form the search over
    the VC points gives the +604 lb of Appendix A p. 199. So the page is reproduced from
    the page's own method, and what is delivered differs from it by the form alone."""
    p, _gust, izz = _side_gust_inputs()
    cgs = {k.name: k for k in flight_cases(p)}
    programmed = max(
        select._vt_side_gust(v, cgs[v.cg], _VTAIL, izz, as_programmed=True)
        for v in select.default_envelope(p).vn if v.condition == "BAL C")
    assert math.isclose(programmed, 604, rel_tol=1e-3)


def test_the_delivered_side_gust_is_23_443_c_by_hand():
    """14 CFR 23.443(c), 1-1-16 edition (Amdt 23-48) p. 228:
    ``mu_gt = [2W / (rho c_t g a_vt S_vt)] (K/l_vt)^2``, ``k_gt = 0.88 mu / (5.3 + mu)``,
    ``L_vt = k_gt U_de V a_vt S_vt / 498``. With ``K^2 = Izz g / W`` the weight and g
    cancel: ``mu_gt = 2 Izz / (rho c_t a_vt S_vt l_vt^2)``. Evaluated here from the
    entered data at the delivered point: 170 kt at 12,000 ft, CG1 (station 85.1 in)."""
    p, gust, izz = _side_gust_inputs()
    point = next(v for v in select.default_envelope(p).vn if v.case == gust.case)
    assert (point.cg, point.altitude_ft) == ("CG1", 12000.0)
    assert math.isclose(point.v_eas_kt, 170.0, rel_tol=1e-9)
    rho = 0.6929149 * 0.0023769          # slug/ft^3: the standard atmosphere at 12,000 ft
    chord, area, slope = 3.367, 14.84, 2.713194     # ft, ft^2, per rad (AR 1.52)
    assert math.isclose(slope, select._avt(_VTAIL), rel_tol=1e-6)
    arm = (266.83 - 85.1) / 12.0                    # ft, c.g. to the fin's 25 % MAC
    mu = 2.0 * izz / (rho * chord * slope * area * arm ** 2)
    k_gt = 0.88 * mu / (5.3 + mu)
    by_hand = k_gt * 50.0 * 170.0 * slope * area / 498.0
    assert math.isclose(mu, 163.0, rel_tol=1e-3) and math.isclose(by_hand, 585.7, rel_tol=1e-3)
    assert math.isclose(_vals(gust)["Total tail load (cp 25%)"], by_hand, rel_tol=1e-4)
    # the two forms of the ratio, each way round
    base = mu / (izz * 32.174 / 3400.0 / arm ** 2)
    k_over_l = math.sqrt(izz * 32.174 / 3400.0) / arm
    assert math.isclose(select.lateral_mass_ratio(3400.0, rho, chord, slope, area, k_over_l),
                        mu, rel_tol=1e-4)
    assert math.isclose(
        select.lateral_mass_ratio(3400.0, rho, chord, slope, area, k_over_l, as_programmed=True),
        base / k_over_l ** 2, rel_tol=1e-4)


def test_the_shipped_project_s_fin_loads_are_the_printed_ones():
    """**#530 row 2, end to end.** ``test_critical_vtail_loads_match_appendix_a``
    builds its ``VTailLoadsInput`` by hand; here the shipped
    ``examples/ga6_normal.project.json`` goes in untouched and SELECT's fin loads
    are scored against Appendix A p. 199: sudden rudder 591 (rudder 167), yaw to
    sideslip -684 and 591 (rudder 110), yaw 15 deg -526, side gust 604 with IZZ
    4169.164 slug-ft^2."""
    p = io.load_project(_GA)
    vt = {c.label: _vals(c) for c in select.build_critical(p).conditions if c.component == "vtail"}
    assert set(vt) == {"SUDDEN RUDDER", "YAW TO SIDESLIP", "YAW 15 NEUTRAL", "SIDE GUST"}
    assert math.isclose(vt["YAW TO SIDESLIP"]["Load due to yaw 19.5deg (cp 25%)"], -684, rel_tol=1e-3)
    assert math.isclose(vt["YAW 15 NEUTRAL"]["Total tail load (cp 25%)"], -526, rel_tol=1e-3)
    assert math.isclose(vt["SIDE GUST"]["Yaw inertia IZZ"], 4169.164, rel_tol=1e-3)
    assert math.isclose(vt["SUDDEN RUDDER"]["Total tail load"], 591, rel_tol=1.5e-2)  # band: -0.91 %: the rudder's large-deflection factor is entered at 1.0 by ruling (#453); the page corresponds to 1.009
    assert math.isclose(vt["YAW TO SIDESLIP"]["Load due to rudder (cp 50%)"], 591, rel_tol=1.5e-2)  # band: the same EFV ruling (#453)
    assert math.isclose(vt["SUDDEN RUDDER"]["Load on rudder"], 167, rel_tol=1.5e-2)  # band: the same EFV ruling (#453)
    assert math.isclose(vt["YAW TO SIDESLIP"]["Load on rudder"], 110, rel_tol=1.5e-2)  # band: the same EFV ruling (#453), on the camber share of the rudder load
    # With EFV at the chart's 1.009 the project reproduces each rudder figure of p. 199.
    p.vtail_loads.rudder_large_deflection_factor = 1.009
    efv = {c.label: _vals(c) for c in select.build_critical(p).conditions if c.component == "vtail"}
    assert math.isclose(efv["SUDDEN RUDDER"]["Total tail load"], 591, rel_tol=1e-3)
    assert math.isclose(efv["YAW TO SIDESLIP"]["Load due to rudder (cp 50%)"], 591, rel_tol=1e-3)
    assert efv["SUDDEN RUDDER"]["Load on rudder"] == pytest.approx(167, abs=0.5)   # printed integer
    assert efv["YAW TO SIDESLIP"]["Load on rudder"] == pytest.approx(110, abs=0.5)  # printed integer
    # The side gust: DEVIATION, registered (02_approved_corrections.md, the side gust's
    # lateral mass ratio, #510). Delivered 585.7 lb; the program's form of the ratio,
    # on this project's own inputs, gives the printed 604.
    p = io.load_project(_GA)
    assert math.isclose(vt["SIDE GUST"]["Total tail load (cp 25%)"], 585.7, rel_tol=1e-3)
    cgs = {k.name: k for k in flight_cases(p)}
    inputs = select.effective_vtail_inputs(p)
    programmed = max(
        select._vt_side_gust(v, cgs[v.cg], inputs, vt["SIDE GUST"]["Yaw inertia IZZ"],
                             as_programmed=True)
        for v in select.default_envelope(p).vn if v.condition == "BAL C")
    assert math.isclose(programmed, 604, rel_tol=1e-3)


def test_the_shipped_project_s_horizontal_tail_figures_are_the_printed_ones():
    """**#530 row 3, end to end.** The horizontal tail figures the hand-built
    ``TailLoadsInput`` tests score and #506 did not: from the shipped project,
    Appendix A "Critical Horizontal Tail Loads": the checked manoeuvres' pitch inertia
    Iyy 2242.777 and 2723.372 (p. 196), the up and down gust increments 1016.986 and
    -981.5886 (p. 197), and the balancing totals 519.85 / -613.92 with LT25 907.62
    (p. 195). The 23.427 unsymmetrical load -1204.7 (RH -700.4, LH -504.3,
    72 %) is the approved deviation M1-4 from the page's -1111.8 (the listing and the
    CFR govern; ``test_htail_gust_and_unsymmetrical_match_appendix_a``)."""
    p = io.load_project(_GA)
    h = {c.label: _vals(c) for c in select.build_critical(p).conditions if c.component == "htail"}
    assert math.isclose(h["CHECKED MAN DN"]["Pitch inertia Iyy"], 2242.777, rel_tol=1e-3)
    assert math.isclose(h["CHECKED MAN UP"]["Pitch inertia Iyy"], 2723.372, rel_tol=1e-3)
    assert math.isclose(h["GUST UP RETRACTED"]["Gust increment (cp 25%)"], 1016.986, rel_tol=1e-3)
    assert math.isclose(h["GUST DN RETRACTED"]["Gust increment (cp 25%)"], -981.5886, rel_tol=1e-3)
    u = h["UNSYMMETRICAL"]
    assert math.isclose(u["Total tail load"], -1204.7, rel_tol=1e-3)   # printed -1111.8, approved M1-4
    assert math.isclose(u["RH side load"], -700.4, rel_tol=1e-3)       # printed -646.4
    assert math.isclose(u["LH side load"], -504.3, rel_tol=1e-3)       # printed -465.4
    assert math.isclose(u["Other-side percent"], 72.0, abs_tol=0.05)
    assert math.isclose(h["BAL UP RETRACTED"]["Total tail load"], 519.85, rel_tol=4e-3)  # band: as case 202 LT above: the approved wing MAC and FLTLOADS' stall band on the STALL +N point
    assert math.isclose(h["BAL DN RETRACTED"]["Total tail load"], -613.92, rel_tol=2e-3)  # band: -0.19 %, wing MAC (approved)
    assert math.isclose(h["BAL UP RETRACTED"]["AoA load LT25 (cp 25%)"], 907.62, rel_tol=1e-3)


def test_vtail_far_references():
    p = _ga6_three_altitudes()
    p.vtail_loads = _VTAIL
    vt = {c.label: c for c in select.build_critical(p).conditions if c.component == "vtail"}
    assert vt["SUDDEN RUDDER"].far_reference == "23.441(a)(1)"
    assert vt["SIDE GUST"].far_reference == "23.443(c)"


def test_vtail_large_deflection_factor_recovers_oracle():
    # Setting EFV to the chart value (~1.009) recovers the printed rudder load 591.
    p = _ga6_three_altitudes()
    p.vtail_loads = VTailLoadsInput(**{**_VTAIL.__dict__, "rudder_large_deflection_factor": 1.009})
    vt = {c.label: c for c in select.build_critical(p).conditions if c.component == "vtail"}
    assert math.isclose(_vals(vt["SUDDEN RUDDER"])["Total tail load"], 591, rel_tol=1e-3)


def test_concept_flag_in_report():
    p = _ga6_three_altitudes()
    p.speeds.category = "C"
    p.speeds.chosen_n = 4.0
    p.speeds.chosen_nneg = -2.0
    result = select.run(p)
    assert any("Concept mode" in c.note for c in result.conditions)


# --------------------------------------------------------------------------- #
# Stale persisted envelope (review CR-B-4)
# --------------------------------------------------------------------------- #
def _persisted(project):
    """The project with its V-n matrix persisted, as a saved file carries it."""
    project.envelope = build_envelope(project)
    return project


def test_a_persisted_envelope_naming_a_lost_cg_case_is_refused():
    """Renaming a CG case after running FLTLOADS used to change the loads quietly.

    Every V-n row names the case it was balanced at. When the name stops
    resolving, the wing search read the weight as ``0.0`` and published
    ``nx = 0.0`` into a WINGINER load case; the 23.421 h-tail search dropped the
    candidate with a ``continue``. Both are stale persistence, not a case with no
    weight, so the owner refuses before any of it -- naming what is missing and
    what the project now carries, because the fix is the user's to make.
    """
    import pytest

    project = _persisted(io.load_project(_GA))
    renamed = flight_cases(project)[0]
    was = renamed.name
    renamed.name = "CG1 forward"

    with pytest.raises(ValueError) as excinfo:
        select.default_envelope(project)
    message = str(excinfo.value)
    assert was in message                    # the name the matrix still uses
    assert "CG1 forward" in message          # and what the project has instead
    assert "FLTLOADS" in message


def test_an_extra_flight_case_the_matrix_has_not_seen_is_not_an_error():
    """One-way on purpose: a case added since the last run is simply not in the
    matrix yet, which is an ordinary edit and not a reason to refuse."""
    project = _persisted(io.load_project(_GA))
    cases = flight_cases(project)
    extra = replace(cases[0], name="CG5 new")
    project.weight.cg_cases.append(extra)

    assert select.default_envelope(project) is project.envelope


def test_a_threaded_envelope_refuses_at_the_read_instead_of_zeroing():
    """The owner cannot see an envelope a caller builds and passes in, so the two
    reads that resolve a CG name refuse for themselves as well."""
    import pytest

    project = io.load_project(_GA)
    envelope = build_envelope(project)
    for case in flight_cases(project):
        case.name = f"{case.name} (renamed)"

    with pytest.raises(ValueError) as excinfo:
        select.select_wing(project, envelope=envelope)
    assert "does not carry" in str(excinfo.value)

    with pytest.raises(ValueError):
        select.select_htail_balancing(project, envelope=envelope)


# --------------------------------------------------------------------------- #
# #95 (C210-3/5): SE/SR/wing-span falsy-derives on the effective inputs
# --------------------------------------------------------------------------- #
def test_a_blank_elevator_area_derives_from_its_hinge_halves():
    p = io.load_project(_GA)
    p.geometry.empennage.htail.elevator_area_sqft = 0.0
    ti = select.effective_tail_inputs(p)
    assert math.isclose(ti.elevator_area_sqft, 1.639 + 14.792)
    # ...and a typed SE passes through verbatim (the override half).
    p.geometry.empennage.htail.elevator_area_sqft = 16.403
    assert select.effective_tail_inputs(p).elevator_area_sqft == 16.403


def test_a_blank_rudder_area_and_wing_span_derive():
    p = io.load_project(_GA)
    vt = p.geometry.empennage.vtail
    vt.rudder_area_sqft = 0.0
    vt.wing_span_in = 0.0
    eff = select.effective_vtail_inputs(p)
    assert math.isclose(eff.rudder_area_sqft, 0.57 + 4.63)
    # The WINGGEOM strip integral's own span (C210-3: the C210 build typed
    # 440 in against the integrator's 441).
    from sloads.derived_geometry import wing_span_in

    assert eff.wing_span_in == wing_span_in(p) > 0
    # The stored slice is untouched -- effective inputs live on a copy.
    assert vt.rudder_area_sqft == 0.0 and vt.wing_span_in == 0.0


def test_the_one_engine_out_rudder_is_selects_rudder():
    """Rule 4: the 23.367 simulation sizes the same derived SR SELECT does --
    before #95 it read the raw slice and a blank SR was silently 0."""
    from sloads.modules.one_engine_out import _case_inputs

    # A twin -- 23.367 does not apply to the single-engine ga6.
    p = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    vt = p.geometry.empennage.vtail
    vt.rudder_area_sqft = 0.0
    ci = _case_inputs(p, 180.0)
    from sloads.constants import IN2_PER_FT2

    # The halves derive from the rudder polyline since design note 69 D-69.17
    # (the typed scalars are blank), so the comparison is against the resolved
    # inputs SELECT itself reads.
    resolved = select.effective_vtail_inputs(p)
    halves = resolved.rudder_fwd_hinge_sqft + resolved.rudder_aft_hinge_sqft
    assert halves > 0 and math.isclose(ci.sr_in2, halves * IN2_PER_FT2)


def test_the_rod_izz_resolver_is_the_calcs_own_number():
    """The registry caption's IZZ (C210-25 disclosure) is the same rod estimate
    a blank izz_slugft2 computes with -- resolver == calc, the OV mechanics."""
    from sloads import field_registry as fr

    p = io.load_project(_GA)
    izz = select.default_side_gust_izz(p)
    assert izz is not None and izz > 0
    assert fr.external_value("geometry.empennage.vtail.izz_slugft2", p) == izz



# --------------------------------------------------------------------------- #
# #320: the ACRL tie -- LZW within the balance's resolution, broken on the
# net root Mxx the slot delivers
# --------------------------------------------------------------------------- #
_RJ = os.path.join(_EXAMPLES, "concept_regional_jet.project.json")


def _rj_fwd_gross():
    p = io.load_project(_RJ)
    return p, [q for q in select.vn_points(p) if q.cg == "fwd gross"]


def test_the_accel_roll_tie_band_is_the_balance_resolution():
    """The band is the balance's own number, never a second literal (rule 3)."""
    import inspect

    from sloads import constants

    assert select.LZW_TIE_REL is constants.NZ_BALANCE_TOL
    assert "0.005" not in inspect.getsource(select._accel_roll_band)


def test_an_accel_roll_tie_is_broken_on_the_net_root_bending():
    """**#320**: the regional jet's fwd gross roll points at 20,000 ft (V-n case
    200; 180 until #424's ``mzfw fwd`` case added twenty V-n rows ahead of it)
    and sea level (40) differ by 0.185 % in LZW, inside the balance's
    0.5 %. SELECT.BAS took 200 on LZW; the tie goes to 40, whose net root Mxx
    is the larger (5,528,024 against 5,494,982 lb-in; 5,527,521 / 5,486,079
    before #422 gave `fwd gross` its full-fuel loading), and the variant
    table delivers the slot there."""
    from sloads.modules.wing_variants import assessor, wing_variant_table

    p, vn = _rj_fwd_gross()
    band = select._accel_roll_band(vn)
    assert [q.case for q in band] == [200, 40]
    gap = (band[0].lzw - band[1].lzw) / band[0].lzw
    assert 0.0 < gap < select.LZW_TIE_REL
    run = assessor(p)
    assert not isinstance(run, str)
    mxx = {q.case: run("ACRL", "23.349(a)(2)", q, vn).root_mxx for q in band}
    assert mxx[40] == pytest.approx(5528024.0, rel=1e-4)
    assert mxx[200] == pytest.approx(5494982.0, rel=1e-4)
    assert select._pick_accel_roll(p, vn, "23.349(a)(2)").case == 40
    row = wing_variant_table(p).governing()["ACRL"]
    assert (row.case, row.cg) == (40, "fwd gross")
    assert row.root_mxx == pytest.approx(mxx[40], rel=1e-12)
    acrl = next(c for c in select.select_wing(p) if c.label == "ACRL")
    assert "#320" in acrl.note and "case 40" in acrl.note


def test_a_lift_change_inside_the_band_does_not_move_the_pick():
    """The point of the band: moving either tied point's LZW by less than the
    balance's resolution -- what a change to the iteration does -- leaves the
    pick where it was, and a point pushed out of the band leaves the tie."""
    p, vn = _rj_fwd_gross()
    top = max(q.lzw for q in vn if q.case in (40, 200))

    def with_lzw(case: int, lzw: float):
        return [replace(q, lzw=lzw) if q.case == case else q for q in vn]

    # Case 40 now the larger lift, then case 200 raised almost to the band's edge.
    for moved in (with_lzw(40, top * 1.001), with_lzw(200, top * 1.003)):
        assert select._pick_accel_roll(p, moved, "23.349(a)(2)").case == 40
    # Case 40 dropped out of the band: SELECT.BAS's largest LZW, alone.
    out = with_lzw(40, top * (1.0 - 2.0 * select.LZW_TIE_REL))
    assert [q.case for q in select._accel_roll_band(out)] == [200]
    assert select._pick_accel_roll(p, out, "23.349(a)(2)").case == 200


def test_an_accel_roll_tie_without_a_wing_model_keeps_the_largest_lift():
    """No wing model, no root bending to rank on: the tie falls to SELECT.BAS's
    largest LZW, and the delivered ACRL says so with the reason."""
    p = io.load_project(_RJ)
    p.wing_mass = None
    acrl = next(c for c in select.select_wing(p) if c.label == "ACRL")
    assert acrl.case == 200
    assert "#320" in acrl.note and "cannot run" in acrl.note and "wing_mass" in acrl.note


def test_an_untied_accel_roll_says_nothing():
    """concept_heavy has one roll point in its band: no tie, no note."""
    p = io.load_project(os.path.join(_EXAMPLES, "concept_heavy.project.json"))
    acrl = next(c for c in select.select_wing(p) if c.label == "ACRL")
    assert "#320" not in acrl.note


# --------------------------------------------------------------------------- #
# The method map's named tests (#503): each SELECT owner called by its name
# --------------------------------------------------------------------------- #
def test_elevator_load_reproduces_the_printed_elevator_loads():
    """``elevator_load`` at the printed LT50/LT25 of three Appendix A balancing
    blocks ("Critical Horizontal Tail Loads", pp. 195-196), against the
    printed ELEVATOR LOAD: UP retracted (case 202) -387.77 / +907.62 ->
    -38.87363; DOWN retracted (165) -831.5 / +217.58 -> -310.5405; UP extended
    (81) -61.94 / -34.68 -> -29.81962. The printed LT figures are rounded to
    0.01 lb, so the band is the oracle's ±0.1 %."""
    for lt50, lt25, printed in ((-387.77, 907.62, -38.87363),
                                (-831.5, 217.58, -310.5405),
                                (-61.94, -34.68, -29.81962)):
        assert math.isclose(select.elevator_load(lt50, lt25, _TAIL), printed, rel_tol=1e-3), printed


def test_rudder_load_parts_reproduce_the_printed_rudder_loads():
    """``rudder_load_parts`` at Appendix A p. 199's own side loads: the sudden
    full rudder (23.441(a)(1)) is all camber, 591 lb -> LOAD ON RUDDER 167; yaw
    to sideslip (a)(2) carries 591 of rudder and -684 of yaw -> LOAD ON RUDDER
    110. The printed loads are integers, so the floor is half a pound."""
    cam, att = select.rudder_load_parts(591.0, 0.0, _VTAIL)
    assert att == 0.0 and math.isclose(cam, 167.0, abs_tol=0.5)  # band: p. 199 prints whole pounds, so half its last digit is 0.5 lb
    cam, att = select.rudder_load_parts(591.0, -684.0, _VTAIL)
    assert math.isclose(cam, 167.0, abs_tol=0.5)  # band: p. 199 prints whole pounds, so half its last digit is 0.5 lb
    assert math.isclose(cam + att, 110.0, abs_tol=0.5)  # band: p. 199 prints whole pounds, so half its last digit is 0.5 lb


def test_select_vtail_by_name_reproduces_appendix_a():
    """``select_vtail`` called directly gives p. 199's four conditions, each on
    the point the manual searched: reference case 14 (BAL A) for the three
    23.441 ones with yaw 19.5 deg -684 and yaw 15 deg -526 (exact), and a BAL C
    point for the side gust with IZZ 4169.164 slug-ft^2. The rudder-deflection
    figures' -0.91 % is :func:`test_critical_vtail_loads_match_appendix_a`'s."""
    p = _ga6_three_altitudes()
    p.vtail_loads = _VTAIL
    vt = {c.label: c for c in select.select_vtail(p)}
    assert set(vt) == {"SUDDEN RUDDER", "YAW TO SIDESLIP", "YAW 15 NEUTRAL", "SIDE GUST"}
    points = {v.case: v for v in select.default_envelope(p).vn}
    for label in ("SUDDEN RUDDER", "YAW TO SIDESLIP", "YAW 15 NEUTRAL"):
        assert points[vt[label].case].condition == "BAL A", label
    assert points[vt["SIDE GUST"].case].condition == "BAL C"
    assert math.isclose(vt["YAW TO SIDESLIP"].lt25, -684, rel_tol=1e-3)
    assert math.isclose(vt["YAW 15 NEUTRAL"].lt25, -526, rel_tol=1e-3)
    assert math.isclose(_vals(vt["SIDE GUST"])["Yaw inertia IZZ"], 4169.164, rel_tol=1e-3)


def test_vtail_sideslip_derivatives_give_back_the_printed_yaw_load():
    """``vtail_sideslip_derivatives`` against p. 199: the fin's ``Cy_beta`` at 15 deg
    on the condition's own dynamic pressure and the wing area is the side load of
    "YAW OF 15 DEG WITH RUDDER IN NEUTRAL", printed -526 lb (the wing area
    cancels, so the check is free of the reference). Its ``Cn_beta`` on ``S b``
    is that load's moment about ``xw`` on the arm to the fin's 25 % MAC, FS 266.83
    (p. 199), negative: restoring. Missing wing span gives ``(None, None)``."""
    p = _ga6_three_altitudes()
    p.vtail_loads = _VTAIL
    vt = select.effective_vtail_inputs(p)
    cy, cn = select.vtail_sideslip_derivatives(p, vt)
    wr = require_wing_reference(p)
    yaw15 = next(c for c in select.select_vtail(p) if c.label == "YAW 15 NEUTRAL")
    v = next(q for q in select.default_envelope(p).vn if q.case == yaw15.case).v_eas_kt
    q = dynamic_pressure_psf(v)
    side = cy * 15.0 * q * wr.s_sqft
    assert math.isclose(side, -526.0, rel_tol=1e-3)
    assert cn < 0.0
    assert math.isclose(cn * 15.0 * q * wr.s_sqft * (33.5 * 12.0),
                        side * (266.83 - wr.xw), rel_tol=1e-3)
    assert select.vtail_sideslip_derivatives(p, replace(vt, wing_span_in=0.0)) == (None, None)


def test_select_fuselage_by_name_reproduces_appendix_a():
    """``select_fuselage`` called directly gives p. 198's four conditions; at the
    points it picks, the manual's ``LZW - NZ*WW`` (WW 306 lb, p. 198) is the
    printed 13347.6 / 12569.6 / -6390.3 (the last in the band
    :func:`test_critical_fuselage_conditions_match_appendix_a` explains), and the
    greatest vertical inertia factor is the printed NZ = 5.808678."""
    p = _ga6_three_altitudes()
    f = {c.label: c for c in select.select_fuselage(p)}
    assert set(f) == {"MAX DOWN LOAD ON WING", "AFT DOWN BENDING", "AFT UP BENDING", "GREATEST NZ"}
    manual = _manual_fuselage_loads(p, f)
    assert math.isclose(manual["MAX DOWN LOAD ON WING"], 13347.6, rel_tol=1e-3)
    assert math.isclose(manual["AFT DOWN BENDING"], 12569.6, rel_tol=1e-3)
    assert math.isclose(manual["AFT UP BENDING"], -6390.3, rel_tol=3e-3)  # band: the program's q = V^2/295 (the p. 198 oracle test)
    assert math.isclose(_vals(f["GREATEST NZ"])["Load factor NZ"], 5.808678, rel_tol=1e-3)

if __name__ == "__main__":
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
