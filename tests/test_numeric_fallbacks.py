"""No number stands in for a missing value without a stated reason (#477, P1 rule 9).

Rule 9: never return a guess. Raise an error that names the offending field;
never a silent NaN, a default, or a skipped input. The defects of this class
were found one at a time (#341, #343, #361, #364 to #366, #409, #515), and each
was a number written where a value was missing: ``x or 0.0``, ``x if x is not
None else 0.0``, ``d.get(key, 0.0)``, ``getattr(x, name, 0.0)``, or an early
``return 0.0`` under ``if x is None``.

Most such sites are honest (a ratio of an empty sum, the sign of a sense, a
slice the airplane does not have), so the rule is not *never*. It is that each
one states, on its own line or the line above, why a number is right there:
``# default: <why>``. A new one cannot land unstated.

The scan is the calculation path. The reader's defaults have their own owner
and gate (``io.absent_inputs``, ``tests/test_absent_inputs.py``, #515); the
report, the validation sentences, the migrations and the registries render or
describe values and deliver none of their own.
"""

import ast
import os
import pathlib
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_ROOT = pathlib.Path(__file__).resolve().parents[1] / "sloads"
_MARKER = "# default:"
#: Outside the calculation path (the module docstring says why).
_NOT_SCANNED = ("report/", "models/", "io.py", "validation.py", "migrations.py",
                "field_registry.py", "units.py", "fleet.py", "workflow.py")
PATTERNS = ("or-number", "conditional-number", "get-number", "getattr-number",
            "guard-return-number")


def _number(node) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        node = node.operand
    return (isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool))


def _numbers(node) -> bool:
    return _number(node) or (isinstance(node, ast.Tuple) and bool(node.elts)
                             and all(_number(e) for e in node.elts))


