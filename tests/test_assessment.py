"""The assessment tool (design note 92 D-92.8 to D-92.11, #535): a stated flight
case, run through the released chain.

* **G-92.6** the tool runs the released chain: a case that restates a released
  wing case's run gives that case's wing root loads to 1e-9 and its deck cards.
* **G-92.7** independent closure at a real condition: ``STEADY`` at 1 g and the
  cruise speed, wing lift plus tail load against the weight, inside the deck's
  2.5 % residual ceiling, scored from the written files.
* **G-92.8** a case that names an unknown mass state, manoeuvre or
  configuration, or omits a field, is refused by the field's name.
* An assessment id is no release id: its own prefix, its own subcase block.
"""

import csv
import io as _io
import json
import math
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cli
from sloads import assessment, case_ids, io
from sloads.export.lra_model import lra_model_bdf
from sloads.modules.net_loads import build_net_loads
from sloads.modules.select import default_critical, default_envelope
from sloads.report.tables import case_index_rows

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")

#: The deck's residual ceiling, as a fraction of n*W (design note 92 G-92.7).
_CEILING = 0.025


def _path(name):
    return os.path.join(_EXAMPLES, f"{name}.project.json")


def _project(name):
    return io.load_project(_path(name))


def _phaa_point(project):
    """The V-n point SELECT picked for the released PHAA (W-01)."""
    envelope = default_envelope(project)
    pick = next(c for c in default_critical(project, envelope).conditions
                if c.component == "wing" and c.label == "PHAA")
    assert pick.case_ref.case_id == "W-01"
    return next(p for p in envelope.vn if p.case == pick.case)


def _restated(point, name="PHAA restated", **changes):
    case = {"name": name, "manoeuvre": point.condition, "v_eas_kt": point.v_eas_kt,
            "altitude_ft": point.altitude_ft, "nz": None, "config": point.config,
            "power": "off", "mass_state": point.cg}
    case.update(changes)
    return case


def _cruise(project, point, name="cruise 1g"):
    """1 g at the cruise speed: the speed of the matrix's own ``BAL C`` point at
    the PHAA case's mass state, stated as a ``STEADY`` case."""
    bal_c = next(p for p in default_envelope(project).vn
                 if p.condition == "BAL C" and p.cg == point.cg and p.config == point.config)
    return {"name": name, "manoeuvre": assessment.STEADY, "v_eas_kt": bal_c.v_eas_kt,
            "altitude_ft": bal_c.altitude_ft, "nz": 1.0, "config": point.config,
            "power": "off", "mass_state": point.cg}


def _cards(deck, sid):
    """``[(card, grid, cid, scale, x, y, z)]`` of one load set, as written."""
    out = []
    for line in deck.splitlines():
        if line.startswith(("FORCE,", "MOMENT,")):
            fields = [f.strip() for f in line.split(",")]
            if fields[1] == str(sid):
                out.append(tuple(fields[:1] + fields[2:]))
    return out


def _rows(text):
    return list(csv.DictReader(ln for ln in _io.StringIO(text) if not ln.startswith("#")))


@pytest.fixture(scope="module", params=["ga6_normal", "atr42_300"])
def run(request):
    """``(project, PHAA point, result)`` of a two-case set: the released PHAA
    restated, then 1 g at the cruise speed."""
    project = _project(request.param)
    point = _phaa_point(project)
    cases = assessment.cases_from_data([_restated(point), _cruise(project, point)])
    return project, point, assessment.run_assessment(project, cases)


# ---- G-92.6: the released chain ------------------------------------------------------ #
def test_a_restated_released_case_gives_its_wing_root_loads(run):
    """G-92.6. The wing load files' PHAA and the assessment case that restates
    its run are one computation: root shear, bending and torsion, and every
    station behind them, to 1e-9."""
    project, _, result = run
    released = next(r for r in build_net_loads(project).wing_net if r.case == "PHAA")
    assessed = next(r for r in result.loads.wing_net if r.case == "ASM-01")
    assert len(assessed.stations) == len(released.stations)
    for got, want in zip(assessed.stations, released.stations):
        for key in ("sz", "mxx", "myy", "sx", "mzz", "fz", "fx"):
            assert math.isclose(getattr(got, key), getattr(want, key),
                                rel_tol=1e-9, abs_tol=1e-9), key
    assert assessed.mass_state == released.mass_state


