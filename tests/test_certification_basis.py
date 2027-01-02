"""The certification basis is one project field with one owner (design note 80, #441).

Gates G-80.1 to G-80.7. G-80.8 (the schema) is ``tests/test_migrations.py``,
``tests/test_schema_guards.py`` and ``tests/test_data_dictionary.py``; the
Imperial digests (``tests/fixtures_imperial/digests.json``) hold every delivered
number of every fixture to the parent commit, which is G-80.1's number half.
"""

import ast
import copy
import json
import os
import sys
import warnings

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
sys.path.insert(0, _ROOT)
sys.path.insert(0, _HERE)

from sloads import CertificationBasis, io, registry  # noqa: E402
from sloads.basis import (  # noqa: E402
    OVER_LIMIT_SENTENCE,
    PART25_REFERENCES,
    PART25_ROWS,
    is_part25_reference,
    is_part25_row,
)
from sloads.report.methods import bundle_stamps, methods_statement  # noqa: E402
from sloads.report.package_data import BUILT_ON_REDUCTION  # noqa: E402
from sloads.export.deliverables import render  # noqa: E402
from sloads.models.report import ReportSpec  # noqa: E402
from sloads.modules import structural_speeds  # noqa: E402
from sloads.report.oracle_content import (  # noqa: E402
    build_oracle_document,
    default_limitations,
)
from sloads.report.oracle_latex import render_oracle_document  # noqa: E402
from sloads.report.oracle_sections import vn_conditions_csv  # noqa: E402
from sloads.units import UnitSystem  # noqa: E402

_EXAMPLES = os.path.join(_ROOT, "examples")
_PART23 = ("ga6_normal", "baron_58", "concept_heavy")
_PART25 = ("atr42_300", "concept_regional_jet")

#: G-80.2: the engine-mount conditions of the two Part 25 fixtures and the
#: subcases of their LRA deck, measured on the parent commit (e221c9e2, where
#: the fixtures carried ``include_far25``; run from ``git archive e221c9e2``):
#: (all delivered conditions, the Part 25 ones, deck SUBCASE lines).
_PARENT_COUNTS = {"atr42_300": (30, 12, 93 + 22 + 7 - 2), "concept_regional_jet": (30, 12, 74 + 9)}  # + design note 88's (#490) and 89's (#491); - #519's two (F-01 and F-50 are W-03 and W-42's point, named beside them)


def _subcases(project):
    deck = render(project, "lra")
    return sum(1 for line in deck.splitlines() if line.startswith("SUBCASE"))


def _path(name):
    return os.path.join(_EXAMPLES, f"{name}.project.json")


def _raw(name):
    with open(_path(name), encoding="utf-8") as fh:
        return json.load(fh)


def _text(name):
    with open(_path(name), encoding="utf-8") as fh:
        return fh.read()


def _load(name):
    return io.load_project(_path(name))


def _as_v84(d, *, flag):
    """``d`` written back as the parent schema did: ``include_far25`` in place
    of the basis key."""
    old = copy.deepcopy(d)
    old["schema_version"] = 84
    old.pop("certification_basis", None)
    if flag is not None:
        old["include_far25"] = flag
    return old


# --------------------------------------------------------------------------- #
# G-80.1 Part 23 unchanged on save
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", _PART23)
def test_a_part23_fixture_is_part23_and_saves_byte_for_byte(name):
    project = _load(name)
    assert not project.is_part25
    out = io.project_to_dict(project)
    assert "certification_basis" not in out and "include_far25" not in out
    assert io.project_to_json(project) == _text(name).rstrip("\n")


@pytest.mark.parametrize("name", _PART25)
def test_a_part25_fixture_saves_its_basis_and_nothing_else(name):
    project = _load(name)
    assert project.is_part25
    out = io.project_to_dict(project)
    assert out["certification_basis"] == "part25"
    assert io.project_to_json(project) == _text(name).rstrip("\n")


# --------------------------------------------------------------------------- #
# G-80.2 Migration
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", _PART25)
def test_the_flag_migrates_to_part25_with_one_note_and_the_same_engine_cases(name):
    project = io.project_from_dict(_as_v84(_raw(name), flag=True))
    assert project.is_part25
    notes = _basis_notes(project)
    assert len(notes) == 1 and "include_far25 was set" in notes[0]
    conditions = registry.get("engine")(project).conditions
    part25 = [c for c in conditions if is_part25_reference(c.far_reference)]
    assert (len(conditions), len(part25), _subcases(project)) == _PARENT_COUNTS[name]
    again = io.project_from_dict(io.project_to_dict(project))
    assert io.project_to_dict(again) == io.project_to_dict(project)
    assert not again.migration_notes


