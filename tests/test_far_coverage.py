"""The FAR 23 Subpart C coverage matrix (Step G8.4).

This is the section of the summary report that tells a reviewer what is
**missing**, so its failure mode is silence: a regulation that quietly falls out
of the table, or a real gap classified as something harmless. The tests below
pin exactly that.

Reference for the static table: `docs/10_standard/PROGRAM_SPEC.md` (per-module
FAR conditions) cross-read with the FAA User's Guide Table 2.2.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401  (module registration)
from sloads import io
from sloads.registry import run_all_modules
from sloads.report.coverage import (
    COVERED,
    FAR23_SUBPART_C,
    NOT_ANALYSED,
    NOT_APPLICABLE,
    OUT_OF_SCOPE,
    coverage_matrix,
    coverage_summary,
)

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


def _run(path):
    project = io.load_project(path)
    refs = [c.far_reference for mr in run_all_modules(project) for c in mr.conditions]
    return project, refs, coverage_matrix(project, refs)


def test_every_regulation_is_classified_exactly_once():
    """No regulation is silently dropped, and none is double-counted."""
    _, _, rows = _run(_GA)
    assert len(rows) == len(FAR23_SUBPART_C)
    fars = [r.far for r in rows]
    assert len(set(fars)) == len(fars), "duplicate regulation row"
    assert set(fars) == {reg.far for reg in FAR23_SUBPART_C}
    assert all(r.status in (COVERED, NOT_APPLICABLE, NOT_ANALYSED, OUT_OF_SCOPE) for r in rows)


def test_every_absent_row_carries_a_reason():
    """'Absent' without a reason is unreviewable — the analyst cannot tell a
    conclusion from an omission."""
    _, _, rows = _run(_GA)
    for r in rows:
        if r.status != COVERED:
            assert r.reason.strip(), f"{r.far} is {r.status} with no reason"


def test_ga_fixture_covers_the_core_flight_and_ground_regulations():
    _, _, rows = _run(_GA)
    covered = {r.far for r in rows if r.status == COVERED}
    # The conditions the Appendix A oracle locks: envelope, speeds, load factors,
    # tail balancing/manoeuvre/gust, engine torque, and the landing cases.
    for far in ("23.301", "23.331", "23.333", "23.335", "23.337", "23.421",
                "23.423", "23.425", "23.427", "23.441", "23.443",
                "23.361", "23.363", "23.479", "23.481", "23.483", "23.485", "23.493"):
        assert far in covered, f"{far} should be covered by the GA fixture"


def test_combined_citations_credit_every_regulation_they_name():
    """``flight_envelope`` cites ``23.333/23.337/23.341/23.345/23.421`` in one
    string. A prefix test against the whole string would credit only 23.333 and
    report the other four as gaps despite their having been analysed."""
    _, refs, rows = _run(_GA)
    assert any("/" in (r or "") for r in refs), "fixture no longer exercises a combined citation"
    covered = {r.far for r in rows if r.status == COVERED}
    assert {"23.333", "23.337", "23.341", "23.345", "23.421"} <= covered


def test_out_of_scope_rows_are_never_reported_as_gaps():
    """A regulation no module implements is a permanent boundary of the tool, not
    a gap in this run — misclassifying it buries the real gaps."""
    _, _, rows = _run(_GA)
    out = [r for r in rows if r.status == OUT_OF_SCOPE]
    assert out, "expected some out-of-scope regulations (water loads, jacking, ...)"
    assert not any(r.is_gap for r in out)
    assert all(not r.module for r in out), "an out-of-scope row must name no module"
    # A representative sample the suite genuinely does not do.
    fars = {r.far for r in out}
    assert {"23.521", "23.507", "23.509", "23.562"} <= fars


def test_every_in_suite_row_is_cited_by_some_shipped_fixture():
    """A row credited to a module that never cites it states a rule as addressed
    that is not (#468: 23.393 was credited to ``taildist``, which computes no
    load parallel to the hinge line). #469 emptied the pending list this test
    held: five general paragraphs are credited through the rows their text
    names, and 23.407 left the suite."""
    import glob

    cited = set()
    for path in sorted(glob.glob(os.path.join(_EXAMPLES, "*.project.json"))):
        _, _, rows = _run(path)
        cited |= {r.far for r in rows if r.status == COVERED}
    never = {reg.far for reg in FAR23_SUBPART_C if reg.in_suite} - cited
    assert not never, f"in-suite rows no shipped fixture covers: {sorted(never)}"


#: The rulings of #469, each read from the paragraph's text as captured in
#: reference/14CFR_23_general_paragraphs.md (14 CFR, 2016-01-01 edition).
_THROUGH = {
    # 23.321 is not in the captured text: its carriers are #529 item 24's
    # ruling, the envelope and its factors (the balanced V-n conditions that
    # cite 23.321 by name are not among the report's sections).
    "23.321": {"23.333", "23.337", "23.341"},
    "23.347": {"23.349", "23.351"},           # (a): "the ... conditions of §§ 23.349 and 23.351"
    "23.351": {"23.441", "23.443"},           # "§§ 23.441 through 23.445"; 23.445 out of suite
    "23.391": {"23.409", "23.421", "23.423", "23.425", "23.427",
               "23.441", "23.443", "23.455", "23.457"},  # "§§ 23.397 through 23.459", in suite
    "23.471": {"23.473", "23.479", "23.481", "23.483", "23.485",
               "23.493", "23.499"},           # "The limit ground loads specified in this subpart"
    "23.477": {"23.479", "23.481", "23.483"},  # "Sections 23.479 through 23.483"
}


def test_the_general_paragraphs_are_credited_through_the_rows_their_text_names():
    by_far = {reg.far: reg for reg in FAR23_SUBPART_C}
    assert {f: set(by_far[f].through) for f in _THROUGH} == _THROUGH
    assert {reg.far for reg in FAR23_SUBPART_C if reg.through} == set(_THROUGH)


def test_a_through_row_names_in_suite_rows_of_the_table_and_no_cycle():
    """A carrier outside the table or the suite could never cover the row, and a
    cycle would recurse without end."""
    by_far = {reg.far: reg for reg in FAR23_SUBPART_C}

    def walk(far, seen):
        for f in by_far[far].through:
            assert f in by_far, f"{far} is credited through {f}, which has no row"
            assert by_far[f].in_suite, f"{far} is credited through {f}, outside the suite"
            assert f not in seen, f"cycle through {f}"
            walk(f, seen | {f})

    for reg in FAR23_SUBPART_C:
        walk(reg.far, {reg.far})


def test_a_general_paragraph_is_covered_when_a_carrier_is_and_says_through_which():
    _, _, rows = _run(_GA)
    row = next(r for r in rows if r.far == "23.351")
    assert row.status == COVERED and row.case_count == 0
    assert "through 23.441, 23.443" in row.reason


def test_a_general_paragraph_reaches_its_carriers_through_another_general_paragraph():
    """23.347 names 23.351, which cites nothing itself: a run with only a fin
    condition covers both."""
    project = io.load_project(_GA)
    rows = {r.far: r for r in coverage_matrix(project, ["23.441(a)(1)"])}
    assert rows["23.351"].status == COVERED
    assert rows["23.347"].status == COVERED and "23.351" in rows["23.347"].reason


def test_a_general_paragraph_whose_carriers_are_absent_is_a_gap_naming_them():
    """Its gap is one inputs can close: the carriers' own rows say which."""
    project = io.load_project(_GA)
    rows = {r.far: r for r in coverage_matrix(project, [])}
    row = rows["23.477"]
    assert row.status == NOT_ANALYSED
    assert "23.479, 23.481, 23.483" in row.reason