def test_a_restated_released_case_gives_its_deck_cards(run):
    """G-92.6. Every FORCE and MOMENT card the released deck writes for W-01
    is written for the assessment case, grid for grid and figure for figure."""
    project, _, result = run
    released = _cards(lra_model_bdf(project), case_ids.balanced_subcase_id("W-01"))
    assessed = _cards(assessment.deck_text(result), case_ids.balanced_subcase_id("ASM-01"))
    assert len(released) > 100, "the released deck wrote no W-01 cards: the test proves nothing"
    assert assessed == released


# ---- G-92.7: closure at a real condition --------------------------------------------- #
def test_one_g_at_cruise_closes_from_the_written_files(run):
    """G-92.7. Twice the one-side sum of the wing's air load strips
    (``assessment_wing_loads.csv``) plus the tail load is the weight times the
    load factor, inside the deck's 2.5 % ceiling. The weight is the project
    file's own for the mass case and the load factor is the 1 g the case
    stated, so ``n*W`` owes nothing to the tool; the tail load is the balance's,
    read from ``assessment_cases.csv``. Measured 0.4 % on ``ga6_normal`` and
    0.6 % on ``atr42_300``: the strip table integrates the wing-body lift the
    balance solved. The deck's own force sum is zero by construction and scores
    nothing.
    """
    project, point, result = run
    case = next(r for r in _rows(assessment.cases_csv(result)) if r["Name"] == "cruise 1g")
    assert case["ID"] == "ASM-02" and case["Manoeuvre"] == assessment.STEADY
    assert case["V-n case"] == "", "a STEADY case is no row of the V-n matrix"
    wing = _rows(assessment.wing_loads_csv(result))
    lift = 2.0 * sum(float(r["Fz"]) for r in wing
                     if r["ID"] == "ASM-02" and r["Family"] == "air")
    weight = next(c.weight_lb for c in project.weight.cg_cases if c.name == point.cg)
    n_w = 1.0 * weight
    assert abs(lift + float(case["Tail load (lb)"]) - n_w) < _CEILING * n_w
    assert float(case["Weight (lb)"]) == pytest.approx(weight, rel=1e-3)
    assert float(case["nz (g)"]) == pytest.approx(1.0, abs=0.005)   # the balance's own band


def test_a_steady_case_is_flown_at_its_stated_speed_and_load_factor(run):
    project, point, result = run
    stated = _cruise(project, point)
    flown = result.points[1]
    assert flown.v_eas_kt == pytest.approx(stated["v_eas_kt"], rel=1e-9)
    assert flown.nz == pytest.approx(1.0, abs=0.005)
    assert flown.condition == assessment.STEADY and not result.in_matrix[1]
    assert flown.case > max(p.case for p in default_envelope(project).vn)
    assert result.in_matrix[0] and result.points[0].case == point.case


# ---- An assessment id is no release id ----------------------------------------------- #
def test_an_assessment_id_is_in_no_released_table(run):
    """D-92.10. The ``ASM`` prefix is minted by no component, its subcase block
    holds no released subcase, and the project's case index is untouched by a
    run."""
    project, _, result = run
    assert list(result.ids) == ["ASM-01", "ASM-02"]
    assert case_ids.ASSESSMENT_PREFIX not in case_ids.COMPONENT_PREFIX.values()
    released = {int(s) for s in re.findall(r"^SUBCASE\s+(\d+)", lra_model_bdf(project), re.M)}
    assessed = {int(s) for s in re.findall(r"^SUBCASE\s+(\d+)",
                                           assessment.deck_text(result), re.M)}
    assert assessed == {5901, 5902} and not assessed & released
    assert not [r for r in case_index_rows(project)
                if str(r["ID"]).startswith(case_ids.ASSESSMENT_PREFIX)]


def test_the_files_say_not_released_and_state_the_factor(run):
    _, _, result = run
    for text in (assessment.cases_csv(result), assessment.wing_loads_csv(result)):
        assert text.startswith("# ASSESSMENT, NOT RELEASED")
        assert "LIMIT" in text
    assert assessment.deck_text(result).startswith("$ ASSESSMENT, NOT RELEASED")
    assert {r["SF"] for r in _rows(assessment.cases_csv(result))} == {"1.500"}
    assert {r["Basis"] for r in _rows(assessment.wing_loads_csv(result))} == {"LIMIT"}


def test_a_set_holds_ninety_nine_cases():
    assert case_ids.assessment_case_id(0) == "ASM-01"
    assert case_ids.assessment_case_id(98) == "ASM-99"
    with pytest.raises(ValueError, match="at most 99 cases"):
        case_ids.assessment_case_id(99)


