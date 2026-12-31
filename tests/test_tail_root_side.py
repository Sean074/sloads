"""The horizontal tail's root table states the heavier half of a handed case, named (#518).

The h-tail's two root stations straddle the centreline at an equal ``|y|``, and "the
station nearest the root" was a tie list order gave to the port side. A case that loads
the halves differently (23.427, the T-tail's induced roll) stated its lighter half, with
no side named: the root shear read 19 to 71 % low on the shipped airplanes.
"""

from __future__ import annotations

import csv
import functools
import io as _io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.models.report import default_spec
from sloads.modules.tail_span import (
    ROOT_BOTH,
    ROOT_ONLY,
    ROOT_PORT,
    ROOT_STARBOARD,
    build_tail_span,
    root_cut,
    root_index,
)
from sloads.report.oracle_content import build_oracle_document
from sloads.units import format_value

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TITLE = "Horizontal tail spanwise loads at the root (LIMIT)"


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def _atr_document():
    return build_oracle_document(_project("atr42_300"), default_spec(),
                                 fingerprint="test", fingerprint_version=1)


def _tables(sections):
    for section in sections:
        yield from section.tables
        yield from _tables(section.subsections)


def _side_sums(doc, case_id):
    """``(starboard, port)`` sums of Fz over one case's strips in the package's
    applied-load file: the two halves' root shears, from the delivered rows."""
    text = next(f.content for f in doc.data if f.name == "data/htail_applied_loads.csv")
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    rows = [r for r in csv.DictReader(_io.StringIO(body)) if r["Case ID"] == case_id]
    assert rows, case_id
    y = next(k for k in rows[0] if k.startswith("Y "))
    fz = next(k for k in rows[0] if k.startswith("Fz "))
    stbd = sum(float(r[fz]) for r in rows if float(r[y]) > 0.0)
    port = sum(float(r[fz]) for r in rows if float(r[y]) < 0.0)
    return stbd, port


@pytest.mark.parametrize("case_id", ["HT-23", "HT-09", "HT-21", "HT-24"])
def test_the_report_states_the_heavier_half_of_a_handed_case(case_id):
    doc = _atr_document()
    table = next(t for t in _tables(doc.sections) if t.title == _TITLE)
    side, shear = table.columns.index("Side"), table.columns.index("Root Sn (lb)")
    row = next(r for r in table.rows if r[0] == case_id)
    stbd, port = _side_sums(doc, case_id)
    # band: not a tolerance on a result; it only rules out a symmetric case
    assert abs(stbd) != pytest.approx(abs(port), rel=0.05), "not a handed case"  # band: handedness check
    heavier, name = (stbd, ROOT_STARBOARD) if abs(stbd) > abs(port) else (port, ROOT_PORT)
    assert row[side] == name
    assert row[shear] == format_value(heavier, "lb"), (row, stbd, port)


def test_the_table_names_the_side_and_the_cut():
    table = next(t for t in _tables(_atr_document().sections) if t.title == _TITLE)
    assert table.columns[:2] == ["Case", "Side"]
    assert {r[1] for r in table.rows} == {ROOT_STARBOARD, ROOT_PORT, ROOT_BOTH}
    assert "innermost strip station of that half" in table.note
    assert "not the centreline" in table.note


def test_a_symmetric_case_states_the_station_it_always_did():
    """No symmetric root value moves: the halves agree, and the port station is kept."""
    for name in ("ga6_normal", "atr42_300"):
        for r in build_tail_span(_project(name))["htail"]:
            cut = root_cut(r)
            if cut.side != ROOT_BOTH:
                continue
            ys = [abs(st.y) for st in r.stations]
            first = ys.index(min(ys))
            assert root_index(r) == first
            other = next(i for i, st in enumerate(r.stations)
                         if i != first and abs(st.y) == ys[first])
            assert r.stations[other].sz == pytest.approx(r.stations[first].sz, rel=1e-9)


def test_the_vertical_tail_has_one_half_and_no_side():
    project = _project("atr42_300")
    assert {root_cut(r).side for r in build_tail_span(project)["vtail"]} == {ROOT_ONLY}
    table = next(t for t in _tables(_atr_document().sections)
                 if t.title == "Vertical tail spanwise loads at the root (LIMIT)")
    assert "Side" not in table.columns


def test_the_module_view_names_the_half_of_a_handed_case():
    from sloads import registry

    conditions = registry.get("tail_span")(_project("ga6_normal")).conditions
    handed = [c for c in conditions if c.case_ref and c.case_ref.case_id == "HT-09"]
    assert handed and "root values are the starboard half's" in handed[0].note
    plain = [c for c in conditions if c.case_ref and c.case_ref.case_id == "HT-01"]
    assert plain and "root values are" not in plain[0].note


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