def test_trim_tab_effects_are_out_of_scope_with_their_reason():
    """23.407 applies "only where the surface loads are limited by maximum pilot
    effort", which is 23.397, and 23.397 is outside the suite."""
    _, _, rows = _run(_GA)
    row = next(r for r in rows if r.far == "23.407")
    assert row.status == OUT_OF_SCOPE and not row.module
    assert "pilot effort" in row.reason and "23.397" in row.reason


def test_the_hinge_line_load_is_out_of_scope_with_its_reason():
    _, _, rows = _run(_GA)
    row = next(r for r in rows if r.far == "23.393")
    assert row.status == OUT_OF_SCOPE and not row.module
    assert "hinge line" in row.reason


def test_gap_list_is_short_enough_to_be_read():
    """The section fails at its job if the gap list is 25 rows of noise."""
    _, _, rows = _run(_GA)
    gaps = [r for r in rows if r.is_gap]
    # Since #469 the complete GA fixture lists no gap: every one it listed was a
    # general paragraph no input could close.
    assert gaps == [], [r.far for r in gaps]
    # A run that produced nothing lists every in-suite row; each must still name
    # the module that would close it.
    project = io.load_project(_GA)
    empty = [r for r in coverage_matrix(project, []) if r.is_gap]
    assert empty and all(r.module for r in empty), \
        "a gap must name the module that would close it"


