"""The load type register (design note 90, #497): step 1.

Every case sloads calculates names a row of ``sloads.load_types``, and the
factor of that row is the one the case states today. The rows and their
factors are typed here by hand from the note's §3, the owner's rulings of
2026-12-30, so the register is scored against something it did not write.
"""

from __future__ import annotations

import glob
import os
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import sloads.modules  # noqa: F401, E402
from sloads import io, load_types  # noqa: E402
from sloads.models.results import CaseRef  # noqa: E402
from sloads.modules.select import default_envelope  # noqa: E402
from sloads.registry import run_all_modules  # noqa: E402
from sloads.report.content import component_loads  # noqa: E402

_EXAMPLES = sorted(glob.glob(os.path.join(_ROOT, "examples", "*.project.json")))

#: Design note 90 §3, typed by hand: the case load types at 1.5.
_LIMIT = """
PHAA PLAA PMAA NMAA NLAA NHAA PNZ NNZ ACRL TORS FDUP FDDN FDTN FDAF
|AILERON DOWN|AILERON UP|FLAP CRITICAL|FLAP GUST|FLAP SLIPSTREAM|TAB
|MAX DOWN LOAD ON WING|GREATEST NZ|AFT DOWN BENDING|AFT UP BENDING
|BAL UP RETRACTED|BAL DN RETRACTED|BAL UP EXTENDED|BAL DN EXTENDED
|UNCHECKED MAN DN|UNCHECKED MAN UP|CHECKED MAN DN|CHECKED MAN UP
|GUST UP RETRACTED|GUST DN RETRACTED|GUST UP EXTENDED|GUST DN EXTENDED
|UNSYMMETRICAL
|INDUCED ROLL — SUDDEN RUDDER|INDUCED ROLL — YAW TO SIDESLIP
|INDUCED ROLL — YAW 15 NEUTRAL|INDUCED ROLL — SIDE GUST
|INDUCED ROLL — ENGINE FAILURE VD|INDUCED ROLL — ENGINE FAILURE LOW SPEED
|SUDDEN RUDDER|YAW TO SIDESLIP|YAW 15 NEUTRAL|SIDE GUST|HTAIL UNSYM
|ENGINE FAILURE VD|ENGINE FAILURE LOW SPEED
|TAKEOFF TORQUE|MAX CONTINUOUS TORQUE|PROPELLER MALFUNCTION|SUDDEN STOPPAGE
|SIDE LOAD ENGINE|GYROSCOPIC|SUDDEN DECELERATION|MAXIMUM ACCELERATION|GYROSCOPIC 25
|LEVEL 3-WHEEL|LEVEL 2-WHEEL|TAIL-DOWN|ONE-WHEEL|SIDE LOAD
|BRAKED ROLL NOSE DOWN|BRAKED ROLL NOSE CLEAR|NOSE WHEEL
"""
_FIRST, _, _REST = _LIMIT.strip().partition("|")
_LIMIT_KEYS = set(_FIRST.split()) | {k.strip() for k in _REST.split("|")}

#: The two the regulation prescribes as ultimate (23.367(a)(2)), at 1.0.
_ULTIMATE_KEYS = {"ENGINE FAILURE VC", "INDUCED ROLL — ENGINE FAILURE VC"}

#: Found at build and not in the note's §3, each at 1.5: a wing case entered
#: under its own name, and an engine failure at a speed the user listed, with
#: the T-tail load it induces.
_FOUND_AT_BUILD = {"ENTERED WING CASE", "ENGINE FAILURE ENTERED SPEED",
                   "INDUCED ROLL — ENGINE FAILURE ENTERED SPEED"}

#: Load types no shipped example produces as a case of its own, with why.
_NO_EXAMPLE = {
    "FDTN": "the same point as FDDN on both flapped examples (note 89 D-89.6)",
    "FLAP CRITICAL": "calculated on every run and never critical: the gust-combined load exceeds it",
    "ENTERED WING CASE": "no example enters a wing case under its own name",
    "ENGINE FAILURE ENTERED SPEED": "no example lists engine-failure speeds",
    "INDUCED ROLL — ENGINE FAILURE ENTERED SPEED": "as its fin case",
}


def _cases(project):
    """Every case-carrying result one run of this project produces."""
    groups = [mr.conditions for mr in run_all_modules(project)]
    comps = component_loads(project)
    groups += [comps.wing, comps.body, comps.tail, comps.control, comps.critical]
    return [item for g in groups for item in g
            if getattr(item, "case_ref", None) is not None]


