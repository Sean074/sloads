"""Fuel lies in its tank: the CG, the wing and body loads and the mass deck (#111).

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``) step 5, gate
G-86.12. The expected numbers are closed forms of a uniform band, worked here and not
read from the code under test.
"""

import ast
import copy
import dataclasses
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from sloads import io, validation
from sloads import mass_distribution as md
from sloads import mass_points as mp
from sloads.export.lra_mass import lra_mass_fragment
from sloads.field_registry import reduce_to_oracle_inputs
from sloads.fuel_tanks import (
    TANK_STRIPS,
    part_full,
    placed_rows,
    tank_centroid,
    tank_faults,
    tank_strips,
    weight_rows,
)
from sloads.migrations import _hop_86, migrate
from sloads.models import (
    FuelTank,
    MassComponent,
    MassItem,
    MassItemKind,
    WingCarriage,
)
from sloads.modules.net_loads import build_net_loads
from sloads.modules.weight_onecg import case_mass_properties, refresh_mass
from sloads.modules.wing_inertia import fold_units, panel_shape

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = ("atr42_300", "baron_58", "concept_heavy", "concept_regional_jet", "ga6_normal")
TANKED = {"atr42_300": "Wing tanks", "baron_58": "Main wing tanks"}


def _load(example):
    return io.load_project(os.path.join(_ROOT, "examples", f"{example}.project.json"))


def _fuel(name, y, weight=300.0, component=MassComponent.WING, tank="T", **kw):
    return MassItem(name=name, weight_lb=weight, x=80.0, y=y, z=95.0, component=component,
                    kind=MassItemKind.DISCRETIONARY, consumable=True, usable_fuel=True,
                    carriage=WingCarriage.POINT, tank=tank, **kw)


def _flat(masses):
    return [v for m in sorted(masses, key=lambda m: m.y) for v in (m.x, m.y, m.weight_lb)]


def _uniform_wing(y0=40.0, y1=160.0):
    """ga6 on a 60 in constant-chord wing with one pair of tanks, 300 lb a side."""
    p = _load("ga6_normal")
    wing = p.geometry.by_name("wing")
    wing.leading_edge, wing.trailing_edge = [[60.0, 0.0], [60.0, 200.0]], [[120.0, 0.0], [120.0, 200.0]]
    p.geometry.tanks = [FuelTank("T", MassComponent.WING, y0, y1, 0.2, 0.6)]
    p.weight.items = [it for it in p.weight.items if not it.usable_fuel]
    p.weight.items += [_fuel("Fuel, left", -100.0), _fuel("Fuel, right", 100.0)]
    return p


def _wing_units(p):
    surface = p.geometry.by_name("wing")
    shape = panel_shape(surface, p.wing_mass, 95.0, 0.0, 165.0)
    masses = md.half_span(weight_rows(p), p).masses
    return fold_units(shape, 165.0, masses), fold_units(shape, 165.0, ())


# --------------------------------------------------------------------------- #
# The closed forms
# --------------------------------------------------------------------------- #
def test_a_constant_chord_tank_is_a_uniform_band():
    """W = 300 lb a side from butt line 40 to 160: at a station y inboard of the tank the
    shear is W and the bending W (100 - y); half way along, W/2 and (W/2)(30); and the
    roll inertia is 2 W (100^2 + 120^2/12), both sides."""
    p = _uniform_wing()
    u, bare = _wing_units(p)
    i = 0
    assert u.ye[i] < 40.0
    assert u.sz_v[i] - bare.sz_v[i] == pytest.approx(300.0, rel=1e-9)
    assert u.mxx_v[i] - bare.mxx_v[i] == pytest.approx(300.0 * (100.0 - u.ye[i]), rel=1e-9)
    # Chord fractions 0.2 to 0.6 of 60 in from station 60: the middle is station 84.
    assert u.tyy_v[i] - bare.tyy_v[i] == pytest.approx(300.0 * (u.c25x[i] - 84.0), rel=1e-9)
    k = min(range(len(u.ye)), key=lambda j: abs(u.ye[j] - 100.0))
    out = (160.0 - u.ye[k]) / 120.0 * 300.0
    assert u.sz_v[k] - bare.sz_v[k] == pytest.approx(
        out, abs=300.0 / TANK_STRIPS)
    assert u.mxx_v[k] - bare.mxx_v[k] == pytest.approx(
        out * (160.0 - u.ye[k]) / 2.0, rel=0.005)   # band: one strip, 1/24 of the tank
    assert u.iwxx - bare.iwxx == pytest.approx(
        600.0 * (100.0 ** 2 + 120.0 ** 2 / 12.0), rel=1e-3)


