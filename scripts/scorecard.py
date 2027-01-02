#!/usr/bin/env python
"""Write the scorecard, docs/60_guide/SCORECARD.md: every example run from its project
file to its solved deck, and how far each check of it is independent of the code
(design note 91, D-91.8).

    .venv/bin/python scripts/scorecard.py --write    # rewrite the page
    .venv/bin/python scripts/scorecard.py --check    # exit 1 when the page is stale

One row an example, ``examples/*.project.json``. The pipeline is run here: the project
loads, the registered modules run, the issue package's files build and the LRA deck is
written. Everything else is read from the owner that already states it: the residuals
from the balanced cases the deck states them for, with the gated family of
``modules/balance/queries.residual_gate_family``; the sbeam solve from the test that
makes it (``tests/test_sbeam_roundtrip.py``, read, not run: a solve belongs to the
suite); the oracle counts from ``docs/20_theory/VALIDATION.md``, which
``scripts/build_validation.py`` measures at each release cut; the reference-program
comparisons from ``tests/module_gates.py``. ``tests/test_doc_currency.py`` fails while
the page is stale. The page carries no date and no path of the machine it ran on.
"""

from __future__ import annotations

import argparse
import ast
import glob
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from module_gates import GATES  # noqa: E402  (tests/module_gates.py: the gate owner)

import sloads.modules  # noqa: E402,F401  (importing it fills the registry)
from sloads import io, registry  # noqa: E402
from sloads.export.lra_model import lra_model_bdf  # noqa: E402
from sloads.field_registry import refuse_never_zero  # noqa: E402
from sloads.models.inputs import REFUSALS  # noqa: E402
from sloads.models.report import default_spec  # noqa: E402
from sloads.modules.balance import build_balanced_cases  # noqa: E402
from sloads.modules.balance.constants import FORCE_RESIDUAL_ACCEPTANCE, RESIDUAL_GATE  # noqa: E402
from sloads.modules.balance.queries import refuse_over_residual, residual_gate_family  # noqa: E402
from sloads.report.oracle_package import package_members  # noqa: E402

PAGE = os.path.join(ROOT, "docs", "60_guide", "SCORECARD.md")
EXAMPLES = os.path.join(ROOT, "examples")
VALIDATION = os.path.join(ROOT, "docs", "20_theory", "VALIDATION.md")
ROUNDTRIP = os.path.join(ROOT, "tests", "test_sbeam_roundtrip.py")
PACKAGE_TEST = os.path.join(ROOT, "tests", "test_package_matches_deck.py")
DIGESTS = os.path.join(ROOT, "tests", "fixtures_imperial", "digests.json")
SOLVE_TEST = "test_the_lra_model_solves_and_reacts_only_the_residual"

#: The example whose inputs are Reference 1's Appendix A airplane, so the printed figures
#: of ``VALIDATION.md`` are its figures (``examples/ga6_normal.sources.md``: "the fixture
#: is the oracle lock"). No other example has a printed oracle: Appendix B, the twin, is
#: not in the available copy of Reference 1 (``tests/module_gates.py``).
ORACLE_EXAMPLE = "ga6_normal"


@dataclass
class Example:
    """One example, run."""

    name: str
    what: str
    modules: List[str] = field(default_factory=list)
    no_input: List[str] = field(default_factory=list)
    refused: List[str] = field(default_factory=list)
    package: str = ""
    deck: str = ""
    cases: int = 0
    force: Optional[float] = None      # worst |Fz| residual of the judged cases, of n*W
    force_case: str = ""
    pitch: Optional[float] = None      # worst |My| residual of the judged cases, of n*W*MAC
    judged: int = 0
    clamped: int = 0


def _what(name: str) -> str:
    """The first sentence of the example's own sources file. A constructed fixture says
    so first; the next sentence, to its first bracket, says which one it is."""
    with open(os.path.join(EXAMPLES, f"{name}.sources.md"), encoding="utf-8") as fh:
        text = fh.read()
    para = " ".join(text.split("\n\n")[1].replace("**", "").split())
    cut = re.search(r"(?<=[^A-Z.][.:])\s", para + " ")
    first = (para[:cut.start()] if cut else para).rstrip(".:")
    if first.startswith("A constructed test fixture") and cut:
        rest = para[cut.end():].split(" (")[0].rstrip(".")
        first += ": " + rest[:1].lower() + rest[1:]
    return first.replace("|", "\\|")


