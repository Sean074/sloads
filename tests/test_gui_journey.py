"""The GUI walked end to end, as a user walks it (#145).

Per-page coverage is extensive -- ``test_dirty_flag`` pins OG-F on the pages
that persist, ``test_oracle_gui`` renders each one -- and every one of those
tests starts a *fresh* session with a *fresh* project on *one* page. The release
gate above them (``scripts/smoke_test.sh``, RELEASE_PROCESS §3.5) boots the
entry point and checks the root page answers 200. Neither shape can reach a
defect that needs a **journey**: load an example, touch something on one page,
and find the damage two pages later.

Both post-0.8.0 escapes of that shape were found by hand, not by the suite.
#143 needed load-example → Aerodynamic Data → one touch → Flight Envelope; the
schema-58 stale-process incident was likewise only visible by walking a loaded
example through the workflow. This file is that walk, in CI:

* **every bundled example** is loaded,
* **every** ``workflow.py`` step is visited **in order** -- the nav SSOT, so the
  journey cannot rot as pages are added or reordered,
* one **no-op interaction** per editable block on each page: every value-bearing
  widget is set to the value it already has and every ``Apply`` is pressed,
* the session -- widget state included -- is **carried from page to page**, which
  is what makes the walk a journey rather than fourteen renders (the stale-widget
  class ``widget_keys`` exists for lives in exactly that carry-over),
* **every registered module** is run at the end, and must either run clean or
  refuse by name with :class:`MissingInputError`,
* and the project is asserted **byte-identical** across the whole walk, because
  no edit was intended anywhere in it.

That last assertion is the #143 catch: silent data *gain* -- a block attached by
a touch, persisted into the saved ``.project.json`` -- shows up here as a diff
against a walk that entered nothing. It is the #51 data-*loss* class from the
other side at the same time; on the first run of this file it caught both, in
one page.

**Re-aimed at the surviving GUI at #270** (note 57, gate 7). It walked the
retired front-end's 22 hand-written view files, and :data:`KNOWN_OPEN` held the
five no-op-Apply diffs that #148 was filed for and the ``app/views/`` freeze
forbade fixing. Those pages are gone and so are their diffs: the gate starts
empty and is asserted empty, because the surviving GUI persists through one
generic renderer rather than through a rebuild per page -- which is the class
#148 was, stated structurally instead of listed.
"""

import glob
import logging
import os
import sys

import pytest
from helpers import APPTEST_TIMEOUT_S  # noqa: E402

#: The fast lane (#308): every test drives the whole GUI through AppTest; skipped by the per-item gate.
pytestmark = pytest.mark.slow

logging.disable(logging.CRITICAL)  # silence Streamlit's bare-mode warnings

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = sorted(glob.glob(os.path.join(_ROOT, "examples", "*.project.json")))

#: One page of the GUI: the generic renderer bound to a step key, which is
#: exactly what ``Oracle.py``'s navigation runs for that page. There are no view
#: files to walk -- a file per page is the hand-maintained page list gate G2
#: refuses -- so the journey builds each page the way the entry point does.
_PAGE_SCRIPT = "from oracle_app.form import render_step\nrender_step({key!r})\n"

# The __main__ self-runner has to put the repo root on the path itself, or every
# view fails on ``import app_shell`` (conftest.py does it under pytest).
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

pytest.importorskip("streamlit.testing.v1")

#: Widget kinds whose value the journey re-enters unchanged. ``st.data_editor``
#: is deliberately absent: AppTest cannot drive a canvas, and the frame it would
#: replay is the one the page just offered -- a no-op by construction that proves
#: nothing here. ``test_oracle_journey`` carries the recorder/replayer for the
#: places where the *frame* is the input under test.
_TOUCHABLE = ("number_input", "checkbox", "selectbox", "text_input", "radio",
              "slider", "multiselect", "text_area", "toggle")


#: Project paths a no-op Apply is **known** to change -- **empty, and asserted
#: empty** (note 57, gate 7).
#:
#: It held five entries until #270, all of them #148 and all of them behind the
#: ``app/views/`` freeze: a slice attached with its defaults by an Apply that
#: entered nothing, or a value dropped by a rebuild whose form did not render
#: it. Both shapes are properties of a page that rebuilds its slice from its own
#: widgets, which is what a hand-written view does and what one generic renderer
#: over the field registry does not. The pages went at #270 and the diffs went
#: with them. A new entry here is a regression, not a carve-out: nothing may be
#: added without the backlog row that removes it again.
KNOWN_OPEN: dict = {}