def test_the_chord_squared_law_against_its_polynomials():
    """The Baron's straight-tapered wing: with chord c(y) = a + b y, the tank's butt line is
    the integral of y c^2 over that of c^2, from the planform's own four corners."""
    p = _load("baron_58")
    (tank,) = p.geometry.tanks
    wing = p.geometry.by_name("wing")
    (x0, _), (x1, tip) = wing.leading_edge[0], wing.leading_edge[-1]
    assert len(wing.leading_edge) == len(wing.trailing_edge) == 2
    a = wing.trailing_edge[0][0] - x0
    b = (wing.trailing_edge[-1][0] - x1 - a) / tip
    lo, hi = tank.inboard_y_in, tank.outboard_y_in

    def integral(n):
        """of y^n c^2"""
        return math.fsum(k * (hi ** (m + 1) - lo ** (m + 1)) / (m + 1)
                         for k, m in ((a * a, n), (2 * a * b, n + 1), (b * b, n + 2)))
    y = integral(1) / integral(0)
    mid = 0.5 * (tank.front_chord_frac + tank.rear_chord_frac)
    # x = LE(y) + mid c(y), a straight line, so its mean needs only the first moment.
    x = x0 + (x1 - x0) / tip * y + mid * (a + b * y)
    assert tank_centroid(tank, p) == pytest.approx((x, y), rel=1e-9)
    assert tank_centroid(tank, p) == pytest.approx((92.9, 96.6), abs=0.05)   # note 86 Q9


def test_a_body_tank_is_a_uniform_rod_on_the_beam_and_in_the_mass_set():
    p = _load("ga6_normal")
    p.geometry.tanks = [FuelTank("T", MassComponent.FUSELAGE, forward_x_in=60.0, aft_x_in=120.0)]
    row = _fuel("Body fuel", 0.0, weight=240.0, component=MassComponent.FUSELAGE)
    before = md.derived_fuselage_stations(p)
    p.weight.items.append(row)
    beam = md.derived_fuselage_stations(p)
    assert (math.fsum(s.weight_lb for s in beam) - math.fsum(s.weight_lb for s in before)
            == pytest.approx(240.0, rel=1e-9))
    assert (math.fsum(s.weight_lb * s.x for s in beam) - math.fsum(s.weight_lb * s.x for s in before)
            == pytest.approx(240.0 * 90.0, rel=1e-4))     # a strip merges into a station 0.05 in off
    got = mp.mass_properties(mp.place_rows([row], p))
    assert got.cg == pytest.approx((90.0, 0.0, 95.0), abs=1e-9)
    placed = mp.place_rows([row], p)
    assert {m.source for m in placed} == {mp.BODY_INERTIA_SOURCE}
    # Strips sampled at their middles read low by 1 - 1/N^2.
    assert math.fsum(m.weight_lb * (m.x - 90.0) ** 2 for m in placed) == pytest.approx(
        240.0 * 60.0 ** 2 / 12.0 * (1.0 - 1.0 / TANK_STRIPS ** 2), rel=1e-9)