def _refusal(exc: Exception) -> str:
    """A refusal's own sentence, to its first clause."""
    return str(exc).split(" -- ")[0].split("\n")[0].rstrip(".").replace("|", "\\|")


def run(name: str) -> Example:
    """The example from its project file to its written deck."""
    out = Example(name, _what(name))
    project = io.load_project(os.path.join(EXAMPLES, f"{name}.project.json"))
    results, failures = registry.run_all_modules_reporting(project)
    out.modules = [r.module for r in results]
    out.refused = [module for module, _ in failures]
    out.no_input = [m for m in registry.available() if m not in out.modules and m not in out.refused]
    cases = build_balanced_cases(project)
    out.cases = len(cases)
    judged, clamped = residual_gate_family(cases)
    out.judged, out.clamped = len(judged), len(clamped)
    if judged:
        worst = max(judged, key=lambda c: abs(c.force_residual_fraction))
        out.force, out.force_case = abs(worst.force_residual_fraction), worst.label
        out.pitch = max(abs(c.moment_residual_fraction) for c in judged)
    try:
        refuse_never_zero(project)
        refuse_over_residual(cases)
        members = package_members(project, default_spec(), built="scorecard")
        out.package = f"{len(members)} files"
    except REFUSALS as exc:
        out.package = "refused: " + _refusal(exc)
    try:
        deck = lra_model_bdf(project, cases=cases)
    except REFUSALS as exc:
        out.deck = "refused: " + _refusal(exc)
    else:
        written = len(re.findall(r"^SUBCASE\b", deck, re.M))
        if written != out.cases:
            raise SystemExit(f"{name}: the deck writes {written} subcases of {out.cases} cases")
        out.deck = f"{written} subcases"
    return out


def collect() -> List[Example]:
    names = sorted(os.path.basename(p)[:-len(".project.json")]
                   for p in glob.glob(os.path.join(EXAMPLES, "*.project.json")))
    return [run(n) for n in names]


# --------------------------------------------------------------------------- #
# What the owners already state                                               #
# --------------------------------------------------------------------------- #

def _module_tree(path: str) -> ast.Module:
    with open(path, encoding="utf-8") as fh:
        return ast.parse(fh.read())


def _constant(tree: ast.Module, name: str) -> object:
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node.value
    raise SystemExit(f"no module-level {name} in the test file")


def _strings(node: ast.AST, tree: ast.Module) -> List[str]:
    """The strings of a tuple of string constants, or of ``A + (...)`` over such tuples."""
    if isinstance(node, ast.Tuple):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _strings(node.left, tree) + _strings(node.right, tree)
    if isinstance(node, ast.Name):
        return _strings(_constant(tree, node.id), tree)  # type: ignore[arg-type]
    raise SystemExit(f"cannot read {ast.dump(node)[:60]} as a tuple of names")


def solves() -> Tuple[List[str], List[str]]:
    """``(solved, SI refused)``: the examples the sbeam solve test runs on, and the ones
    whose SI deck it marks as sbeam's condition heuristic refusing."""
    tree = _module_tree(ROUNDTRIP)
    solved = [s.removesuffix(".project.json") for s in _strings(_constant(tree, "LRA_SOLVE_MATRIX"), tree)]
    test = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == SOLVE_TEST), None)
    if test is None:
        raise SystemExit(f"tests/test_sbeam_roundtrip.py has no {SOLVE_TEST}")
    refused: List[str] = []
    for node in ast.walk(test):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "startswith" and node.args):
            refused += _strings(node.args[0], tree)
    return solved, refused


def packaged() -> List[str]:
    """The examples whose package files ``tests/test_package_matches_deck.py`` holds to the deck."""
    node = _constant(_module_tree(PACKAGE_TEST), "_SUBCASES")
    if not isinstance(node, ast.Dict):
        raise SystemExit("tests/test_package_matches_deck.py: _SUBCASES is not a dict")
    return [k.value for k in node.keys if isinstance(k, ast.Constant)]