def test_turboprop_only_conditions_are_not_applicable_to_a_piston_single():
    project, _, rows = _run(_GA)
    assert not project.is_concept
    by_far = {r.far: r for r in rows}
    for far in ("23.367", "23.371"):
        assert by_far[far].status == NOT_APPLICABLE, (far, by_far[far])
    # 23.367 is *engine failure*, so on a single the governing reason is that there
    # is no second engine to fail — reported ahead of the turboprop reason, which
    # would also apply. 23.371(b)'s rotor gyroscopic case is turboprop-specific.
    assert "single-engine" in by_far["23.367"].reason.lower()
    assert "turboprop" in by_far["23.371"].reason.lower()


def test_unflapped_airplane_marks_the_flap_conditions_not_applicable():
    """23.345 / 23.457 are an engineering conclusion on an unflapped wing, not a gap."""
    project = io.load_project(_GA)
    project.flap_loads = None
    if project.aero_coeffs is not None:
        project.aero_coeffs.flaps_down = None
    if project.speeds is not None:
        project.speeds.vf = None
    rows = {r.far: r for r in coverage_matrix(project, [])}
    for far in ("23.345", "23.457"):
        assert rows[far].status == NOT_APPLICABLE, (far, rows[far])
        assert "flap" in rows[far].reason.lower()


def test_summary_counts_add_up():
    _, _, rows = _run(_GA)
    summary = coverage_summary(rows)
    assert sum(summary.values()) == len(rows)
    assert summary[COVERED] > 0


# --------------------------------------------------------------------------- #
# #529 items 24 and 25: the table as the report builds it
# --------------------------------------------------------------------------- #
_ATR = os.path.join(_EXAMPLES, "atr42_300.project.json")
_BARON = os.path.join(_EXAMPLES, "baron_58.project.json")


def _report_rows(project):
    """The coverage rows as the oracle report builds them: on the sections' run,
    with the refusals that run recorded."""
    from sloads.models.report import ReportSpec
    from sloads.report import front_sections as fs
    from sloads.report import oracle_content as oc

    results = oc.run_sections(project, ReportSpec())
    table, headline = fs.coverage_table(
        project, [r for r in results.values() if r is not None], results.refused)
    return {row[0]: row for row in table.rows}, headline


def test_23_321_is_covered_through_the_envelope_in_the_report():
    """The report's sections do not include the balanced V-n conditions that cite
    23.321 by name; the general paragraph is credited through the envelope and
    its factors, never "NOT ANALYSED ... check its inputs" (#529 item 24)."""
    rows, _ = _report_rows(io.load_project(_ATR))
    assert rows["23.321"][3] == "covered", rows["23.321"]
    assert "23.333" in rows["23.321"][5]


def test_the_cases_column_counts_cases_not_result_blocks():
    """ATR's six 23.367 fin cases VT-30 to VT-35 are each emitted twice (load
    and history); the column counts six (#529 item 24)."""
    rows, _ = _report_rows(io.load_project(_ATR))
    assert rows["23.367"][4] == "6", rows["23.367"]
    # The same counting in the pure function: two blocks of one case are one.
    project = io.load_project(_GA)
    by_far = {r.far: r for r in coverage_matrix(
        project, ["23.441", "23.441", "23.441"], case_ids=["VT-01", "VT-01", None])}
    assert by_far["23.441"].case_count == 2


def test_a_refused_module_is_not_analysed_with_its_refusal(tmp_path):
    """A Baron with a zero rudder travel time: one_engine_out refuses it, and
    the 23.367 row says so rather than "not applicable: no turbopropeller
    engine", which would call a refusal an engineering conclusion (#529 item 25)."""
    import json

    data = json.loads(open(_BARON, encoding="utf-8").read())
    data["one_engine_out"]["rudder_travel_time_s"] = 0
    path = tmp_path / "baron_rtt0.project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    rows, headline = _report_rows(io.load_project(str(path)))
    row = rows["23.367"]
    assert row[3] == "NOT ANALYSED", row
    assert "refused" in row[5] and "rudder_travel_time_s" in row[5], row
    assert "turbopropeller" not in row[5]
    assert "refused" in headline
    # The unmodified airplane runs its engine-failure cases.
    rows, _ = _report_rows(io.load_project(_BARON))
    assert rows["23.367"][3] == "covered"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
