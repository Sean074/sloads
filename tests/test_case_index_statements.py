"""What the case index and the package files state about their rows (#529 items 4, 7-12).

Built on the issue package of ``atr42_300`` and ``baron_58``, once each: every
finding here was a row that read blank, or read a name or a speed another
delivered file contradicted.
"""

import csv
import io as _io
import os
import sys

import pytest

from sloads import io
from sloads.models.report import ReportSpec
from sloads.report.oracle_package import package_members

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _members(example):
    project = io.load_project(os.path.join(_ROOT, "examples", f"{example}.project.json"))
    return {m.name: m.content for m in package_members(
        project, ReportSpec(), built="2027-01-01", tool_version="test")}


@pytest.fixture(scope="module")
def atr():
    return _members("atr42_300")


@pytest.fixture(scope="module")
def baron():
    return _members("baron_58")


def _file(members, tail):
    return next(v for k, v in members.items() if k.endswith(tail))


def _rows(text):
    body = "".join(ln + "\n" for ln in text.splitlines() if not ln.startswith("#"))
    return list(csv.DictReader(_io.StringIO(body)))


def _header(text):
    return " ".join(ln[1:].strip() for ln in text.splitlines() if ln.startswith("#"))


def test_every_unassembled_row_states_why(atr):
    """Item 4: HT-20..29, VT-20, W-50/51/60/61, HT-50 had no subcase and no reason."""
    text = _file(atr, "data/case_index.csv")
    head = _header(text)
    rows = _rows(text)
    blank = {r["ID"] for r in rows if not r["LOAD/SUBCASE (assembled)"]}
    for cid in ("HT-20", "HT-29", "VT-20", "W-50", "W-51", "W-60", "W-61", "HT-50"):
        assert cid in blank
        assert f" {cid} " in head, cid
    assert "htail HT-20 INDUCED ROLL — SUDDEN RUDDER = VT-01R and VT-01L" in head
    assert "vtail VT-20 HTAIL UNSYM = HT-09R and HT-09L" in head
    deck_record = "wing W-50 down aileron"
    assert deck_record in head


def test_engine_rows_state_the_state_they_are_assembled_at(atr):
    """Item 7: EM rows read a blank CG, speed and altitude."""
    rows = {r["ID"]: r for r in _rows(_file(atr, "data/case_index.csv"))}
    em = rows["EM-01"]
    assert em["LOAD/SUBCASE (assembled)"] and em["CG"] and em["Speed (kt)"] \
        and em["Altitude (ft)"]


def test_a_gyroscopic_pair_is_named_in_the_index(atr):
    assert "IDENTICAL LOAD SET: EM-06 (SUBCASE 5506), EM-15 (SUBCASE 5515)" in \
        _header(_file(atr, "data/case_index.csv"))


def test_a_ground_case_names_its_design_weight(atr):
    """Item 9: LG-13..24 named 'aft max landing' at the take-off weight."""
    rows = {r["ID"]: r for r in _rows(_file(atr, "data/case_index.csv"))}
    assert rows["LG-13"]["CG"] == "aft max landing at 36,817 lb"
    assert rows["LG-01"]["CG"] == "aft max landing"
    gear = [r for r in _rows(_file(atr, "data/gear_loads.csv")) if r["ID"] == "LG-13"]
    assert gear and all(r["Loading"] == "aft max landing at 36,817 lb" for r in gear)


def test_select_states_every_altitude(atr):
    """Item 10: F, HT and VT rows printed a dash."""
    rows = _rows(_file(atr, "data/load_cases/select.csv"))
    assert rows and all(r["Altitude (ft)"] not in ("", "—") for r in rows)


def test_the_accelerated_roll_speeds_are_both_stated(atr):
    """Item 11: W-44 152.8 kt in the wing rows, 152.5 kt at its V-n point."""
    for tail in ("data/case_index.csv", "data/wing_applied_loads.csv",
                 "data/load_cases/wing_loads.csv"):
        head = _header(_file(atr, tail))
        assert "W-44 ACRL-P: its wing rows state 152.8 kt" in head, tail
        assert "at 152.5 kt" in head, tail


def test_a_component_id_with_no_wing_row_is_stated(baron):
    """Item 8: W-09/W-10/W-48/W-49 have component ids and no wing file row."""
    head = _header(_file(baron, "data/case_index.csv"))
    assert "W-09" in head and "no row in the wing files" in head
    assert "section 7.1" in head
    assert "wing W-10 NNZ (V-n 173)" in head       # its not-derivable statement


def test_the_engine_file_names_the_identical_deck_cases(atr):
    head = _header(_file(atr, "data/engine_applied_loads.csv"))
    assert "IDENTICAL LOAD SET: EM-06 (SUBCASE 5506), EM-15 (SUBCASE 5515)" in head


