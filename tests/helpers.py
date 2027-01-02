"""Shared test helpers (M4-12a).

Before this module every second test file carried its own private ``_value``
lookup -- nine near-identical copies with three subtly different signatures
(one ``ConditionResult`` vs. a list of them; value vs. ``LoadValue``) -- and
seven files imported fixtures out of ``test_engine``, so a test module was also
a library. Both are consolidated here.

The three lookup functions are the D-18 API (see
``docs/25_notes/07_m4_maintainability_sequence_plan.md`` §2). They all take the
same ``source``: a :class:`~sloads.models.ModuleResult`, a single
:class:`~sloads.models.ConditionResult`, or a (possibly nested) list of either
-- the same normalisation ``sloads.io._as_conditions`` performs for the CSV
writer. All raise ``KeyError`` on a missing key, matching the helpers they
replace.

All three look up ``LoadValue.key`` -- the calc's stable machine identity for a
quantity -- **not** the display label (**M4-9**). That is the point of having
consolidated them here first: re-pointing ~150 assertions was one edit to three
functions plus a mechanical rename of the string constants, and a reworded label
now breaks nothing.

Test input builders live next door in :mod:`fixtures`; no test module imports
another test module.
"""

import os
from typing import Dict


def _conditions(source):
    """Normalise ``source`` to a flat list of ``ConditionResult``.

    Accepts a ``ModuleResult`` (has ``.conditions``), a ``ConditionResult``
    (has ``.values``), or any iterable of those, nested arbitrarily.
    """
    if hasattr(source, "conditions"):
        return list(source.conditions)
    if hasattr(source, "values"):
        return [source]
    out = []
    for item in source:
        out.extend(_conditions(item))
    return out


def load_value(source, key):
    """The first :class:`LoadValue` whose ``key`` is ``key``. ``KeyError`` if absent.

    Use this when the assertion is about ``units`` or ``quantity``; use
    :func:`value_of` when only the number matters.
    """
    for cond in _conditions(source):
        for v in cond.values:
            if v.key == key:
                return v
    raise KeyError(key)


def value_of(source, key) -> float:
    """The first value keyed ``key``. ``KeyError`` if absent."""
    return load_value(source, key).value


def values_by_key(source) -> Dict[str, float]:
    """Every ``key -> value`` pair, flattened across all conditions.

    Later duplicates win, so this is for property tables whose keys are unique
    across conditions; prefer :func:`value_of` when one quantity is under test.
    """
    out = {}
    for cond in _conditions(source):
        for v in cond.values:
            out[v.key] = v.value
    return out


# --------------------------------------------------------------------------- #
# Streamlit AppTest
# --------------------------------------------------------------------------- #
def widgets_editing(at, path, kind="number_input"):
    """Every ``kind`` widget in ``at`` whose key edits ``path``.

    A widget key is not the thing it edits. Two shell mechanisms decorate it:
    ``unit_number_input`` appends the active unit system, so a system switch
    re-seeds the field, and ``app_shell.widget_keys`` prefixes the *project
    generation*, so a project replacement retires the widget. Both are the
    shell's business, not a test's — this matches on what the widget edits and
    lets either decoration be whatever the shell chose. Three test modules had
    grown their own copy of this lookup before it moved here.
    """
    from app_shell.widget_keys import unstamped

    hits = []
    for widget in getattr(at, kind):
        base = unstamped(widget.key)
        if base == path or base.startswith(f"{path}_"):
            hits.append(widget)
    return hits


def widget_editing(at, path, kind="number_input"):
    """The one ``kind`` widget editing ``path``; fails if there is not exactly one."""
    hits = widgets_editing(at, path, kind)
    assert len(hits) == 1, (
        f"expected one {kind} for {path!r}, got {[w.key for w in hits]}")
    return hits[0]


def apply_button(at, form_key: str):
    """The submit button of the form keyed ``form_key``, or fail loudly.

    ``AppTest`` exposes every ``st.form_submit_button`` in the flat ``at.button``
    list, so selecting "the Apply button" positionally silently rebinds to a
    different form whenever a view gains, loses or reorders one -- and the test
    keeps passing while asserting something else entirely. Selecting through the
    form's key is stable, and the assertion below turns a key rename into a
    failure instead of an empty selection.
    """
    hits = [b for b in at.button if b.proto.form_id == form_key]
    assert hits, (
        f"no submit button found for form {form_key!r}; "
        f"forms present: {sorted({b.proto.form_id for b in at.button})}"
    )
    assert len(hits) == 1, f"form {form_key!r} has {len(hits)} submit buttons"
    return hits[0]


# --------------------------------------------------------------------------- #
# Free-field BDF reader (sbeam export deck)
# --------------------------------------------------------------------------- #
# The reader now lives in ``sloads.export.equilibrium`` -- production code, so
# the round-trip harness and any later runtime deck validator read decks the same
# way the tests do rather than reimplementing it. Re-exported here so no existing
# test import moves.
from sloads.export.equilibrium import parse_cards  # noqa: E402,F401


