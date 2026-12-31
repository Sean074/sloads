"""One case id states one regulation paragraph in every delivered file (#511).

A case states the paragraph its load type holds for the project's certification basis
(#498; design note 90 Q4): ``case_ids.stated_paragraph``, written by
``GoverningTable.stamp``. The whole-program review of 0.13.0 found the engine-out load
cases of the Part 25 example citing Part 23 in one file and Part 25 in the case index,
and every case comment of its deck citing 14 CFR 23.303. The checks read the delivered
text, never the function that writes it.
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
from sloads import io
from sloads.export.balanced_deck import balanced_deck
from sloads.export.deck_format import basis_sentence
from sloads.export.lra_model import lra_model_bdf
from sloads.models.report import default_spec
from sloads.report.methods import methods_statement
from sloads.report.oracle_content import build_oracle_document
from sloads.report.package_data import data_files

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = ["ga6_normal", "baron_58", "atr42_300", "concept_regional_jet", "concept_heavy"]


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def _tables(name: str):
    """``{file name: [row dict]}`` for the package's data files that name a case id."""
    doc = build_oracle_document(_project(name), default_spec())
    out = {}
    for f in data_files(doc):
        body = "\n".join(ln for ln in f.content.splitlines() if not ln.startswith("#"))
        rows = list(csv.DictReader(_io.StringIO(body)))
        if rows and "ID" in rows[0] and "FAR" in rows[0]:
            out[f.name] = rows
    return out


@pytest.mark.parametrize("name", _EXAMPLES)
def test_every_file_states_the_case_index_s_paragraph_for_a_case_id(name):
    """The case index is the stamped paragraph. Every other file of the package that
    prints a case id beside a paragraph prints that one."""
    tables = _tables(name)
    index = {r["ID"]: r["FAR"] for r in tables["data/case_index.csv"]}
    assert index, name
    wrong = sorted({(fname, r["ID"], r["FAR"], index[r["ID"]])
                    for fname, rows in tables.items() for r in rows
                    if r["ID"] in index and r["FAR"] != index[r["ID"]]})
    assert not wrong, wrong[:10]


def test_the_part_25_engine_out_cases_state_part_25():
    """``atr42_300``: VT-30 to VT-35 are 25.367 cases in ``one_engine_out.csv``. Before
    #511 the six rows said 23.367 beside a case index that said 25.367."""
    rows = {r["ID"]: r["FAR"] for r in _tables("atr42_300")["data/load_cases/one_engine_out.csv"]}
    assert {rows[f"VT-{n}"] for n in (30, 33)} == {"25.367(a)(2)"}
    assert {rows[f"VT-{n}"] for n in (31, 34)} == {"25.367(a)(1)"}
    assert {rows[f"VT-{n}"] for n in (32, 35)} == {"25.367"}


@pytest.mark.parametrize("name, paragraph, other", [
    ("atr42_300", "25.303", "23.303"),
    ("concept_regional_jet", "25.303", "23.303"),
    ("ga6_normal", "23.303", "25.303"),
])
def test_the_deck_s_factor_sentence_cites_the_basis_s_paragraph(name, paragraph, other):
    """Each case comment that states the factor not applied cites the paragraph of the
    project's basis; 120 comments of the ATR's LRA deck cited 23.303."""
    project = _project(name)
    assert project.is_part25 == (paragraph == "25.303")
    for deck in (lra_model_bdf(project), balanced_deck(project)):
        prose = " ".join(ln.lstrip("$ ").strip() for ln in deck.splitlines())
        cited = re.findall(r"The 14 CFR (2[35]\.303) safety factor SF=", prose)
        assert len(cited) > 10 and set(cited) == {paragraph}, (name, set(cited))
        assert f"14 CFR {other}" not in prose, name


def test_the_sentence_itself_follows_the_basis():
    assert "14 CFR 25.303" in basis_sentence(1.5, part25=True, ultimate=False)
    assert "14 CFR 23.303" in basis_sentence(1.5, part25=False, ultimate=False)


def test_the_methods_statement_cites_the_basis_s_paragraphs():
    """The stamp every file and deck carries names the factor paragraph and the
    ultimate engine-failure paragraph of the project's basis."""
    part25 = methods_statement(_project("atr42_300"))
    assert "14 CFR 25.303" in part25 and "23.303" not in part25
    assert "25.367(a)(2)" in part25 and "23.367(a)(2)" not in part25
    part23 = methods_statement(_project("ga6_normal"))
    assert "14 CFR 23.303" in part23 and "23.367(a)(2)" in part23


#: The package and deck channels: a file here prints the stamped paragraph.
_CHANNELS = ["sloads/report/render.py", "sloads/report/applied.py",
             "sloads/report/tables.py", "sloads/report/package_data.py",
             "sloads/export"]


def test_no_package_or_deck_renderer_reads_a_condition_s_own_paragraph():
    """Guard: in the package and deck channels ``.far_reference`` is read only off a
    case reference (``case_ref`` or a name bound to one, ``ref``). A condition's own
    citation is the Part 23 method's and goes through ``case_ids.stated_paragraph``."""
    files = []
    for entry in _CHANNELS:
        path = os.path.join(_ROOT, entry)
        if os.path.isdir(path):
            files += [os.path.join(path, f) for f in sorted(os.listdir(path)) if f.endswith(".py")]
        else:
            files.append(path)
    found = []
    for path in files:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and node.attr == "far_reference"
                    and isinstance(node.ctx, ast.Load)):
                owner = node.value
                name = (owner.attr if isinstance(owner, ast.Attribute)
                        else owner.id if isinstance(owner, ast.Name) else "")
                if name not in ("case_ref", "ref"):
                    found.append(f"{os.path.relpath(path, _ROOT)}:{node.lineno}")
    assert not found, found


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
