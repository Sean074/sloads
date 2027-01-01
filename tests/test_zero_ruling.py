"""What a zero means in each input field is one column of the field registry
(design note 93, #537; P1 rule 9).

The default of a physical input is ``0.0``. #515 named every field a project
file lacks; a zero that is *present* was still a value whatever the field, and
on three shipped examples 44, 48 and 51 fields could be zeroed with a changed
delivery and no message (a fin area of zero delivered a fin load of zero).
Each numeric field now states what its zero means, and a zero that is never a
value refuses the delivery by field.
"""

from __future__ import annotations

import copy
import json
import os
import sys
import warnings

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import assessment, io
from sloads import field_registry as fr
from sloads.export import deliverables
from sloads.field_registry import REGISTRY, Zero
from sloads.units import UnitSystem
from sloads.validation import consistency_warnings

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = ("ga6_normal", "atr42_300", "baron_58", "concept_regional_jet", "concept_heavy")
_NEVER = (Zero.NEVER, Zero.NEVER_IF_ENTERED)
#: The page each of these is edited on, stated here and not read from the row.
_PAGES = {"geometry.landing_gear.tread_in": "configuration_layout",
          "landing.tire_od_in": "landing_loads"}
_CLEAN = {"aero_coeffs.clmax_clean", "aero_coeffs.cruise.stall_cl"}
_PAIRED = _CLEAN | {"aero_coeffs.flaps_down.stall_cl"}      # its pair is clmax_flap