def test_a_tank_narrowed_to_nothing_is_the_point():
    """G-86.12: the Baron's fuel in a sliver at its entered butt line and station gives the
    loads of the fuel as a point there."""
    p = _load("baron_58")
    fuel = next(it for it in p.weight.items if it.name == "Fuel, right wing")
    tank = p.geometry.tanks[0]
    tank.inboard_y_in, tank.outboard_y_in = fuel.y - 1e-6, fuel.y + 1e-6
    x, y = tank_centroid(tank, p)
    point = copy.deepcopy(p)
    for it in point.weight.items:
        if it.tank:
            it.x, it.y, it.tank = x, math.copysign(y, it.y), ""
    narrow, as_point = build_net_loads(p).wing_net, build_net_loads(point).wing_net
    assert [r.case for r in narrow] == [r.case for r in as_point]
    for a, b in zip(narrow, as_point):
        for s, t in zip(a.stations, b.stations):
            assert (s.sz, s.mxx, s.myy, s.mzz) == pytest.approx((t.sz, t.mxx, t.myy, t.mzz), rel=1e-6)


# --------------------------------------------------------------------------- #
# One place for the fuel
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", TANKED)
def test_no_fuel_is_outside_the_tank_and_every_reader_has_the_same_fuel(example):
    p = _load(example)
    (tank,) = p.geometry.tanks
    rows = [it for it in weight_rows(p) if it.tank]
    assert len(rows) == 2 and {it.tank for it in rows} == {TANKED[example]}
    placed = mp.place_rows(rows, p)
    assert all(tank.inboard_y_in < abs(m.y) < tank.outboard_y_in for m in placed)
    assert math.fsum(m.weight_lb for m in placed) == pytest.approx(
        math.fsum(it.weight_lb for it in rows), rel=1e-12)
    # The rows' CG (weight and CG), the wing's masses (WINGINER) and the deck's agree.
    got = mp.mass_properties(placed)
    assert got.cg == pytest.approx((rows[0].x, 0.0, rows[0].z), abs=1e-9)
    assert _flat(md.half_span(rows, p).masses) == pytest.approx(
        _flat(m for m in placed if m.side == "R"))
    assert got.cg[0] != pytest.approx(
        next(it.x for it in p.weight.items if it.tank), abs=1.0)


@pytest.mark.parametrize("example", TANKED)
def test_the_weight_rows_turn_like_the_fuel_they_stand_for(example):
    """WTONECG's yaw inertia is what the engine-out march divides by, so a tank's row has
    the inertia of fuel lying along it and not of a point at its centroid: the rows' own
    parallel-axis sum is the strips' (roll, pitch and yaw), left, right or both sides."""
    p = _load(example)
    rows = [it for it in weight_rows(p) if it.tank]
    both = dataclasses.replace(next(it for it in p.weight.items if it.tank), y=0.0)
    for some in (rows, placed_rows([both], p)):
        want = mp.mass_properties(mp.place_rows(some, p)).tensor
        w = math.fsum(it.weight_lb for it in some)
        x = math.fsum(it.weight_lb * it.x for it in some) / w
        ixx = math.fsum(it.ixx + it.weight_lb * it.y ** 2 for it in some)
        iyy = math.fsum(it.iyy + it.weight_lb * (it.x - x) ** 2 for it in some)
        izz = math.fsum(it.izz + it.weight_lb * ((it.x - x) ** 2 + it.y ** 2) for it in some)
        assert (ixx, iyy, izz) == pytest.approx((want.ixx, want.iyy, want.izz), rel=1e-9)


def test_fuel_burned_off_leaves_the_tanks_cg_where_it_was():
    p = _uniform_wing()
    full = [it for it in weight_rows(p) if it.tank]
    part = [part_full(it, 0.3) for it in full]
    assert [it.izz for it in part] == pytest.approx([0.3 * it.izz for it in full])
    a, b = (mp.mass_properties(mp.place_rows(rows, p)) for rows in (full, part))
    assert b.weight_lb == pytest.approx(0.3 * a.weight_lb, rel=1e-12)
    assert b.cg == pytest.approx(a.cg, abs=1e-9)