def _basis_notes(project):
    """The v85 hop's own notes; v88 adds one of its own on the inertia basis (#487)."""
    return [n for n in project.migration_notes if "inertia_basis" not in n]


@pytest.mark.parametrize("flag", [False, None])
def test_the_flag_false_or_absent_migrates_to_part23_with_no_note(flag):
    project = io.project_from_dict(_as_v84(_raw("atr42_300"), flag=flag))
    assert not project.is_part25
    assert not _basis_notes(project)


def test_the_mach_margin_route_migrates_to_part25_with_its_own_note():
    """Q2: the route moves to the basis, so a file using it without the flag is
    Part 25 after the hop. No shipped fixture is one: the RJ, the one fixture on
    the route, carries the flag too (measured at build)."""
    d = _as_v84(_raw("concept_regional_jet"), flag=None)
    assert d["speeds"]["vd_basis"] == "mach_margin"
    project = io.project_from_dict(d)
    assert project.is_part25
    notes = _basis_notes(project)
    assert len(notes) == 1 and "Mach-margin route" in notes[0]
    on_route = [n for n in _PART23 + _PART25
                if _raw(n)["speeds"].get("vd_basis") == "mach_margin"]
    assert on_route == ["concept_regional_jet"]


def test_a_basis_that_is_not_one_is_refused_by_name():
    d = _raw("ga6_normal")
    d["certification_basis"] = "part24"
    with pytest.raises(ValueError, match="certification_basis 'part24'"):
        io.project_from_dict(d)


# --------------------------------------------------------------------------- #
# G-80.3 One owner
# --------------------------------------------------------------------------- #
_SCANNED = ("sloads", "app_shell", "oracle_app", "cli.py")
#: The modules that may touch the raw field (D-80.5): the model, its reader and
#: writer, the hop, the registry.
_RAW_READERS = {os.path.join("sloads", f) for f in
                ("models/project.py", "io.py", "migrations.py", "basis.py")}


def _python_files():
    for top in _SCANNED:
        full = os.path.join(_ROOT, top)
        if full.endswith(".py"):
            yield top
            continue
        for here, _, files in os.walk(full):
            for f in files:
                if f.endswith(".py"):
                    yield os.path.relpath(os.path.join(here, f), _ROOT)


def test_no_module_names_the_retired_flag_or_reads_the_raw_basis():
    retired, raw = [], []
    for rel in _python_files():
        with open(os.path.join(_ROOT, rel), encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), rel)
        for node in ast.walk(tree):
            name = (node.attr if isinstance(node, ast.Attribute) else
                    node.arg if isinstance(node, ast.keyword) else
                    node.id if isinstance(node, ast.Name) else None)
            if name == "include_far25":
                retired.append(f"{rel}:{node.lineno}")
            if (isinstance(node, ast.Attribute) and node.attr == "certification_basis"
                    and rel not in _RAW_READERS):
                raw.append(f"{rel}:{node.lineno}")
            # A read by quoted name: d.get("include_far25"), getattr(p, "...").
            # The hop is the one module that may still say the retired key.
            if (isinstance(node, ast.Constant) and node.value == "include_far25"
                    and rel != os.path.join("sloads", "migrations.py")):
                retired.append(f"{rel}:{node.lineno}")
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "getattr" and len(node.args) > 1
                    and isinstance(node.args[1], ast.Constant)
                    and node.args[1].value == "certification_basis"
                    and rel not in _RAW_READERS):
                raw.append(f"{rel}:{node.lineno}")
    assert not retired, f"include_far25 is retired (D-80.4): {retired}"
    assert not raw, f"read the basis through Project.is_part25 (D-80.5): {raw}"
    for name in sorted(os.listdir(_EXAMPLES)):
        if name.endswith(".json"):
            with open(os.path.join(_EXAMPLES, name), encoding="utf-8") as fh:
                assert "include_far25" not in json.load(fh), name


# --------------------------------------------------------------------------- #
# G-80.4 Registry
# --------------------------------------------------------------------------- #
def _references(project):
    return {c.far_reference for r in registry.run_all_modules(project)
            for c in r.conditions}