def test_the_engine_file_names_its_point_and_its_gyroscopic_ids(atr):
    """Item 15: the header promised an a/b/c/d suffix on ids that are EM-06 to
    EM-09, Station repeated the case title, a blank Loading was unexplained and
    the manifest put gear and engine rows "at the LRA beam grids"."""
    text = _file(atr, "data/engine_applied_loads.csv")
    head = _header(text)
    assert "a/b/c/d" not in head
    assert "consecutive case ids: EM-06 to EM-09, EM-52 to EM-55" in head
    assert "Loading is blank by design (#241)" in head
    rows = _rows(text)
    assert rows and {r["Station"] for r in rows} == {"engine + propeller CG"}
    assert {r["GID"] for r in rows} == {""}
    manifest = " ".join(_file(atr, "MANIFEST.txt").split())
    for name in ("engine_applied_loads.csv", "landing_gear_applied_loads.csv"):
        entry = manifest.split(f"data/{name}", 1)[1].split("data/", 1)[0]
        assert "LRA beam grids" not in entry, name
        assert "at the point the Station column names" in entry, name
    assert "a/b/c/d" not in _file(atr, "report.tex")


def test_the_engine_mount_file_states_its_senses(atr):
    """Item 16: thrust-line scalars under an airplane-axes stanza, senses unnamed."""
    from sloads.export.coordinates import ENGINE_MOUNT_SENSES

    assert " ".join(ENGINE_MOUNT_SENSES.split()) in _header(
        _file(atr, "data/load_cases/engine_mount.csv"))


def test_the_wing_files_say_which_conditions_they_hold(baron):
    """Item 17: the wing files held the entered slots only and said nothing."""
    from sloads.input_statements import wing_case_filter_statement

    said = " ".join(wing_case_filter_statement(_baron_project()).split())
    for tail in ("data/wing_applied_loads.csv", "data/load_cases/wing_loads.csv",
                 "data/load_cases/wing_inertia.csv"):
        assert said in _header(_file(baron, tail)), tail
    assert "Not held: W-02 PLAA, W-03 PMAA" in " ".join(
        _file(baron, "report.tex").split())


def test_the_safety_factor_file_says_what_its_component_is(atr):
    """Item 22: a tab's load type is 'tab' there and its case 'htail' in the index."""
    head = _header(_file(atr, "data/safety_factors.csv"))
    assert "Component is the load type's family" in head
    assert "Component column of case_index.csv" in head


def _baron_project():
    return io.load_project(os.path.join(_ROOT, "examples", "baron_58.project.json"))


def test_an_si_package_and_deck_name_a_ground_case_alike():
    """#338 D3: a re-weighted ground case's name is an identifier, the same in
    every system -- so the SI case index and gear report name LG-13 exactly as
    the SI LRA deck's case map does ("aft max landing at 36,817 lb")."""
    import re

    from sloads.export.lra_model import lra_model_bdf
    from sloads.units import UnitSystem

    project = io.load_project(os.path.join(_ROOT, "examples", "atr42_300.project.json"))
    si = {m.name: m.content for m in package_members(
        project, ReportSpec(unit_system=UnitSystem.SI), built="2027-01-01",
        tool_version="test")}
    rows = {r["ID"]: r for r in _rows(_file(si, "data/case_index.csv"))}
    name = rows["LG-13"]["CG"]
    assert name == "aft max landing at 36,817 lb"
    gear = [r for r in _rows(_file(si, "data/gear_loads.csv")) if r["ID"] == "LG-13"]
    assert gear and all(r["Loading"] == name for r in gear)
    deck = lra_model_bdf(project, system=UnitSystem.SI)
    flat = re.sub(r"\s+", " ", " ".join(
        re.sub(r"^\$\s*", "", ln) for ln in deck.splitlines() if ln.startswith("$")))
    entry = re.search(r"SUBCASE \d+ = LG-13 -- .*? -- (.+?) -- ", flat)
    assert entry is not None and entry.group(1) == name, entry
    # Item 20: the gear report and the applied files are in N-mm; the UNITS
    # line and the manifest say so rather than putting every data/ table in N-m.
    units = next(ln for ln in _file(si, "data/gear_loads.csv").splitlines()
                 if ln.startswith("# UNITS:"))
    assert "(gear_loads.csv)" in units and "(*_applied_loads.csv)" in units
    manifest = " ".join(_file(si, "MANIFEST.txt").split())
    entry = manifest.split("data/gear_loads.csv", 1)[1].split("data/", 1)[0]
    assert "N-mm in SI" in entry, entry


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__), "-q"]))
