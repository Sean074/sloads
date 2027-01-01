"""A physical input a project file lacks is never read as a number in silence (#515).

P1 rule 9: an error that names the offending field, never a silent default. The
reader kept the model default for an absent key, and the default of a physical
input is a zero a load is then delivered from: on ``ga6_normal`` a deleted
``rudder_deflection_deg`` delivered VT-01 SUDDEN RUDDER at 0 lb for 586, a deleted
``strut_stroke_in`` a landing load factor of 26.98 for 3.167, and 69 of the 140
numeric inputs could be deleted with a changed delivery and no message.

The gate is the issue's own: delete each numeric input of ``ga6_normal`` and
``atr42_300`` in turn, and require a refusal that names the field, a warning that
names it, or no change in any delivered number.
"""

from __future__ import annotations

import copy
import json
import os
import sys
import warnings

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import input_statements, io, registry
from sloads.export import deliverables
from sloads.modules import engine
from sloads.units import UnitSystem
from sloads.validation import consistency_warnings

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "examples")
#: Not inputs: the results the loader derives or does not read.
_NOT_INPUT = {"schema_version", "envelope", "loads", "mass", "migration_notes"}


def _said(project, full):
    """Whether a consistency warning of ``project`` names the field ``full``."""
    return any(full in c.message.render(UnitSystem.IMPERIAL)
               for c in consistency_warnings(project))


