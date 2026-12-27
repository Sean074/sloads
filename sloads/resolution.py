"""One resolution of a shared result per build (#452).

A report build, a page's figure block and ``run_all_modules`` each ask the same
pure questions of one :class:`~sloads.models.Project` many times over: the V-n
matrix (:func:`sloads.modules.select.default_envelope`) and the critical-load
set (:func:`~sloads.modules.select.default_critical`) are each the *single
owner* of their answer, and every consumer comes through them -- so on a
project that persists neither, every consumer rebuilt them. One ATR report
build resolved the envelope about 190 times.

:func:`resolution_scope` gives a build one answer to each. Inside the scope an
owner wrapped in :func:`resolved` computes once for the scope's project and
returns that result to every later caller; outside any scope, or for another
project, it computes as before. Nothing outlives the scope.

**The contract is that the project does not change inside the scope**, and it
is checked, not assumed: the scope fingerprints the project on entry and
refuses on a clean exit if the fingerprint moved, because a result resolved
before the change would have been handed out after it. Enter a scope around a
computation, never around code that edits the project.

The shared result is the same object for every caller. SELECT stamps case ids
and feasibility flags onto it, so an owner whose answer is stored on the project
hands a scope a copy (``select.default_envelope``, ``select.default_critical``).
"""

from __future__ import annotations

import pickle
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import Any, Callable, Dict, Hashable, Iterator, Optional, TypeVar, cast

from .models import Project

T = TypeVar("T")
F = TypeVar("F", bound=Callable[..., Any])


class _Scope:
    __slots__ = ("fingerprint", "memo", "outer", "project")

    def __init__(self, project: Project, outer: "Optional[_Scope]") -> None:
        self.project = project
        self.outer = outer
        self.fingerprint = _fingerprint(project)
        self.memo: Dict[Hashable, object] = {}


_ACTIVE: ContextVar[Optional[_Scope]] = ContextVar("sloads_resolution_scope",
                                                   default=None)


def _fingerprint(project: Project) -> bytes:
    """Every field the project holds, persisted or not, as bytes."""
    return pickle.dumps(project)


class ProjectChangedInScope(RuntimeError):
    """The project was edited inside a :func:`resolution_scope`."""


@contextmanager
def resolution_scope(project: Project) -> Iterator[None]:
    """Resolve each :func:`resolved` owner once for ``project`` within the block.

    Re-entrant: a scope opened for the project an outer scope already holds
    joins it, so a report build that runs ``run_all_modules`` shares one set of
    results. A scope for a *different* project replaces the outer one for its
    own block and restores it after; inside it, a scope for the outer project
    joins the outer one again. A report build holds two projects that way, the
    one entered and its FAR 23 reduction, and resolves each once (#482).
    """
    outer = _ACTIVE.get()
    held_by = outer
    while held_by is not None and held_by.project is not project:
        held_by = held_by.outer
    if held_by is not None:
        joined = _ACTIVE.set(held_by)
        try:
            yield
        finally:
            _ACTIVE.reset(joined)
        return
    scope = _Scope(project, outer)
    token = _ACTIVE.set(scope)
    try:
        yield
    finally:
        _ACTIVE.reset(token)
    # Reached on a clean exit only: an exception has already left through the
    # ``finally`` above, and it is the news.
    if _fingerprint(project) != scope.fingerprint:
        raise ProjectChangedInScope(
            "the project changed inside a resolution scope, so a result resolved "
            "before the change may have been used after it; open the scope "
            "around the computation only")


def resolved(project: Project, key: Hashable, build: Callable[[], T]) -> T:
    """``build()``, once per scope for the scope's own project.

    Outside a scope, or for a project the scope does not hold, this is
    ``build()``. A build that raises is not remembered: the refusal is raised
    again by the next caller's own attempt.
    """
    scope = _ACTIVE.get()
    if scope is None or scope.project is not project:
        return build()
    if key not in scope.memo:
        scope.memo[key] = build()
    return scope.memo[key]  # type: ignore[return-value]


def in_scope(project: Project) -> bool:
    """Whether the **active** scope holds ``project``, so it may not be written
    to. A project held only by an outer scope is not asked for here: a build
    that turns back to it reopens its scope, which rejoins the outer one."""
    scope = _ACTIVE.get()
    return scope is not None and scope.project is project


def scoped(fn: F) -> F:
    """``fn(project, ...)`` run inside a :func:`resolution_scope` for its first
    argument: the decorator for a build's entry point."""
    @wraps(fn)
    def run(project: Project, *args: Any, **kwargs: Any) -> Any:
        with resolution_scope(project):
            return fn(project, *args, **kwargs)
    return cast(F, run)


def held(project: Project, key: Hashable) -> Optional[object]:
    """The result the scope already holds for ``key``, or ``None``: lets an
    owner recognise its own shared result when a caller hands it back."""
    scope = _ACTIVE.get()
    if scope is None or scope.project is not project:
        return None
    return scope.memo.get(key)


__all__ = ["ProjectChangedInScope", "held", "in_scope", "resolution_scope", "resolved",
           "scoped"]
