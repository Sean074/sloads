"""No test tolerance is looser than the oracle band without a reason on its line (#304).

The suite's band is ±0.1 % (``PROJECT_GUIDE.md`` Decision 3; ``rel_tol=1e-3``).
A passing assertion records no margin, so a looser ``rel_tol`` that nobody
explains cannot be told apart from a disagreement nobody has looked at. This
guard walks every test file's syntax tree and refuses a relative tolerance
above :data:`BAND` unless a ``# band: <reason>`` comment sits on the statement
that sets it:

* a ``rel_tol=`` or ``rel=`` keyword on any call -- ``math.isclose``,
  ``pytest.approx`` or a test's own helper;
* the default of a helper parameter named ``rel`` or ``rel_tol``;
* a module- or function-level constant passed by name: the reason goes on the
  constant's own line, once.

A tolerance imported from ``sloads`` is the package's own stated band and
carries its reason at its owner. A name the guard cannot resolve fails: the
guard reads every tolerance or it reads none.

The reason says why the band is wider: a print resolution belongs in
``abs_tol`` instead, an approved correction names its register entry, an open
disagreement names its issue.
"""

import ast
import importlib
import io
import operator
import os
import tokenize
from pathlib import Path

#: The oracle band (Decision 3): ±0.1 %, ``math.isclose(rel_tol=1e-3)``.
BAND = 1e-3

_MARK = "band:"
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow}
_KEYWORDS = ("rel_tol", "rel")
_TESTS = Path(__file__).resolve().parent


def _comment_lines(src: str) -> set:
    """Line numbers carrying a ``# band:`` comment."""
    lines = set()
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT and _MARK in tok.string:
            lines.add(tok.start[0])
    return lines


def _number(node, env):
    """The numeric value of ``node`` under the constants in ``env``, or None."""
    try:
        return float(ast.literal_eval(node))
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        pass
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id][0]
    if isinstance(node, ast.BinOp):
        left, right = _number(node.left, env), _number(node.right, env)
        if left is not None and right is not None:
            op = _OPS.get(type(node.op))
            try:
                return float(op(left, right)) if op else None
            except ArithmeticError:
                return None
    return None


def _constants(body, env):
    """Name -> (value, first line, last line) for the numeric constants in ``body``."""
    out = dict(env)
    for stmt in body:
        if isinstance(stmt, ast.Assign):
            targets = stmt.targets
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets = [stmt.target]
        else:
            continue
        value = _number(stmt.value, out)
        for target in targets:
            if isinstance(target, ast.Name) and value is not None:
                out[target.id] = (value, stmt.lineno, stmt.end_lineno)
    return out


def _imported(tree):
    """Names imported from ``sloads``, resolved to their values where numeric."""
    out = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and (stmt.module or "").startswith("sloads"):
            module = importlib.import_module(stmt.module)
            for alias in stmt.names:
                value = getattr(module, alias.name, None)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[alias.asname or alias.name] = float(value)
    return out


def _params(fn):
    a = fn.args
    return {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}


def unexplained(path: Path):
    """``(line, text)`` for each tolerance in ``path`` looser than the band with no reason."""
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    marked = _comment_lines(src)
    imported = _imported(tree)
    found = []

    def reasoned(first, last):
        return any(line in marked for line in range(first, last + 1))

    def check(value_node, stmt, env, params, what):
        if isinstance(value_node, ast.Name) and value_node.id in imported:
            return                                   # the package's band, reasoned at its owner
        if isinstance(value_node, ast.Name) and value_node.id in params \
                and value_node.id not in env:
            return                                   # a helper's parameter: its default is checked
        value = _number(value_node, env)
        if value is None:
            found.append((value_node.lineno, f"{what}={ast.unparse(value_node)} (unresolved)"))
            return
        if value <= BAND * (1 + 1e-9):
            return
        if isinstance(value_node, ast.Name) and value_node.id in env:
            _, first, last = env[value_node.id]
            if reasoned(first, last):
                return
            found.append((first, f"{value_node.id} = {value:g}"))
            return
        if not reasoned(stmt.lineno, stmt.end_lineno):
            found.append((value_node.lineno, f"{what}={value:g}"))

    def visit(node, env, params, stmt):
        for child in ast.iter_child_nodes(node):
            child_env, child_params = env, params
            child_stmt = child if isinstance(child, ast.stmt) else stmt
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = child.args
                positional = a.posonlyargs + a.args
                pairs = list(zip(positional[len(positional) - len(a.defaults):], a.defaults))
                pairs += [(k, d) for k, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None]
                for arg, default in pairs:
                    if arg.arg in _KEYWORDS:
                        check(default, child, env, set(), f"default {arg.arg}")
                child_params = params | _params(child)
                child_env = _constants(child.body, {k: v for k, v in env.items()
                                                    if k not in _params(child)})
            if isinstance(child, ast.Call):
                for kw in child.keywords:
                    if kw.arg in _KEYWORDS:
                        check(kw.value, child_stmt, child_env, child_params, kw.arg)
            visit(child, child_env, child_params, child_stmt)

    visit(tree, _constants(tree.body, {}), set(), tree)
    return sorted(set(found))


def _test_files():
    return sorted(p for p in _TESTS.rglob("*.py") if "__pycache__" not in p.parts)


def test_no_tolerance_is_looser_than_the_band_without_a_reason():
    misses = [f"{p.relative_to(_TESTS)}:{line}  {text}"
              for p in _test_files() for line, text in unexplained(p)]
    assert not misses, (
        f"{len(misses)} tolerance(s) looser than ±{BAND:.1%} with no '# {_MARK} <reason>' "
        "on the statement (#304) -- tighten to the band, move a print resolution to "
        "abs_tol, or state why:\n  " + "\n  ".join(misses))


def test_the_guard_sees_each_form(tmp_path):
    """Each way a test spells a tolerance is read, and a reason clears it."""
    sample = tmp_path / "sample.py"
    sample.write_text(
        "import math\nimport pytest\n"
        "WIDE = 5e-3\n"
        "OK = 1e-3\n"
        "WHY = 2e-2  # band: a chart-reading band\n"
        "def _close(a, e, rel=2e-3):\n"
        "    return math.isclose(a, e, rel_tol=rel)\n"
        "def test_x():\n"
        "    local = 4e-3\n"
        "    assert math.isclose(1, 1, rel_tol=2e-3)\n"
        "    assert math.isclose(1, 1, rel_tol=2e-3)  # band: stated\n"
        "    assert 1 == pytest.approx(1, rel=1e-2)\n"
        "    assert math.isclose(1, 1, rel_tol=WIDE)\n"
        "    assert math.isclose(1, 1, rel_tol=OK)\n"
        "    assert math.isclose(1, 1, rel_tol=WHY)\n"
        "    assert math.isclose(1, 1, rel_tol=local)\n"
        "    assert _close(1, 1, rel=3e-3)\n"
        "    assert math.isclose(1, 1,\n"
        "                        rel_tol=2e-3)  # band: on the statement's last line\n"
        "    assert math.isclose(1, 1, rel_tol=unknown_name)\n",
        encoding="utf-8")
    lines = [line for line, _ in unexplained(sample)]
    assert lines == [3, 6, 9, 10, 12, 17, 20], unexplained(sample)


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([os.path.abspath(__file__), "-q", "-n", "0"]))