#: Writes that are the **point** of the button pressed, not a defect. A form
#: whose whole subject is one ``Optional`` block *is* that block's named gesture
#: (#143's rule: created by a named click). The journey presses every Apply on
#: the page, so it would see these; they are listed apart from
#: :data:`KNOWN_OPEN` because they carry no backlog row and nothing is waiting
#: to fix them.
BY_DESIGN: dict = {}


def _ids(paths):
    return [os.path.basename(p).replace(".project.json", "") for p in paths]


def _diffs(before, after, path=""):
    """Every leaf where the two project dicts differ, as ``dotted.path`` strings."""
    out = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            out += _diffs(before.get(key), after.get(key),
                          f"{path}.{key}" if path else key)
    elif (isinstance(before, list) and isinstance(after, list)
            and len(before) == len(after)):
        for i, (b, a) in enumerate(zip(before, after)):
            out += _diffs(b, a, f"{path}[{i}]")
    elif before != after:
        out.append(path)
    return out


def _key(diff):
    """A diff path reduced to its :data:`KNOWN_OPEN` key: list indices dropped,
    so ``weight.items[20].wing_fraction`` and ``[21]`` are one entry."""
    import re
    return re.sub(r"\[\d+\]", "", diff)


def _unexpected(diffs):
    """The diffs neither :data:`KNOWN_OPEN` nor :data:`BY_DESIGN` covers."""
    return [d for d in diffs
            if _key(d) not in KNOWN_OPEN and _key(d) not in BY_DESIGN]


def _touch_everything(at):
    """One no-op interaction with every editable block on the rendered page.

    Every value-bearing widget is re-entered with the value it is already
    showing, and every ``st.form_submit_button`` is pressed -- because a widget
    inside a form persists nothing until its Apply, so touching without
    submitting would assert nothing about the pages that matter. An Apply
    pressed over unedited widgets is precisely "no edit intended".

    **Disabled widgets are skipped**, which is what "editable" above has always
    meant: a page disables a control to say this cannot be entered here and now,
    and a journey that drove it anyway would assert about a gesture no browser
    user can make. Streamlit began refusing the interaction outright in 2026-09
    ("Cannot update a disabled radio widget"), which is how the test's own
    contract came to be enforced from the outside; the skip states it from the
    inside, and holds on the versions that still permit it.
    """
    touched = 0
    for kind in _TOUCHABLE:
        for widget in getattr(at, kind, []):
            if getattr(widget, "disabled", False):
                continue
            widget.set_value(widget.value)
            touched += 1
    for button in at.button:
        if getattr(button.proto, "form_id", "") and not getattr(button, "disabled", False):
            button.set_value(True)
    return touched


def _carry(at):
    """The session's user state and keyed widgets, as a plain dict.

    This is the journey's carry-over: what page N leaves behind and page N+1
    arrives holding. Streamlit exposes it two ways depending on the version,
    and the unbounded pin (``pyproject.toml``, the ``streamlit>=1.51``
    rationale) means CI runs whichever is current while a developer's venv may
    be months behind -- so both are supported rather than one being chosen.

    Up to 1.63 ``AppTest.session_state`` *was* the internal ``SafeSessionState``
    and the only route to the filtered view was its private ``filtered_state``
    property. 1.64 wrapped it in a documented tester-facing object with mapping
    methods and moved the real state to ``_session_state``; the private property
    no longer resolves through it, and the wrapper's ``__getattr__`` reports the
    reach as a missing *key* (``filtered_state not found in session_state``),
    which is why the break read as a state defect rather than an API change.

    ``to_dict()`` is the public spelling and returns that same filtered view --
    user state and keyed widgets, internal Streamlit keys excluded -- so the
    walk carries exactly what it carried before.
    """
    state = at.session_state
    to_dict = getattr(state, "to_dict", None)   # Streamlit >= 1.64
    if callable(to_dict):
        return dict(to_dict())
    return dict(state.filtered_state)           # Streamlit <= 1.63


