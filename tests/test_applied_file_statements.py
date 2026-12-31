"""What the applied-load files and their appendices say of themselves is true (#513, #517,
#524, #525).

Four statements the whole-program review of 0.13.0 found false or missing, each with no
wrong load behind it: an applied row was said to be the deck's card; the wing file did not
say it holds one wing; the fuselage file carried the wing reaction as an ordinary row; and
the fin root table of a T-tail was described as what the root attachment carries. Each
check reads the delivered text or scores the delivered rows against the deck's own cards.
"""

from __future__ import annotations

import csv
import functools
import io as _io
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.export.lra_model import lra_model_bdf
from sloads.models.report import default_spec
from sloads.report import applied as ap
from sloads.report.oracle_content import build_oracle_document
from sloads.report.oracle_latex import render_oracle_document
from sloads.report.package_data import data_files

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = ["ga6_normal", "baron_58", "atr42_300", "concept_regional_jet", "concept_heavy"]


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def _document(name: str):
    return build_oracle_document(_project(name), default_spec())


@functools.lru_cache(maxsize=None)
def _file(name: str, filename: str):
    """``(header prose, rows)`` of one package data file."""
    text = next(f.content for f in data_files(_document(name)) if f.name == f"data/{filename}")
    lines = text.splitlines()
    prose = " ".join(ln.lstrip("# ").strip() for ln in lines if ln.startswith("#"))
    rows = list(csv.DictReader(_io.StringIO("\n".join(
        ln for ln in lines if not ln.startswith("#")))))
    return prose, rows


@functools.lru_cache(maxsize=None)
def _cards(name: str):
    """``{(case id, grid): [fx, fy, fz]}`` summed over the LRA deck's FORCE cards."""
    sid_case, out = {}, {}
    for line in lra_model_bdf(_project(name)).splitlines():
        if line.startswith("$ LRA model case "):
            case_id = line.split()[4]
        if line.startswith("FORCE,"):
            f = [c.strip() for c in line.split(",")]
            sid_case.setdefault(int(f[1]), case_id)
            key = (sid_case[int(f[1])], int(f[2]))
            got = out.setdefault(key, [0.0, 0.0, 0.0])
            for i in range(3):
                got[i] += float(f[5 + i])
    return out


def _unwrapped(text: str) -> str:
    return " ".join(text.split())


# --------------------------------------------------------------------------- #
# #513 -- a row is not the deck's card, and the file says what the deck adds
# --------------------------------------------------------------------------- #
def test_the_tail_row_differs_from_the_deck_card_and_the_header_says_why():
    """``ga6_normal`` HT-03 at grid 23006: the file's Fz is -70.7 lb and the deck's
    card -55.477 lb (the closure's pitch acceleration relieves the tail). Either
    the two are equal or the header states the difference; before #513 neither held."""
    prose, rows = _file("ga6_normal", "htail_applied_loads.csv")
    row = next(r for r in rows if r["Case ID"] == "HT-03" and r["GID"] == "23006")
    fz = float(next(v for k, v in row.items() if k.startswith("Fz")))
    card = _cards("ga6_normal")[("HT-03", 23006)][2]
    assert fz == pytest.approx(-70.7, abs=0.05)         # the file prints one decimal
    assert card == pytest.approx(-55.47675, rel=1e-6)   # the deck's FORCE card
    assert abs(fz - card) > 10.0
    assert "A row is not the exported deck's card" in prose
    assert "closure field" in prose and "pitch, roll and yaw acceleration" in prose


@pytest.mark.parametrize("component", ["wing", "fuselage", "htail", "vtail"])
def test_each_component_file_states_what_the_deck_adds(component):
    prose, _ = _file("atr42_300", f"{component}_applied_loads.csv")
    assert _unwrapped(ap.APPLIED_VERSUS_DECK) in _unwrapped(prose)


def test_the_engine_file_still_says_its_rows_are_the_deck_s_cards():
    """The engine rows are the deck's cards (#504), so the general statement is not on it."""
    prose, _ = _file("atr42_300", "engine_applied_loads.csv")
    assert "A row is not the exported deck's card" not in prose
    assert "These are the loads of the deck's cards" in prose


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300"])
def test_no_appendix_says_a_row_and_its_card_are_the_same_load(name):
    tex = _unwrapped(render_oracle_document(_document(name)))
    assert "the card that carries it are the same load" not in tex
    assert tex.count("A row is not the exported deck's card") >= 4, name


