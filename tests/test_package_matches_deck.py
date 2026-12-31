"""The issue package's load files name and load the cases the deck does (#482).

Design note 87. The deck is built on the project as entered; until #482 every
file of the package was built on the FAR 23 reduction, so one case id named two
different cases, some deck cases were in no index, and some cases carried two
sets of loads. The gates:

* **G-87.1** each subcase read from the written deck text is in the packaged case
  index under the same number, id, condition and paragraph;
* **G-87.2** each applied-load file equals the one built on the project as
  entered, and every row of it joins the index;
* **G-87.3** an engine case id names one condition on either basis;
* **G-87.6** a field outside the FAR 23 inputs moves no page;
* **G-87.7** each file says which project it was built on, and none advises
  setting a basis that is set.

G-87.8 (sensitivity) is ``test_an_index_built_on_the_reduction_fails_the_gate``.
"""

import copy
import csv
import functools
import json
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.export.balanced_deck import balanced_deck, build_balanced_cases
from sloads.field_registry import reduce_to_oracle_inputs
from sloads.models import CertificationBasis, MissingInputError
from sloads.models.report import ReportSpec, default_spec
from sloads.modules import engine
from sloads.modules.select import default_critical, default_envelope
from sloads.report import package_data as pd
from sloads.report.applied import APPLIED_CSV_NAMES, applied_load_csv
from sloads.report.fingerprint import fingerprint, project_fingerprint
from sloads.report.oracle_content import build_oracle_document
from sloads.report.oracle_latex import render_oracle_document
from sloads.report.oracle_sections import applied_set_source

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Assembled subcases per fixture, measured on the deck before the change
#: (note 87 §1): the gate counts what it compared, so it cannot pass on nothing.
#: The second figure is design note 88's tail and fuselage cases (#490, G-88.9);
#: the Baron's 29th is GREATEST NZ SUBSTITUTE-P, at `full fuel aft` (#111).
# #519: on the ATR and the Baron MAX DOWN LOAD ON WING, each power state, is now a wing
# case's own point (W-03/W-42, W-02/W-41) and is named beside it, not repeated: -2 each.
_SUBCASES = {"atr42_300": 93 + 22 + 7 - 2, "concept_regional_jet": 74 + 9, "baron_58": 63 + 29 - 2,
             "ga6_normal": 50 + 10 + 7, "concept_heavy": 8 + 1}
_PART25 = ("atr42_300", "concept_regional_jet")


def _load(name):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def _files(name):
    doc = build_oracle_document(_load(name), default_spec(),
                                fingerprint=fingerprint(_load(name)),
                                fingerprint_version=1)
    return {f.name: f.content for f in doc.data}


def _rows(text):
    return list(csv.DictReader(ln for ln in text.splitlines()
                               if ln and not ln.startswith("#")))


#: ``$ SUBCASE 5510 = EM-10 -- [PW120 (RH)] Limit``: the deck's own map line,
#: whose condition is cut at the card width, or followed by the V-n point's own facts.
_MAP = re.compile(r"^\$ SUBCASE (\d+) = (\S+) -- (.*)$")


#: What follows a condition's name on that line: the point's own facts, and the
#: hand, which the index states in its number or its id.
_NOT_THE_NAME = re.compile(r"(-[LR])?(\s+--.*)?$")


def _deck_map(text):
    """``{subcase: (case id, condition as far as the line goes)}`` off the text."""
    commands = {int(ln.split()[1]) for ln in text.splitlines()
                if ln.startswith("SUBCASE ")}
    out = {int(m.group(1)): (m.group(2), _NOT_THE_NAME.sub("", m.group(3)))
           for m in map(_MAP.match, text.splitlines()) if m}
    assert set(out) == commands, "a subcase the deck solves is not in its map"
    return out


def _index_faults(deck, index):
    """The deck's subcases the index misses or describes differently."""
    by_subcase = {}
    for row in index:
        for number in re.findall(r"\d+", row["LOAD/SUBCASE (assembled)"]):
            by_subcase[int(number)] = row
    faults = []
    for number, (case_id, condition) in deck.items():
        row = by_subcase.get(number)
        if row is None:
            faults.append((number, case_id, "not in the index"))
        elif row["ID"] != case_id or not row["Condition"].lower().startswith(
                condition.lower()):
            faults.append((number, case_id, condition, row["ID"], row["Condition"]))
    return faults


