#!/usr/bin/env python
"""Build ``docs/20_theory/VALIDATION.md``, the validation matrix (#413).

The matrix answers, for each registered module, *what is the evidence and what
did it measure*: the printed figure, the computed value, the difference, the
tolerance the test allows and, where that tolerance is wider than the ±0.1 %
band, the reason its test states (``# band:``, #304).

**Where the rows come from.** ``tests/module_gates.py`` names each module's gate
tests. This script runs exactly those tests in process with a recorder that
wraps ``math.isclose`` and ``pytest.approx``'s scalar comparison, so every
comparison a gate test makes is captured with its values, its tolerances and its
line. An ``assert <expr> == <number>`` in a passing gate test is an exact match
and is read from the test's source. The test files are not changed.

Oracle-locked modules get one row per printed figure, then the independent
closure that stands beside it (#406); closure-locked modules have no printed
figure, so they get their invariant and their tests' outcome.

**When it runs: at the release cut** (``RELEASE_PROCESS.md`` §4 step 2). The
file states the version it was measured on, and ``tests/test_validation_matrix.py``
refuses one whose version is not the latest release in the changelog, so a cut
cannot skip it. The tagged tree's copy is that release's verification baseline.

    .venv/bin/python scripts/build_validation.py            # write the matrix
    .venv/bin/python scripts/build_validation.py --check    # exit 1 if a gate fails
"""

from __future__ import annotations

import argparse
import ast
import datetime as _dt
import io
import math
import re
import sys
import tokenize
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
OUT = ROOT / "docs" / "20_theory" / "VALIDATION.md"

#: The oracle band (Decision 3), the same value ``tests/test_tolerance_band.py`` holds.
BAND = 1e-3

_PAGE = re.compile(r"\bp\d{2,3}\b|\bCh\s+\d+\b")
_MARK = "band:"
_COMPOUND = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
             ast.For, ast.While, ast.If, ast.With, ast.Try)


@dataclass
class Row:
    """One comparison a gate test made."""

    test: str
    line: int                 # the comparison's line in the test file
    test_line: int            # the line in the test function that led to it
    printed: float
    computed: float
    rel: float
    abs_: float
    exact: bool = False
    page: str = ""
    reason: str = ""


@dataclass
class ModuleRecord:
    name: str
    kind: str
    cites: str
    tests: Tuple[str, ...]
    closures: Tuple[str, ...] = ()
    invariant: str = ""
    no_closure: str = ""
    validations: Tuple[str, ...] = ()
    validated_against: str = ""
    outcomes: Dict[str, str] = field(default_factory=dict)
    rows: List[Row] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Recording                                                                   #
# --------------------------------------------------------------------------- #

class _Recorder:
    """A pytest plugin that captures each tolerance comparison a gate test makes."""

    def __init__(self) -> None:
        self.item = None
        self.raw: Dict[str, list] = {}
        self.outcomes: Dict[str, str] = {}

    def _site(self):
        """(comparison line, test-function line) of the running test's file."""
        path = str(self.item.path)
        name = self.item.originalname
        site = test_line = None
        why = ""
        frame = sys._getframe(2)
        while frame is not None:
            if frame.f_code.co_filename == path:
                if site is None:
                    site = frame.f_lineno
                    stated = frame.f_locals.get("why")
                    why = stated if isinstance(stated, str) else ""
                if frame.f_code.co_name == name:
                    test_line = frame.f_lineno
                    break
            frame = frame.f_back
        return site, test_line, why

    def record(self, a, b, rel, abs_, ok, approx):
        if self.item is None:
            return
        try:
            a, b = float(a), float(b)
        except (TypeError, ValueError):
            return
        site, test_line, why = self._site()
        if site is None:
            return
        self.raw.setdefault(self.item.nodeid, []).append(
            (site, test_line or site, a, b, float(rel), float(abs_), bool(ok), approx, why))

    def pytest_runtest_call(self, item):
        self.item = item

    def pytest_runtest_teardown(self):
        self.item = None

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.outcomes[report.nodeid] = report.outcome


def _patched(recorder: _Recorder):
    """Install the recording wrappers; return a function that removes them."""
    import pytest

    # The class is taken from the public call: the private module that holds it
    # moved in pytest 9.2 (#492).
    ApproxScalar = type(pytest.approx(1.0))
    real_isclose = math.isclose
    real_eq = ApproxScalar.__eq__

    def isclose(a, b, *, rel_tol=1e-9, abs_tol=0.0):
        ok = real_isclose(a, b, rel_tol=rel_tol, abs_tol=abs_tol)
        recorder.record(a, b, rel_tol, abs_tol, ok, approx=False)
        return ok

    def eq(self, actual):
        ok = real_eq(self, actual)
        if self.rel is None and self.abs is None:
            rel, abs_ = 1e-6, 1e-12
        elif self.rel is None:
            rel, abs_ = 0.0, self.abs
        else:
            rel, abs_ = self.rel, 1e-12 if self.abs is None else self.abs
        # approx(expected): the expected is the reference, the other side computed.
        recorder.record(actual, self.expected, rel, abs_, ok, approx=True)
        return ok

    math.isclose = isclose
    ApproxScalar.__eq__ = eq

    def undo():
        math.isclose = real_isclose
        ApproxScalar.__eq__ = real_eq
    return undo