@pytest.mark.parametrize("name", _PART23 + _PART25)
def test_every_part25_result_is_a_registry_row_and_only_on_part25(name):
    project = _load(name)
    cited = {ref for ref in _references(project) if is_part25_reference(ref)}
    # A sub-paragraph of a row is that row (25.367(a)(2) under 25.367, #498).
    assert all(is_part25_row(ref) for ref in cited), cited - set(PART25_REFERENCES)
    if not project.is_part25:
        assert not cited, f"Part 25 rows on a Part 23 project: {sorted(cited)}"


def test_the_engine_rows_follow_the_basis_alone():
    """The registry's engine rows appear on Part 25 and not on Part 23, on the
    same airplane: the ATR switched to Part 23 loses exactly them."""
    project = _load("atr42_300")
    on = {c.far_reference for c in registry.get("engine")(project).conditions}
    project.certification_basis = CertificationBasis.PART23
    off = {c.far_reference for c in registry.get("engine")(project).conditions}
    engine_rows = {r.far_reference for r in PART25_ROWS if r.module == "engine"}
    assert on - off == engine_rows
    assert not {ref for ref in off if is_part25_reference(ref)}


def test_every_registry_row_names_a_registered_module():
    for row in PART25_ROWS:
        registry.get(row.module)
        assert is_part25_reference(row.far_reference), row


# --------------------------------------------------------------------------- #
# G-80.5 Stated in band
# --------------------------------------------------------------------------- #
def _channels(project):
    csv, bdf = bundle_stamps(project, UnitSystem.IMPERIAL)
    return {"methods": methods_statement(project), "csv": csv, "bdf": bdf}


def _oracle_row(project, spec=None):
    """The oracle report's generated basis row, built with ``spec``."""
    doc = build_oracle_document(project, spec or ReportSpec())
    return dict(doc.control)["Certification basis"]


@pytest.mark.parametrize("name", _PART23)
def test_every_channel_states_the_part23_basis(name):
    for channel, text in _channels(_load(name)).items():
        assert "CERTIFICATION BASIS: 14 CFR Part 23" in text, channel
    assert _oracle_row(_load(name)).startswith("14 CFR Part 23 method")


@pytest.mark.parametrize("name", _PART25)
def test_every_channel_states_the_part25_basis_and_names_each_row(name):
    for channel, text in _channels(_load(name)).items():
        flat = " ".join(line.lstrip("#$ ") for line in text.splitlines())
        assert "CERTIFICATION BASIS: 14 CFR Part 25" in flat, channel
        assert "not a complete Part 25 load set" in flat, channel
        for row in PART25_ROWS:
            assert row.far_reference in flat, (channel, row.far_reference)


def test_the_oracle_report_states_its_own_basis_whatever_the_author_wrote():
    """Q9 (ruled 2026-12-21): the oracle report is built on the oracle
    reduction, so its loads are the Part 23 method on any project. Its basis is
    a generated control row the author cannot edit, not a line of the
    author-owned limitations snapshot, which no longer carries one."""
    project = _load("atr42_300")
    stale = ReportSpec(limitations="CERTIFICATION BASIS: 14 CFR Part 23 (written earlier).")
    row = _oracle_row(project, stale)
    assert row.startswith("14 CFR Part 23 method")
    for ref in PART25_REFERENCES:
        assert ref in row
    assert "CERTIFICATION BASIS" not in default_limitations(project)
    # A field the oracle GUI cannot set moves nothing in it (G-OR-6).
    project.certification_basis = CertificationBasis.PART23
    assert _oracle_row(project) == row


