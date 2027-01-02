"""Report notes that state a count or a sum of the rows printed (#529 items 26, 27).

A note beside a table is read as a statement about that table's rows; these
tests hold each one to the rows the table prints.
"""

import os

import pytest

from sloads import io
from sloads.models.report import ReportSpec
from sloads.report import oracle_content as oc
from sloads.report import oracle_sections as osec
from sloads.units import UnitSystem

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


def _project(name):
    return io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))


@pytest.mark.parametrize("name, unsym, source", [
    ("atr42_300", "HT-09", "HT-08"),   # -12413 + 2833 = -9580 (HT-08), total -8622
    ("ga6_normal", "HT-09", "HT-03"),  # -54 + -1346 = -1401 (HT-03), total -1204
])
def test_the_unsymmetrical_rows_split_is_named_as_its_sources(name, unsym, source):
    """Item 26: the unsymmetrical case carries its governing symmetric case's
    quarter- and half-chord loads, so "they sum to the total" is false for its
    row; the row names the case the split is of, and the note says so."""
    table = osec._tail_summary_table(_project(name), "htail", UnitSystem.IMPERIAL)
    rows = {r[0]: r for r in table.rows}
    assert rows[unsym][2:4] == [f"{v} (of {source})" for v in rows[source][2:4]]
    assert f"{unsym} takes {source}'s split" in table.note
    # Every row not marked is one whose two columns do sum to its total.
    for row in table.rows:
        if "(of " in row[2]:
            continue
        total, aoa, camber = (float(v) for v in row[1:4])
        assert abs(aoa + camber - total) <= 1.0, row


def test_a_table_with_no_borrowed_split_keeps_the_plain_sentence():
    table = osec._tail_summary_table(_project("atr42_300"), "vtail", UnitSystem.IMPERIAL)
    assert not any("(of " in r[2] for r in table.rows)
    assert "The angle-of-attack and camber loads sum to the total." in table.note


@pytest.mark.parametrize("name, words", [
    ("ga6_normal", "Two of the six conditions"),     # F-01..F-04 and HT-03, HT-05
    ("atr42_300", "Two of the ten conditions"),      # F-01..F-04, F-50..F-53, two pull-ups
])
def test_the_fuselage_summary_counts_the_conditions_it_prints(name, words):
    """Item 27: the sentence said "two of the seven" (the manual's page 198)
    where ga6 prints six."""
    project = _project(name)
    spec = ReportSpec()
    results = oc.run_sections(project, spec)
    plan = oc.section_plan(project, spec, results=results)
    section = osec._body_critical(project, results, system=UnitSystem.IMPERIAL, plan=plan)
    assert any(words in b for b in section.body), section.body[:2]
    assert not any("of the seven" in b for b in section.body)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