# --------------------------------------------------------------------------- #
# Reading the test source                                                     #
# --------------------------------------------------------------------------- #

def _number(node) -> Optional[float]:
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class _Source:
    """One test file's syntax tree, comments and the lookups the rows need."""

    def __init__(self, path: Path) -> None:
        self.text = path.read_text(encoding="utf-8")
        self.lines = self.text.splitlines()
        self.tree = ast.parse(self.text)
        self.comments: Dict[int, str] = {}
        for tok in tokenize.generate_tokens(io.StringIO(self.text).readline):
            if tok.type == tokenize.COMMENT and _MARK in tok.string:
                self.comments[tok.start[0]] = tok.string.split(_MARK, 1)[1].strip()
        self.functions = {n.name: n for n in ast.walk(self.tree)
                          if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        self.stmts = [n for n in ast.walk(self.tree) if isinstance(n, ast.stmt)]
        self.calls = [n for n in ast.walk(self.tree) if isinstance(n, ast.Call)]

    def _stmt_at(self, line: int):
        """The innermost simple statement spanning ``line``."""
        best = None
        for s in self.stmts:
            if (s.lineno <= line <= (s.end_lineno or s.lineno)
                    and not isinstance(s, _COMPOUND)
                    and (best is None or s.lineno >= best.lineno)):
                best = s
        return best

    def _enclosing_function(self, line: int):
        best = None
        for f in self.functions.values():
            if (f.lineno <= line <= (f.end_lineno or f.lineno)
                    and (best is None or f.lineno >= best.lineno)):
                best = f
        return best

    def _reason_in(self, first: int, last: int) -> str:
        for ln in range(first, last + 1):
            if ln in self.comments:
                return self.comments[ln]
        return ""

    def reason(self, line: int, test_line: int) -> str:
        """The reason the test states for the tolerance of the comparison at ``line``."""
        if test_line != line:
            found = self._reason_in(test_line, test_line)
            if found:
                return found
        stmt = self._stmt_at(line)
        if stmt is not None:
            found = self._reason_in(stmt.lineno, stmt.end_lineno or stmt.lineno)
            if found:
                return found
        # The tolerance came by name: a constant's line, or a helper's default.
        names = set()
        for call in self.calls:
            if call.lineno <= line <= (call.end_lineno or call.lineno):
                for kw in call.keywords:
                    if kw.arg in ("rel_tol", "rel") and isinstance(kw.value, ast.Name):
                        names.add(kw.value.id)
        for s in self.stmts:
            targets = (s.targets if isinstance(s, ast.Assign)
                       else [s.target] if isinstance(s, ast.AnnAssign) else [])
            if any(isinstance(t, ast.Name) and t.id in names for t in targets):
                found = self._reason_in(s.lineno, s.end_lineno or s.lineno)
                if found:
                    return found
        fn = self._enclosing_function(line)
        if fn is not None:
            return self._reason_in(fn.lineno, fn.body[0].lineno - 1 if fn.body else fn.lineno)
        return ""

    def literal_first(self, line: int) -> bool:
        """Whether the comparison at ``line`` puts the printed literal first."""
        for call in self.calls:
            if call.lineno <= line <= (call.end_lineno or call.lineno) and len(call.args) >= 2:
                func = call.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                if name == "isclose":
                    return _number(call.args[0]) is not None and _number(call.args[1]) is None
        return False

    def page(self, test: str, line: int, fallback: str) -> str:
        """The last page cited in ``test`` at or above ``line``."""
        fn = self.functions.get(test)
        first = fn.lineno if fn is not None else line
        found = ""
        for ln in range(first, line + 1):
            for m in _PAGE.finditer(self.lines[ln - 1]):
                found = m.group(0)
        return found or fallback

    def exact_asserts(self, test: str):
        """``(line, number)`` for each ``assert <expr> == <number>`` in ``test``."""
        fn = self.functions.get(test)
        if fn is None:
            return []
        out = []
        for node in ast.walk(fn):
            if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
                cmp = node.test
                if len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.Eq):
                    value = _number(cmp.comparators[0])
                    if value is not None:
                        out.append((node.lineno, value))
        return sorted(out)


