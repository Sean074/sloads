"""Every theory chapter on one form, and every method named on a ``Code:`` line
(design note 91, D-91.7, D-91.10, gate G-91.7; #541).

The form is ``scripts/theory_form.py``'s: six ``## `` sections in order (Scope, Method,
Assumptions and limitations, Worked example, Validation, Sources), each section of
``## Method`` that explains a method opening with its ``Code:`` line. Chapters 1 and 2
explain no method and are exempt (``theory_form.EXEMPT`` gives the reason).

**The gate blocks (D-91.7, switched on by #541 once every chapter was on the form).**
A chapter off the form, or a method no ``Code:`` line names, fails. Setting
:data:`BLOCKING` to ``False`` turns the two gate tests back into a report (xfail). The
checks of the checker, and that every ``Code:`` name is a method
(``tests/test_doc_currency.py``), block now.
"""

from __future__ import annotations

import importlib.util
import os
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

#: The switch of G-91.7: ``False`` reports, ``True`` blocks (on since #541).
BLOCKING = True


def _script(name):
    spec = importlib.util.spec_from_file_location(f"{name}_script",
                                                  os.path.join(_ROOT, "scripts", f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def form():
    return _script("theory_form")


def _gate(faults):
    if not faults:
        return
    said = f"{len(faults)} off the form (G-91.7):\n" + "\n".join(faults)
    if BLOCKING:
        pytest.fail(said)
    pytest.xfail(said)


def test_every_method_chapter_has_the_six_sections_in_order(form):
    found = form.report()
    _gate([f"{name}: {said}" for name, items in found.items() for said in items])


def test_every_method_of_the_map_is_named_on_a_code_line():
    methods = _script("methods")
    _gate([f"{m['name']}: no section of docs/20_theory names it on a Code: line"
           for m in methods.collect() if not m["sections"]])


def test_the_exempt_chapters_exist_and_give_their_reason(form):
    for name, reason in form.EXEMPT.items():
        assert os.path.isfile(os.path.join(form.THEORY, name)), name
        assert reason.strip(), name


_ON_FORM = """# Chapter 99 — A chapter

## Scope

What it covers.

## Method

### The first step

Code: `modules.landing.drop_energy_ratio`

The step.

## Assumptions and limitations

## Worked example

None: the reason.

## Validation

## Sources
"""


def test_a_chapter_on_the_form_passes_and_each_way_off_it_is_named(form, tmp_path):
    chapter = tmp_path / "ch99_x.md"
    chapter.write_text(_ON_FORM, encoding="utf-8")
    assert form.faults(str(chapter)) == []
    chapter.write_text(_ON_FORM.replace("## Validation\n", "## How it is validated\n"), encoding="utf-8")
    assert form.faults(str(chapter))[0].startswith("sections are 'Scope', 'Method', "
                                                   "'Assumptions and limitations', 'Worked example', "
                                                   "'How it is validated'")
    chapter.write_text(_ON_FORM.replace("Code: `", "Prose first.\n\nCode: `"), encoding="utf-8")
    assert form.faults(str(chapter)) == [
        "line 13: the Code: line of 'The first step' does not open its section",
        "## Method has no Code: line"]
    chapter.write_text(_ON_FORM.replace("None: the reason.", "Code: `constants.standard_atmosphere`"),
                       encoding="utf-8")
    assert form.faults(str(chapter)) == [
        "line 19: a Code: line outside ## Method (in 'Worked example')"]
    chapter.write_text(_ON_FORM.replace("Code: `modules.landing.drop_energy_ratio`\n", ""),
                       encoding="utf-8")
    assert form.faults(str(chapter)) == ["## Method has no Code: line"]
    # A heading inside a fenced block is not a section.
    chapter.write_text(_ON_FORM.replace("None: the reason.", "```\n## Not a section\n```"),
                       encoding="utf-8")
    assert form.faults(str(chapter)) == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0", "-rx"]))