# --------------------------------------------------------------------------- #
# The GUI source trees, owned once (#239, design note 60 §3)
# --------------------------------------------------------------------------- #
#: Every tree a guard that sweeps "the GUI source" must read. Two tests owned a
#: ``_GUI_TREES`` of their own and they disagreed: ``test_app_shell.py`` swept
#: all three front-end trees, while ``test_basis_statements.py`` swept
#: ``("app", "app_shell")`` and excluded ``oracle_app`` under note 44's OR-13
#: freeze -- so G-OR-74's screen sweep did not cover the oracle GUI, and its
#: results captions went on claiming ULTIMATE for the whole of note 49. That is
#: #239. A prose rule would have missed it again; the cure is that there is now
#: one tuple, and a guard cannot narrow its own scope without editing the owner
#: every other guard reads (practice 3, and practice 4's sweep of the class).
#:
#: Whole trees, not sub-directories: ``app/Home.py`` was GUI source that
#: ``("app", "views")`` never reached. Two entries since #270, which deleted
#: ``app/`` under D-57.1 -- the sweep now covers the whole of what runs, which
#: is note 57's gate 5.
GUI_TREES = ("app_shell", "oracle_app")

#: The timeout, in seconds, of one ``AppTest`` script run -- **the single owner**
#: (#451). It bounds one render, not one test. Sized for the parallel suite on a
#: loaded machine, where a render runs several times slower than alone: the
#: slowest render is to stay under a third of it, so a page that grows toward
#: the limit is a cost to remove (a result rebuilt per case, a figure built
#: twice), not a number to raise. ``test_ci_conformance`` refuses any other
#: value at an ``AppTest`` construction.
APPTEST_TIMEOUT_S = 120


def oracle_section(doc, step_key):
    """The oracle report's section for one workflow step, found through the plan.

    Consolidated here at #278 (rule 4). Six test files looked their sections up
    by the **printed number** -- ``doc.sections`` first title starting ``"6."``
    -- which is the same defect in a test that F-R2 names in prose: a literal
    number does not move when a section is inserted above it, and the merge of
    the summary report's cross-cutting sections inserted four. The plan is the
    numbering owner, so the lookup goes through it and a later insertion moves
    every call site with it.

    Subsections are searched too: a step whose section renders as a group member
    is still one plan row.
    """
    entry = next(e for e in doc.plan if e.step_key == step_key and e.number)

    def walk(sections):
        for section in sections:
            yield section
            yield from walk(section.subsections)

    heading = f"{entry.number}. {entry.title}"
    return next(s for s in walk(doc.sections) if s.title == heading)


def isa_1976(altitude_ft: float):
    """Speed of sound (kt) and density ratio of the U.S. Standard Atmosphere,
    1976 (NOAA-S/T 76-1562), troposphere and lower stratosphere (#406).

    The independent reference the suite's own atmosphere
    (``sloads.constants.standard_atmosphere``, McMaster's curve fit) is closed
    against. Written from the standard's defining constants, not from the
    suite's: sea level 288.15 K, lapse 6.5 K/km to the tropopause at 11 km
    (36,089 ft), isothermal above; R = 287.05287 J/(kg K), gamma 1.4,
    g0 = 9.80665 m/s^2. Valid to 20 km.
    """
    import math as _m
    t0, lapse, g0, r, h11 = 288.15, 0.0065, 9.80665, 287.05287, 11000.0
    h = altitude_ft * 0.3048
    if h <= h11:
        t = t0 - lapse * h
        sigma = (t / t0) ** (g0 / (r * lapse) - 1.0)
    else:
        t = t0 - lapse * h11
        sigma = (t / t0) ** (g0 / (r * lapse) - 1.0) * _m.exp(-g0 * (h - h11) / (r * t))
    return _m.sqrt(1.4 * r * t) / (1852.0 / 3600.0), sigma


#: The register of approved corrections, ``docs/20_theory/02_approved_corrections.md``.
CORRECTIONS_REGISTER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "docs", "20_theory", "02_approved_corrections.md")

#: The register marks a correction that is approved but whose implementing step has
#: not landed with ``ships with ...`` in its heading suffix (the register's policy
#: paragraph). Such an entry is a promise, not a deviation the delivered numbers carry.
PENDING_MARKER = "ships with"


def register_entries(text, state):
    """``### `` headings under one ``## `` section of the register's ``text``, as
    ``(title, pending)`` pairs -- the title with its ``*(approved ...)*`` suffix
    stripped, and whether the suffix carries :data:`PENDING_MARKER`.

    ``state`` is the section heading to read ("Register", "Considered and
    declined"). Parsing stops at the next ``## `` so that a *withdrawn* or
    *declined* entry can never be mistaken for an approved one -- which is the
    whole reason the register keeps them in separate sections. The approval date
    is register metadata, not part of the entry's identity, so it is dropped.
    """
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip() == state
            continue
        if inside and line.startswith("### "):
            head, _, suffix = line[4:].strip().partition(" *(")
            out.append((head.strip(), PENDING_MARKER in suffix))
    return out
