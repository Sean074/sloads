"""The critical flaps-down wing conditions, as airplane cases (note 89 step 2, #491).

The airplane is ``ga6_normal`` with Appendix A's landing data, built by
``fixtures.landing_project``. The numbers below are design note 89 section 3's, measured on
a prototype before this code existed, so the gates score the deck against a
prediction made outside it.
"""

import functools
import math
import os
import sys
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fixtures import clean_project, landing_project, on_half_chord
from fixtures import example as load_example

from sloads.case_ids import (
    EXTENDED_HTAIL_CONDITIONS,
    FLAPS_DOWN_SLOTS,
    WING_BAND_EXTRA,
    WING_SLOTS,
    balanced_subcase_id,
    band_case_id,
    is_wing_slot,
    wing_case_id,
)
from sloads.constants import dynamic_pressure_psf
from sloads.derived_geometry import require_wing_reference
from sloads.export.equilibrium import closes, parse_cards, resultant
from sloads.export.lra_model import build_lra_model, lra_model_bdf
from sloads.export.roundtrip import solve_deck, total_reaction
from sloads.mass_distribution import derive_case_loadings
from sloads.models import WingLoadCase
from sloads.modules import flap
from sloads.modules.airloads import air_load_distribution, flaps_down_aero, schrenk_distribution
from sloads.modules.balance import build_balanced_cases
from sloads.modules.balance.applied import TRIM_TAIL_SOURCE
from sloads.modules.balance.constants import FORCE_RESIDUAL_ACCEPTANCE
from sloads.modules.balance.queries import htail_load
from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
from sloads.modules.select import (
    build_critical,
    default_envelope,
    substitute_pairs,
    vn_by_case,
)
from sloads.modules.wing_geometry import chord_fraction_x
from sloads.power import is_substitute
from sloads.modules.wing_variants import flaps_down_picks, flaps_down_statement
from sloads.report.methods import methods_statement

#: Note 89 section 3: the root torsion about the 40 % chord axis and the aft root
#: bending, net, LIMIT, lb-in, with the V-n point each was found at.
ROOT_TORSION = -77_684.0
ROOT_AFT_BENDING = 18_538.0


@functools.lru_cache(maxsize=None)
def _run():
    """``(project, cases, record)`` -- read, never changed."""
    p = landing_project()
    record = []
    return p, build_balanced_cases(p, record), record


def _flaps_down(cases):
    return [c for c in cases if c.label in FLAPS_DOWN_SLOTS]


# ---- the ids ------------------------------------------------------------------------ #
def test_the_flaps_down_ids_are_their_own_band():
    assert [wing_case_id(s) for s in ("FDUP", "FDDN", "FDTN", "FDAF")] == [
        "W-26", "W-27", "W-28", "W-29"]
    assert all(is_wing_slot(s) for s in FLAPS_DOWN_SLOTS)
    assert not set(FLAPS_DOWN_SLOTS) & set(WING_SLOTS)
    # A thrust of zero may be taken (23.345(c)): there is no power-on twin to name.
    assert not is_wing_slot("FDUP-P")


def test_a_seventh_hand_authored_wing_case_is_refused():
    assert band_case_id("wing", WING_BAND_EXTRA, 5) == "W-25"
    with pytest.raises(ValueError, match=r"W-20\.\.W-25 is full"):
        band_case_id("wing", WING_BAND_EXTRA, 6)


# ---- the selection ------------------------------------------------------------------ #
def test_the_slots_are_the_extremes_note_89_predicts():
    p = _run()[0]
    picks = {k.slot: k for k in flaps_down_picks(p, default_envelope(p).vn)}
    assert set(picks) == {"FDUP", "FDDN", "FDAF"}
    assert picks["FDDN"].run.run == "GUST -VF" and picks["FDDN"].also == ("FDTN",)  # D-89.6
    # note 89's figure was found with the panel on the 50 % chord line (#508)
    q = on_half_chord(landing_project())
    on_line = {k.slot: k for k in flaps_down_picks(q, default_envelope(q).vn)}
    assert on_line["FDDN"].run.root_myy_lra == pytest.approx(ROOT_TORSION, rel=1e-3)
    assert picks["FDDN"].run.root_myy_lra == pytest.approx(ROOT_TORSION, rel=2e-3)  # band: the entered wing row is 0.66 in off that line, 0.13 % of this torsion
    assert picks["FDAF"].value == pytest.approx(ROOT_AFT_BENDING, rel=1e-3)
    assert picks["FDUP"].run.run == "STALL 2G"