@pytest.mark.parametrize("name", sorted(_SUBCASES))
def test_every_deck_subcase_is_in_the_packaged_index_as_the_same_case(name):
    """G-87.1. Before: 26, 13 and 9 missing on the ATR, the jet and the Baron."""
    project = _load(name)
    deck = _deck_map(balanced_deck(project))
    index = _rows(_files(name)["data/case_index.csv"])
    assert len(deck) == _SUBCASES[name]
    assert _index_faults(deck, index) == []
    # The map line carries no paragraph and cuts the condition, so both are
    # compared in full off the case the card set was written from.
    by_id = {r["ID"]: r for r in index}
    for case in build_balanced_cases(project):
        ref = case.case_ref
        assert (by_id[ref.case_id]["Condition"], by_id[ref.case_id]["FAR"]) == (
            ref.condition, ref.far_reference), ref.case_id


@pytest.mark.parametrize("name", ["atr42_300", "concept_regional_jet", "baron_58"])
def test_an_index_built_on_the_reduction_fails_the_gate(name):
    """G-87.8: the comparison sees the defect it was written for."""
    doc = build_oracle_document(reduce_to_oracle_inputs(_load(name)), default_spec())
    index = _rows(next(f.content for f in doc.data
                       if f.name == "data/case_index.csv"))
    assert _index_faults(_deck_map(balanced_deck(_load(name))), index)


@pytest.mark.parametrize("name", sorted(_SUBCASES))
def test_the_applied_files_are_the_entered_project_s_and_join_the_index(name):
    """G-87.2. Before: 20, 7 and 4 cases carried other loads than the deck's."""
    project, files = _load(name), _files(name)
    ids = {r["ID"] for r in _rows(files["data/case_index.csv"])}
    checked = 0
    for component, filename in APPLIED_CSV_NAMES.items():
        shipped = files.get(f"data/{filename}")
        try:
            want = _rows(applied_load_csv(applied_set_source(project, component),
                                          component=component, project=project))
        except MissingInputError:
            want = []
        assert (shipped is not None) is bool(want), component
        if shipped is None:
            continue
        rows = _rows(shipped)
        assert rows == want, component
        assert {r["Case ID"] for r in rows} <= ids, component
        checked += 1
    assert checked >= 2, name


@pytest.mark.parametrize("name", _PART25)
def test_the_per_module_engine_file_carries_the_part_25_rows(name):
    """D-87.5: the next file along does not keep the defect."""
    text = _files(name)["data/load_cases/engine_mount.csv"]
    assert "25.371" in text and "25.361(a)(3)(i)" in text


@pytest.mark.parametrize("name", ["ga6_normal", "baron_58", *_PART25])
def test_an_engine_id_names_one_condition_on_either_basis(name):
    """G-87.3. In memory, so a Part 23 fixture is asked too: its turbopropeller
    rows are what the Part 25 basis would add. Before: nine ids on each Part 25
    fixture (``EM-10`` to ``EM-18``) named another case."""
    def ids(basis):
        project = _load(name)
        project.certification_basis = basis
        if project.speeds is not None:
            project.speeds.category = "C"
        return {c.case_ref.case_id: (c.case_ref.condition, c.case_ref.far_reference)
                for c in engine.run(project).conditions}

    part23, part25 = ids(CertificationBasis.PART23), ids(CertificationBasis.PART25)
    assert part23
    assert {k: part25[k] for k in part23} == part23
    extra = set(part25) - set(part23)
    assert all(int(k.split("-")[1]) >= 50 for k in extra), sorted(extra)
    if name in _PART25:
        assert extra == {f"EM-{n}" for n in range(50, 62)}


def test_a_section_left_out_of_the_issue_stays_in_the_index():
    """The deck knows no section choice, so the index may not either."""
    name = "atr42_300"
    doc = build_oracle_document(_load(name), ReportSpec(excluded_steps=("engine_mount",)))
    files = {f.name: f.content for f in doc.data}
    assert "data/load_cases/engine_mount.csv" not in files
    assert files["data/case_index.csv"].count("\nEM-") == 30


@pytest.mark.parametrize("name", sorted(_SUBCASES))
def test_each_file_says_which_project_it_was_built_on(name):
    """G-87.7, with D-87.9's second fingerprint on the load files alone."""
    project = _load(name)
    basis = "14 CFR Part 25" if project.is_part25 else "14 CFR Part 23"
    pages = loads = 0
    for filename, text in _files(name).items():
        head = " ".join(ln.lstrip("# ") for ln in text.splitlines() if ln.startswith("#"))
        page = f"/{pd.FIGURES_DIR}/" in filename or "/appendix_" in filename
        built_on = pd.BUILT_ON_REDUCTION if page else pd.BUILT_ON_ENTERED
        assert f"BUILT ON: {built_on}" in head, filename
        assert (project_fingerprint(project) in head) is not page, filename
        if page:
            pages += 1
        else:
            loads += 1
            assert f"CERTIFICATION BASIS: {basis}" in head, filename
        if project.is_part25:
            assert "set certification_basis to" not in head, filename
    assert pages and loads


