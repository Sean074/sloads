#!/usr/bin/env python
"""Write the method map, docs/20_theory/METHODS.md, from the code, the tests and the
theory manual (design note 91, D-91.5 to D-91.7).

    .venv/bin/python scripts/methods.py --write    # rewrite the page
    .venv/bin/python scripts/methods.py --check    # exit 1 when the page is stale

One row a method: each registered module's ``run`` and each function ``sloads/methods.py``
names. For each: the first sentence of its own description, the sources that description
cites, every section of ``docs/20_theory`` that names it on a line beginning ``Code:``
(the name as this page spells it, or with ``sloads.`` before it),
and the number of test functions that name it. Nothing is written by hand, so a row with
no citation, no section or no test says what the code and the manual do not yet hold;
the page lists those rows. Run it after changing a method's description, a test that
calls one, or a ``Code:`` line. ``tests/test_doc_currency.py`` fails while the page is stale.
"""

from __future__ import annotations

import argparse
import ast
import glob
import importlib
import inspect
import os
import re
import sys
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import sloads.modules  # noqa: E402,F401  (importing it fills the registry)
from sloads import methods as register  # noqa: E402
from sloads import registry  # noqa: E402

PAGE = os.path.join(ROOT, "docs", "20_theory", "METHODS.md")
THEORY = os.path.join(ROOT, "docs", "20_theory")
TESTS = os.path.join(ROOT, "tests")

#: What counts as a citation in a description: a register key with its locator, a page
#: or chapter of Reference 1, a listing, a paragraph of 14 CFR, a report number.
_CITED = re.compile(
    r"\[[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\](?: (?:§ ?|Ch\.? ?|Eq\.? ?|Fig\.? ?|Table ?|pp?\. ?)[\w.()–-]+)*"
    r"|Appendix [A-C],? pp?\.? ?\d+(?:[-–]\d+)?"
    r"|\bCh(?:apter|\.)? ?\d+(?:,? pp?\.? ?\d+(?:[-–]\d+)?)?"
    r"|\b[A-Z][A-Z0-9]+\.BAS(?: (?:lines? |subroutine )?\d+(?:[-–]\d+)?)?"
    r"|\b(?:23|25)\.\d{3,4}(?:\([a-z0-9]+\))*"
    r"|\bAC \d+[.-]\d+[A-Z]?(?:-\d+[A-Z]?)?"
    r"|\bNACA (?:TN|TR|TM|RM|Report) ?[A-Z]?\d+[A-Z0-9]*"
    r"|\bDATCOM \d+(?:\.\d+)+"
    # #503: a method with no printed source says so; the statement is its citation.
    r"|\bDerived by hand\b")
_CODE = re.compile(r"^Code:\s*(.+)$")
_SHOWN = 6    # citations printed in a row; the rest are counted


def _function(name: str) -> Callable[..., Any]:
    module, attr = name.rsplit(".", 1)
    found = getattr(importlib.import_module("sloads." + module), attr)
    if not inspect.isfunction(found):
        raise TypeError(f"sloads.{name} is not a function")
    return found


def method_names() -> List[Tuple[str, str]]:
    """``(name, registry name or "")`` of every method, registered modules first."""
    out: List[Tuple[str, str]] = []
    for module in registry.available():
        run = inspect.unwrap(registry.get(module))
        home = run.__module__.removeprefix("sloads.").removesuffix(".__init__")
        out.append((f"{home}.{run.__name__}", module))
    return out + [(name, "") for name in register.METHODS]


def _first_sentence(text: str) -> str:
    flat = " ".join(text.strip().split("\n\n")[0].replace("``", "`").split())
    flat = re.sub(r":(?:func|data|class|mod|meth):`~?([^`]+)`", r"`\1`", flat)
    cut = re.search(r"(?<=[^A-Z.][.])\s", flat + " ")
    return (flat[:cut.start()] if cut else flat).rstrip(".").replace("|", "\\|")


def _cited(text: str) -> List[str]:
    seen: List[str] = []
    for raw in _CITED.findall(" ".join(text.split())):
        hit = raw.rstrip(".,;:")
        if hit not in seen:
            seen.append(hit)
    return seen