@pytest.fixture(scope="module")
def produced():
    """Per example: its cases, and the labels of its V-n matrix points."""
    out = {}
    for path in _EXAMPLES:
        project = io.load_project(path)
        out[os.path.basename(path)] = (
            _cases(project), [p.condition for p in default_envelope(project).vn])
    return out


def test_the_register_is_the_hand_typed_list():
    """G-90.3: the rows and the factor of each, against the owner's rulings."""
    rows = {t.key: t for t in load_types.LOAD_TYPES}
    assert len(rows) == len(load_types.LOAD_TYPES)
    cases = {k for k, t in rows.items()
             if t.computed and t.component != load_types.FLIGHT_POINT}
    assert cases == _LIMIT_KEYS | _ULTIMATE_KEYS | _FOUND_AT_BUILD
    assert len(_LIMIT_KEYS) + len(_ULTIMATE_KEYS) == 69          # the note's §3
    assert len(cases) == 72
    for key in cases:
        want = 1.0 if key in _ULTIMATE_KEYS else 1.5
        assert rows[key].factor == want, key
        assert (rows[key].load_class == load_types.ULTIMATE) == (key in _ULTIMATE_KEYS)
    points = [t for t in rows.values() if t.component == load_types.FLIGHT_POINT]
    assert len(points) == 29 and all(t.factor == 1.5 for t in points)   # Q1
    idle = {t.key: t.factor for t in rows.values() if not t.computed}
    assert idle == {"EMERGENCY LANDING": 1.0, "WATER": 1.5}             # D-90.9


def test_part_23_is_the_baseline_and_part_25_a_column():
    """D-90.8: a row has a Part 23 paragraph, a Part 25 one, or both; the only
    rows without Part 23 are the Part 25 engine mount cases."""
    assert all(t.part23 or t.part25 for t in load_types.LOAD_TYPES)
    only25 = {t.key: t.part25 for t in load_types.LOAD_TYPES if not t.part23}
    assert only25 == {"SUDDEN DECELERATION": "25.361(a)(3)(i)",
                      "MAXIMUM ACCELERATION": "25.361(a)(3)(ii)",
                      "GYROSCOPIC 25": "25.371"}
    assert all(t.part23.startswith("23.") for t in load_types.LOAD_TYPES if t.part23)


#: The one row no source prints: a wing case the user enters, which the owner
#: ruled into the register at build (design note 90, status line). Its source
#: is that ruling. A second name here needs the same.
_RULED_WITHOUT_A_SOURCE = {"ENTERED WING CASE"}


def test_every_row_cites_its_source():
    """G-90.8, P1 rule 8: a register key with a printed page, a captured file
    that exists, or the design note that added a case no source prints."""
    import re

    # ``reference/`` holds licensed copies and is tracked only for the
    # public-domain captures the ignore file lists (#469), so a clean checkout
    # has those alone. Where the local copies are present, every file is checked.
    with open(os.path.join(_ROOT, ".gitignore"), encoding="utf-8") as fh:
        tracked = {line.strip()[1:] for line in fh if line.startswith("!reference/")}
    local = os.path.exists(os.path.join(_ROOT, "reference", "ug.txt"))
    for t in load_types.LOAD_TYPES:
        assert t.source, t.key
        files = re.findall(r"reference/[\w.]+", t.source)
        for name in files:
            if local or name in tracked:
                assert os.path.exists(os.path.join(_ROOT, name)), (t.key, name)
        paged = re.search(r"\[[A-Z0-9-]+\][^;]* pp?\. \d+", t.source)
        if t.key in _RULED_WITHOUT_A_SOURCE:
            assert re.search(r"design note \d+", t.source), t.key
        else:
            assert paged or files, (t.key, t.source)
        # A Part 25 paragraph is entered only from captured text (D-90.8).
        if t.part25:
            assert files, (t.key, t.part25)


