"""The oracle GUI's **Load Types** page: the table every safety factor is read from.

Design note 90 (#497). Table 1 is the input: every analysis case type the
program calculates, the paragraph it addresses on each certification basis and
its safety factor. A project may edit a factor, with a stated basis, and
nothing else: the list is the program's. Table 2 is the output: this project's
load conditions, each with its load type and the factor read from table 1.

Nothing is decided here. The rows are ``sloads.report.tables.load_type_rows``
and ``case_index_rows``; the edit is ``sloads.safety_factors.set_override``,
which refuses a factor that is not positive or an edit without a basis.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app_shell.components import active_project, active_system
from app_shell.widget_keys import widget_key
from sloads import workflow as wf
from sloads.report import tables as rt
from sloads.report.content import component_loads
from sloads.report.render import format_value
from sloads.safety_factors import GoverningTable, clear_override, set_override
from sloads.units import DIMENSIONLESS_FORMAT
from sloads.validation import consistency_warnings

#: The page's key and label, owned in ``workflow.NON_STEP_PAGES``.
PAGE_KEY = "load_types"
PAGE_TITLE = wf.non_step_page(PAGE_KEY).title

_TABLE_1 = ["Load type", "Component", "Part 23", "Part 25", "SF", "Derived SF", "Status"]
_TABLE_2 = ["ID", "Component", "Condition", "Load type", "Run", "CG", "SF"]


def _edit_block(project) -> None:
    st.subheader("Edit a safety factor")
    st.caption(
        "The edit applies to every condition of the load type. It changes the "
        "factor stated beside the loads and no load: every load stays LIMIT. "
        "An edit must state its basis, and it is marked in the report, the "
        "case index and every stamped file.")
    table = GoverningTable.for_project(project)
    keys = [r.key for r in table.rows]
    key = st.selectbox("Load type", keys, key=widget_key("load_types_pick"))
    row = table.row(key)
    st.caption(f"{row.far_reference}. The regulation requires "
               f"{format_value(row.derived_factor)}; this project states "
               f"{format_value(row.factor)}.")
    factor = st.number_input("Safety factor", value=float(row.factor), min_value=0.0,
                             step=0.01, format=DIMENSIONLESS_FORMAT,
                             key=widget_key(f"load_types_factor_{key}"))
    basis = st.text_input("Basis", value=row.basis if row.is_override else "",
                          key=widget_key(f"load_types_basis_{key}"))
    apply, clear = st.columns(2)
    if apply.button("Apply the edit", key=widget_key("load_types_apply")):
        try:
            set_override(project, key, factor, basis)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.rerun()
    if clear.button("Return to the regulation's factor",
                    key=widget_key("load_types_clear"), disabled=not row.is_override):
        clear_override(project, key)
        st.rerun()


def render_load_types_page() -> None:
    """The page. Nothing is computed here that the calc package does not own."""
    project = active_project()
    st.title(PAGE_TITLE)
    st.caption(
        "Every analysis case type sloads calculates, the regulation it "
        "addresses and the safety factor it requires. Part 23 is the baseline: "
        "N/A under Part 23 is a case that exists only for Part 25, and a blank "
        "under Part 25 means no Part 25 paragraph is assigned yet. More cases "
        "are calculated than are delivered; a load type holds for both.")
    st.subheader("Table 1: load types")
    rows = rt.load_type_rows(project)
    st.dataframe(pd.DataFrame(rows)[_TABLE_1], hide_index=True, width="stretch")
    edited = [r for r in rows if r["Status"] != "derived"]
    if edited:
        st.warning(f"{len(edited)} load type(s) carry an edited factor: "
                   + ", ".join(f"{r['Load type']} = {r['SF']}" for r in edited))
    _edit_block(project)
    for warning in consistency_warnings(project):
        # The edit's own warnings, shown where the edit is made: below the
        # regulation's value, and again below 1.0 (design note 90 D-90.4).
        if warning.code.startswith("safety_factor"):
            st.warning(warning.message.render(active_system()))
    st.divider()
    st.subheader("Table 2: this project's load conditions")
    st.caption("Each load condition with the load type it reads its factor "
               "from. Run is the flight point a pick was taken at. The issue "
               "package's case index is the full list, with the engine mount, "
               "landing gear and airplane cases.")
    if not st.checkbox("Calculate and show the load conditions",
                       key=widget_key("load_types_show_conditions")):
        return
    with st.spinner("Calculating the load conditions"):
        loads = component_loads(project)
        conditions = rt.case_index_rows_from(
            loads.wing, loads.body, loads.tail, loads.control, loads.critical)
    if not conditions:
        st.info("This project's inputs produce no load condition yet.")
        return
    st.dataframe(pd.DataFrame(conditions)[_TABLE_2], hide_index=True, width="stretch")


__all__ = ["PAGE_KEY", "PAGE_TITLE", "render_load_types_page"]