def _sections() -> Dict[str, List[Tuple[str, str, str]]]:
    """``method -> [(file, chapter title, section heading)]`` from the ``Code:`` lines."""
    named: Dict[str, List[Tuple[str, str, str]]] = {}
    for path in sorted(glob.glob(os.path.join(THEORY, "*.md"))):
        if os.path.abspath(path) == PAGE:
            continue
        title = heading = ""
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                head = re.match(r"(#{1,6}) (.*)", line)
                if head:
                    heading = head.group(2).strip()
                    title = heading if len(head.group(1)) == 1 else title
                code = _CODE.match(line)
                if code:
                    for said in re.findall(r"`([A-Za-z_.0-9]+)`", code.group(1)):
                        name = said.removeprefix("sloads.")   # either spelling names it
                        named.setdefault(name, []).append((os.path.basename(path), title, heading))
    return named


def _tests(functions: Dict[str, Callable[..., Any]], modules: Dict[str, str]) -> Dict[str, Set[str]]:
    """``method -> the test functions that name it``.

    A function names a method when its body holds a name the file imported as that
    function, an attribute of a module the file imported that is that function, or
    ``registry.get("<module>")`` for a registered module's ``run``. A test names a
    method when it does, or when a helper or fixture of its own file that it uses
    does. A method reached only through another file's helper is not counted."""
    by_object = {id(inspect.unwrap(fn)): name for name, fn in functions.items()}
    by_module = {module: name for name, module in modules.items() if module}
    found: Dict[str, Set[str]] = {name: set() for name in functions}
    for path in sorted(glob.glob(os.path.join(TESTS, "test_*.py"))):
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        direct: Dict[str, str] = {}      # local name -> method
        aliases: Dict[str, Any] = {}     # local name -> imported module object
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "sloads":
                try:
                    source = importlib.import_module(node.module)
                except ImportError:
                    continue
                for alias in node.names:
                    local = alias.asname or alias.name
                    obj = getattr(source, alias.name, None)
                    if inspect.ismodule(obj):
                        aliases[local] = obj
                    elif id(inspect.unwrap(obj)) in by_object if callable(obj) else False:
                        direct[local] = by_object[id(inspect.unwrap(obj))]
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] == "sloads" and alias.asname:
                        try:
                            aliases[alias.asname] = importlib.import_module(alias.name)
                        except ImportError:
                            continue
        named: Dict[str, Set[str]] = {}      # function of the file -> methods it names
        uses: Dict[str, Set[str]] = {}       # function of the file -> local names it uses
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef):
                continue
            mine = named.setdefault(fn.name, set())
            used = uses.setdefault(fn.name, {a.arg for a in fn.args.args})
            for node in ast.walk(fn):
                if isinstance(node, ast.Name):
                    used.add(node.id)
                    if node.id in direct:
                        mine.add(direct[node.id])
                elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                      and node.value.id in aliases):
                    obj = getattr(aliases[node.value.id], node.attr, None)
                    if callable(obj) and id(inspect.unwrap(obj)) in by_object:
                        mine.add(by_object[id(inspect.unwrap(obj))])
                elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                      and node.func.attr == "get" and node.args
                      and isinstance(node.args[0], ast.Constant)
                      and node.args[0].value in by_module):
                    mine.add(by_module[node.args[0].value])
        base = os.path.basename(path)
        for test in (name for name in named if name.startswith("test_")):
            seen, queue = {test}, [test]
            while queue:
                here = queue.pop()
                for method in named[here]:
                    found[method].add(f"{base}::{test}")
                for other in uses[here] & set(named) - seen:
                    seen.add(other)
                    queue.append(other)
    return found


def collect() -> List[Dict[str, Any]]:
    """Every method with what the code, the tests and the manual say of it."""
    names = method_names()
    functions = {name: _function(name) for name, _ in names}
    sections = _sections()
    tests = _tests(functions, dict(names))
    out: List[Dict[str, Any]] = []
    for name, module in names:
        fn = functions[name]
        own = inspect.getdoc(fn) or ""
        about = inspect.getdoc(inspect.getmodule(fn)) or "" if module else ""
        out.append({
            "name": name, "module": module,
            "what": _first_sentence(about or own),
            "cites": _cited(about + "\n" + own),
            "sections": sections.get(name, []),
            "tests": sorted(tests[name]),
        })
    return out