def _net_roots(p, points):
    """``V-n case -> root station`` of each point's net wing load about the loads
    reference axis, through NETLOADS."""
    root = {}
    # The hand-authored band holds six: the points go through in its batches.
    for k in range(0, len(points), 6):
        q = replace(p, wing_mass=replace(p.wing_mass, cases=[
            WingLoadCase(name=f"POINT {v.case}", case=v.case) for v in points[k:k + 6]]))
        for r in loads_ref_axis_results(q, build_net_loads(q).wing_net):
            root[int(r.case.split()[1])] = r.stations[0]
    assert len(root) == len(points)
    return root


def test_the_slots_are_the_extremes_of_the_net_load_chain():
    """Every flaps-down point run through NETLOADS, which shares neither the search
    nor the root transfer: no point beats the slot that claims the extreme."""
    p = landing_project()
    points = [v for v in default_envelope(p).vn if v.config == "LANDING"]
    root = _net_roots(p, points)
    picks = {k.slot: k.run for k in flaps_down_picks(p, points)}
    for slot, name, pick in (("FDUP", "mxx", max), ("FDDN", "mxx", min), ("FDAF", "mzz", max)):
        extreme = pick(root, key=lambda c, n=name: getattr(root[c], n))
        assert picks[slot].case == extreme, slot
    assert min(root, key=lambda c: root[c].myy) == picks["FDDN"].case      # FDTN's point
    for run in picks.values():
        s = root[run.case]
        assert (run.root_mxx, run.root_myy_lra, run.root_mzz) == pytest.approx(
            (s.mxx, s.myy, s.mzz), rel=1e-9)


def test_the_condition_says_what_it_is_the_extreme_of():
    p = _run()[0]
    by_label = {c.label: c for c in build_critical(p).conditions if c.component == "wing"}
    assert by_label["FDDN"].far_reference == "23.345(a)"
    assert "smallest net root Mxx" in by_label["FDDN"].note
    assert "also the FDTN condition" in by_label["FDDN"].note
    assert "FDTN" not in by_label
    assert by_label["FDDN"].case_ref.config == "LANDING"


def test_without_landing_section_data_there_is_no_flaps_down_wing_condition():
    p = landing_project()
    p.aero.by_name("wing").flaps_down = None
    assert not [c for c in build_critical(p).conditions if c.label in FLAPS_DOWN_SLOTS]


def test_a_flaps_down_condition_on_a_loading_the_items_cannot_make_gets_a_substitute():
    """FDDN's own CG case is moved off anything the weight items can produce."""
    p = landing_project()
    lost = vn_by_case(p)[next(c.case for c in build_critical(p).conditions
                              if c.label == "FDDN")].cg
    cg = next(c for c in p.weight.cg_cases if c.name == lost)
    cg.loading = None
    cg.xcg += 1.0
    critical = {c.label: c for c in build_critical(p).conditions if c.component == "wing"}
    vn = vn_by_case(p)
    assert vn[critical["FDDN"].case].cg == lost
    stand_in = critical["FDDN SUBSTITUTE"]
    assert vn[stand_in.case].cg != lost and vn[stand_in.case].config == "LANDING"
    assert stand_in.case_ref.case_id == "W-77"            # FDDN's own place (#495)


def _without(lost):
    """The landing airplane with each CG case of ``lost`` moved off anything the
    weight items can produce: ``{name: station shift}``."""
    p = landing_project()
    for cg in p.weight.cg_cases:
        if cg.name in lost:
            cg.loading = None
            cg.xcg += lost[cg.name]
    assert {ld.name for ld in derive_case_loadings(p) if not ld.derivable} == set(lost)
    return p