# ---- G-92.8: refused by the field's name --------------------------------------------- #
def _good():
    return {"name": "cruise", "manoeuvre": "STEADY", "v_eas_kt": 150.0, "altitude_ft": 0.0,
            "nz": 1.0, "config": "CRUISE", "power": "off", "mass_state": "CG2"}


@pytest.mark.parametrize("field", assessment.FIELDS)
def test_an_omitted_field_is_refused_by_name(field):
    case = _good()
    del case[field]
    with pytest.raises(ValueError, match=rf"cases\[0\]\.{field}: not stated"):
        assessment.cases_from_data([case])


@pytest.mark.parametrize("change,said", [
    ({"v_eas_kt": "fast"}, r"cases\[0\]\.v_eas_kt: 'fast' is not a number"),
    ({"v_eas_kt": 0.0}, r"cases\[0\]\.v_eas_kt: 0.0 is not a speed"),
    ({"nz": None}, r"cases\[0\]\.nz: a STEADY case states its load factor"),
    ({"power": "climb"}, r"cases\[0\]\.power: 'climb' is not one of off, on"),
    ({"name": " "}, r"cases\[0\]\.name: ' ' is not a name"),
    ({"payload": 400.0}, r"cases\[0\]\.payload: not a field of an assessment case"),
    ({"name": "x\n$ injected\nFORCE,1,1,0,1.,1.,1.,1."}, r"cases\[0\]\.name: .* holds a line break"),
    ({"name": "n" * 49}, r"cases\[0\]\.name: longer than 48 characters"),
    ({"v_eas_kt": float("nan")}, r"cases\[0\]\.v_eas_kt: nan is not a finite number"),
    ({"altitude_ft": float("inf")}, r"cases\[0\]\.altitude_ft: inf is not a finite number"),
    ({"nz": float("nan")}, r"cases\[0\]\.nz: nan is not a finite number"),
    ({"v_eas_kt": 10 ** 400}, r"cases\[0\]\.v_eas_kt: .* is not a finite number"),
    ({"altitude_ft": -5000.0}, r"cases\[0\]\.altitude_ft: -5000.0 is below sea level"),
])
def test_a_malformed_field_is_refused_by_name(change, said):
    with pytest.raises(ValueError, match=said):
        assessment.cases_from_data([dict(_good(), **change)])


def test_a_set_that_is_not_a_list_of_distinct_cases_is_refused():
    with pytest.raises(ValueError, match="a JSON list of cases, not dict"):
        assessment.cases_from_data({"cases": [_good()]})
    with pytest.raises(ValueError, match="holds no case"):
        assessment.cases_from_data([])
    with pytest.raises(ValueError, match=r"cases\[1\]\.name: 'cruise' is also cases\[0\]'s"):
        assessment.cases_from_data([_good(), _good()])


@pytest.mark.parametrize("change,said", [
    ({"mass_state": "CG9"}, r"cases\[0\]\.mass_state: 'CG9' is not a flight weight/CG case"),
    ({"config": "TAKEOFF"}, r"cases\[0\]\.config: 'TAKEOFF' is not a configuration"),
    ({"manoeuvre": "LOOP", "nz": None}, r"cases\[0\]\.manoeuvre: 'LOOP' is not in the V-n matrix"),
    ({"manoeuvre": "AC ROLL", "nz": None}, r"cases\[0\]\.manoeuvre: 'AC ROLL' is a rolling condition"),
    ({"manoeuvre": "MAN C", "nz": None, "mass_state": "CG9"},
     r"cases\[0\]\.mass_state: 'CG9' is not in the V-n matrix"),
    ({"manoeuvre": "MAN C", "nz": None, "altitude_ft": 1234.0},
     r"cases\[0\]\.altitude_ft: 1234.0 is not in the V-n matrix"),
    ({"manoeuvre": "MAN C", "nz": None, "v_eas_kt": 150.0},
     r"cases\[0\]\.v_eas_kt: MAN C is at 170.0 KEAS in the V-n matrix"),
    ({"manoeuvre": "MAN C", "nz": 2.0, "v_eas_kt": 170.0},
     r"cases\[0\]\.nz: MAN C is at 3.80 g in the V-n matrix"),
    ({"manoeuvre": "MAN C", "nz": None, "v_eas_kt": 170.0, "power": "on"},
     r"cases\[0\]\.power: this project's V-n matrix holds no power-on point"),
    ({"power": "on"}, r"cases\[0\]\.power: this project analyses no power-on case"),
    ({"v_eas_kt": 300.0}, r"cases\[0\]\.v_eas_kt: .* is past the design dive Mach number"),
    ({"altitude_ft": 1e9}, r"cases\[0\]"),
])
def test_a_case_the_project_cannot_fly_is_refused_by_name(change, said):
    """G-92.8 on ``ga6_normal``: an unknown mass state, configuration or
    manoeuvre; a matrix manoeuvre stated at another speed or load factor, which
    is refused and never moved."""
    project = _project("ga6_normal")
    cases = assessment.cases_from_data([dict(_good(), **change)])
    with pytest.raises(ValueError, match=said):
        assessment.run_assessment(project, cases)