def _asks_whether_present(test) -> bool:
    """``x is None``, ``x is not None``, ``not x`` or a bare ``x``: the tests a
    missing value is caught by. A comparison of two values is a calculation."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return True
    if isinstance(test, ast.Compare):
        return any(isinstance(op, (ast.Is, ast.IsNot)) for op in test.ops)
    return isinstance(test, (ast.Name, ast.Attribute))


def pattern_of(node):
    """The pattern ``node`` is a site of, or ``None``."""
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or) and _number(node.values[-1]):
        return "or-number"
    # One branch a number and the other a value: two numbers are a choice
    # between two constants (a sign, a count), which stands in for nothing.
    if (isinstance(node, ast.IfExp) and _asks_whether_present(node.test)
            and _number(node.orelse) != _number(node.body)):
        return "conditional-number"
    if isinstance(node, ast.Call) and len(node.args) == 2 + isinstance(node.func, ast.Name):
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and _number(node.args[1])):
            return "get-number"
        if (isinstance(node.func, ast.Name) and node.func.id == "getattr"
                and _number(node.args[2])):
            return "getattr-number"
    if (isinstance(node, ast.If) and _asks_whether_present(node.test) and len(node.body) == 1
            and isinstance(node.body[0], ast.Return) and node.body[0].value is not None
            and _numbers(node.body[0].value)):
        return "guard-return-number"
    return None


def _statement_lines(node, parent):
    """The first and last line of the statement ``node`` sits in: the whole of
    a simple statement, the header of a compound one, and for a guarding ``if``
    its header and the ``return`` under it."""
    stmt = node
    while not isinstance(stmt, ast.stmt):
        stmt = parent[stmt]
    if stmt is node:                       # the guarding ``if`` itself
        return stmt.lineno, stmt.body[0].end_lineno
    body = getattr(stmt, "body", None)
    if isinstance(body, list) and body:
        return stmt.lineno, max(stmt.lineno, body[0].lineno - 1)
    return stmt.lineno, stmt.end_lineno


def sites_of(source):
    """``[(line, pattern, stated)]`` for every site in ``source``.

    A site is stated by ``# default: <why>`` anywhere on its statement's lines,
    or on the line above the statement. One reason above a run of adjacent
    statements that are all sites states each of them."""
    lines = source.splitlines()
    tree = ast.parse(source)
    parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []
    for node in ast.walk(tree):
        pattern = pattern_of(node)
        if pattern is not None:
            found.append((node.lineno, pattern, *_statement_lines(node, parent)))
    first_of = {last: first for _, _, first, last in found}

    def stated(first, last):
        if any(_MARKER in text for text in lines[first - 1:last]):
            return True
        above = first - 1
        while above >= 1:
            if lines[above - 1].strip().startswith(_MARKER):
                return True
            if above not in first_of:
                return False
            above = first_of[above] - 1
        return False

    return sorted((line, pattern, stated(first, last)) for line, pattern, first, last in found)


def sites():
    out = []
    for path in sorted(_ROOT.rglob("*.py")):
        rel = path.relative_to(_ROOT).as_posix()
        if rel.startswith(_NOT_SCANNED):
            continue
        out += [(f"sloads/{rel}", line, pattern, stated)
                for line, pattern, stated in sites_of(path.read_text(encoding="utf-8"))]
    return out


def test_every_number_in_place_of_a_missing_value_states_why():
    unstated = [f"{p}:{n} ({pattern})" for p, n, pattern, stated in sites() if not stated]
    assert not unstated, (
        "a number standing in for a missing value must say why it is right "
        f"('{_MARKER} <why>' on or above the line), or raise naming the field: {unstated}")


def test_the_scan_is_not_vacuous():
    """Every pattern has sites in the tree, and a stated reason is never empty."""
    found = sites()
    seen = {pattern for _, _, pattern, _ in found}
    assert seen >= set(PATTERNS) - {"getattr-number"}, seen
    assert len(found) > 100
    for path in sorted(_ROOT.rglob("*.py")):
        for n, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if _MARKER in text:
                assert text.split(_MARKER, 1)[1].strip(), f"{path}:{n}: a reason is stated"


@pytest.mark.parametrize("pattern, planted", [
    ("or-number", "area = wing.area_sqft or 0.0\n"),
    ("or-number", "hp = eng.takeoff_hp or eng.max_cont_hp or 1.0\n"),
    ("conditional-number", "mlw = w.max_landing_weight_lb if w is not None else 0.0\n"),
    ("conditional-number", "wr = mtow / mlw if mlw else 1.0\n"),
    ("conditional-number", "z = 0.0 if section.z is None else section.z\n"),
    ("get-number", "vc = speeds.get('C', 0.0)\n"),
    ("getattr-number", "k = getattr(inp, 'lift_factor', 0.667)\n"),
    ("guard-return-number", "def f(twist):\n    if not twist:\n        return 0.0\n    return g(twist)\n"),
    ("guard-return-number", "def f(eng):\n    if eng is None:\n        return 0.0, 0.0\n    return g(eng)\n"),
])
def test_a_planted_site_of_each_pattern_fails_until_it_states_why(pattern, planted):
    assert [(p, stated) for _, p, stated in sites_of(planted)] == [(pattern, False)]
    first = planted.splitlines()[0]
    indent = "    " if planted.startswith("def") else ""
    body = planted.splitlines()
    at = 1 if planted.startswith("def") else 0
    above = "\n".join(body[:at] + [f"{indent}{_MARKER} the airplane has none"] + body[at:]) + "\n"
    assert [stated for _, _, stated in sites_of(above)] == [True]
    if not planted.startswith("def"):
        beside = f"{first}  {_MARKER} the airplane has none\n"
        assert [stated for _, _, stated in sites_of(beside)] == [True]


def test_one_reason_states_a_run_of_adjacent_sites_and_no_further():
    run = ("# default: the airplane has no tail\n"
           "area = ht.area if ht is not None else 0.0\n"
           "span = ht.span if ht is not None else 0.0\n")
    assert [stated for _, _, stated in sites_of(run)] == [True, True]
    broken = run + "x = f(area)\narm = ht.arm if ht is not None else 0.0\n"
    assert [stated for _, _, stated in sites_of(broken)] == [True, True, False]
    spanning = ("values = (vt.izz if vt is not None else 0.0,  # default: no fin entered\n"
                "          oeo.izz if oeo is not None else 0.0)\n")
    assert [stated for _, _, stated in sites_of(spanning)] == [True, True]


@pytest.mark.parametrize("honest", [
    "n = max(chosen, floor)\n",                       # a comparison, not a stand-in
    "sign = -1.0 if x < 0.0 else 1.0\n",               # a calculation on two values
    "sense = -1.0 if aft else 1.0\n",                  # a choice of two constants
    "names = entered or []\n",                         # no number
    "v = table.get(key)\n",                            # no default
    "def f(x):\n    if x is None:\n        raise ValueError('x')\n    return x\n",
])
def test_what_is_no_stand_in_is_not_a_site(honest):
    assert sites_of(honest) == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