def test_every_flaps_down_slot_on_a_lost_loading_has_its_own_place():
    """#495. Without CG2 five flaps-up wing slots fill ``W-30`` to ``W-34``; FDUP and
    FDAF came after them and were cut. Their places are now fixed by slot."""
    p = _without({"CG2": -5.0})
    record = []
    cases = build_balanced_cases(p, record)
    vn = vn_by_case(p)
    wing = {c.label: c for c in build_critical(p).conditions if c.component == "wing"}
    assert {vn[wing[s].case].cg for s in ("FDUP", "FDAF")} == {"CG2"}
    ids = {c.label: c.case_ref.case_id for c in cases if c.case_ref is not None}
    assert ids["FDUP SUBSTITUTE"] == "W-76" and ids["FDAF SUBSTITUTE"] == "W-79"
    assert sorted(c.case_ref.case_id for c in wing.values() if is_substitute(c.label)) == [
        "W-30", "W-31", "W-32", "W-33", "W-34", "W-76", "W-79"]
    codes = {s.label: s.code for s in record if s.label in ("FDUP", "FDAF")}
    assert codes == {"FDUP": "substituted", "FDAF": "substituted"}


def test_two_slots_of_one_point_each_get_their_own_stand_in():
    """#495. FDDN's point is FDTN's too (D-89.6). Without CG3 and CG4 the smallest
    root bending left and the most nose-down root torsion left are different points,
    and only FDDN's was looked for. Scored through NETLOADS, as above."""
    p = _without({"CG3": -5.0, "CG4": 1.0})
    record = []
    cases = {c.label: c for c in build_balanced_cases(p, record)}
    vn = vn_by_case(p)
    left = [v for v in default_envelope(p).vn
            if v.config == "LANDING" and v.cg not in ("CG3", "CG4")]
    root = _net_roots(p, left)
    bending, torsion = cases["FDDN SUBSTITUTE"], cases["FDTN SUBSTITUTE"]
    assert (bending.case_ref.case_id, torsion.case_ref.case_id) == ("W-77", "W-78")
    assert bending.vn_case == min(root, key=lambda c: root[c].mxx)
    assert torsion.vn_case == min(root, key=lambda c: root[c].myy) != bending.vn_case
    said = {s.label: s.text() for s in record if s.code == "substituted"}
    assert "-> W-77" in said["FDDN"] and "-> W-78" in said["FDTN"]
    pairs = {c.label: alt.label for c, _, alt, _ in substitute_pairs(
        build_critical(p), vn.values()) if c.label in FLAPS_DOWN_SLOTS}
    assert pairs == {"FDDN": "FDDN SUBSTITUTE", "FDTN": "FDTN SUBSTITUTE"}


# ---- G-89.6: the balanced cases ------------------------------------------------------ #
def test_the_flaps_down_wing_conditions_balance():
    """Both residuals on ``max(|n|, 1)*W``, the case's own denominator: the 0 g and
    negative-gust points would divide by nothing. The force residual is the strips
    against the trim polar, the same few pounds the clean negative cases carry."""
    cases = _flaps_down(_run()[1])
    assert [(c.label, c.case_ref.case_id, c.hand) for c in cases] == [
        ("FDUP", "W-26", ""), ("FDDN", "W-27", ""), ("FDAF", "W-29", "")]
    for c in cases:
        assert c.n_w >= c.weight_lb
        assert c.force_residual_fraction < 0.01 < FORCE_RESIDUAL_ACCEPTANCE, c.label
        assert c.moment_residual_fraction < 0.002, c.label
        assert not c.body_axial_clamped, c.label
        assert c.safety_factor == 1.5, c.label          # stated, applied nowhere (SL-1)
        # The same missing parasite drag as the clean cases' (CD about 0.018).
        assert -0.03 < c.delta_cd < 0.0, c.label


