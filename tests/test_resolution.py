"""One resolution of a shared result per build (#452).

``sloads.resolution`` lets a build ask ``select.default_envelope`` and
``select.default_critical`` once. One ATR report build used to resolve the V-n
matrix about 190 times, because each consumer came through the single owner and
the owner rebuilt it for each.

Three things are held here:

* the scope's own rules -- one build per scope, nothing kept outside it, a
  refusal not remembered, another project not served;
* **the contract is checked**: a project edited inside a scope is refused;
* the count -- a report build, a run of every module and a balanced-case build
  each resolve the V-n matrix once on a fixture that persists none.
"""

import glob
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import io, registry
from sloads.models import MissingInputError, Project
from sloads.models.report import ReportSpec
from sloads.modules import select
from sloads.modules.balance import build_balanced_cases
from sloads.report import oracle_content as oc
from sloads.resolution import (
    ProjectChangedInScope,
    held,
    resolution_scope,
    resolved,
)

_EXAMPLES = sorted(glob.glob(os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "*.project.json")))
_IDS = [os.path.basename(p).split(".")[0] for p in _EXAMPLES]


def _counter():
    calls = []

    def build():
        calls.append(1)
        return object()
    return calls, build


def test_outside_a_scope_every_call_builds():
    project = Project(name="p")
    calls, build = _counter()
    assert resolved(project, "k", build) is not resolved(project, "k", build)
    assert len(calls) == 2
    assert held(project, "k") is None


def test_inside_a_scope_one_build_serves_every_caller():
    project = Project(name="p")
    calls, build = _counter()
    with resolution_scope(project):
        first = resolved(project, "k", build)
        assert resolved(project, "k", build) is first
        assert held(project, "k") is first
        # A scope opened again for the same project joins the outer one.
        with resolution_scope(project):
            assert resolved(project, "k", build) is first
        assert resolved(project, "k", build) is first
    assert len(calls) == 1
    # Nothing outlives the scope.
    assert resolved(project, "k", build) is not first


def test_a_scope_serves_only_its_own_project():
    project, other = Project(name="p"), Project(name="q")
    calls, build = _counter()
    with resolution_scope(project):
        resolved(other, "k", build)
        resolved(other, "k", build)
        assert len(calls) == 2
        # An inner scope for another project has its own results, and the outer
        # scope's are back when it closes.
        mine = resolved(project, "k", build)
        with resolution_scope(other):
            theirs = resolved(other, "k", build)
            assert theirs is not mine
            assert resolved(other, "k", build) is theirs
        assert resolved(project, "k", build) is mine


def test_a_refusal_is_not_remembered():
    project = Project(name="p")
    attempts = []

    def build():
        attempts.append(1)
        raise MissingInputError("not yet")

    with resolution_scope(project):
        for _ in range(2):
            with pytest.raises(MissingInputError):
                resolved(project, "k", build)
    assert len(attempts) == 2


def test_a_project_edited_inside_a_scope_is_refused():
    """The contract, checked: a result resolved before an edit must not be
    handed out after it, so the scope refuses on exit and says why."""
    project = io.load_project(_EXAMPLES[0])
    with pytest.raises(ProjectChangedInScope), resolution_scope(project):
        project.name = project.name + " (edited)"


def test_an_exception_inside_a_scope_is_the_one_raised():
    """An edit followed by a failure reports the failure: the fingerprint
    check runs on a clean exit only."""
    project = io.load_project(_EXAMPLES[0])
    with pytest.raises(ZeroDivisionError), resolution_scope(project):
        project.name = "edited"
        raise ZeroDivisionError
    # ...and the scope is closed behind it.
    calls, build = _counter()
    resolved(project, "k", build)
    resolved(project, "k", build)
    assert len(calls) == 2


def _count_envelope_builds(monkeypatch):
    calls = []
    real = select._built_envelope

    def counted(project):
        calls.append(1)
        return real(project)
    monkeypatch.setattr(select, "_built_envelope", counted)
    return calls


@pytest.mark.parametrize("path", _EXAMPLES, ids=_IDS)
def test_a_report_build_resolves_the_vn_matrix_once(path, monkeypatch):
    """**The count guard.** No shipped fixture persists an envelope, so every
    consumer in the document asks ``default_envelope`` to build one. Once for
    each of the build's two projects: the FAR 23 reduction the pages read, and
    the project as entered the load files read (design note 87)."""
    project = io.load_project(path)
    assert project.envelope is None, "the fixture persists an envelope: count nothing"
    calls = _count_envelope_builds(monkeypatch)
    oc.build_oracle_document(project, ReportSpec())
    assert len(calls) == 2


def test_a_scope_for_an_outer_project_joins_it_through_another():
    """Two projects, one resolution each, however the scopes nest (#482)."""
    a, b = io.load_project(_EXAMPLES[0]), io.load_project(_EXAMPLES[1])
    with resolution_scope(a):
        first = select.default_envelope(a)
        with resolution_scope(b):
            other = select.default_envelope(b)
            with resolution_scope(a):
                assert select.default_envelope(a) is first
            assert select.default_envelope(b) is other
        assert select.default_envelope(a) is first


@pytest.mark.parametrize("path", _EXAMPLES, ids=_IDS)
def test_run_all_and_the_balanced_cases_each_resolve_it_once(path, monkeypatch):
    project = io.load_project(path)
    calls = _count_envelope_builds(monkeypatch)
    registry.run_all_modules(project)
    assert len(calls) == 1
    del calls[:]
    build_balanced_cases(project)
    assert len(calls) <= 1


def test_the_resolved_set_is_the_one_a_fresh_call_returns():
    """The shared result is the same answer, not a different one: the critical
    conditions inside a scope equal those of an unscoped call."""
    project = io.load_project(_EXAMPLES[0])
    fresh = select.default_critical(project)
    with resolution_scope(project):
        first = select.default_critical(project)
        again = select.default_critical(project)
        threaded = select.default_critical(project, select.default_envelope(project))
    assert again is first and threaded is first
    assert first == fresh


def test_a_part_selection_does_not_strip_the_shared_matrix_of_its_ids():
    """``body_loads`` stamps the fuselage conditions alone. On a shared matrix
    that used to clear every point and leave only the ``F-`` ids, so Appendix A
    lost ``VT-01, VT-02, VT-03`` from ``ga6_normal``'s case 14 as soon as the
    report build shared one matrix (#452)."""
    from sloads.modules.body_loads import build_body_loads

    project = io.load_project(next(p for p in _EXAMPLES if "ga6_normal" in p))
    with resolution_scope(project):
        env = select.default_envelope(project)
        select.default_critical(project)
        before = {p.case: [r.case_id for r in p.case_refs] for p in env.vn}
        build_body_loads(project)
        after = {p.case: [r.case_id for r in p.case_refs] for p in env.vn}
    assert any(before.values())
    assert after == before


if __name__ == "__main__":  # zero-dependency self-runner
    sys.exit(pytest.main([__file__, "-n", "0", "-q"]))