def test_a_centreline_row_fills_both_tanks():
    p = _uniform_wing()
    pair = mp.place_rows([it for it in weight_rows(p) if it.tank], p)
    p.weight.items = [it for it in p.weight.items if not it.tank] + [_fuel("Fuel", 0.0, 600.0)]
    one = mp.place_rows([it for it in weight_rows(p) if it.tank], p)
    assert _flat(one) == pytest.approx(_flat(pair))


def test_a_carriage_tag_does_not_spread_a_tanks_fuel_along_the_wing():
    p = _uniform_wing()
    panel = md.half_span(weight_rows(p), p).panel_lb
    for it in p.weight.items:
        if it.tank:
            it.carriage = WingCarriage.PANEL
    assert md.half_span(weight_rows(p), p).panel_lb == panel


@pytest.mark.parametrize("example", EXAMPLES)
def test_a_project_whose_rows_name_no_tank_reads_its_rows_unchanged(example):
    """G-86.12: the same objects, so no number can move; and a tank nobody names is not read."""
    p = _load(example)
    for it in p.weight.items:
        it.tank = ""
    assert all(a is b for a, b in zip(weight_rows(p), p.weight.items))
    assert len(weight_rows(p)) == len(p.weight.items)
    p.geometry.tanks.append(FuelTank("half typed"))
    assert weight_rows(p) and tank_faults(p)
    assert not tank_faults(p, in_use=True)


def test_the_loads_that_carry_no_fuel_do_not_move():
    """The Baron's PHAA condition flies with no fuel, so a tank changes nothing in it."""
    p = _load("baron_58")
    bare = copy.deepcopy(p)
    for it in bare.weight.items:
        it.tank = ""
    a, b = build_net_loads(p).wing_net[0], build_net_loads(bare).wing_net[0]
    assert a.case == b.case == "PHAA"
    assert a.stations == b.stations


# --------------------------------------------------------------------------- #
# Refusals and statements
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("change, words", [
    (dict(outboard_y_in=250.0), "an end is off the wing"),
    (dict(inboard_y_in=170.0), "not inside its outboard one"),
    (dict(rear_chord_frac=1.2), "chord fractions"),
    (dict(front_chord_frac=0.6), "chord fractions"),
    (dict(capacity_lb=599.0), "heavier than its capacity"),
    (dict(carrier=MassComponent.HTAIL), "wing or the fuselage"),
    (dict(name="Other"), "names tank 'T'"),
])
def test_a_tank_that_cannot_be_right_is_refused_by_name(change, words):
    p = _uniform_wing()
    for key, value in change.items():
        setattr(p.geometry.tanks[0], key, value)
    with pytest.raises(ValueError, match=words):
        weight_rows(p)
    # The page it is corrected on still opens, and says why.
    found = [w for w in validation.consistency_warnings(p) if w.code == "fuel_tank_invalid"]
    assert found and any(words in w.message.template for w in found)
    refresh_mass(p)
    assert p.mass is None


def test_a_body_tank_off_the_body_and_a_row_on_another_member_are_refused():
    p = _load("ga6_normal")
    p.geometry.tanks = [FuelTank("T", MassComponent.FUSELAGE, forward_x_in=-20.0, aft_x_in=120.0)]
    p.weight.items.append(_fuel("Body fuel", 0.0, component=MassComponent.FUSELAGE))
    with pytest.raises(ValueError, match="off the body outline"):
        weight_rows(p)
    p.geometry.tanks[0].forward_x_in = 60.0
    assert weight_rows(p)
    p.weight.items[-1].component = MassComponent.WING
    with pytest.raises(ValueError, match="'Body fuel' names tank 'T', which the fuselage carries"):
        weight_rows(p)