def test_no_existing_flight_case_moves():
    """D-89.8, G-89.10: the same cases, in the same order, load for load."""
    # Not by V-n number: FLTLOADS numbers the flaps-down points ahead of the second
    # altitude's, as Appendix A does, so entering the landing set renumbers them.
    def key(c):
        return c.label, c.hand, c.cg, c.nz

    clean = build_balanced_cases(clean_project())
    landing = _run()[1]
    added = (*FLAPS_DOWN_SLOTS, *EXTENDED_HTAIL_CONDITIONS)
    assert [key(c) for c in landing if c.label not in added] == [key(c) for c in clean]
    new = {key(c): c for c in landing}
    assert all(new[key(c)].loads == c.loads for c in clean)
    assert all(new[key(c)].case_ref.case_id == c.case_ref.case_id for c in clean)
    # After every flight case SELECT named, ahead of the ground families.
    at = [i for i, c in enumerate(landing) if c.label in added]
    flight = [i for i, c in enumerate(landing)
              if c.case_ref.component in ("wing", "htail", "vtail", "fuselage")]
    assert at == flight[-7:]


# ---- the flaps-extended tail conditions (D-89.7) -------------------------------------- #
#: Appendix A pp. 195-197, lb.
PRINTED_EXTENDED = {"BAL UP EXTENDED": -96.62, "BAL DN EXTENDED": -1030.1,
                    "GUST UP EXTENDED": -473.62, "GUST DN EXTENDED": -1249.8}


def _tail_cases(cases):
    return {c.label: c for c in cases if c.label in EXTENDED_HTAIL_CONDITIONS}


def test_the_flaps_extended_tail_conditions_are_cases_after_the_others():
    _, cases, record = _run()
    assert [(c.label, c.case_ref.case_id, c.hand) for c in _tail_cases(cases).values()] == [
        ("BAL UP EXTENDED", "HT-10", ""), ("BAL DN EXTENDED", "HT-11", ""),
        ("GUST UP EXTENDED", "HT-12", ""), ("GUST DN EXTENDED", "HT-13", "")]
    assert not [s for s in record if s.code == "flaps-extended"]
    for label, printed in PRINTED_EXTENDED.items():
        # band: G-89.5, the balance's own load-factor tolerance of 0.4 %. The smallest
        # load is a difference, so it is held to what that leaves on the largest: 1.6 lb.
        assert htail_load(_tail_cases(cases)[label]) == pytest.approx(
            printed, rel=4e-3, abs=1.6), label  # band: G-89.5, above


def test_the_tail_cards_sum_to_selects_load():
    """G-89.7, off the assembled set and SELECT's own condition."""
    p, cases, _ = _run()
    named = {c.label: c for c in build_critical(p).conditions}
    for label, case in _tail_cases(cases).items():
        assert htail_load(case) == pytest.approx(named[label].loads[0].value, rel=1e-3)
        assert not [ld for ld in case.loads if ld.source == TRIM_TAIL_SOURCE], label


def test_the_extended_cases_fly_on_the_landing_wing():
    """The wing under each is that V-n point's own landing wing. A balancing case is
    in trim, so its pitch residual is a wing case's; on the clean wing it is not."""
    p, cases, _ = _run()
    tails = _tail_cases(cases)
    for label in ("BAL UP EXTENDED", "BAL DN EXTENDED"):
        assert tails[label].moment_residual_fraction < 0.002, label
        assert tails[label].force_residual_fraction < 0.01, label
    # A gust load is the trim load and an increment at the 25 % chord: what is left
    # over in pitch is that increment on its arm, which SELECT publishes.
    named = {c.label: c for c in build_critical(p).conditions}
    for label in ("GUST UP EXTENDED", "GUST DN EXTENDED"):
        c = tails[label]
        step = next(v.value for v in named[label].loads if v.key == "gust_increment_cp_25_pct")
        predicted = -step * (p.tail_loads.xt25 - c.cg_x)
        assert c.residual_my == pytest.approx(predicted, rel=0.01), label  # band: G-89.6's trim half


def test_without_landing_section_data_they_are_listed_with_the_true_reason():
    """G-89.8: the coefficient set alone gives the tail loads and no wing to fly."""
    p = landing_project()
    p.aero.by_name("wing").flaps_down = None
    record = []
    assert not _tail_cases(build_balanced_cases(p, record))
    listed = [s for s in record if s.code == "flaps-extended"]
    assert {s.label for s in listed} == set(EXTENDED_HTAIL_CONDITIONS)
    assert all("no landing section data" in s.reason for s in listed)
    assert listed[-1].text().endswith("tail load -1249 lb")