def _raw(name):
    with open(os.path.join(_EXAMPLES, f"{name}.project.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _dotted(path):
    out = ""
    for key in path:
        out += "[]" if isinstance(key, int) else ("." if out else "") + key
    return out


def _numeric_leaves(node, path=()):
    """Every dict key of the file whose value is a number, as a path."""
    if isinstance(node, dict):
        for key, value in node.items():
            if not path and key in _NOT_INPUT:
                continue
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                yield (*path, key)
            else:
                yield from _numeric_leaves(value, (*path, key))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _numeric_leaves(value, (*path, i))


def _fields(raw):
    """One path per field: the first member of each list stands for the rest.

    A ``loading.fractions`` entry is left out. It is a map from an item's name to
    the fraction of it aboard, not a field: an item the map does not name is
    aboard in full by the model's own rule, as a row absent from a list is."""
    seen = {}
    for path in _numeric_leaves(raw):
        if "fractions" in path:
            continue
        seen.setdefault(_dotted(path), path)
    return seen


def _without(raw, path):
    out = copy.deepcopy(raw)
    node = out
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]
    return out


def _delivered(project):
    """Every module's load-case file and the LRA deck, as text."""
    out = []
    try:
        out += [io.load_cases_csv(result) for result in registry.run_all_modules(project)]
    except ValueError as exc:
        out.append(f"modules refused: {exc}")
    try:
        out += list(deliverables.render_set(project, "x", ("lra",)).values())
    except ValueError as exc:
        out.append(f"deck refused: {exc}")
    return out


def _verdict(raw, path, baseline):
    """``refused``, ``warned``, ``stated`` or ``unchanged``; ``""`` is the defect."""
    full, key = _dotted(path), path[-1]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            project = io.project_from_dict(_without(raw, path))
        except ValueError as exc:
            return "refused" if key in str(exc) else ""
        if any(full in str(w.message) for w in caught):
            # The same sentence reaches the pages and the report.
            assert _said(project, full)
            return "warned"
        delivered = _delivered(project)
    if delivered == baseline:
        return "unchanged"
    # A module that refuses by name leaves its family out, and the deck says
    # which field under CONDITIONS NOT ASSEMBLED (#523).
    return "stated" if any(full in text for text in delivered) else ""


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300"])
def test_no_numeric_input_can_be_deleted_in_silence(name):
    raw = _raw(name)
    with warnings.catch_warnings():
        warnings.simplefilter("error")       # the shipped file lacks nothing
        baseline = _delivered(io.project_from_dict(copy.deepcopy(raw)))
    fields = _fields(raw)
    assert len(fields) > 100
    verdicts = {full: _verdict(raw, path, baseline) for full, path in fields.items()}
    silent = sorted(full for full, verdict in verdicts.items() if not verdict)
    assert not silent, f"{name}: deleted with a changed delivery and no message: {silent}"
    # The reader's sentence is not the only answer: some are refused where used.
    assert {"warned", "refused"} <= set(verdicts.values())


@pytest.mark.parametrize("path", [
    ("landing", "strut_stroke_in"),                                  # N 3.167 to 26.98
    ("geometry", "empennage", "vtail", "rudder_deflection_deg"),     # VT-01 586 to 0 lb
    ("geometry", "empennage", "htail", "elevator_te_up_deg"),        # HT-03 -1,401 to -54 lb
    ("aileron_loads", "down_deflection_deg"),                        # 272 to 0 lb
    ("flap_loads", "flap_deflection_deg"),                           # 629 to 95 lb
    ("geometry", "landing_gear", "tread_in"),                        # no gear rolling moment
    ("landing", "tail_down_angle_deg"),                              # drag -1,045 to 0 lb
    ("speeds", "chosen_vc"),                                         # blank: derived
])
def test_the_rows_of_the_issue_are_named(path):
    """The issue's table, on ``ga6_normal``: each deleted field is in the sentence."""
    with pytest.warns(UserWarning, match="lacks 1 input field") as caught:
        project = io.project_from_dict(_without(_raw("ga6_normal"), path))
    assert any(_dotted(path) in str(w.message) for w in caught)
    assert _said(project, _dotted(path))


def test_a_list_member_and_a_short_list_and_a_section_are_named():
    raw = _raw("ga6_normal")
    del raw["tab_loads"]["tabs"][0]["deflection_deg"]
    del raw["geometry"]["landing_gear"]["main_gear"]
    lift = raw["aero_coeffs"]["cruise"]["lift"]
    assert len(lift) == 5
    del lift[3:]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        io.project_from_dict(raw)
    text = " ".join(str(w.message) for w in caught)
    assert "tab_loads.tabs[].deflection_deg" in text
    assert "geometry.landing_gear.main_gear (the whole section)" in text
    assert "aero_coeffs.cruise.lift (3 of 5 values)" in text


def _lists(node, path=()):
    """Every dict key of the file whose value is a list, as a path; the first
    member of a list stands for the rest."""
    if isinstance(node, dict):
        for key, value in node.items():
            if not path and key in _NOT_INPUT:
                continue
            if isinstance(value, list):
                yield (*path, key)
            yield from _lists(value, (*path, key))
    elif isinstance(node, list):
        for i, value in enumerate(node[:1]):
            yield from _lists(value, (*path, i))


#: A list whose absence is a statement about the airplane, with the reason.
_NO_SUCH_THING = {
    "tab_loads.tabs": "a tab section with no tab is an airplane with no tab: no tab file is written",
}


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300"])
def test_no_table_or_coordinate_can_be_deleted_in_silence(name):
    """#477, the gate of #515 carried to every list: a table, a coordinate, a
    list of records. Deleted, it is named on load, or the delivery is unchanged,
    or what is delivered says something it did not say before (a refusal, a
    consistency warning). ``ga6_normal`` had 12 silent ones, ``atr42_300`` 13."""
    raw = _raw(name)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        first = io.project_from_dict(copy.deepcopy(raw))
    baseline = _delivered(first)
    before = {c.message.render(UnitSystem.IMPERIAL) for c in consistency_warnings(first)}
    paths = {_dotted(path): path for path in _lists(raw)}
    assert len(paths) > 30
    silent = []
    for full, path in paths.items():
        if _verdict(raw, path, baseline) or full in _NO_SUCH_THING:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            project = io.project_from_dict(_without(raw, path))
            delivered = _delivered(project)
        refused = any("refused:" in text and text not in baseline for text in delivered)
        warned = {c.message.render(UnitSystem.IMPERIAL)
                  for c in consistency_warnings(project)} - before
        if not refused and not warned:
            silent.append(full)
    assert not silent, f"{name}: deleted with a changed delivery and no message: {silent}"


@pytest.mark.parametrize("path", [
    ("geometry", "landing_gear", "main_gear", "axle_static"),   # read as the datum: LG-19 moved
    ("geometry", "landing_gear", "nose_gear", "axle_compressed"),
    ("aero", "surfaces", 0, "twist"),                           # read as none: every wing case moved
    ("aero", "surfaces", 0, "profile_drag"),
    ("aero", "surfaces", 0, "section_cm"),
])
def test_a_deleted_table_or_coordinate_is_named(path):
    """#477: a list is an input as a number is. A coordinate the model starts at
    the datum and a table it starts empty were read in silence, since the first
    is written back as a tuple and the second as ``[]``."""
    with pytest.warns(UserWarning, match="lacks 1 input field") as caught:
        project = io.project_from_dict(_without(_raw("ga6_normal"), path))
    assert any(_dotted(path) in str(w.message) for w in caught)
    assert _said(project, _dotted(path))


@pytest.mark.parametrize("name, path, said", [
    ("ga6_normal", ("aero", "surfaces", 0, "section_slope"), "aero.surfaces['wing'].section_slope"),
    ("atr42_300", ("one_engine_out", "time_step_s"), "one_engine_out.time_step_s"),
    ("concept_regional_jet", ("speeds", "chosen_n"), "speeds.chosen_n"),
    ("concept_regional_jet", ("speeds", "chosen_nneg"), "speeds.chosen_nneg"),
])
def test_a_zero_that_was_a_division_by_zero_is_refused_by_field(name, path, said):
    """#477: each was a bare ``ZeroDivisionError`` from the middle of a module."""
    raw = _raw(name)
    node = raw
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = 0.0
    delivered = _delivered(io.project_from_dict(raw))
    assert any("refused" in text and said in text for text in delivered), said


@pytest.mark.parametrize("name", sorted(
    f[:-len(".project.json")] for f in os.listdir(_EXAMPLES) if f.endswith(".project.json")))
def test_a_file_sloads_wrote_lacks_nothing(name):
    """No shipped example is told anything, and neither is its saved form."""
    raw = _raw(name)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        project = io.project_from_dict(copy.deepcopy(raw))
        assert io.absent_inputs(project, raw) == []
        again = io.project_from_dict(io.project_to_dict(project))
    assert again.migration_notes == []


def _atr_engine(**changes):
    project = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    for field, value in changes.items():
        setattr(project.engines[0], field, value)
    return project


@pytest.mark.parametrize("field", ["takeoff_rpm", "max_cont_rpm"])
def test_a_zero_rpm_on_an_engine_with_a_propeller_is_refused_by_name(field):
    """In memory too, where no key is absent: the ATR's stoppage torque was
    delivered at -3,571 ft-lb for -24,473 with ``takeoff_rpm`` blank."""
    project = _atr_engine(**{field: 0.0})
    with pytest.raises(ValueError, match=f"EngineInput.{field} is zero and the engine "
                                         "has a propeller"):
        engine.run(project)


def test_a_zero_rpm_stays_legal_without_a_propeller():
    """A jet's entry: the rotors carry their own speeds."""
    project = io.load_project(os.path.join(_EXAMPLES, "concept_regional_jet.project.json"))
    eng = project.engines[0]
    assert eng.takeoff_rpm == 0.0 and eng.max_cont_rpm == 0.0 and eng.rotors
    assert engine.run(project).conditions


# ---- #538: a section the project lacks, and a wing table with no point -------

def _sections(node, path=()):
    """Every dict key of the file whose value is a dict, as a path; the first
    member of a list stands for the rest."""
    if isinstance(node, dict):
        for key, value in node.items():
            if not path and key in _NOT_INPUT:
                continue
            if isinstance(value, dict):
                yield (*path, key)
            yield from _sections(value, (*path, key))
    elif isinstance(node, list):
        for i, value in enumerate(node[:1]):
            yield from _sections(value, (*path, i))


def _new_messages(raw, edited):
    """What ``edited`` says that ``raw`` does not: its new consistency warnings,
    its new refusals, and the new comment lines of its deck (the record of
    conditions not assembled, #523; the flaps-down statement, design note 89)."""
    def said(data):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            project = io.project_from_dict(copy.deepcopy(data))
            delivered = _delivered(project)
        comments = {line for text in delivered if "BEGIN BULK" in text
                    for line in text.split("\n") if line.startswith("$")}
        return ({c.message.render(UnitSystem.IMPERIAL) for c in consistency_warnings(project)}
                | {text for text in delivered if "refused:" in text} | comments), delivered

    before, baseline = said(raw)
    after, delivered = said(edited)
    return after - before, delivered, baseline


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300"])
def test_no_section_can_be_deleted_in_silence(name):
    """#538. Each section of the file (a key that holds a record) deleted in
    turn: a new warning, a new refusal or a new line of the deck's header says
    so, or the delivery is unchanged. Nine of ``ga6_normal``'s were silent, among them the
    horizontal tail (no tail case in the deck, and no line saying why)."""
    raw = _raw(name)
    paths = {_dotted(path): path for path in _sections(raw)}
    assert len(paths) > 15
    silent = []
    for full, path in paths.items():
        new, delivered, baseline = _new_messages(raw, _without(raw, path))
        if not new and delivered != baseline:
            silent.append(full)
    assert not silent, f"{name}: deleted with a changed delivery and no message: {silent}"


@pytest.mark.parametrize("path", input_statements.STATED_SECTIONS)
def test_a_section_the_project_lacks_is_stated_by_path(path):
    """The statement names the section, on the warnings and (where a deck is
    still written) in the deck header under INPUT NOT ENTERED."""
    raw = _raw("ga6_normal")
    node = raw
    *head, last = path.split(".")
    for key in head:
        node = node[key]
    del node[last]
    new, delivered, _ = _new_messages(_raw("ga6_normal"), raw)
    assert any(text.startswith(f"{path} is not entered: ") for text in new), new
    decks = [text for text in delivered if "BEGIN BULK" in text]
    for deck in decks:
        assert "INPUT NOT ENTERED" in deck and path in deck


@pytest.mark.parametrize("table", input_statements.STATED_WING_TABLES)
def test_a_wing_table_with_no_point_is_stated(table):
    """An empty twist table is the stated way to say an untwisted wing, and it
    stays so (the owner's ruling): the delivery says the wing was analysed
    that way. Emptied on ``ga6_normal`` every wing case changed in silence."""
    raw = _raw("ga6_normal")
    wing = next(s for s in raw["aero"]["surfaces"] if s.get("name", "wing") == "wing")
    assert wing[table]
    wing[table] = []
    new, delivered, baseline = _new_messages(_raw("ga6_normal"), raw)
    assert delivered != baseline
    path = f"aero.surfaces['wing'].{table}"
    assert any(text.startswith(f"{path} holds no point: ") for text in new), new
    deck = next(text for text in delivered if "BEGIN BULK" in text)
    assert "INPUT NOT ENTERED" in deck and f".{table}" in deck


def test_a_project_that_enters_everything_states_nothing():
    for name in ("ga6_normal", "atr42_300", "baron_58", "concept_regional_jet"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            project = io.project_from_dict(_raw(name))
        assert input_statements.input_statements(project) == [], name
        deck = deliverables.render_set(project, "x", ("lra",))
        assert "INPUT NOT ENTERED" not in next(iter(deck.values())), name


def test_the_case_index_of_the_package_states_it_too():
    """The third surface (#538): the case index's notes carry the sentence, so
    a reader of the package who opens no deck still sees that no horizontal
    tail case is delivered, and why."""
    from sloads.models.report import default_spec
    from sloads.report.oracle_content import build_oracle_document
    from sloads.report.package_data import data_files

    raw = _raw("ga6_normal")
    del raw["geometry"]["empennage"]["htail"]
    next(s for s in raw["aero"]["surfaces"] if s.get("name", "wing") == "wing")["twist"] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        project = io.project_from_dict(raw)
        files = data_files(build_oracle_document(project, default_spec()))
    index = next(f.content for f in files if f.name.endswith("case_index.csv"))
    flat = " ".join(index.replace("#", " ").split())
    for sentence in input_statements.statement_lines(project):
        assert " ".join(sentence.split()) in flat, sentence
    assert "geometry.empennage.htail is not entered" in flat
    assert "aero.surfaces['wing'].twist holds no point" in flat


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