# --------------------------------------------------------------------------- #
# #524 -- the wing file is one wing
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", _EXAMPLES)
def test_the_wing_file_says_it_is_the_starboard_wing(name):
    prose, rows = _file(name, "wing_applied_loads.csv")
    assert _unwrapped(ap.WING_ONE_SIDE) in _unwrapped(prose), name
    y = [float(next(v for k, v in r.items() if k.startswith("Y"))) for r in rows]
    assert min(y) >= 0.0, name          # the statement is true of the rows


def test_the_centre_line_row_is_half_the_deck_s_card():
    """``atr42_300`` W-01 at grid 26001: the row is 2,777.1 lb, and the wing's own share
    of the deck's card there is twice it. Scored as the header states it: the row is the
    starboard half."""
    prose, rows = _file("atr42_300", "wing_applied_loads.csv")
    row = next(r for r in rows if r["Case ID"] == "W-01" and r["GID"] == "26001")
    assert float(next(v for k, v in row.items() if k.startswith("Y"))) == 0.0
    assert float(next(v for k, v in row.items() if k.startswith("Fz"))) == pytest.approx(
        2777.1, abs=0.1)
    assert "twice the row" in prose


def test_the_manifest_and_the_appendix_say_one_wing_too():
    doc = _document("atr42_300")
    tex = _unwrapped(render_oracle_document(doc))
    assert "starboard (right) wing only" in tex


# --------------------------------------------------------------------------- #
# #525 -- the wing reaction is a named row
# --------------------------------------------------------------------------- #
def test_the_wing_reaction_is_a_row_of_its_own_named_as_a_reaction():
    """``atr42_300`` F-02 at grid 22013: the reaction is the one row labelled as the
    wing carry-through reaction, upward and tens of thousands of pounds; the masses at
    the same grid are their own row. Before #525 one unnamed row carried +47,120.6 lb."""
    prose, rows = _file("atr42_300", "fuselage_applied_loads.csv")
    case = [r for r in rows if r["Case ID"] == "F-02"]
    named = [r for r in case if r["Station"] == ap.WING_REACTION_LABEL]
    assert len(named) == 1 and named[0]["GID"] == "22013"
    fz = {r["Station"]: float(next(v for k, v in r.items() if k.startswith("Fz")))
          for r in case if r["GID"] == "22013"}
    assert set(fz) == {ap.WING_REACTION_LABEL, "22013"}
    assert math.fsum(fz.values()) == pytest.approx(47120.6, abs=0.2)
    assert fz[ap.WING_REACTION_LABEL] > 47120.6 and fz["22013"] < 0.0
    assert _unwrapped(ap.BODY_FREE_BODY) in _unwrapped(prose)
    assert "closed free body" in prose and "counted twice" in prose


@pytest.mark.parametrize("name", _EXAMPLES)
def test_every_fuselage_case_has_one_reaction_row_and_sums_to_zero(name):
    """The header's two claims, measured: one reaction row per case, and a closed set."""
    _, rows = _file(name, "fuselage_applied_loads.csv")
    cases = {}
    for r in rows:
        cases.setdefault(r["Case ID"], []).append(r)
    assert cases, name
    for case_id, case in cases.items():
        assert sum(r["Station"] == ap.WING_REACTION_LABEL for r in case) == 1, (name, case_id)
        fz = [float(next(v for k, v in r.items() if k.startswith("Fz"))) for r in case]
        assert abs(math.fsum(fz)) < 0.06 * len(fz) + 1.0, (name, case_id, math.fsum(fz))


# --------------------------------------------------------------------------- #
# #517 -- the fin root table of a T-tail is the fin's own loads
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", ["atr42_300", "concept_regional_jet"])
def test_a_t_tail_s_fin_root_table_is_not_called_what_the_root_carries(name):
    """The table leaves the tip set out (design note 51 D-51.10): 1,116,809 lb-in for the
    ATR's VT-30 against 1,772,483 with it. Its note says so and points to the value that
    includes it; the paragraph no longer says the table 'below' includes the tip set."""
    doc = _document(name)
    tex = _unwrapped(render_oracle_document(doc))
    assert "they are not what the root attachment carries" in tex
    assert "the numbers below include the tip set" not in tex
    assert "can differ in sign for one condition" in tex
    # the old sentence stays true of the horizontal tail, and is on it alone
    assert tex.count("the structure carries at its root attachment") == 1, name


def test_a_conventional_tail_keeps_the_root_sentence_on_both_surfaces():
    tex = _unwrapped(render_oracle_document(_document("ga6_normal")))
    assert tex.count("the structure carries at its root attachment") == 2
    assert "they are not what the root attachment carries" not in tex


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