# --------------------------------------------------------------------------- #
# G-80.6 Invalid pair
# --------------------------------------------------------------------------- #
def test_part25_with_a_part23_category_loads_is_flagged_once_and_delivers_nothing():
    d = _raw("atr42_300")
    d["speeds"]["category"] = "N"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        project = io.project_from_dict(d)
    flags = [w for w in caught if "certification_basis part25" in str(w.message)]
    assert len(flags) == 1
    problem = project.basis_problem()
    assert problem and "category 'N'" in problem
    for name in registry.available():
        with pytest.raises(ValueError, match="certification_basis part25"):
            registry.get(name)(project)
    # The deliverables that do not go through a runner (review of #441, MAJOR 1).
    producers = {
        "speeds": lambda: structural_speeds.design_speed_values(project, project.speeds),
        "stamps": lambda: bundle_stamps(project, UnitSystem.IMPERIAL),
        "deck": lambda: render(project, "lra"),
    }
    for channel, produce in producers.items():
        with pytest.raises(ValueError, match="certification_basis part25"):
            produce()
    # The V-n CSV is a load file, built on the project as entered since #482, so
    # it is withheld with the rest, and the package ships no load file at all.
    assert vn_conditions_csv(project) == ""
    shipped = [f.content for f in build_oracle_document(project, ReportSpec()).data]
    assert shipped and all(BUILT_ON_REDUCTION in text for text in shipped)
    # ...and the document says which files are missing and why.
    tex = render_oracle_document(build_oracle_document(project, ReportSpec()))
    assert "Load files not in this package" in tex
    assert "the ones to use with it" not in " ".join(tex.split())
    results, failures = registry.run_all_modules_reporting(project)
    assert not results and len(failures) == 1


@pytest.mark.parametrize("route", ("--export-sbeam", "--export-conm2"))
def test_the_cli_refuses_the_invalid_pair_with_one_error_line(route, tmp_path, capsys):
    import cli

    d = _raw("atr42_300")
    d["speeds"]["category"] = "N"
    bad = tmp_path / "bad.project.json"
    bad.write_text(json.dumps(d), encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert cli.main([str(bad), route, str(tmp_path / "out")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "certification_basis part25" in err
    assert not list(tmp_path.glob("out*"))


def test_part25_with_category_c_and_part23_with_any_category_are_valid():
    assert _load("atr42_300").basis_problem() is None
    for name in _PART23:
        assert _load(name).basis_problem() is None


# --------------------------------------------------------------------------- #
# G-80.7 Over-limit statement
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name, expected", [
    ("concept_heavy", True), ("ga6_normal", False), ("baron_58", False),
    ("atr42_300", False), ("concept_regional_jet", False)])
def test_a_part23_project_over_the_limits_says_so_in_every_channel(name, expected):
    for channel, text in _channels(_load(name)).items():
        flat = " ".join(line.lstrip("#$ ") for line in text.splitlines())
        assert (OVER_LIMIT_SENTENCE in flat) is expected, channel


def test_the_oracle_report_states_the_extrapolation_over_the_limits():
    assert "extrapolated" in _oracle_row(_load("concept_heavy"))
    assert "extrapolated" not in _oracle_row(_load("ga6_normal"))


def test_a_part25_reference_is_found_in_any_form():
    for ref in ("25.371", "FAR 25.371", "23.361 / 25.361(a)", "14 CFR 25.335(b)"):
        assert is_part25_reference(ref), ref
    for ref in ("23.371(b)", "125.3", "23.25", ""):
        assert not is_part25_reference(ref), ref


def test_a_plain_string_basis_reads_as_that_basis():
    project = _load("ga6_normal")
    project.certification_basis = "part25"  # type: ignore[assignment]
    assert project.is_part25


def test_an_n_category_airplane_over_the_limits_is_not_told_it_is_inside_them():
    """Swept with D-80.10: the category line claimed the band on any N, U or A
    airplane, over the limits or not."""
    project = _load("concept_heavy")
    project.speeds.category = "N"
    project.speeds.chosen_n = None
    project.speeds.chosen_nneg = None
    text = methods_statement(project)
    assert "inside the certificated band" not in text
    assert OVER_LIMIT_SENTENCE in " ".join(text.split())
    assert "inside the certificated band" in methods_statement(_load("ga6_normal"))


def test_the_oracle_introduction_does_not_call_the_basis_part_23():
    """#529 F2: the default introduction said "The certification basis is 14 CFR
    Part 23 Subpart C" on the Part 25 examples too. It is one fixed text (the
    report may not read the basis, G-OR-6, note 80 Q9), so it names the method's
    part and points at the control table's basis row instead. It points also at
    the exported deck's header, whose CERTIFICATION BASIS line (``basis_lines``)
    states the basis and the Part 25 rules applied (#542)."""
    from sloads.report.oracle_content import default_introduction

    text = " ".join(default_introduction().split())
    assert "The certification basis is 14 CFR Part 23" not in text
    assert "on either certification basis" in text
    assert "basis row" in text
    assert ("The header of the exported sbeam deck states the project's certification "
            "basis and the Part 25 rules applied (its CERTIFICATION BASIS line).") in text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