def digested() -> Dict[str, int]:
    """Example -> the Imperial channels ``tests/fixtures_imperial/digests.json`` freezes."""
    import json

    with open(DIGESTS, encoding="utf-8") as fh:
        frozen = json.load(fh)
    return {k.removesuffix(".project.json"): len(v) for k, v in frozen.items()}


@dataclass
class Evidence:
    """The summary of ``VALIDATION.md``, per module."""

    version: str
    rows: List[Dict[str, str]]


def evidence() -> Evidence:
    with open(VALIDATION, encoding="utf-8") as fh:
        text = fh.read()
    version = re.search(r"\*\*Measured on sloads (\S+?),", text)
    if not version:
        raise SystemExit("VALIDATION.md states no version it was measured on")
    head = ("module", "evidence", "source", "figures", "largest", "wider", "closure", "gate", "validation")
    rows = []
    for line in text.split("## Summary", 1)[1].split("\n## ", 1)[0].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| [") and len(cells) == len(head):
            row = dict(zip(head, cells))
            row["module"] = re.sub(r"\[`([^`]+)`\].*", r"\1", row["module"])
            rows.append(row)
    if sorted(r["module"] for r in rows) != sorted(registry.available()):
        raise SystemExit("VALIDATION.md's summary does not list every registered module")
    return Evidence(version.group(1), rows)


# --------------------------------------------------------------------------- #
# The page                                                                    #
# --------------------------------------------------------------------------- #

def _pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{100.0 * x:.3f} %"


def _independent(name: str, ev: Evidence) -> str:
    parts = []
    if name == ORACLE_EXAMPLE:
        oracle = [r for r in ev.rows if r["evidence"] == "oracle"]
        figures = sum(int(r["figures"]) for r in oracle)
        wider = sum(int(r["wider"]) for r in oracle)
        parts.append(f"printed oracle: {figures} figures of Reference 1 Appendix A over "
                     f"{len(oracle)} modules, {wider} of them allowed wider than ±0.1 % with a "
                     "stated reason")
    for module, gate in GATES.items():
        if gate.validated_against and re.search(rf"\b{re.escape(name)}\b", gate.validated_against):
            parts.append(f"reference program: `{module}`, "
                         + gate.validated_against.split(":")[0].replace("|", "\\|"))
    return "; ".join(parts) or "none"


def _closure(e: Example, solved: List[str], si_refused: List[str]) -> str:
    if e.name not in solved:
        return "not solved: no deck is written" if e.deck.startswith("refused") else "not solved"
    systems = "Imperial" + ("; the SI deck is refused by sbeam's condition heuristic"
                            if e.name in si_refused else " and SI")
    return f"solved in sbeam, free-free, reactions zero ({systems})"


def _consistency(name: str, packages: List[str], frozen: Dict[str, int]) -> str:
    parts = []
    if name in frozen:
        parts.append(f"{frozen[name]} Imperial channels frozen by digest")
    if name in packages:
        parts.append("package files match the deck")
    return "; ".join(parts) or "none"


def render(found: List[Example], ev: Evidence) -> str:
    """The page, from the examples run and what the owners state."""
    solved, si_refused = solves()
    packages = packaged()
    frozen = digested()
    total = len(registry.available())
    oracle = [r for r in ev.rows if r["evidence"] == "oracle"]
    closure_locked = [r for r in ev.rows if r["evidence"] == "closure"]
    beside = [r for r in oracle if r["closure"] == "yes"]
    validated = [r for r in ev.rows if r["validation"] == "yes"]
    out = [
        "# Scorecard",
        "",
        "> **Generated file — do not edit by hand.** Produced by "
        "[`scripts/scorecard.py`](../../scripts/scorecard.py) from the examples, the tests "
        "that check them and the validation matrix.",
        "",
        "What runs for each example, from its project file to the deck a stress team is "
        "handed, and how far each check of it is independent of sloads. Start here; the "
        "long record per module, every printed figure with its difference and tolerance, is "
        "the [Validation Matrix](../20_theory/VALIDATION.md).",
        "",
        "## What runs",
        "",
        "*Modules* counts the registered modules that run on the project, of "
        f"{total}; a module that lacks its input does not run, and one that refuses an "
        "input says why. *Package* is the issue package's files (report, case index, load "
        "files). *LRA deck* is the beam model deck, one subcase a delivered case. "
        "*Cases* are the balanced cases delivered. *Worst residual* is the largest "
        "pre-closure residual the deck states, force over n*W and pitching moment over "
        "n*W*MAC, over the cases the residual gate judges; the ground, tail, powered, "
        "engine-mount and engine-out families carry an applied load in full there, and a "
        "case whose body axial force was clamped is gated on its own measured value "
        "(`modules/balance/queries.py`). A package or deck with a judged case past the "
        f"{100.0 * FORCE_RESIDUAL_ACCEPTANCE:.1f} % force acceptance is refused; the "
        f"pitch gate is {100.0 * RESIDUAL_GATE:.0f} %.",
        "",
        "| Example | What it is | Modules | Package | LRA deck | Cases | Worst residual, force | "
        "Worst residual, pitch | Cases judged, clamped |",
        "|---|---|---:|---|---|---:|---:|---:|---|",
    ]
    for e in found:
        mods = f"{len(e.modules)}" + (f", {len(e.refused)} refused" if e.refused else "")
        force = _pct(e.force) + (f" ({e.force_case})" if e.force_case else "")
        out.append(f"| `{e.name}` | {e.what} | {mods} | {e.package} | {e.deck} | {e.cases} | "
                   f"{force} | {_pct(e.pitch)} | {e.judged}, {e.clamped} |")
    out += ["", "Modules that do not run for want of input:", ""]
    for e in found:
        out.append(f"- `{e.name}`: " + (", ".join(f"`{m}`" for m in e.no_input) or "none") + ".")
    for e in found:
        if e.refused:
            out.append(f"- `{e.name}` refuses an input in: " + ", ".join(f"`{m}`" for m in e.refused) + ".")
    out += [
        "",
        "## The validation layers",
        "",
        "In the terms of process rule 2 (`docs/10_standard/00_process_standard_P1.md`): an "
        "**independent source** is a closed form, a printed oracle or a reference program; "
        "a **physics closure** is a law the result must obey, here scored outside the code "
        "under test; a check that shows only that the output agrees with itself or with an "
        "earlier run is **consistency only**. The sbeam solve is "
        f"[`{SOLVE_TEST}`](../../tests/test_sbeam_roundtrip.py); the digests are "
        "`tests/fixtures_imperial/digests.json`; the package check is "
        "[`test_package_matches_deck.py`](../../tests/test_package_matches_deck.py).",
        "",
        "| Example | Independent source | Physics closure | Consistency only |",
        "|---|---|---|---|",
    ]
    for e in found:
        out.append(f"| `{e.name}` | {_independent(e.name, ev)} | {_closure(e, solved, si_refused)} "
                   f"| {_consistency(e.name, packages, frozen)} |")
    out += [
        "",
        "## Per module",
        "",
        f"From the [Validation Matrix](../20_theory/VALIDATION.md), measured on sloads "
        f"{ev.version}. Of the {len(ev.rows)} registered modules, {len(oracle)} are "
        f"oracle-locked, with {sum(int(r['figures']) for r in oracle)} printed figures, and "
        f"{len(beside)} of those have an independent physics closure beside the figure "
        f"(the others state why none can exist); {len(closure_locked)} are closure-locked, "
        "having no printed figure; "
        f"{len(validated)} {'is' if len(validated) == 1 else 'are'} compared with a source "
        "sloads does not contain: "
        + (", ".join(f"`{r['module']}`" for r in validated) or "none") + ". "
        f"Gates passed: {sum(r['gate'] == 'passed' for r in ev.rows)} of {len(ev.rows)}.",
        "",
    ]
    return "\n".join(out).rstrip("\n") + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    page = render(collect(), evidence())
    if args.write:
        with open(PAGE, "w", encoding="utf-8") as fh:
            fh.write(page)
        print(f"wrote {os.path.relpath(PAGE, ROOT)}")
        return 0
    with open(PAGE, encoding="utf-8") as fh:
        current = fh.read() == page
    print("docs/60_guide/SCORECARD.md is " + ("current" if current else "stale: run --write"))
    return 0 if current else 1


if __name__ == "__main__":
    sys.exit(main())