def test_the_project_fingerprint_moves_on_a_field_the_report_s_does_not_see():
    """D-87.9: the four fields of note 87 §1 are outside the report's scope."""
    project = _load("atr42_300")
    moved = copy.deepcopy(project)
    moved.engines[0].feather_travel_time_s = 2.0
    assert fingerprint(moved) == fingerprint(project)
    assert project_fingerprint(moved) != project_fingerprint(project)
    renamed = copy.deepcopy(project)
    renamed.name = "another title"
    assert project_fingerprint(renamed) == project_fingerprint(project)
    # ``45`` and ``45.0`` are one airplane, whichever program wrote the file.
    respelled = copy.deepcopy(project)
    respelled.engines[0].takeoff_rpm = int(project.engines[0].takeoff_rpm)
    assert respelled.engines[0].takeoff_rpm == project.engines[0].takeoff_rpm
    assert project_fingerprint(respelled) == project_fingerprint(project)


def test_the_pages_do_not_move_on_the_basis_and_the_load_files_do():
    """G-87.6 on the field that opened #482: the document is the same ``.tex``."""
    project = _load("atr42_300")
    other = copy.deepcopy(project)
    other.certification_basis = CertificationBasis.PART23
    a, b = (build_oracle_document(p, default_spec()) for p in (project, other))
    assert render_oracle_document(a) == render_oracle_document(b)
    index = [next(f.content for f in d.data if f.name == "data/case_index.csv")
             for d in (a, b)]
    assert "25.371" in index[0]
    assert "25.371" not in "\n".join(",".join(r.values()) for r in _rows(index[1]))


@pytest.mark.parametrize("critical", [False, True], ids=["matrix", "matrix-and-set"])
def test_a_stored_envelope_builds_the_same_deck_and_package(critical):
    """A project holding its V-n matrix, and its critical set, in memory. SELECT
    stamps ids onto the one and flags onto the other, and inside a build the
    project may not change, so the deck (and from #482 the report) stopped on
    ``ProjectChangedInScope``. Through the written form, because the reader drops
    the flags and the set in memory still carries them. The loader itself does
    not read a stored envelope (#514), so the slice is assigned after the load."""
    project = _load("ga6_normal")
    project.envelope = default_envelope(project)
    if critical:
        project.envelope.critical = default_critical(project)
    written = json.loads(io.project_to_json(project))
    stored = io.envelope_from_dict(written.pop("envelope"))
    project = io.project_from_dict(written)
    project.envelope = stored
    assert (project.envelope.critical is not None) is critical
    before = copy.deepcopy(project)
    assert balanced_deck(project) == balanced_deck(_load("ga6_normal"))
    doc = build_oracle_document(project, default_spec(),
                                fingerprint=fingerprint(project), fingerprint_version=1)
    assert {f.name: f.content for f in doc.data} == _files("ga6_normal")
    assert project == before


def test_a_load_file_the_entered_project_cannot_give_is_listed_with_its_reason():
    """The pages build on the reduction, so nothing else explains the gap."""
    project = _load("atr42_300")
    project.engines = []            # power_cases stays on, and needs an engine
    doc = build_oracle_document(project, default_spec())
    names = {f.name for f in doc.data}
    listed = {row[0]: row[1] for s in doc.sections for t in s.tables
              if t.title == "Load files not in this package" for row in t.rows}
    assert {"data/vn_conditions.csv", "data/wing_applied_loads.csv"} <= set(listed)
    assert not names & set(listed)
    for name in ("vn_conditions", "wing_applied_loads", "htail_applied_loads"):
        assert "power_cases" in listed[f"data/{name}.csv"], name
    # Nothing an appendix cites is missing without a line here.
    cited = {t.data_file for s in doc.sections for c in [s, *s.subsections]
             for t in c.tables if t.data_file}
    assert cited and {f"data/{n}" for n in cited} <= names | set(listed)


@pytest.mark.parametrize("name", ["ga6_normal", "concept_heavy"])
def test_a_project_the_reduction_does_not_change_ships_the_same_rows(name):
    """G-87.5. ``gear_loads.csv`` is the one exception: the reduction drops the
    leg each weight row is tagged to, so the old file left the leg weight blank."""
    reduced = build_oracle_document(reduce_to_oracle_inputs(_load(name)), default_spec())
    was = {f.name: _rows(f.content) for f in reduced.data}
    now = {n: _rows(text) for n, text in _files(name).items()}
    assert set(was) == set(now)
    moved = {n for n in now if now[n] != was[n]}
    assert moved == ({"data/gear_loads.csv"} if name == "ga6_normal" else set())


if __name__ == "__main__":  # zero-dependency self-runner
    sys.exit(pytest.main([__file__, "-n", "0", "-q"]))