def test_an_extended_condition_on_a_loading_the_items_cannot_make_gets_a_substitute():
    p = landing_project()
    lost = vn_by_case(p)[next(c.case for c in build_critical(p).conditions
                              if c.label == "GUST DN EXTENDED")].cg
    cg = next(c for c in p.weight.cg_cases if c.name == lost)
    cg.loading = None
    cg.xcg -= 6.0          # forward of anything the items can load
    record = []
    cases = {c.label: c for c in build_balanced_cases(p, record)}
    stand_in = cases["GUST DN EXTENDED SUBSTITUTE"]
    assert stand_in.case_ref.case_id == "HT-19" and stand_in.case_ref.config == "LANDING"
    said = next(s for s in record if s.label == "GUST DN EXTENDED")
    assert said.code == "substituted" and "HT-19" in said.text()


def test_the_unsymmetrical_condition_follows_a_flaps_extended_governor():
    """23.427(a) is taken over the flaps-extended loads too; at such a point it now
    has a wing to fly on. The unchecked manoeuvres govern this airplane, so its
    elevator travel is taken away, and its flapped gust is made the larger one."""
    p = landing_project()
    p.tail_loads.elevator_te_up_deg = p.tail_loads.elevator_te_down_deg = 1.0
    p.speeds.chosen_vf = 125.0
    unsym = next(c for c in build_critical(p).conditions if c.label == "UNSYMMETRICAL")
    assert unsym.case_ref.config == "LANDING"
    assert [c.hand for c in build_balanced_cases(p) if c.label == "UNSYMMETRICAL"] == ["R", "L"]


def test_every_condition_ends_as_a_case_or_in_the_record():
    """G-89.8: once, and with no flaps-down one left out."""
    p, cases, record = _run()
    named = {c.label for c in build_critical(p).conditions}
    assembled = {c.label for c in cases} & named
    listed = {s.label for s in record} & named
    assert assembled | listed == named and not assembled & listed


# ---- G-89.11: the torsion, off the deck's own cards ---------------------------------- #
def _wing_moment_from_cards(label, run=None):
    """``My`` of the wing's cards about its root station on the LRA, one side:
    half the sum over both wings, which share the centreline grid. Read from the
    deck's text."""
    p, cases, record = run or _run()
    text = lra_model_bdf(p, cases=cases, skipped=record)
    members = build_lra_model(p).members
    wing = {n.gid for side in ("wing-R", "wing-L") for n in members[side]}
    geom = p.geometry.by_name("wing")
    root = loads_ref_axis_results(p, build_net_loads(p).wing_net)[0].stations[0]
    assert root.x == pytest.approx(chord_fraction_x(
        geom.leading_edge, geom.trailing_edge, root.y, geom.ref_axis))
    want = next(c for c in cases if c.label == label).case_ref.case_id
    grids, sid, wanted, total = {}, None, None, []
    lines = text.splitlines()
    for line in lines:
        f = [x.strip() for x in line.split(",")]
        if line.startswith("SUBCASE "):
            sid = int(line.split()[1])
        elif line.strip().startswith("LABEL =") and line.split("=")[1].strip() == want:
            wanted = sid
        elif f[0] == "GRID":
            grids[int(f[1])] = tuple(float(v) for v in f[3:6])
    assert wanted is not None
    for line in lines:
        f = [x.strip() for x in line.split(",")]
        if f[0] not in ("FORCE", "MOMENT") or int(f[1]) != wanted or int(f[2]) not in wing:
            continue
        x, _y, z = grids[int(f[2])]
        vx, vy, vz = (float(f[4]) * float(v) for v in f[5:8])
        total.append(vy if f[0] == "MOMENT" else (z - root.z) * vx - (x - root.x) * vz)
    return math.fsum(total) / 2.0