def test_a_capacity_that_holds_the_fuel_is_accepted_and_a_blank_one_is_said():
    p = _uniform_wing()

    def codes():
        return {w.code for w in validation.consistency_warnings(p)}
    assert {"fuel_tank_no_capacity", "fuel_tank_moves_row"} <= codes()
    assert not {"fuel_tank_assumed", "fuel_without_tank", "fuel_tank_invalid"} & codes()
    p.geometry.tanks[0].capacity_lb = 600.0
    assert "fuel_tank_no_capacity" not in codes()


@pytest.mark.parametrize("example", TANKED)
def test_every_result_says_the_extents_are_assumed(example):
    p = _load(example)
    name = TANKED[example]
    assert f"ASSUMED: {name}" in md.database_mass_state(p).label
    deck = " ".join(line.lstrip("$ ") for line in lra_mass_fragment(p).splitlines()
                    if line.startswith("$"))
    assert "Tank extents ASSUMED" in deck and name in deck
    # The fuel is spread, so the deck does not also call it a point (#111 review).
    points = deck[deck.index("POINTS on the wing"):].split(".")[0]
    assert not any(it.name in points for it in p.weight.items if it.tank)
    # Every stamped file carries the methods statement, and it the fuel basis.
    assert f"ASSUMED, not the airplane's own data, for {name}" in md.fuel_basis(p).lines[3]
    p.geometry.tanks[0].extents_assumed = False
    assert "ASSUMED" not in md.database_mass_state(p).label
    assert "Tank extents ASSUMED" not in " ".join(
        line.lstrip("$ ") for line in lra_mass_fragment(p).splitlines())


def test_a_point_and_an_entered_tank_are_both_stated():
    ga6 = _load("ga6_normal")
    assert "carried as a point" in md.fuel_basis(ga6).lines[3]
    p = _load("baron_58")
    p.geometry.tanks[0].extents_assumed = False
    assert md.fuel_basis(p).lines[3] == (
        "Fuel position: every usable-fuel row lies in an entered tank.")
    p.weight.items = [it for it in p.weight.items if not it.usable_fuel]
    p.weight.cg_cases = []
    assert md.fuel_basis(p).lines[3] == "Fuel position: no usable fuel is entered."


def test_two_tanks_in_one_space_are_flagged_and_ballast_is_not_fuel():
    p = _load("baron_58")
    twin = dataclasses.replace(p.geometry.tanks[0], name="Second")
    p.geometry.tanks.append(twin)
    [it for it in p.weight.items if it.tank][0].tank = "Second"
    assert "fuel_tanks_overlap" in {w.code for w in validation.consistency_warnings(p)}
    twin.front_chord_frac, twin.rear_chord_frac = 0.6, 0.7          # aft of the first: no overlap
    assert "fuel_tanks_overlap" not in {w.code for w in validation.consistency_warnings(p)}
    p = _load("baron_58")
    case = next(c for c in p.weight.cg_cases if c.name == "mzfw fwd")
    case.loading.ballast = MassItem(name="Lead", weight_lb=1.0, x=90.0, y=0.0, z=95.0,
                                    kind=MassItemKind.DISCRETIONARY, tank="Main wing tanks")
    with pytest.raises(ValueError, match="ballast is not fuel"):
        md.entered_loading(weight_rows(p), case)


@pytest.mark.parametrize("tank, said", [({"carrier": "wing"}, "no 'name'"),
                                        ({"name": "A", "carrier": "foo"}, "carrier")])
def test_a_malformed_tank_in_a_file_is_named(tank, said):
    d = io.project_to_dict(_load("baron_58"))
    d["geometry"]["tanks"] = [tank]
    with pytest.raises(ValueError, match=r"geometry\.tanks.*" + said):
        io.project_from_dict(d)


# --------------------------------------------------------------------------- #
# The file, the reduction, the re-entered cases
# --------------------------------------------------------------------------- #
def test_the_v87_hop_names_no_tank():
    d = {"schema_version": 86, "weight": {"items": [{"name": "Fuel", "weight_lb": 1.0}]}}
    assert _hop_86(copy.deepcopy(d)) == d
    assert migrate(copy.deepcopy(d))["weight"]["items"] == d["weight"]["items"]


