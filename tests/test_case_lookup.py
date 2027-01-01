"""Every case id is a key that a delivered table answers (design note 92, #531).

A case is known by an id: a V-n case number for a balanced flight condition, a
release id (``W-01``, ``LG-05``) for a delivered case. The owner's requirement
(2026-12-31) is that of a key in a data base: each id is unique, and there is a
CSV in which it is looked up to get everything else that defines the case.

* ``data/vn_conditions.csv``: key ``Case``, one row per balanced condition.
* ``data/case_index.csv``: key ``ID``, one row per delivered case; its
  ``V-n case`` is the key of the run it was taken from.
* ``data/gear_loads.csv``: the ground cases, by ``ID``.
"""
import csv
import io as _io
import os

import pytest

from sloads import io
from sloads.models.report import default_spec
from sloads.report import tables as rt
from sloads.report.oracle_content import build_oracle_document
from sloads.report.oracle_sections import VN_CONDITIONS_CSV, VN_MASS_CASE_COLUMN

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = ["ga6_normal", "baron_58", "atr42_300", "concept_heavy", "concept_regional_jet"]
#: The V-n file's four selection columns, by the component whose ids each holds.
PICKED = {"wing": "W", "fuselage": "F", "htail": "HT", "vtail": "VT"}


def _rows(text):
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    return list(csv.DictReader(_io.StringIO(body)))


_FILES = {}


def _files(name):
    if name not in _FILES:
        project = io.load_project(os.path.join(ROOT, "examples", f"{name}.project.json"))
        doc = build_oracle_document(project, default_spec())
        _FILES[name] = {f.name: f.content for f in doc.data}
    return _FILES[name]


@pytest.mark.parametrize("name", EXAMPLES)
def test_every_key_is_unique_in_its_table(name):
    files = _files(name)
    cases = [r["Case"] for r in _rows(files[f"data/{VN_CONDITIONS_CSV}"])]
    assert cases and len(set(cases)) == len(cases)
    ids = [r["ID"] for r in _rows(files[f"data/{rt.CASE_INDEX_FILENAME}"])]
    assert ids and len(set(ids)) == len(ids)


@pytest.mark.parametrize("name", EXAMPLES)
def test_a_case_taken_from_a_flight_condition_is_looked_up_in_the_vn_file(name):
    """The index row states the V-n case; that row of the V-n file is the same
    run by every field that defines it, and lists the case id back where SELECT
    picked the point."""
    files = _files(name)
    vn = {r["Case"]: r for r in _rows(files[f"data/{VN_CONDITIONS_CSV}"])}
    index = _rows(files[f"data/{rt.CASE_INDEX_FILENAME}"])
    traced = [r for r in index if r[rt.VN_CASE_COLUMN]]
    assert traced, "no case of this example is traced to a flight condition"
    listed_back = 0
    for row in traced:
        run = vn[row[rt.VN_CASE_COLUMN]]
        assert (run["Condition"], run["Config"], run[VN_MASS_CASE_COLUMN]) == (
            row["Run"], row["Config"], row["CG"]), row["ID"]
        assert float(run["Altitude (ft)"]) == float(row["Altitude (ft)"]), row["ID"]
        column = PICKED.get(row["Component"])
        if column and row["ID"] in run[column].split(", "):
            listed_back += 1
    assert listed_back, "no picked point lists its case id back"
    # A case that names a run is traced; one that names none has no V-n case.
    for row in index:
        assert bool(row[rt.VN_CASE_COLUMN]) == bool(row["Run"]), row["ID"]


@pytest.mark.parametrize("name", EXAMPLES)
def test_every_id_the_vn_file_lists_is_a_row_of_the_case_index(name):
    files = _files(name)
    ids = {r["ID"] for r in _rows(files[f"data/{rt.CASE_INDEX_FILENAME}"])}
    for run in _rows(files[f"data/{VN_CONDITIONS_CSV}"]):
        for column in PICKED.values():
            for case_id in filter(None, run[column].split(", ")):
                assert case_id in ids, (run["Case"], case_id)


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300"])
def test_every_ground_case_is_a_row_of_the_case_index(name):
    files = _files(name)
    ids = {r["ID"] for r in _rows(files[f"data/{rt.CASE_INDEX_FILENAME}"])}
    gear = {r["ID"] for r in _rows(files["data/gear_loads.csv"])}
    assert gear and gear <= ids


def test_two_points_on_one_run_key_are_refused_by_name():
    from sloads.modules.select import default_envelope

    project = io.load_project(os.path.join(ROOT, "examples", "ga6_normal.project.json"))
    vn = list(default_envelope(project).vn)
    with pytest.raises(ValueError, match="would name two rows"):
        rt.vn_case_numbers([*vn, vn[0]])


def test_a_case_naming_a_run_the_matrix_lacks_is_refused_by_name():
    from dataclasses import replace

    from sloads.modules.select import default_critical, default_envelope

    project = io.load_project(os.path.join(ROOT, "examples", "ga6_normal.project.json"))
    env = default_envelope(project)
    cond = next(c for c in default_critical(project, env).conditions if c.case_ref.run)
    lost = replace(cond, case_ref=replace(cond.case_ref, run="NO SUCH RUN"))
    with pytest.raises(ValueError, match="not a row of the V-n matrix"):
        rt.case_index_rows_from([lost], vn=env.vn)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