# --------------------------------------------------------------------------- #
# Running                                                                     #
# --------------------------------------------------------------------------- #

def _gates():
    sys.path.insert(0, str(TESTS))
    from module_gates import GATES
    return GATES


def measure() -> List[ModuleRecord]:
    """Run every gate test with the recorder and assemble the per-module records."""
    import pytest

    gates = _gates()
    ids = [f"tests/test_{m}.py::{t}" for m, g in gates.items()
           for t in g.tests + g.closures + g.validations]
    recorder = _Recorder()
    undo = _patched(recorder)
    try:
        code = pytest.main(["-q", "-n", "0", "-p", "no:cacheprovider", "--no-header",
                            "-W", "ignore", *ids], plugins=[recorder])
    finally:
        undo()
    if code not in (0, 1):
        raise SystemExit(f"pytest could not run the gate tests (exit {code})")

    records = []
    for module, gate in gates.items():
        rec = ModuleRecord(module, gate.kind, gate.cites, gate.tests,
                           gate.closures, gate.invariant, gate.no_closure,
                           gate.validations, gate.validated_against)
        src = _Source(TESTS / f"test_{module}.py")
        fallback = (_PAGE.findall(gate.cites) or [""])[0]
        for test in gate.tests + gate.closures + gate.validations:
            prefix = f"tests/test_{module}.py::{test}"
            nodes = sorted(n for n in recorder.outcomes if n == prefix or n.startswith(prefix + "["))
            outcomes = [recorder.outcomes[n] for n in nodes]
            if not outcomes:
                state = "not run"
            elif all(o == "passed" for o in outcomes):
                state = "passed"
            elif any(o == "failed" for o in outcomes):
                state = "failed"
            else:
                state = "skipped"
            rec.outcomes[test] = state
            if gate.kind != "oracle" or test not in gate.tests:
                continue
            passed = state == "passed"
            for node in nodes:
                for site, test_line, a, b, rel, abs_, ok, approx, why in recorder.raw.get(node, []):
                    if not ok and passed:
                        continue          # a probe the test makes, not an asserted figure
                    printed, computed = (a, b) if (not approx and src.literal_first(site)) else (b, a)
                    rec.rows.append(Row(test, site, test_line, printed, computed, rel, abs_,
                                        page=src.page(test, test_line, fallback),
                                        reason=why or src.reason(site, test_line)))
            if passed:
                for line, value in src.exact_asserts(test):
                    rec.rows.append(Row(test, line, line, value, value, 0.0, 0.0, exact=True,
                                        page=src.page(test, line, fallback)))
        rec.rows.sort(key=lambda r: (gate.tests.index(r.test), r.test_line, r.line))
        records.append(rec)
    return records


# --------------------------------------------------------------------------- #
# Rendering                                                                   #
# --------------------------------------------------------------------------- #

def _fmt(x: float) -> str:
    if x == 0:
        return "0"
    return f"{x:.6g}".replace("-", "−")


def _delta(r: Row) -> Optional[float]:
    """Computed minus printed, relative to the printed figure (#447's sign)."""
    if r.printed == 0:
        return None
    return (r.computed - r.printed) / r.printed * 100.0


def _allowed(r: Row) -> float:
    """The difference the test allows at this figure, as a fraction of it."""
    if r.exact or r.printed == 0:
        return 0.0
    return max(r.rel, r.abs_ / abs(r.printed))


def _wide(r: Row) -> bool:
    return _allowed(r) > BAND * (1 + 1e-9)


def _pct(d: Optional[float]) -> str:
    if d is None:
        return "—"
    return f"{d:+.3f}".replace("-", "−")


def _tol(r: Row) -> str:
    if r.exact:
        return "exact"
    parts = []
    if r.rel >= 1e-6:
        parts.append(f"±{r.rel * 100:.3g} %")
    if r.abs_ > 1e-9 and r.abs_ >= r.rel * abs(r.printed):
        shown = f"±{_fmt(r.abs_)}"
        if r.printed:
            shown += f" ({r.abs_ / abs(r.printed) * 100:.2g} %)"
        parts.append(shown)
    return " or ".join(parts) or "exact"


def _anchor(name: str) -> str:
    return name.lower()


