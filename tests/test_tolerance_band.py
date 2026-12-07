"""No test tolerance is looser than the oracle band without a reason on its line (#304, #449).

The suite's band is ±0.1 % (``PROJECT_GUIDE.md`` Decision 3; ``rel_tol=1e-3``).
A passing assertion records no margin, so a looser tolerance that nobody
explains cannot be told apart from a disagreement nobody has looked at. This
guard walks every test file's syntax tree and refuses a tolerance wider than
the band unless a ``# band: <reason>`` comment sits on the statement that sets
it.

**Relative tolerances** above :data:`BAND`:

* a ``rel_tol=`` or ``rel=`` keyword on any call -- ``math.isclose``,
  ``pytest.approx`` or a test's own helper;
* the default of a helper parameter named ``rel`` or ``rel_tol``;
* a module- or function-level constant passed by name: the reason goes on the
  constant's own line, once.

**Absolute tolerances** (#449). An ``abs_tol=`` or ``abs=`` against a figure
written in the test is that figure's print resolution: it may be as wide as
half the figure's last written digit, or as ±0.1 % of it, whichever is wider.
Beyond both it needs the reason. The digits are counted as written, so
``41`` reads to ±0.5 and ``41.0`` to ±0.05: write a figure with the digits its
source prints. Two cases are outside the rule: an expectation of zero (a
closure residual, which prints nothing), and an expectation the test computes.

**Helpers.** A tolerance that is a call to a module-level helper is reasoned
on that helper's ``def`` line, once. A helper's ``allow=`` (an absolute
allowance on top of its own gate) is a widening by definition and needs a
``why="..."`` on the same call, or the reason comment.

A tolerance imported from ``sloads`` is the package's own stated band and
carries its reason at its owner. A name the guard cannot resolve fails: the
guard reads every tolerance or it reads none.

The reason says why the band is wider: an approved correction names its
register entry, an open disagreement names its issue, a quoted figure names
where its rounding comes from.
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
_ABS_KEYWORDS = ("abs_tol", "abs")
#: Calls whose expected value has a known position: name -> index of that argument.
_EXPECTED_ARG = {"isclose": 1, "approx": 0}
#: Keywords by which a test helper takes an absolute allowance on top of its own gate.
_ALLOWANCES = ("allow",)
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


def _half_digit(node, src):
    """Half the last written digit of a numeric literal, or None if ``node`` is not one.

    The syntax tree holds ``0.0100`` and ``0.01`` as one number, so the digits
    are read from the source text.
    """
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        node = node.operand
    if not isinstance(node, ast.Constant) or isinstance(node.value, bool) \
            or not isinstance(node.value, (int, float)):
        return None
    text = (ast.get_source_segment(src, node) or "").lower().replace("_", "")
    mantissa, _, exponent = text.partition("e")
    try:
        power = int(exponent) if exponent else 0
    except ValueError:
        return None
    return 0.5 * 10.0 ** (power - len(mantissa.partition(".")[2]))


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
    #: A module-level helper states its rule on its ``def`` line(s), above the body.
    helpers = {fn.name: (fn.lineno, max(fn.lineno, fn.body[0].lineno - 1))
               for fn in tree.body if isinstance(fn, ast.FunctionDef)}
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

    def owned(node, env):
        """Every part of a tolerance expression carries its reason where it is defined."""
        parts = [n for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Constant))]
        calls = {id(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)}
        seen = False
        for part in parts:
            if isinstance(part, ast.Constant):
                if isinstance(part.value, (int, float)) and part.value not in (0, 1, 2):
                    return False                     # a bare number has no owner
                continue
            if id(part) in calls:
                if part.id not in helpers or not reasoned(*helpers[part.id]):
                    return False
                seen = True
            elif part.id in env:
                if not reasoned(*env[part.id][1:]):
                    return False
                seen = True
        return seen

    def check_abs(call, kw, stmt, env, params):
        """An absolute tolerance against a written figure is that figure's print resolution."""
        func = call.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        index = _EXPECTED_ARG.get(name)
        if index is None or len(call.args) <= index:
            return
        expected = call.args[index]
        half = _half_digit(expected, src)
        if half is None:
            return                                   # a computed expectation prints no digits
        printed = abs(float(ast.literal_eval(expected)))
        if printed == 0.0:
            return                                   # a residual against zero is a closure
        node = kw.value
        if isinstance(node, ast.Name) and node.id in imported:
            return
        if isinstance(node, ast.Name) and node.id in params and node.id not in env:
            return
        if reasoned(stmt.lineno, stmt.end_lineno) or owned(node, env):
            return
        value = _number(node, env)
        if value is None:
            found.append((node.lineno, f"{kw.arg}={ast.unparse(node)} (unresolved)"))
            return
        if value <= half * (1 + 1e-9) or value <= BAND * printed * (1 + 1e-9):
            return
        found.append((node.lineno, f"{kw.arg}={value:g} against {ast.unparse(expected)} "
                                   f"(half a digit is {half:g})"))

    def check_allowance(call, kw, stmt, env, params):
        """An allowance a helper adds to its own gate is a widening by definition.

        The call's own ``why="..."`` is its reason: the helper prints it on failure
        and the validation matrix reads it.
        """
        node = kw.value
        if isinstance(node, ast.Name) and node.id in params and node.id not in env:
            return
        if _number(node, env) == 0.0:
            return
        why = next((k.value for k in call.keywords if k.arg == "why"), None)
        if isinstance(why, ast.JoinedStr) and why.values:
            return
        if isinstance(why, ast.Constant) and isinstance(why.value, str) and why.value.strip():
            return
        if reasoned(stmt.lineno, stmt.end_lineno) or owned(node, env):
            return
        found.append((node.lineno, f"{kw.arg}={ast.unparse(node)}"))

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
                    elif kw.arg in _ABS_KEYWORDS:
                        check_abs(child, kw, child_stmt, child_env, child_params)
                    elif kw.arg in _ALLOWANCES:
                        check_allowance(child, kw, child_stmt, child_env, child_params)
            visit(child, child_env, child_params, child_stmt)

    visit(tree, _constants(tree.body, {}), set(), tree)
    return sorted(set(found))