def test_the_deck_carries_the_flap_torsion():
    assert _wing_moment_from_cards("FDDN") == pytest.approx(
        ROOT_TORSION, rel=0.01)  # band: G-89.11; the deck adds the case's closure relief


# ---- the shipped examples (Q5, D-89.10) ---------------------------------------------- #
#: Note 89 section 3, ``atr42_300`` at VF 150 kt: net root torsion about the 40 %
#: chord axis, LIMIT, lb-in. An estimate: no printed oracle stands behind it.
ATR_ROOT_TORSION = -502_764.0


@functools.lru_cache(maxsize=None)
def _atr():
    return load_example("atr42_300")


def test_the_appendix_a_example_carries_the_printed_landing_data():
    p, q = load_example("ga6_normal"), landing_project()
    assert p.aero_coeffs.flaps_down == q.aero_coeffs.flaps_down
    assert p.aero.by_name("wing").flaps_down == q.aero.by_name("wing").flaps_down


def test_the_atr_torsion_is_the_notes():
    """G-89.12. The note's prototype carried a rounder drag set, which moves the
    aft bending and not the torsion."""
    p = _atr()
    picks = {k.slot: k for k in flaps_down_picks(p, default_envelope(p).vn)}
    assert picks["FDDN"].also == ("FDTN",)
    assert picks["FDDN"].run.root_myy_lra == pytest.approx(
        ATR_ROOT_TORSION, rel=0.01)  # band: G-89.12
    assert picks["FDDN"].run.v_eas_kt == pytest.approx(150.0, rel=1e-3)
    record = []
    cases = build_balanced_cases(p, record)
    assert _wing_moment_from_cards("FDDN", (p, cases, record)) == pytest.approx(
        ATR_ROOT_TORSION, rel=0.01)  # band: G-89.12, off the deck's cards


def _wing_drag(geom, aero, cl):
    """Wing CD in wind axes, off the strips' body-axis forces."""
    t = schrenk_distribution(geom, aero)
    an = math.radians(cl / t.m_wing - t.awo)
    air = air_load_distribution(geom, aero, cl, 100.0, 0.0, 0.0)
    return math.fsum(s.fx * math.cos(an) + s.fz * math.sin(an) for s in air.stations) / (
        dynamic_pressure_psf(100.0) * t.area_total / 2.0 / 144.0)


def test_the_atr_coefficient_set_is_its_section_data_integrated():
    """D-89.10: ``C0`` moves by the lift slope times the shift of the wing's zero-lift
    angle, and ``D0`` by the wing's own drag, profile and induced: the basic span load
    of a flap has induced drag at every lift. The same sum on Appendix A's airplane is
    checked against its printed sets, which are not the wing's alone."""
    p = _atr()
    geom, aero = p.geometry.by_name("wing"), p.aero.by_name("wing")
    clean, down = p.aero_coeffs.cruise, p.aero_coeffs.flaps_down
    up, dn = (schrenk_distribution(geom, a) for a in (aero, flaps_down_aero(aero)))
    assert down.lift[0] - clean.lift[0] == pytest.approx(
        clean.lift[1] * (dn.awo - up.awo), rel=1e-3)
    for cl in (0.0, 0.5, 1.0, 1.5):
        rise = _wing_drag(geom, flaps_down_aero(aero), cl) - _wing_drag(geom, aero, cl)
        assert down.drag[0] - clean.drag[0] == pytest.approx(rise, abs=1e-4), cl
    q = landing_project()
    ga6, row = q.geometry.by_name("wing"), q.aero.by_name("wing")
    printed = q.aero_coeffs.flaps_down.drag[0] - q.aero_coeffs.cruise.drag[0]
    rise = _wing_drag(ga6, flaps_down_aero(row), 0.0) - _wing_drag(ga6, row, 0.0)
    assert rise == pytest.approx(printed, rel=0.08)     # band: 0.0485 against 0.0454


def test_a_slot_that_shares_a_point_is_named_in_the_deck():
    """D-89.6, G-89.8: the critical torsion condition is FDDN's point, and the deck
    says so under its own name."""
    p, cases, record = _run()
    entry = next(s for s in record if s.label == "FDTN")
    assert entry.code == "same-point"
    assert entry.text().endswith(" = W-27 FDDN")
    assert "FDTN" in lra_model_bdf(p, cases=cases, skipped=record)


