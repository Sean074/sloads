#!/usr/bin/env python
"""Report which theory chapters are off the one form (design note 91, D-91.10, G-91.7).

    .venv/bin/python scripts/theory_form.py --report   # list what is off the form; exit 0
    .venv/bin/python scripts/theory_form.py --check    # the same; exit 1 when anything is

A method chapter (``docs/20_theory/chNN_*.md``, less :data:`EXEMPT`) has exactly six
``## `` sections, in the order of :data:`FORM`; subsections are free. Under ``## Method``
each section that explains a method opens with a line ``Code: `name`[, `name`...]``,
the name being the method's path below ``sloads`` as the method map spells it
(``docs/20_theory/METHODS.md``, ``scripts/methods.py``). The ``Method`` section holds at
least one such line, and no ``Code:`` line stands anywhere else. ``tests/test_theory_form.py``
runs this check; it reports until #541 phase 3 sets its ``BLOCKING`` and then blocks.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys
from typing import Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEORY = os.path.join(ROOT, "docs", "20_theory")

#: The six sections of a method chapter, in order (design note 91, D-91.10; ssize and
#: sprelim use the same words). A chapter with no worked example keeps the heading and
#: says under it why there is none.
FORM = ("Scope", "Method", "Assumptions and limitations", "Worked example", "Validation",
        "Sources")

#: Chapters that explain no method, with the reason. Their own sections stand.
EXEMPT: Dict[str, str] = {
    "ch01_introduction.md": "the introduction: what sloads is, the pipeline, how the chapters "
                            "are read; it explains no method",
    "ch02_conventions.md": "the reader's view of CONVENTIONS.md (axes, signs, units, the LIMIT "
                           "contract, case identity); a convention is not a method",
}

_HEADING = re.compile(r"^(#{1,6}) (.*?)\s*$")
_CODE = re.compile(r"^Code:\s*(.+)$")
_FENCE = re.compile(r"^(```|~~~)")


def chapters(theory: str = THEORY) -> List[str]:
    """Every method chapter's path, in chapter order."""
    paths = sorted(glob.glob(os.path.join(theory, "ch[0-9][0-9]_*.md")))
    return [p for p in paths if os.path.basename(p) not in EXEMPT]


def faults(path: str) -> List[str]:
    """What keeps one chapter off the form; ``[]`` when it is on it."""
    out: List[str] = []
    sections: List[str] = []
    section = heading = ""
    opened = False          # a non-blank line has followed the current heading
    code_in_method = 0
    fenced = False
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for number, line in enumerate(lines, 1):
        if _FENCE.match(line):
            fenced = not fenced
            opened = True
            continue
        if fenced:
            continue
        head = _HEADING.match(line)
        if head:
            heading, opened = head.group(2), False
            if len(head.group(1)) == 2:
                section = heading
                sections.append(heading)
            continue
        if _CODE.match(line):
            if section != "Method":
                out.append(f"line {number}: a Code: line outside ## Method (in '{section or '(top)'}')")
            elif opened:
                out.append(f"line {number}: the Code: line of '{heading}' does not open its section")
            else:
                code_in_method += 1
        if line.strip():
            opened = True
    if tuple(sections) != FORM:
        out.insert(0, "sections are " + (", ".join(f"'{s}'" for s in sections) or "none")
                   + "; the form is " + ", ".join(f"'{s}'" for s in FORM))
    elif not code_in_method:
        out.append("## Method has no Code: line")
    return out


def report(theory: str = THEORY) -> Dict[str, List[str]]:
    """``chapter file -> its faults`` for every method chapter off the form."""
    found = {os.path.basename(p): faults(p) for p in chapters(theory)}
    return {name: said for name, said in found.items() if said}


def render(found: Dict[str, List[str]]) -> str:
    if not found:
        return "every method chapter is on the form"
    return "\n".join(f"{name}: {said}" for name, items in found.items() for said in items)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--report", action="store_true")
    group.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    found = report()
    print(render(found))
    return 1 if args.check and found else 0


if __name__ == "__main__":
    sys.exit(main())