def render(records: List[ModuleRecord], version: str, when: str) -> str:
    out: List[str] = []
    w = out.append
    w("# Validation Matrix")
    w("")
    w(f"**Measured on sloads {version}, {when}.** Generated by "
      "[`scripts/build_validation.py`](../../scripts/build_validation.py) at each "
      "release cut (`RELEASE_PROCESS.md` §4 step 2); do not edit. The copy in a "
      "release's tagged tree is that release's verification baseline.")
    w("")
    w("Each registered module's gate is named in "
      "[`tests/module_gates.py`](../../tests/module_gates.py); what the two kinds of "
      "evidence mean is in [Validation Rationale](03_validation_rationale.md). "
      "For an oracle-locked module, each row is one printed figure its gate tests "
      "assert: the printed value, the value sloads computed, the difference "
      "relative to the printed value, and the tolerance the test allows. A "
      "tolerance wider than the ±0.1 % band carries the reason its test states; "
      "the approved deviations are in "
      "[Approved Corrections](02_approved_corrections.md). A printed figure can "
      "only show that sloads repeats the manual, so each oracle-locked module also "
      "has an independent physics closure beside it, or states why none can "
      "exist. A closure-locked module has no printed figure: its invariant and its "
      "tests' outcome are listed.")
    w("")
    w("**Verification and validation.** An oracle and a closure are both "
      "*verification*: the method is implemented as stated, and its loads balance. "
      "*Validation* is a comparison with a source sloads does not contain. The "
      "summary's last column names the modules that have one; every other row is "
      "verification only.")
    w("")
    w("Reproduce: `.venv/bin/python scripts/build_validation.py`.")
    w("")
    w("## Summary")
    w("")
    w("| Module | Evidence | Source | Figures | Largest \\|Δ\\| % | Allowed wider than ±0.1 % | "
      "Closure | Gate | Validation |")
    w("|---|---|---|---:|---:|---:|---|---|---|")
    for rec in records:
        states = set(rec.outcomes.values())
        gate = "passed" if states == {"passed"} else ", ".join(sorted(states))
        link = f"[`{rec.name}`](#{_anchor(rec.name)})"
        valid = "yes" if rec.validations else "—"
        if rec.kind == "oracle":
            deltas = [abs(d) for d in map(_delta, rec.rows) if d is not None]
            largest = f"{max(deltas):.3f}" if deltas else "—"
            wide = sum(1 for r in rec.rows if _wide(r))
            source = (_PAGE.findall(rec.cites) or ["Appendix A"])[0]
            closure = "none (stated)" if rec.no_closure else "yes"
            w(f"| {link} | oracle | {source} | {len(rec.rows)} | {largest} | {wide} | {closure} | {gate} | {valid} |")
        else:
            w(f"| {link} | closure | — | — | — | — | the gate | {gate} | {valid} |")
    w("")
    for rec in records:
        w(f"## {rec.name}")
        w("")
        w(f"**{rec.kind.capitalize()}.** {rec.cites}.")
        w("")
        for test in rec.tests:
            w(f"- `tests/test_{rec.name}.py::{test}` — {rec.outcomes.get(test, 'not run')}")
        w("")
        if rec.closures:
            w(f"**Independent closure.** {rec.invariant[0].upper()}{rec.invariant[1:]}.")
            w("")
            for test in rec.closures:
                w(f"- `tests/test_{rec.name}.py::{test}` — {rec.outcomes.get(test, 'not run')}")
            w("")
        elif rec.no_closure:
            w(f"**No independent closure.** {rec.no_closure[0].upper()}{rec.no_closure[1:]}.")
            w("")
        if rec.validations:
            w(f"**Validation.** {rec.validated_against[0].upper()}{rec.validated_against[1:]}.")
            w("")
            for test in rec.validations:
                w(f"- `tests/test_{rec.name}.py::{test}` — {rec.outcomes.get(test, 'not run')}")
            w("")
        if rec.kind != "oracle":
            continue
        if not rec.rows:
            w("No figure was recorded.")
            w("")
            continue
        w("| Test line | Page | Printed | Computed | Δ % | Tolerance | Reason |")
        w("|---|---|---:|---:|---:|---|---|")
        for r in rec.rows:
            reason = r.reason.replace("|", "\\|") if _wide(r) else ""
            w(f"| [{r.test_line}](../../tests/test_{rec.name}.py#L{r.test_line}) | {r.page} | "
              f"{_fmt(r.printed)} | {_fmt(r.computed)} | {_pct(_delta(r))} | "
              f"{_tol(r)} | {reason} |")
        w("")
    return "\n".join(out).rstrip() + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="measure only; exit 1 if any gate test does not pass")
    args = ap.parse_args(argv)

    sys.path.insert(0, str(ROOT))
    from sloads import __version__

    records = measure()
    failed = [f"{r.name}::{t}" for r in records for t, s in r.outcomes.items() if s != "passed"]
    if args.check:
        print("\n".join(failed) or "every gate test passed")
        return 1 if failed else 0
    if failed:
        print("gate tests did not pass; the matrix is not written:\n  " + "\n  ".join(failed),
              file=sys.stderr)
        return 1
    OUT.write_text(render(records, __version__, _dt.date.today().isoformat()), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
