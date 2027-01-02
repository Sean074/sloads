"""The numbers a document quotes are the code's (P1 rule 7; design note 91, D-91.10; #541).

A fenced block whose info string is ``check``, in a theory chapter
(``docs/20_theory/chNN_*.md``) or a guide page (``docs/60_guide/*.md``), holds lines of
``expression  ->  value`` (two spaces each side of the arrow) and lines that set a name
for the lines after it. Each is run here on the shipped examples, so a number the page
states is the number the code gives. The mechanism is ssize's ``check`` blocks
(``tests/test_tool.py``, its worked-examples test).

A stated value passes when the code's value rounds to it: within half a unit of its last
printed digit (``3144.1`` holds 3144.05 to 3144.15; ``4.2`` holds 4.15 to 4.25). So a
value is written to the digits the page means, and the prose beside the block quotes the
same digits.

What a block can use, beside Python's builtins and ``math``:

* ``example("ga6_normal")``: the shipped project, loaded once.
* ``run("ga6_normal", "landing")``: the registered module's result, run once.
* ``shown("baron_58", "structural_speeds", "cruise_speed_vc", si=True,
  condition="design speeds")``: the value a module's results table shows, in the SI
  channel when ``si`` is set. ``condition`` is a piece of the condition's title (case
  ignored); it is required when more than one condition carries the key.
* ``sloads``, ``io``, ``registry`` and ``units``; a line may import more
  (``from sloads.modules.landing import build_landing``).

Every block blocks from the day it is written.
"""

from __future__ import annotations

import functools
import glob
import math
import os
import re
import sys
from typing import Any, Dict, Iterator, List, Optional, Tuple

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

import sloads  # noqa: E402
import sloads.modules  # noqa: E402  (importing it fills the registry)
from sloads import io, registry, units  # noqa: E402

_EXAMPLES = os.path.join(_ROOT, "examples")
_PAGES = ("docs/20_theory/ch[0-9][0-9]_*.md", "docs/60_guide/*.md")
_BLOCK = re.compile(r"^```check[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M)
_ARROW = "  ->  "


@functools.lru_cache(maxsize=None)
def example(name: str):
    return io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))


@functools.lru_cache(maxsize=None)
def run(name: str, module: str):
    return registry.get(module)(example(name))


def shown(name: str, module: str, key: str, *, si: bool = False,
          condition: Optional[str] = None) -> float:
    conditions = run(name, module).conditions
    if si:
        conditions = units.convert_results(conditions, units.UnitSystem.SI)
    hits = [(c.title, v.value) for c in conditions
            if condition is None or condition.lower() in c.title.lower()
            for v in c.values if v.key == key]
    if len(hits) != 1:
        titles = "; ".join(t for t, _ in hits[:6]) or "none"
        raise LookupError(f"{name} {module} {key!r} (condition {condition!r}) is in "
                          f"{len(hits)} conditions, not one: {titles}")
    return float(hits[0][1])


def _space() -> Dict[str, Any]:
    return {"math": math, "sloads": sloads, "io": io, "registry": registry, "units": units,
            "example": example, "run": run, "shown": shown}


def blocks() -> Iterator[Tuple[str, int, str]]:
    """``(page, first line of the block, block body)`` of every check block."""
    for pattern in _PAGES:
        for path in sorted(glob.glob(os.path.join(_ROOT, pattern))):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            for hit in _BLOCK.finditer(text):
                yield (os.path.relpath(path, _ROOT), text.count("\n", 0, hit.start()) + 1,
                       hit.group(1))


def holds(got: float, stated: str) -> bool:
    """``got`` rounds to ``stated`` at the digits ``stated`` is written to."""
    text = stated.strip().replace(",", "")
    places = len(text.split(".")[1]) if "." in text and "e" not in text.lower() else 0
    return abs(got - float(text)) <= 0.5 * 10.0 ** -places * (1 + 1e-9) + 1e-12


def check(body: str, space: Dict[str, Any]) -> List[Tuple[str, Any]]:
    """Run one block; ``[(line, what the code gave)]`` for each line that does not hold."""
    wrong: List[Tuple[str, Any]] = []
    for line in body.strip().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if _ARROW not in line:
            exec(line, space)      # a line that sets a name for the lines after it
            continue
        expression, stated = line.split(_ARROW)
        got = eval(expression, space)
        if not holds(float(got), stated):
            wrong.append((line, got))
    return wrong


_FOUND = list(blocks())


@pytest.mark.parametrize("page,line,body", _FOUND, ids=[f"{p}:{n}" for p, n, _ in _FOUND])
def test_a_check_block_gives_the_values_it_states(page, line, body):
    wrong = check(body, _space())
    assert not wrong, f"{page}, block at line {line}:\n" + "\n".join(
        f"  {said}   (the code gives {got!r})" for said, got in wrong)


def test_there_are_check_blocks_and_each_states_a_value():
    assert _FOUND, "no check block in the theory manual or the guide"
    for page, line, body in _FOUND:
        assert _ARROW in body, f"{page}, block at line {line}, states no value"


def test_a_value_holds_at_its_own_digits_and_a_wrong_one_is_named():
    assert holds(3144.0888, "3144.1") and holds(3144.0888, "3144") and not holds(3144.0888, "3144.2")
    assert holds(4.2, "4.2") and holds(-1700.0, "-1,700") and not holds(2.56, "2.5")
    space = _space()
    assert check("x = 2.0\nx * 1.5  ->  3.0\nx  ->  2.1", space) == [("x  ->  2.1", 2.0)]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