def test_the_engine_failure_rows_carry_the_captured_part_25_paragraph():
    """Note 90 Q4: 25.367 is the one Part 25 paragraph that decides a factor
    other than 1.5, read from the captured text and scored against it here."""
    with open(os.path.join(_ROOT, "reference", "14CFR_25_367_engine_failure.md"),
              encoding="utf-8") as fh:
        text = " ".join(fh.read().replace(">", " ").split())
    assert ("(1) At speeds between VMC and VD, the loads resulting from power failure "
            "because of fuel flow interruption are considered to be limit loads.") in text
    assert ("(2) At speeds between VMC and VC, the loads resulting from the "
            "disconnection of the engine compressor from the turbine or from loss of "
            "the turbine blades are considered to be ultimate loads.") in text
    rows = {t.key: t for t in load_types.LOAD_TYPES}
    assert (rows["ENGINE FAILURE VD"].part25, rows["ENGINE FAILURE VD"].factor) == (
        "25.367(a)(1)", 1.5)
    assert (rows["ENGINE FAILURE VC"].part25, rows["ENGINE FAILURE VC"].factor) == (
        "25.367(a)(2)", 1.0)


def test_the_case_index_names_each_conditions_load_type(produced):
    """Table 2 of the note: id, load type, factor; a pick's ``Run`` is the
    flight point it was taken at, itself a load type (D-90.7)."""
    from sloads.report import tables as rt

    cases, _ = produced["atr42_300.project.json"]
    rows = {r["ID"]: r for r in rt.case_index_rows_from(cases)}
    assert rows["W-02"]["Load type"] == "PLAA" == rows["W-41"]["Load type"]   # D-90.5
    assert rows["HT-24"]["Load type"] == "INDUCED ROLL — ENGINE FAILURE VC"
    assert rows["HT-24"]["FAR"] == "23.427(c)" and rows["HT-24"]["SF"] == "1.000"
    for r in rows.values():
        assert load_types.get(r["Load type"]).key == r["Load type"], r["ID"]
        if r["Run"]:
            load_types.flight_point(r["Run"])


def test_every_case_states_its_load_types_paragraph_for_the_basis(produced):
    """#498: a case's stated paragraph is the one its load type holds for the
    project's certification basis: Part 25 where the project is Part 25 and
    the row has one, else Part 23 (design note 90 D-90.8). The expectation is
    read from the register's two columns, not from the table that stamps it.
    Every table that prints a case id prints that paragraph."""
    from sloads.case_ids import stated_paragraph
    from sloads.report import tables as rt

    bases = set()
    for name, (cases, _) in produced.items():
        part25 = io.load_project(os.path.join(_ROOT, "examples", name)).is_part25
        bases.add(part25)

        def expected(key):
            row = load_types.get(key)
            return row.part25 if (part25 and row.part25) or not row.part23 else row.part23

        index = rt.case_index_rows_from(cases)
        assert index, name
        for r in index:
            assert r["FAR"] == expected(r["Load type"]), (name, r["ID"])
        for item in cases:
            assert stated_paragraph(item) == expected(item.case_ref.load_type), (
                name, item.case_ref.case_id)
    assert bases == {True, False}          # both bases are among the examples

    atr = {r["ID"]: r for r in rt.case_index_rows_from(produced["atr42_300.project.json"][0])}
    assert atr["VT-30"]["Load type"] == "ENGINE FAILURE VC"
    assert atr["VT-30"]["FAR"] == "25.367(a)(2)"
    ga = {r["ID"]: r for r in rt.case_index_rows_from(produced["ga6_normal.project.json"][0])}
    assert all(not r["FAR"].startswith("25.") for r in ga.values())


def test_a_failure_case_row_fits_the_register_unchanged():
    """G-90.11: the owner's 25.302 example is a row like any other."""
    row = load_types.LoadType("OVERSPEED PROTECTION FAILED", "wing", "", "25.302",
                              factor=1.23)
    assert (row.part23, row.part25, row.factor) == ("", "25.302", 1.23)


def test_a_condition_naming_a_failure_case_row_states_its_factor(monkeypatch):
    """G-90.11's second half (#499): with the owner's 25.302 example in the
    register, a condition that names it states 1.23 and its paragraph, on a
    Part 25 project. Test-only: the 25.302 rows themselves are #459's."""
    from sloads.models.results import ConditionResult, LoadValue
    from sloads.safety_factors import GoverningTable

    row = load_types.LoadType("OVERSPEED PROTECTION FAILED", "wing", "", "25.302",
                              factor=1.23)
    monkeypatch.setattr(load_types, "LOAD_TYPES", load_types.LOAD_TYPES + (row,))
    monkeypatch.setitem(load_types._BY_KEY, row.key, row)
    monkeypatch.setattr(load_types, "KEYS", load_types.KEYS | {row.key})
    project = io.load_project(os.path.join(_ROOT, "examples", "atr42_300.project.json"))
    condition = ConditionResult(
        title="overspeed protection failed", far_reference="25.302",
        values=[LoadValue("Wing shear", 1000.0, "lb")],
        case_ref=CaseRef("W-80", "wing", "overspeed protection failed",
                         load_type=row.key))
    GoverningTable.for_project(project).stamp([condition])
    assert condition.safety_factor == 1.23
    assert condition.case_ref.far_reference == "25.302"