def _raw(name):
    with open(os.path.join(_ROOT, "examples", f"{name}.project.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _load(raw):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return io.project_from_dict(copy.deepcopy(raw))


def _holder(raw, path):
    """The dict that holds the last key of a registry ``path`` in a project
    file (the first member of each list), or ``None`` where the file has none."""
    node = raw
    *head, last = path.split(".")
    for part in head:
        many = part.endswith(fr.LIST_MARKER)
        node = node.get(part[:-2] if many else part) if isinstance(node, dict) else None
        if many:
            node = node[0] if node else None
        if node is None:
            return None, last
    return (node if isinstance(node, dict) and last in node else None), last


def _zeroed(raw, path):
    """``raw`` with the field at ``path`` set to zero, or ``None`` where the
    example does not hold it at a non-zero value."""
    out = copy.deepcopy(raw)
    holder, key = _holder(out, path)
    if holder is None or not holder[key] or isinstance(holder[key], bool):
        return None
    holder[key] = 0.0 if isinstance(holder[key], float) else 0
    return out


# ---- G-93.1: every numeric field is ruled ------------------------------------

def _unruled(rows):
    return sorted(e.path for e in rows if fr.is_numeric(e.path) and e.zero is None)


def test_a_numeric_row_with_no_ruling_is_caught():
    """The planted case: a ruled row with its ruling taken off."""
    import dataclasses

    row = fr.entry("landing.tire_od_in")
    assert _unruled([row]) == []
    assert _unruled([dataclasses.replace(row, zero=None)]) == ["landing.tire_od_in"]


def test_every_numeric_field_is_ruled_and_no_other():
    """The failure message is the worklist. A field added tomorrow cannot land
    without a ruling; a text, flag or list field has no zero to rule."""
    unruled = _unruled(REGISTRY)
    assert not unruled, (
        "rule what a zero means in each (zero=_VALUE, _BLANK, _NEVER or _IF_ENTERED "
        f"on its field_registry row; design note 93): {unruled}")
    stray = sorted(e.path for e in REGISTRY if not fr.is_numeric(e.path) and e.zero is not None)
    assert not stray, f"no single number, so no zero to rule: {stray}"
    kinds = {e.zero for e in REGISTRY if e.zero is not None}
    assert kinds == set(Zero), "every kind is in use"


def test_the_fields_the_owner_ruled_carry_their_ruling():
    """A sample of design note 93 §4, one of each kind and each family."""
    ruled = {
        "geometry.empennage.vtail.vtail_area_sqft": Zero.NEVER,
        "geometry.empennage.htail.xt25": Zero.NEVER,
        "geometry.landing_gear.tread_in": Zero.NEVER,
        "aero_coeffs.clmax_clean": Zero.NEVER,
        "weight.envelope.fwd_regardless_weight": Zero.NEVER,
        "engines[].prop_blades": Zero.NEVER_IF_ENTERED,
        "tab_loads.tabs[].mac_in": Zero.NEVER_IF_ENTERED,
        # Ruled by the owner after the review, 2027-01-01 (outside the note's 66).
        "aero_coeffs.cruise.neg_stall_cl": Zero.NEVER,
        "aero_coeffs.flaps_down.stall_cl": Zero.NEVER,
        "geometry.empennage.htail.elevator_te_up_deg": Zero.NEVER,
        "geometry.empennage.htail.elevator_te_down_deg": Zero.NEVER,
        "speeds.chosen_vc": Zero.BLANK,
        "flap_loads.gust_load_factor": Zero.BLANK,
        "geometry.fuselage.beam_waterline_z": Zero.VALUE,
        "speeds.shoulder_altitude_ft": Zero.VALUE,
        "landing.lift_factor": Zero.VALUE,          # a free number, note 37 LF-4
        "landing.strut_stroke_in": Zero.VALUE,      # D-93.5: refused at its use site
        "geometry.empennage.vtail.xv50": Zero.NEVER,
        "flight_loads.mn": Zero.VALUE,
    }
    assert {path: fr.entry(path).zero for path in ruled} == ruled


# ---- G-93.5: what ships holds no such zero -----------------------------------

@pytest.mark.parametrize("name", _EXAMPLES)
def test_a_shipped_example_holds_no_zero_that_is_never_a_value(name):
    assert fr.zero_refusals(_load(_raw(name))) == []


def test_no_released_fixture_holds_a_zero_that_is_never_a_value():
    import glob

    paths = sorted(glob.glob(os.path.join(_ROOT, "tests", "fixtures_schema", "release_*.json")))
    assert len(paths) >= 8
    for path in paths:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            assert fr.zero_refusals(io.load_project(path)) == [], path


# ---- G-93.2, G-93.3, G-93.6: a never-zero refuses the delivery by field ------

@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300", "baron_58"])
def test_each_never_field_zeroed_refuses_the_deck_by_field_and_warns_on_its_page(name):
    """Each ``NEVER`` field the example holds, set to zero in turn. The project
    still loads (G-93.6); the sentence starts with the field's path (G-93.3);
    the LRA deck refuses on it (D-93.3); the page that edits the field carries
    the same sentence as a consistency warning (D-93.4)."""
    raw = _raw(name)
    tried = 0
    inherited, drawn = set(), set()
    for row in REGISTRY:
        if row.zero not in _NEVER:
            continue
        edited = _zeroed(raw, row.path)
        if edited is None:
            continue
        project = _load(edited)
        if not any(value == 0 for _, value in fr._values_at(project, row.path.split("."))):
            inherited.add(row.path)      # the loader filled it from its pair
            continue
        if row.path in fr._drawn_tail_paths(project):
            drawn.add(row.path)          # the drawn tail supplies it (note 54 D-54.1)
            assert row.path not in [r.path for r, _ in fr.zero_refusals(project)]
            continue
        tried += 1
        found = [sentence for r, sentence in fr.zero_refusals(project) if r.path == row.path]
        assert len(found) == 1 and found[0].startswith(f"{row.path}: "), row.path
        with pytest.raises(ValueError, match=row.path.replace("[", r"\[").replace("]", r"\]")):
            deliverables.render_set(project, "x", ("lra",))
        warned = [c for c in consistency_warnings(project) if c.code == "zero_never_a_value"]
        assert len(warned) == 1 and warned[0].message.render(UnitSystem.IMPERIAL).startswith(f"{row.path}: "), row.path
        assert warned[0].page == _PAGES.get(row.path, warned[0].page), row.path
    assert tried >= 15, tried
    assert drawn and all(path.startswith("geometry.empennage.") for path in drawn), drawn
    # A stall CL is one quantity entered twice (design note 36 OV-3): a zero in
    # one takes the other at load, so only both at zero is refused (the next
    # test). Nothing else may escape this way.
    assert inherited <= _PAIRED, sorted(inherited - _PAIRED)


def test_a_paired_stall_cl_is_refused_when_both_are_zero():
    raw = _raw("ga6_normal")
    raw["aero_coeffs"]["clmax_clean"] = 0.0
    raw["aero_coeffs"]["cruise"]["stall_cl"] = 0.0
    assert {r.path for r, _ in fr.zero_refusals(_load(raw))} == _CLEAN


def test_a_value_or_blank_zero_refuses_nothing():
    """A waterline on the datum, sea level, a blank chosen speed: accepted."""
    raw = _raw("ga6_normal")
    for path in ("geometry.fuselage.beam_waterline_z", "speeds.shoulder_altitude_ft",
                 "speeds.chosen_vc", "geometry.parametric.dihedral_deg"):
        edited = _zeroed(raw, path)
        assert edited is not None, path
        assert fr.zero_refusals(_load(edited)) == [], path


# ---- G-93.4: never, once entered ---------------------------------------------

def test_a_blade_count_of_zero_is_refused_on_a_propeller_and_not_on_a_jet():
    atr = _raw("atr42_300")
    assert atr["engines"][0]["prop_diameter_in"] > 0
    atr["engines"][0]["prop_blades"] = 0
    assert [r.path for r, _ in fr.zero_refusals(_load(atr))] == ["engines[].prop_blades"]
    for engine in atr["engines"]:            # the same engine rows, as jets
        engine["prop_blades"] = 0
        engine["prop_diameter_in"] = 0.0
    assert "engines[].prop_blades" not in [r.path for r, _ in fr.zero_refusals(_load(atr))]


def test_a_list_field_is_named_once_and_an_absent_slice_not_at_all():
    ga6 = _raw("ga6_normal")
    for tab in ga6["tab_loads"]["tabs"]:
        tab["mac_in"] = 0.0
    assert [r.path for r, _ in fr.zero_refusals(_load(ga6))] == ["tab_loads.tabs[].mac_in"]
    del ga6["tab_loads"]
    assert fr.zero_refusals(_load(ga6)) == []


# ---- the older rule stands: a drawn tail supplies a blank tail field ----------

def test_a_blank_tail_field_is_refused_only_when_no_tail_is_drawn():
    """Design note 54 D-54.1: a blank tail area, aspect ratio or MAC station
    derives from the entered boundary lines, so no load comes from the zero.
    ``ga6_normal`` ships its fin's 50 % station blank on that rule. With the
    fin's outline removed nothing supplies the field, and it is refused."""
    raw = _raw("ga6_normal")
    vtail = raw["geometry"]["empennage"]["vtail"]
    assert vtail["xv50"] == 0.0
    vtail["vtail_area_sqft"] = 0.0
    assert fr.zero_refusals(_load(raw)) == []
    raw["geometry"]["surfaces"] = [surface for surface in raw["geometry"]["surfaces"]
                                   if surface["name"] != "vtail"]
    refused = {r.path for r, _ in fr.zero_refusals(_load(raw))}
    assert refused == {"geometry.empennage.vtail.vtail_area_sqft",
                       "geometry.empennage.vtail.xv50"}


def test_every_tail_field_the_drawing_can_supply_is_refused_with_no_tail_drawn():
    """The sweep above skips these on every shipped example, which all draw
    their tails. Here the tails are typed scalars only (a legal project), and
    each field at zero is refused by field: a zero span dropped the tail's
    spanwise cases from the deck with no field named."""
    from sloads.models.inputs import HTAIL_BOUNDARY_DERIVED, VTAIL_BOUNDARY_DERIVED

    raw = _raw("baron_58")
    raw["geometry"]["surfaces"] = [surface for surface in raw["geometry"]["surfaces"]
                                   if surface["name"] not in ("htail", "vtail", "elevator", "rudder")]
    tried = []
    for record, fields in (("geometry.empennage.htail", HTAIL_BOUNDARY_DERIVED),
                           ("geometry.empennage.vtail", VTAIL_BOUNDARY_DERIVED)):
        for name in fields:
            path = f"{record}.{name}"
            if fr.entry(path).zero is not Zero.NEVER:
                continue                      # a control area or the wing's copy: BLANK
            edited = _zeroed(raw, path)
            assert edited is not None, path
            assert path in [r.path for r, _ in fr.zero_refusals(_load(edited))], path
            tried.append(name)
    assert {"htail_area_sqft", "aspect_ratio_htail", "xt25", "xt50", "htail_semispan_in",
            "vtail_area_sqft", "vtail_mac_in", "aspect_ratio_vtail", "xv25", "xv50",
            "vtail_span_in"} == set(tried)


# ---- D-93.3: the other deliveries --------------------------------------------

def test_an_assessment_and_the_printed_report_refuse_on_the_same_sentence(tmp_path, capsys):
    import cli

    raw = _zeroed(_raw("ga6_normal"), "geometry.landing_gear.tread_in")
    project = _load(raw)
    case = {"name": "cruise", "manoeuvre": assessment.STEADY, "v_eas_kt": 150.0,
            "altitude_ft": 0.0, "nz": 1.0, "config": "CRUISE", "power": "off",
            "mass_state": project.weight.cg_cases[0].name}
    with pytest.raises(ValueError, match="geometry.landing_gear.tread_in: it holds 0"):
        assessment.run_assessment(project, assessment.cases_from_data([case]))
    path = tmp_path / "zeroed.project.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    status = cli.main(["--report", str(tmp_path / "report.tex"), str(path)])
    assert status == 1
    assert "error: geometry.landing_gear.tread_in: it holds 0" in capsys.readouterr().err
    assert not (tmp_path / "report.tex").exists()


def test_every_export_route_of_the_command_line_refuses(tmp_path, capsys):
    """The guard for "a delivery calls the refusal first": every export target
    the command line offers, and the mass-model route. A gear file was written
    from a zero tread with the main gear on the centreline."""
    import cli

    path = tmp_path / "zeroed.project.json"
    path.write_text(json.dumps(_zeroed(_raw("ga6_normal"), "geometry.landing_gear.tread_in")),
                    encoding="utf-8")
    routes = [["--export-sbeam", str(path), "--export-target", target]
              for target in cli.EXPORT_TARGETS]
    routes.append(["--export-conm2", str(path)])
    for number, route in enumerate(routes):
        before = set(os.listdir(tmp_path))
        flag, project_path, *rest = route
        status = cli.main([flag, str(tmp_path / f"out{number}"), project_path, *rest])
        assert status == 1, route
        assert "error: geometry.landing_gear.tread_in: it holds 0" in capsys.readouterr().err, route
        assert set(os.listdir(tmp_path)) == before, route


def test_the_issue_package_refuses(tmp_path):
    from sloads.export import report_package as pkg
    from sloads.models.report import ReportSpec

    project = _load(_zeroed(_raw("ga6_normal"), "landing.tire_od_in"))
    with pytest.raises(ValueError, match="landing.tire_od_in: it holds 0"):
        pkg.build_package(project, ReportSpec(), root=str(tmp_path))
    assert os.listdir(tmp_path) == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