def test_a_steady_case_past_the_stall_is_refused():
    """A load factor the wing cannot hold at the stated speed is no case: the
    balance does not converge on it, and says so under the case's index."""
    project = _project("ga6_normal")
    cases = assessment.cases_from_data([dict(_good(), v_eas_kt=60.0, nz=3.8)])
    with pytest.raises(ValueError, match=r"cases\[0\]"):
        assessment.run_assessment(project, cases)


def test_a_mass_state_with_no_derivable_loading_is_refused():
    """The Baron's ``fwd regardless`` is a weight and CG no loading of the
    airplane reaches (#309). The released deck does not assemble a case on it
    (it ships a substitute); an assessment case on it would be out of balance by
    the whole weight, so it is refused by name, on both routes."""
    project = _project("baron_58")
    steady = dict(_good(), v_eas_kt=195.0, mass_state="fwd regardless")
    gust = dict(steady, manoeuvre="GUST +C", nz=None)
    for case in (steady, gust):
        with pytest.raises(ValueError, match=r"cases\[0\]\.mass_state: 'fwd regardless' "
                                             "has no loading the weight items can produce"):
            assessment.run_assessment(project, assessment.cases_from_data([case]))


def test_a_case_that_does_not_balance_is_not_delivered(monkeypatch):
    """Whatever the cause, no case past the deck's residual ceiling leaves the
    tool: the ceiling is lowered under a case that closes to 0.3 %."""
    project = _project("ga6_normal")
    cases = assessment.cases_from_data([_good()])
    assessment.run_assessment(project, cases)
    monkeypatch.setattr(assessment, "RESIDUAL_CEILING", 1e-6)
    with pytest.raises(ValueError, match=r"cases\[0\]: 'cruise' does not balance"):
        assessment.run_assessment(project, cases)


def test_the_deck_claims_nothing_about_selects_conditions(run):
    """The record of what became of SELECT's conditions is the released deck's;
    an assessment deck says its cases are the caller's."""
    _, _, result = run
    deck = assessment.deck_text(result)
    assert "CONDITIONS NOT ASSEMBLED" not in deck
    assert "stated by its caller" in deck


# ---- The command line ---------------------------------------------------------------- #
def test_the_command_writes_the_three_files(tmp_path, capsys):
    """D-92.8: ``sloads assess <project> <case-set> -o <folder>``."""
    case_set = tmp_path / "set.json"
    case_set.write_text(json.dumps([_good()]), encoding="utf-8")
    out = tmp_path / "out"
    assert cli.main(["assess", _path("ga6_normal"), str(case_set), "-o", str(out)]) == 0
    assert sorted(os.listdir(out)) == sorted(cli.ASSESSMENT_FILES)
    (row,) = _rows((out / "assessment_cases.csv").read_text(encoding="utf-8"))
    assert (row["ID"], row["Name"], row["Mass case"]) == ("ASM-01", "cruise", "CG2")
    assert "wrote" in capsys.readouterr().out


def test_the_command_refuses_on_one_line(tmp_path, capsys):
    """The CLI's one error contract: ``error:`` on stderr, status 1, no file."""
    case_set = tmp_path / "set.json"
    case_set.write_text(json.dumps([dict(_good(), mass_state="CG9")]), encoding="utf-8")
    out = tmp_path / "out"
    assert cli.main(["assess", _path("ga6_normal"), str(case_set), "-o", str(out)]) == 1
    assert capsys.readouterr().err.startswith("error: cases[0].mass_state: 'CG9'")
    assert not out.exists()
    case_set.write_text("{not json", encoding="utf-8")
    assert cli.main(["assess", _path("ga6_normal"), str(case_set), "-o", str(out)]) == 1
    assert capsys.readouterr().err.startswith("error: ")
    # A folder that cannot be made: the case set's own path, which is a file.
    case_set.write_text(json.dumps([_good()]), encoding="utf-8")
    assert cli.main(["assess", _path("ga6_normal"), str(case_set), "-o", str(case_set)]) == 1
    assert capsys.readouterr().err.startswith("error: ")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