def problems(found: List[Dict[str, Any]]) -> List[str]:
    """What cannot stand in any state of the map: a ``Code:`` line naming no method, and
    (since #503 brought both counts to zero) a method whose description cites nothing or
    that no test names. A method no ``Code:`` line names is ``tests/test_theory_form.py``'s."""
    known = {m["name"] for m in found}
    out = [f"{file}, section '{heading}': Code names `{name}`, which is not a method"
           for name, places in sorted(_sections().items()) if name not in known
           for file, _, heading in places]
    out += [f"`{m['name']}`: its description cites no source and does not say it is "
            "derived by hand (#503)" for m in found if not m["cites"]]
    out += [f"`{m['name']}`: no test names it (#503)" for m in found if not m["tests"]]
    return out


def _row(m: Dict[str, Any]) -> str:
    cites = m["cites"]
    shown = "; ".join(cites[:_SHOWN]) + (f"; and {len(cites) - _SHOWN} more" if len(cites) > _SHOWN else "")
    where = "; ".join(f"[{heading}]({file})" for file, _, heading in m["sections"])
    label = f"`{m['name']}`" + (f" ({m['module']})" if m["module"] else "")
    return (f"| {label} | {m['what']} | {shown.replace('|', chr(92) + '|') or '—'} | {where or '—'} "
            f"| {len(m['tests'])} |")


def render(found: List[Dict[str, Any]]) -> str:
    """The page, from the collected methods."""
    head = "| Method | What it is | Cites | Explained in | Tests |\n|---|---|---|---|---|"
    modules = [m for m in found if m["module"]]
    owners = [m for m in found if not m["module"]]
    out = [
        "# The Method Map",
        "",
        "> **Generated file — do not edit by hand.** Produced by "
        "[`scripts/methods.py`](../../scripts/methods.py) from the code, the tests and this "
        "manual.",
        "",
        "One row a method. *What it is* is the first sentence of the function's own "
        "description and *Cites* the sources that description names: a key of the "
        "[citation register](01_citation_register.md), a chapter or page of Reference 1 "
        "([MCMASTER-1996]), a listing, a paragraph of 14 CFR. *Explained in* is every "
        "section of this manual that names the function on a line beginning `Code:`. "
        "*Tests* counts the test functions that name it, themselves or through a helper of "
        "their own file. A name is the path "
        "below `sloads`.",
        "",
        "## The registered modules",
        "",
        "Each analysis module's entry, with the name it is registered and run under. Its "
        "description is the module's own.",
        "",
        head, *[_row(m) for m in modules],
        "",
        "## The calculation owners",
        "",
        "The functions `sloads/methods.py` names, in the order of the analysis.",
        "",
        head, *[_row(m) for m in owners],
        "",
        "## Rows to complete",
        "",
        "Every method is to have all three: a citation, a section of the manual and a test "
        "(design note 91, D-91.7; #503). The gates block, so each list below is empty.",
        "",
    ]
    for title, lacking in (
            ("No citation in the function's description", [m for m in found if not m["cites"]]),
            ("No section of the manual names it", [m for m in found if not m["sections"]]),
            ("No test names it", [m for m in found if not m["tests"]])):
        names = ", ".join(f"`{m['name']}`" for m in lacking) or "none"
        out += [f"**{title}:** {len(lacking)} of {len(found)}. {names}.", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    found = collect()
    page = render(found)
    faults = problems(found)
    for line in faults:
        print(line)
    if args.write:
        with open(PAGE, "w", encoding="utf-8") as fh:
            fh.write(page)
        print(f"wrote {os.path.relpath(PAGE, ROOT)}: {len(found)} methods")
        return 1 if faults else 0
    with open(PAGE, encoding="utf-8") as fh:
        current = fh.read() == page
    print("docs/20_theory/METHODS.md is " + ("current" if current else "stale: run --write"))
    return 0 if current and not faults else 1


if __name__ == "__main__":
    sys.exit(main())
