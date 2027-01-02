"""The method map's collector (design note 91, D-91.5 to D-91.7): what it reads from a
description, from the tests and from the manual. That the page is current is
``tests/test_doc_currency.py``'s.
"""

from __future__ import annotations

import importlib.util
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import methods as register

_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "scripts", "methods.py")


@pytest.fixture(scope="module")
def mm():
    spec = importlib.util.spec_from_file_location("methods_script", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def found(mm):
    return {m["name"]: m for m in mm.collect()}


def test_every_named_method_is_a_function_with_a_description(mm):
    assert len(set(register.METHODS)) == len(register.METHODS)
    for name in register.METHODS:
        assert (mm._function(name).__doc__ or "").strip(), name


def test_a_citation_is_read_from_the_description(mm):
    said = ("Schrenk's method, AIRLOADS.BAS lines 4600-5060 (Reference 1 Ch 7 p46-47; "
            "Appendix A p207). [MCMASTER-1996] p. 69 and [AFWAL-TR-83-3048] Fig. 6.1.5.1-1, "
            "14 CFR 23.349(a)(2), AC 23-9, NACA TN 3781, DATCOM 5.2.1.1. No source here: 12 lb.")
    assert mm._cited(said) == [
        "AIRLOADS.BAS lines 4600-5060", "Ch 7 p46-47", "Appendix A p207", "[MCMASTER-1996] p. 69",
        "[AFWAL-TR-83-3048] Fig. 6.1.5.1-1", "23.349(a)(2)", "AC 23-9", "NACA TN 3781",
        "DATCOM 5.2.1.1"]
    assert mm._cited("The weight of a panel, by hand.") == []
    # #503: a method with no printed source says so, and that statement is its citation.
    assert mm._cited("Derived by hand: the LRA topology is sloads' own.") == ["Derived by hand"]


def test_a_row_says_what_the_function_says(found):
    row = found["constants.gust_alleviation_factor"]
    assert row["what"].startswith("`Kg = 0.88*mu / (5.3 + mu)`")
    assert row["cites"] == ["23.341(c)"]
    assert found["modules.airloads.run"]["module"] == "airloads"
    assert "AIRLOADS.BAS" in found["modules.airloads.run"]["cites"]


def test_a_test_is_counted_when_it_or_its_helper_names_the_method(found):
    """Three ways in: the function imported by name, an attribute of an imported module,
    and a helper of the test's own file (``_net_roots`` in the flaps-down tests)."""
    assert ("test_airloads.py::test_the_swept_span_load_at_cl_zero_is_the_limit_of_its_neighbours"
            in found["modules.airloads.schrenk_distribution"]["tests"])
    assert ("test_flaps_down_cases.py::test_two_slots_of_one_point_each_get_their_own_stand_in"
            in found["modules.net_loads.build_net_loads"]["tests"])
    assert all(t.split("::")[1].startswith("test_")
               for row in found.values() for t in row["tests"])


def test_a_code_line_that_names_no_method_is_a_fault(mm, found, tmp_path, monkeypatch):
    (tmp_path / "ch99_x.md").write_text(
        "# Chapter 99\n\n## Method\n\nCode: `modules.airloads.schrenk_distribution`, `nowhere.nothing`\n"
        "\n### A step\n\nCode: `sloads.modules.landing.drop_energy_ratio`\n",
        encoding="utf-8")
    monkeypatch.setattr(mm, "THEORY", str(tmp_path))
    assert mm._sections()["modules.airloads.schrenk_distribution"] == [
        ("ch99_x.md", "Chapter 99", "Method")]
    # The name with ``sloads.`` before it is the same name.
    assert mm._sections()["modules.landing.drop_energy_ratio"] == [("ch99_x.md", "Chapter 99", "A step")]
    assert mm.problems(list(found.values())) == [
        "ch99_x.md, section 'Method': Code names `nowhere.nothing`, which is not a method"]


def test_the_rows_to_complete_are_listed(mm, found):
    page = mm.render(list(found.values()))
    assert "## Rows to complete" in page
    unnamed = sum(1 for m in found.values() if not m["sections"])
    assert f"**No section of the manual names it:** {unnamed} of {len(found)}." in page



def test_a_method_without_a_citation_or_a_test_is_a_problem(mm, found):
    """#503: the three counts reached zero and the map now blocks on two of them
    (the third, the ``Code:`` line, is ``tests/test_theory_form.py``'s)."""
    rows = list(found.values())
    assert mm.problems(rows) == []
    bare = dict(rows[0], cites=[], tests=[])
    said = mm.problems([bare, *rows[1:]])
    assert any("cites no source" in p and bare["name"] in p for p in said)
    assert any("no test names it" in p and bare["name"] in p for p in said)

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