def _journey(example, touch=True):
    """Walk every workflow step in order on one session. Returns the end state."""
    from streamlit.testing.v1 import AppTest

    from sloads import io
    from sloads import workflow as wf

    project = io.load_project(example)
    before = io.project_to_dict(project)
    state = {"project": project}
    visited = []

    for step in wf.oracle_steps():
        at = AppTest.from_string(_PAGE_SCRIPT.format(key=step.key),
                                 default_timeout=APPTEST_TIMEOUT_S)
        for key, value in state.items():
            at.session_state[key] = value
        at.run()
        assert not at.exception, (
            f"{step.key} raised on arrival, walking {os.path.basename(example)}: "
            f"{[e.message for e in at.exception]}")
        if touch:
            _touch_everything(at)
            at.run()
            assert not at.exception, (
                f"{step.key} raised on a no-op interaction, walking "
                f"{os.path.basename(example)}: "
                f"{[e.message for e in at.exception]}")
        # Carry the whole session forward -- widget state included. Anything less
        # is fourteen fresh sessions, and the class this file exists for lives in
        # what a widget remembers across a page change.
        state = _carry(at)
        visited.append(step.key)

    return state["project"], before, visited


# --------------------------------------------------------------------------- #
# The journey
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", _EXAMPLES, ids=_ids(_EXAMPLES))
def test_the_journey(example):
    """One walk, three assertions -- kept in one test because the walk is the
    expensive part and running it three times to ask three questions is the
    whole-pipeline-per-assertion shape #92 exists to remove.

    1. no page raises, on arrival or on one no-op interaction;
    2. the project is unchanged by the walk, bar :data:`KNOWN_OPEN` (OG-F over
       the journey -- the #143 silent-data-gain catch, and since #270 the whole
       of it: :data:`KNOWN_OPEN` is empty);
    3. every registered module then runs clean or refuses by name (#144's
       class: never an opaque failure two pages downstream).
    """
    from sloads import io, registry
    from sloads import workflow as wf
    from sloads.models import MissingInputError

    project, before, visited = _journey(example)

    assert visited == [s.key for s in wf.oracle_steps()], (
        "the journey did not visit every analysis page in workflow order")

    unexpected = _unexpected(_diffs(before, io.project_to_dict(project)))
    assert not unexpected, (
        f"walking {os.path.basename(example)} changed the project with no edit "
        f"entered anywhere: {unexpected}")

    for name in registry.available():
        try:
            registry.get(name)(project)
        except MissingInputError as exc:
            assert str(exc).strip(), f"{name} refused without naming what is missing"
        except Exception as exc:
            raise AssertionError(
                f"{name} failed on {os.path.basename(example)} after the journey "
                f"with {type(exc).__name__}: {exc}") from exc


# --------------------------------------------------------------------------- #
# The allowlist is asserted, not trusted
# --------------------------------------------------------------------------- #
def test_the_gate_carries_no_carve_outs():
    """The allowlists are empty, and that is asserted rather than assumed.

    A carve-out nobody re-measures is how a gate quietly stops testing what it
    claims to (``CLAUDE.md``: no silent caps). It used to assert the reverse --
    that every listed diff *still reproduced*, so a fix would turn the list red
    and force its own removal. #270 removed the pages that produced them, and
    with nothing left to list the honest assertion is that the list is empty:
    a no-op walk of this GUI changes nothing at all.
    """
    assert KNOWN_OPEN == {}, (
        f"a no-op-Apply diff has been allowed rather than fixed: {KNOWN_OPEN}")
    assert BY_DESIGN == {}, (
        f"a no-op-Apply diff has been declared by-design: {BY_DESIGN}")


def test_a_module_with_an_invalid_input_is_named_not_fatal_to_the_page():
    """M2R-8 keeps an invalid input from vanishing; it must not take a whole page
    with it. Three bundled examples carry an aileron or flap slice with no area,
    and Results Review and Export were dead on all three (#145)."""
    from sloads import io, registry

    project = io.load_project(os.path.join(_ROOT, "examples", "ga6_normal.project.json"))
    project.aileron_loads.area_fwd_hinge_sqft = 0.0
    project.aileron_loads.area_aft_hinge_sqft = 0.0

    results, failures = registry.run_all_modules_reporting(project)
    assert results, "one bad slice emptied the whole run"
    assert [name for name, _ in failures] == ["aileron"], failures
    assert "area" in str(failures[0][1]), "the failure does not say what is wrong"
    # ...and the calc-side owner still fails the run outright, as M2R-8 requires.
    import pytest as _pytest
    with _pytest.raises(ValueError):
        registry.run_all_modules(project)


if __name__ == "__main__":  # needs streamlit; walks one example for speed
    test_the_journey(os.path.join(_ROOT, "examples", "ga6_normal.project.json"))
    test_the_gate_carries_no_carve_outs()
    test_a_module_with_an_invalid_input_is_named_not_fatal_to_the_page()
    print("ok")