def test_half_of_the_landing_data_is_said_to_give_no_wing_case():
    sections, coefficients = landing_project(), landing_project()
    sections.aero_coeffs.flaps_down = None
    coefficients.aero.by_name("wing").flaps_down = None
    assert "no flaps-down coefficient set" in flaps_down_statement(sections)
    assert "no landing section data" in flaps_down_statement(coefficients)


def test_the_atr_flap_panel_load_moves_by_the_predicted_ratio():
    """G-89.10. FLAPLOAD's governing 2 g at VF load is ``CLf q SF`` with ``CLf = D1
    delta + D2 CLw``, ``D1 = -2.6 E + 2.6`` and ``D2 = 0.59 E + 0.08`` ([MCMASTER-1996]
    Ch 17), so the move from 30 deg at 145.9 kt to 27 deg at 150 kt is known by hand."""
    p = _atr()
    now = next(c for c in flap.run(p).conditions if c.title == "Critical flap loads")
    load = {v.key: v.value for v in now.values}["critical_flap_load_23_345_a"]
    e, area = p.flap_loads.flap_chord_ratio, require_wing_reference(p).s_sqft

    def cl_q(delta_deg, vf):
        q = dynamic_pressure_psf(vf)
        cl_wing = 2.0 * 36_817.0 / (q * area)
        return ((-2.6 * e + 2.6) * math.radians(delta_deg) + (0.59 * e + 0.08) * cl_wing) * q

    was = 5409.854          # lb LIMIT, at the 30 deg and 145.9 kt before note 89
    assert load == pytest.approx(was * cl_q(27.0, 150.0) / cl_q(30.0, 145.859), rel=1e-3)


def test_landing_data_moves_no_existing_case():
    """G-89.10: no case the airplane had without the data changes id or load."""
    before = build_balanced_cases(clean_project())
    after = {(c.case_ref.case_id, c.label, c.hand): c for c in _run()[1] if c.case_ref}
    for c in before:
        if c.case_ref:
            assert after[c.case_ref.case_id, c.label, c.hand].loads == c.loads, c.label


# ---- what the cases leave out is said once, wherever they are read (D-89.8) ----------- #
def test_the_deck_and_the_methods_statement_say_what_the_cases_leave_out():
    """One wording, present only where the project carries the cases."""
    def flat(text):          # a wrapped comment may break after a hyphen
        return "".join(text.replace("$", " ").split())

    said = flat(flaps_down_statement(landing_project()))
    assert said.startswith("Flaps-downcases:")
    assert flaps_down_statement(clean_project()) == ""
    p = landing_project()
    record = []
    cases = build_balanced_cases(p, record)
    assert said in flat(lra_model_bdf(p, cases=cases, skipped=record))
    assert said in flat(methods_statement(p))
    assert "Flaps-downcases:" not in flat(methods_statement(clean_project()))


# ---- G-89.9: the deck solves free-free ------------------------------------------------ #
@pytest.mark.roundtrip
def test_the_flaps_down_deck_solves_free_free(sbeam):
    """The real solver on the deck as it ships: the support reacts nothing, to the
    round-trip gate's own tolerance, in every flaps-down subcase."""
    p, cases, record = _run()
    text = lra_model_bdf(p, cases=cases, skipped=record)
    solved = solve_deck(text)
    grids, _, _, forces, moments = parse_cards(text)
    sids = [balanced_subcase_id(c.case_ref.case_id)
            for c in (*_flaps_down(cases), *_tail_cases(cases).values())]
    assert len(sids) == 7
    for sid in sids:
        applied = resultant(forces, moments, grids, sid, (0.0, 0.0, 0.0))
        rx = total_reaction(solved[sid].reactions, grids)
        assert all(closes(v, 0.0, scale=applied.force_scale) for v in rx.force), sid
        assert all(closes(v, 0.0, scale=applied.moment_scale) for v in rx.moment), sid


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