def _test_files():
    return sorted(p for p in _TESTS.rglob("*.py") if "__pycache__" not in p.parts)


def test_no_tolerance_is_looser_than_the_band_without_a_reason():
    misses = [f"{p.relative_to(_TESTS)}:{line}  {text}"
              for p in _test_files() for line, text in unexplained(p)]
    assert not misses, (
        f"{len(misses)} tolerance(s) looser than ±{BAND:.1%} or half a printed digit with "
        f"no '# {_MARK} <reason>' on the statement (#304, #449) -- tighten it, or state "
        "why:\n  " + "\n  ".join(misses))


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


def test_the_guard_sees_each_absolute_form(tmp_path):
    """An absolute tolerance is held to the digits its figure is written with (#449)."""
    sample = tmp_path / "sample.py"
    sample.write_text(
        "import math\nimport pytest\n"
        "LOOSE = 0.02\n"
        "STATED = 0.02  # band: a chart reading\n"
        "def _settled():  # band: an iteration's own stop band\n"
        "    return 0.01\n"
        "def _silent():\n"
        "    return 0.01\n"
        "def _oracle(a, e, allow=0.0, why=''):\n"
        "    return math.isclose(a, e, abs_tol=allow)\n"
        "def test_x(x):\n"
        "    assert math.isclose(x, 0.12, abs_tol=0.005)\n"        # half a digit
        "    assert math.isclose(x, 0.12, abs_tol=0.02)\n"         # 13
        "    assert math.isclose(x, 0.12, abs_tol=0.02)  # band: stated\n"
        "    assert x == pytest.approx(0.0100, abs=5e-5)\n"        # the zeros count
        "    assert x == pytest.approx(0.0100, abs=5e-3)\n"        # 16
        "    assert x == pytest.approx(41, abs=0.5)\n"
        "    assert x == pytest.approx(41.0, abs=0.5)\n"           # 18
        "    assert x == pytest.approx(-1020.2, abs=0.5)\n"        # inside ±0.1 %
        "    assert x == pytest.approx(1.5e3, abs=60)\n"           # 20
        "    assert x == pytest.approx(0.0, abs=1.0)\n"            # a residual
        "    assert x == pytest.approx(2 * x, abs=1.0)\n"          # computed
        "    assert math.isclose(x, 0.12, abs_tol=LOOSE)\n"        # 23
        "    assert math.isclose(x, 0.12, abs_tol=STATED)\n"
        "    assert math.isclose(x, 3.25, abs_tol=_settled())\n"
        "    assert math.isclose(x, 3.25, abs_tol=_silent())\n"    # 26
        "    _oracle(x, 5.0)\n"
        "    _oracle(x, 5.0, allow=0.0)\n"
        "    _oracle(x, 5.0, allow=0.3)\n"                         # 29
        "    _oracle(x, 5.0, allow=0.3, why='a measured input error')\n"
        "    _oracle(x, 5.0, allow=0.3, why=f'case {x}')\n"
        "    _oracle(x, 5.0, allow=0.3, why='')\n"                 # 32
        "    _oracle(x, 5.0, allow=_settled())\n",
        encoding="utf-8")
    lines = [line for line, _ in unexplained(sample)]
    assert lines == [13, 16, 18, 20, 23, 26, 29, 32], unexplained(sample)


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([os.path.abspath(__file__), "-q", "-n", "0"]))
