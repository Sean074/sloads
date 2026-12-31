"""An edited safety factor is the one every report table and deck sentence states (#528).

The report's two engine-out tables printed ``VtailCase.load_case.safety_factor``, which
ONENGOUT minted from the regulation and the governing table never stamped: with ENGINE
FAILURE VC edited to 1.25 on ``atr42_300`` four rows of ``report.tex`` stated VT-30 and
VT-33 at 1.000 beside a case index that stated 1.250. Fixed sentences stated "the 14 CFR
23.303 factor of 1.5" whatever the table held. Gate G-90.5 tried one load type.
"""

from __future__ import annotations

import ast
import csv
import functools
import io as _io
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io, load_types
from sloads.export.deck_format import basis_sentence
from sloads.export.lra_model import lra_model_bdf
from sloads.models.report import default_spec
from sloads.report import oracle_latex
from sloads.report.oracle_content import build_oracle_document
from sloads.safety_factors import set_override, table_for
from sloads.units import format_value

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BASIS = "Agreed with the authority."
_VC = load_types.ENGINE_FAILURE["mechanical"]


def _atr():
    return io.load_project(os.path.join(_ROOT, "examples", "atr42_300.project.json"))


def _tables(sections):
    for section in sections:
        yield from section.tables
        yield from _tables(section.subsections)


def _index(doc):
    text = next(f.content for f in doc.data if f.name == "data/case_index.csv")
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    return list(csv.DictReader(_io.StringIO(body)))


@functools.lru_cache(maxsize=None)
def _engine_failure_edited():
    project = _atr()
    set_override(project, _VC, 1.25, _BASIS)
    doc = build_oracle_document(project, default_spec(), fingerprint="test",
                                fingerprint_version=1)
    return project, doc, oracle_latex.render_oracle_document(doc)


def test_every_vt30_row_of_the_report_states_the_edited_factor():
    _project, doc, tex = _engine_failure_edited()
    rows = [[cell.strip() for cell in ln.rstrip("\\* ").split("&")]
            for ln in tex.splitlines() if ln.lstrip().startswith("VT-30 &")]
    with_factor = [r for r in rows if "1.250" in r]
    assert len(with_factor) >= 6, with_factor
    assert not [r for r in rows if "1.000" in r], "a VT-30 row states the regulation's factor"
    for title in ("Load cases assessed",
                  "Critical one-engine-inoperative fin loads (LIMIT)"):
        tables = [t for t in _tables(doc.sections) if t.title == title]
        assert tables, title
        stated = {row[0]: row[t.columns.index("SF")] for t in tables for row in t.rows}
        assert stated["VT-30"] == stated["VT-33"] == "1.250", (title, stated)
        assert stated["VT-31"] == "1.500", (title, stated)        # the fuel-flow case: untouched


def test_the_deck_states_an_entered_factor_as_entered():
    project, _doc, _tex = _engine_failure_edited()
    set_override(project, "PHAA", 1.25, _BASIS)
    prose = " ".join(ln[1:].strip() for ln in lra_model_bdf(project).splitlines()
                     if ln.startswith("$"))
    assert "Loads are LIMIT. The entered safety factor SF=1.25 (an edit of the" in prose
    assert "Loads are ULTIMATE as the regulation prescribes them. The entered safety " \
           "factor SF=1.25 is NOT applied here." in prose
    assert not re.search(r"The 14 CFR 2[35]\.303 safety factor SF=1\.25", prose)
    # Unedited, the sentences are the ones every other deck carries.
    assert "14 CFR 23.303 safety factor SF=1.5" in basis_sentence(
        1.5, part25=False, ultimate=False)


@pytest.mark.slow
def test_every_load_type_edited_reaches_every_table_that_states_a_factor():
    """G-90.5 over the whole register: each load type takes a factor of its own,
    and every report table with a case id and an ``SF`` column states the case
    index's factor for that id, which is its load type's."""
    project = _atr()
    edits = {key: round(1.01 + 0.01 * i, 2) for i, key in enumerate(load_types.KEYS)}
    for key, factor in edits.items():
        set_override(project, key, factor, _BASIS)
    doc = build_oracle_document(project, default_spec(), fingerprint="test",
                                fingerprint_version=1)
    index = [r for r in _index(doc) if r["SF"] != "N/A"]
    assert len(index) > 100
    for row in index:
        assert float(row["SF"]) == edits[row["Load type"]], row["ID"]
    stated = {r["ID"]: format_value(float(r["SF"])) for r in index}
    checked = 0
    for table in _tables(doc.sections):
        if "SF" not in table.columns:
            continue
        ids = [i for i, name in enumerate(table.columns) if name in ("Case", "Case ID", "ID")]
        if not ids:
            continue
        sf = table.columns.index("SF")
        for row in table.rows:
            if row[ids[0]] in stated and row[sf] not in ("", "--", "N/A"):
                assert row[sf] == stated[row[ids[0]]], (table.title, row[ids[0]], row[sf])
                checked += 1
    assert checked > 100, checked
    assert table_for(project).row(_VC).factor == edits[_VC]


#: A factor written as a number inside a sentence.
_LITERAL_FACTOR = re.compile(
    r"SF ?= ?1\.[05]\b|SF 1\.[05]\b|factor of 1\.[05]\b|carries 1\.[05]\b|factor is 1\.0\b")


@pytest.mark.parametrize("folder", ["report", "export", "modules"])
def test_no_delivered_sentence_states_a_factor_as_a_literal(folder):
    """Docstrings may explain the regulation; a string that reaches a file may
    not carry a factor of its own, because the governing table owns it."""
    offenders = []
    for root, _dirs, files in os.walk(os.path.join(_ROOT, "sloads", folder)):
        for file in sorted(files):
            if not file.endswith(".py"):
                continue
            path = os.path.join(root, file)
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            docstrings = {
                id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef))
                and node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)}
            for node in ast.walk(tree):
                if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and id(node) not in docstrings
                        and _LITERAL_FACTOR.search(node.value)):
                    offenders.append(f"{os.path.relpath(path, _ROOT)}:{node.lineno}")
    assert not offenders, offenders


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