def test_an_unknown_load_type_is_not_read_as_inputs_absent():
    """#499: handlers take ``KeyError`` and ``ValueError`` to mean a module's
    inputs are absent and skip it. A case with no load type is not that."""
    from sloads.report.content import _CALC_ERRORS

    assert not issubclass(load_types.UnknownLoadType, _CALC_ERRORS)


def test_a_twin_and_a_substitute_are_their_parents_type():
    """D-90.5."""
    assert load_types.of_label("PLAA-P") == "PLAA"
    assert load_types.of_label("PNZ SUBSTITUTE") == "PNZ"
    assert load_types.of_label("PNZ SUBSTITUTE-P") == "PNZ"
    assert load_types.flight_point("MAN A-P") == "MAN A"


def test_an_unregistered_load_type_is_refused_by_name():
    """D-90.3, P1 rule 9: nothing defaults."""
    with pytest.raises(load_types.UnknownLoadType, match="'PXAA' is not in the register"):
        load_types.of_label("PXAA")
    with pytest.raises(load_types.UnknownLoadType, match="not a flight point"):
        load_types.flight_point("PHAA")
    with pytest.raises(load_types.UnknownLoadType):
        load_types.get(CaseRef(case_id="W-01", component="wing", condition="c").load_type)


def test_an_induced_roll_type_takes_its_class_from_its_fin_type():
    """D-90.6: one type per fin type, the factor written once in the register."""
    for fin in ("SUDDEN RUDDER", "ENGINE FAILURE VC", "ENGINE FAILURE VD"):
        carried = load_types.get(load_types.induced_roll(fin))
        assert carried.part23 == "23.427(c)" and carried.component == "htail"
        assert carried.factor == load_types.get(fin).factor
    with pytest.raises(load_types.UnknownLoadType):
        load_types.get(load_types.induced_roll("HTAIL UNSYM"))


def test_every_case_names_a_registered_load_type(produced):
    """G-90.1, and step 1's bridge: the register's factor is the one the case
    states today, on every case of every example."""
    for name, (cases, _) in produced.items():
        assert cases, name
        for item in cases:
            ref = item.case_ref
            row = load_types.get(ref.load_type)          # refuses an unregistered one
            assert item.safety_factor == row.factor, (name, ref.case_id, row.key)


def test_every_flight_point_names_a_registered_load_type(produced):
    """Q1: each V-n matrix label is a flight point load type."""
    for name, (_, labels) in produced.items():
        assert labels, name
        for label in labels:
            load_types.flight_point(label)


def test_the_atr_cases_at_1_are_the_engine_failure_at_vc_and_its_induced_roll(produced):
    """G-90.4, scored by id: the fin case of each failed engine and the T-tail
    load it induces."""
    cases, _ = produced["atr42_300.project.json"]
    ultimate = {i.case_ref.case_id for i in cases
                if load_types.get(i.case_ref.load_type).factor == 1.0}
    assert ultimate == {"VT-30", "VT-33", "HT-24", "HT-27"}
    # The other half (#499): every other case id states 1.5, counted. 138 is
    # the count recorded at 22a3cda6 (tests/fixtures_safety_factors).
    stated = {i.case_ref.case_id: i.safety_factor for i in cases}
    others = [sf for case_id, sf in stated.items() if case_id not in ultimate]
    assert set(others) == {1.5} and len(others) == 138
    assert {stated[case_id] for case_id in ultimate} == {1.0}


def test_every_computed_load_type_is_produced_or_says_why_not(produced):
    """D-90.1: the list is definitive in both directions. A row no example
    produces is named here with its reason, and loses the entry when one does."""
    seen = set()
    for cases, labels in produced.values():
        seen |= {i.case_ref.load_type for i in cases}
        seen |= {load_types.flight_point(label) for label in labels}
    computed = {t.key for t in load_types.LOAD_TYPES if t.computed}
    assert computed - seen == set(_NO_EXAMPLE)
    assert not seen - computed


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