@pytest.mark.parametrize("example", TANKED)
def test_a_tank_survives_the_file_and_the_oracle_reduction(example):
    p = _load(example)
    again = io.project_from_dict(io.project_to_dict(p))
    assert again.geometry.tanks == p.geometry.tanks
    reduced = reduce_to_oracle_inputs(p)
    assert reduced.geometry.tanks == p.geometry.tanks
    assert [it.tank for it in reduced.weight.items] == [it.tank for it in p.weight.items]


@pytest.mark.parametrize("example", TANKED)
def test_the_re_entered_cases_sit_on_their_stated_weight_and_cg(example):
    """The owner's ruling (2026-12-27): the payload moved, and every case kept its weight
    and fore-aft CG."""
    p = _load(example)
    cases = {c.name: c for c in p.weight.cg_cases}
    entered = [ld for ld in md.derive_case_loadings(p, p.weight.cg_cases) if ld.derivable]
    assert len(entered) >= 8
    for ld in entered:
        assert ld.entered
        # The ATR's two lightest forward cases carry the ballast they did before; no fuel.
        assert (ld.ballast is None) == (ld.name not in ("fwd regardless", "fwd light")
                                        or example != "atr42_300")
        assert ld.weight_lb == pytest.approx(cases[ld.name].weight_lb, abs=0.01)
        assert ld.cg_x == pytest.approx(cases[ld.name].xcg, abs=0.01)
        assert ld.cg_z == pytest.approx(cases[ld.name].zcg, abs=md.cg_match_tolerance())
    assert len(case_mass_properties(p).rows) == len(entered) + 1


# --------------------------------------------------------------------------- #
# The one entry point
# --------------------------------------------------------------------------- #
#: Functions that read both ``weight.items`` and a row's position and are right to:
#: each compares or edits what was *entered*.
RAW_READERS = {
    "unplaced_items",                     # asks whether a station was typed at all
    "_check_derive_overrides",            # an engine row, which no tank carries
    "_check_fuel_tanks",                  # says where the entered position differs
    "wing_parts_summary",                 # asks only whether there is a data base
}


def test_every_reader_of_a_rows_position_goes_through_weight_rows():
    """``weight.items`` is what was entered; where a row's mass is, is ``weight_rows``."""
    found = {}
    for folder in ("sloads", "oracle_app"):
        for base, _, files in os.walk(os.path.join(_ROOT, folder)):
            for name in files:
                if not name.endswith(".py") or name == "fuel_tanks.py":
                    continue
                path = os.path.join(base, name)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                for fn in ast.walk(tree):
                    if not isinstance(fn, ast.FunctionDef):
                        continue
                    attrs = [n for n in ast.walk(fn) if isinstance(n, ast.Attribute)]
                    items = any(a.attr == "items" and (
                        (isinstance(a.value, ast.Attribute) and a.value.attr == "weight")
                        or (isinstance(a.value, ast.Name) and a.value.id == "weight"))
                        and not any(isinstance(c, ast.Call) and c.func is a for c in ast.walk(fn))
                        for a in attrs)
                    if items and any(a.attr in ("x", "y") for a in attrs):
                        found[fn.name] = path
    assert set(found) == RAW_READERS, found


def test_strips_and_centroids_share_one_owner():
    p = _uniform_wing()
    strips = tank_strips(p.geometry.tanks[0], p)
    assert len(strips) == TANK_STRIPS
    assert math.fsum(s.fraction for s in strips) == pytest.approx(1.0, rel=1e-12)
    assert math.fsum(s.length for s in strips) == pytest.approx(120.0, rel=1e-12)
    moved = [it for it in placed_rows(p.weight.items, p) if it.tank]
    assert [v for it in moved for v in (it.x, it.y, it.z)] == pytest.approx(
        [84.0, -100.0, 95.0, 84.0, 100.0, 95.0])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
