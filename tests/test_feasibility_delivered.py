"""The balance-feasibility flags reach the delivered report and deck (#521).

Design note 73 D-73.9 sends each flag to SELECT's condition note in the report and to
the deck as a ``$ NOTE:`` line. The flags were calculated and reached neither: the deck's
case header copied two named notes only, and no report table read them. ``atr42_300``
delivered HT-02 with the elevator 2.59 deg past its 25 deg stop and no mark.

Every assertion here reads a delivered file: ``report.tex`` and the LRA deck.
"""

from __future__ import annotations

import functools
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.export.deck_format import deck_ascii
from sloads.export.lra_model import lra_model_bdf
from sloads.feasibility import FLAG_PREFIX
from sloads.models.report import default_spec
from sloads.modules.balance import build_balanced_cases
from sloads.modules.select import default_critical
from sloads.report import oracle_latex
from sloads.report.oracle_content import build_oracle_document

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HT02 = "FEASIBILITY: elevator -27.59 deg past the 25.00 deg TE-up stop (rational balance)"


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def _report(name: str) -> str:
    doc = build_oracle_document(_project(name), default_spec(), fingerprint="test",
                                fingerprint_version=1)
    return " ".join(oracle_latex.render_oracle_document(doc).split())


@functools.lru_cache(maxsize=None)
def _deck(name: str) -> str:
    return lra_model_bdf(_project(name))


def _header(deck: str, case_id: str) -> str:
    """The ``$`` block that opens one case of the deck, as one unwrapped line."""
    lines = deck.splitlines()
    start = next(i for i, ln in enumerate(lines)
                 if ln.startswith(f"$ LRA model case {case_id} --"))
    block = []
    for ln in lines[start:]:
        if not ln.startswith("$"):
            break
        block.append(ln[1:].strip())
    return " ".join(block)


def test_the_atr_s_ht02_flag_is_in_the_report_and_under_sid_5202():
    assert _HT02 in _report("atr42_300")
    header = _header(_deck("atr42_300"), "HT-02")
    assert "SID 5202" in header
    assert f"NOTE: {_HT02}" in header
    assert any(ln.startswith("$ NOTE: FEASIBILITY:") for ln in _deck("atr42_300").splitlines())


def test_every_flagged_condition_of_the_atr_is_named_in_the_report():
    flagged = [c for c in default_critical(_project("atr42_300")).conditions if c.feasibility]
    assert len(flagged) == 9                      # #521's count on the shipped file
    report = _report("atr42_300")
    for c in flagged:
        assert f"{c.case_ref.case_id} {c.label}: {FLAG_PREFIX}" in report, c.label


@pytest.mark.parametrize("name", ["atr42_300", "ga6_normal", "baron_58",
                                  "concept_regional_jet"])
def test_every_flag_of_a_deck_case_is_under_that_case_s_header(name):
    project, deck = _project(name), _deck(name)
    seen = 0
    for case in build_balanced_cases(project):
        flags = [n for n in case.notes if n.startswith(FLAG_PREFIX)]
        if not flags or case.case_ref is None:
            continue
        marker = f"$ LRA model case {case.case_ref.case_id} --"
        if not any(ln.startswith(marker) for ln in deck.splitlines()):
            continue                              # a case the deck names beside another
        header = _header(deck, case.case_ref.case_id)
        for flag in flags:
            # The deck spells the flag in ASCII (#529 item 5: ``+/-`` for ``±``).
            assert f"NOTE: {' '.join(deck_ascii(flag).split())}" in header, (case.label, flag)
            seen += 1
    assert seen, f"{name} delivers flagged cases; none was found in its deck"


def test_an_airplane_with_no_flag_states_none():
    project = _project("concept_heavy")
    assert not any(c.feasibility for c in default_critical(project).conditions)
    # The report only: this airplane enters no body, so it has no LRA deck.
    assert "Balance feasibility" not in _report("concept_heavy")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
