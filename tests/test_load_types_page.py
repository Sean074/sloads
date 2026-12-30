"""The Load Types page (design note 90 Q5, #497) and the one edit it makes."""

from __future__ import annotations

import os
import sys

import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sloads.modules  # noqa: F401, E402
from helpers import APPTEST_TIMEOUT_S  # noqa: E402
from sloads import io, load_types  # noqa: E402
from sloads import workflow as wf  # noqa: E402
from sloads.safety_factors import (  # noqa: E402
    GoverningTable,
    UnknownLoadType,
    clear_override,
    set_override,
)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_GA = os.path.join(_ROOT, "examples", "ga6_normal.project.json")

_SCRIPT = """
from oracle_app.load_types import render_load_types_page
render_load_types_page()
"""


def _render(project) -> AppTest:
    at = AppTest.from_string(_SCRIPT, default_timeout=APPTEST_TIMEOUT_S)
    at.session_state["project"] = project
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _press(at: AppTest, label: str) -> None:
    next(b for b in at.button if b.label == label).click().run()


def test_the_page_is_a_declared_non_step_page():
    page = wf.non_step_page("load_types")
    assert page.title == "Load Types" and "load_types" in wf.gui_pages()


def test_the_page_shows_every_load_type_and_no_edit_on_a_shipped_airplane():
    at = _render(io.load_project(_GA))
    table = at.dataframe[0].value
    assert list(table["Load type"]) == [t.key for t in load_types.LOAD_TYPES]
    assert set(table["Status"]) == {"derived"}
    assert not at.warning and not at.error


def test_an_edit_is_applied_to_the_project_and_marked():
    at = _render(io.load_project(_GA))
    at.selectbox[0].set_value("PLAA").run()
    at.number_input[0].set_value(1.25).run()
    at.text_input[0].set_value("Agreed with the authority.").run()
    _press(at, "Apply the edit")
    assert not at.exception and not at.error
    held = at.session_state["project"].safety_factors.overrides
    assert [(o.load_type, o.factor, o.basis) for o in held] == [
        ("PLAA", 1.25, "Agreed with the authority.")]
    assert any("PLAA = 1.250" in w.value for w in at.warning)


def test_an_edit_without_a_basis_is_refused_on_the_page():
    at = _render(io.load_project(_GA))
    at.selectbox[0].set_value("PLAA").run()
    at.number_input[0].set_value(1.25).run()
    _press(at, "Apply the edit")
    assert any("give a basis for 'PLAA'" in e.value for e in at.error)
    assert at.session_state["project"].safety_factors is None


def test_the_one_writer_refuses_what_is_not_an_edit():
    """G-90.6, at the owner: by name, and nothing is written."""
    project = io.load_project(_GA)
    with pytest.raises(UnknownLoadType, match="'PXAA'"):
        set_override(project, "PXAA", 1.25, "b")
    for bad in (0.0, -1.5, float("nan"), True, "1.5"):
        with pytest.raises(ValueError, match="positive number"):
            set_override(project, "PLAA", bad, "b")
    with pytest.raises(ValueError, match="give a basis for 'PLAA'"):
        set_override(project, "PLAA", 1.25, "  ")
    assert project.safety_factors is None


def test_an_edit_replaces_its_own_row_and_clearing_returns_the_regulation():
    project = io.load_project(_GA)
    set_override(project, "PLAA", 1.25, "first")
    set_override(project, "PHAA", 1.75, "house")
    set_override(project, "PLAA", 1.23, "second")
    assert [(o.load_type, o.factor) for o in project.safety_factors.overrides] == [
        ("PHAA", 1.75), ("PLAA", 1.23)]                    # the register's order
    assert GoverningTable.for_project(project).row("PLAA").factor == 1.23
    clear_override(project, "PLAA")
    clear_override(project, "PHAA")
    assert project.safety_factors is None
    assert "safety_factors" not in io.project_to_dict(project)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))


def test_table_2_is_calculated_on_request_and_states_an_edit():
    """D-90.11: the page shows table 2, with the factor an edit gives it
    (#497 review: it read a persisted slice no front end writes)."""
    project = io.load_project(_GA)
    set_override(project, "PHAA", 1.75, "Agreed with the authority.")
    at = _render(project)
    assert len(at.dataframe) == 1
    at.checkbox[0].check().run()
    assert not at.exception, [e.message for e in at.exception]
    table = at.dataframe[1].value
    assert {"ID", "Load type", "SF"} <= set(table.columns)
    phaa = table[table["Load type"] == "PHAA"]
    assert len(phaa) and set(phaa["SF"]) == {"1.750"}
    assert set(table[table["Load type"] == "PLAA"]["SF"]) == {"1.500"}


def test_a_low_factor_warns_on_the_page_it_is_entered_on():
    """D-90.4: below the regulation's value warns, below 1.0 warns again."""
    project = io.load_project(_GA)
    set_override(project, "PHAA", 0.9, "A sensitivity study.")
    def low(at):
        return [w.value for w in at.warning if "below" in w.value]

    assert len(low(_render(project))) == 2
    set_override(project, "PHAA", 1.25, "Agreed with the authority.")
    assert len(low(_render(project))) == 1
    set_override(project, "PHAA", 1.75, "Agreed with the authority.")
    assert not low(_render(project))

