#!/usr/bin/env python
"""Write docs/60_guide/LIMITATIONS.md from the register docs/30_future/limitations.yaml
(design note 91, D-91.1 to D-91.4).

    .venv/bin/python scripts/limitations.py --write    # rewrite the page
    .venv/bin/python scripts/limitations.py --check    # exit 1 when the page is stale

The register is the only source. An entry names an open issue or the heading of an
item of ``02_parked.md``; it leaves the register in the commit that closes its issue
(``backlog_issues.py render --closing N`` calls :func:`drop`). ``tests/test_limitations.py``
fails while the page is stale, an entry is malformed, or a page an entry names does not
carry its issue number. ``backlog_issues.py check`` holds the entries to the issue states.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Any, Dict, List, Optional, Set

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER = os.path.join(ROOT, "docs", "30_future", "limitations.yaml")
PAGE = os.path.join(ROOT, "docs", "60_guide", "LIMITATIONS.md")
PARKED = os.path.join(ROOT, "docs", "30_future", "02_parked.md")
REPOSITORY = "Sean074/sloads"

#: The headings of the page, in order (D-91.3).
KINDS = ("Regulation coverage", "Method", "Validation", "Tool and documentation")
REQUIRED = {"key", "kind", "title", "effect", "closes", "where"}
OPTIONAL = {"issue", "parked", "also"}

#: Open issues of the feature bands that are not limitations of a delivered load, each
#: with its reason. ``backlog_issues.py check`` asks that every other open issue of
#: :data:`FEATURE_BANDS` is an entry (gate G-91.2).
NOT_LIMITATIONS: Dict[int, str] = {
    461: "the form of a release document, not a missing case",
    467: "source capture for rules already cited",
}
#: The bands whose open issues are cases sloads does not calculate yet.
FEATURE_BANDS = ("band:B15", "band:B16")


def parse(text: str) -> List[Dict[str, Any]]:
    """The entries of a register, each checked for its fields."""
    entries = yaml.safe_load(text) or []
    keys: Set[str] = set()
    for e in entries:
        name = e.get("key", "?")
        missing = REQUIRED - set(e)
        unknown = set(e) - REQUIRED - OPTIONAL
        if missing or unknown:
            raise ValueError(f"limitations entry '{name}': missing {sorted(missing)}, "
                             f"unknown {sorted(unknown)}")
        if ("issue" in e) == ("parked" in e):
            raise ValueError(f"limitations entry '{name}' names an issue or a parked item, "
                             "one and not both")
        if "also" in e and "issue" not in e:
            raise ValueError(f"limitations entry '{name}': 'also' needs an 'issue'")
        if e["kind"] not in KINDS:
            raise ValueError(f"limitations entry '{name}': kind {e['kind']!r} is not one of {KINDS}")
        if name in keys:
            raise ValueError(f"limitations entry '{name}' appears twice")
        keys.add(name)
    return entries


def load() -> List[Dict[str, Any]]:
    with open(REGISTER, encoding="utf-8") as fh:
        return parse(fh.read())


def issues_of(entry: Dict[str, Any]) -> List[int]:
    """Every issue an entry rests on: its own, then ``also``."""
    return ([entry["issue"]] if "issue" in entry else []) + list(entry.get("also", []))


def register_issues(entries: List[Dict[str, Any]]) -> Set[int]:
    return {n for e in entries for n in issues_of(e)}


def _link(n: int) -> str:
    return f"[#{n}](https://github.com/{REPOSITORY}/issues/{n})"


def _source(entry: Dict[str, Any]) -> str:
    if "parked" in entry:
        return f"Parked, with no issue: *{entry['parked']}* in the parked list of the repository."
    also = entry.get("also", [])
    return _link(entry["issue"]) + (", with " + ", ".join(_link(n) for n in also) if also else "") + "."


def render(entries: List[Dict[str, Any]]) -> str:
    """The page, from the register's entries."""
    out = [
        "# Known Limitations and Open Items",
        "",
        "> **Generated file — do not edit by hand.** Produced by "
        "[`scripts/limitations.py`](../../scripts/limitations.py) from "
        "`docs/30_future/limitations.yaml`.",
        "",
        "What sloads does not yet calculate, has not yet shown, or delivers in a form that "
        "is known to be incomplete. Each entry is an open issue of the repository "
        f"`{REPOSITORY}`, or an item its owner has parked, and leaves this page when it is "
        "closed. Read it before you rely on a load for a case that may not be here.",
        "",
        "What sloads is built for, and the limits that are choices and not open items, are in "
        "[Scope and Applicability](../20_theory/04_scope_and_applicability.md). The "
        "assumptions of each method are in its chapter of the theory manual. Every report "
        "carries a coverage table that classifies each regulation for that run.",
        "",
    ]
    for kind in KINDS:
        here = [e for e in entries if e["kind"] == kind]
        if not here:
            continue
        out += [f"## {kind}", ""]
        for e in here:
            out += [f"### {e['title']}", "", f"{_source(e)} {e['effect'].strip()}", "",
                    f"*Closed when:* {e['closes'].strip()}", ""]
            if e["where"]:
                pages = ", ".join(f"[{os.path.basename(w)}](../{w})" for w in e["where"])
                out += [f"*Stated in:* {pages}.", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def problems(entries: List[Dict[str, Any]], docs_root: Optional[str] = None) -> List[str]:
    """What the register says that the tree does not bear out: a page under ``where``
    that is missing or does not carry the entry's issue number, and a parked heading
    that ``02_parked.md`` does not hold."""
    docs = docs_root or os.path.join(ROOT, "docs")
    with open(os.path.join(docs, "30_future", "02_parked.md"), encoding="utf-8") as fh:
        parked = fh.read()
    out: List[str] = []
    for e in entries:
        if "parked" in e and e["parked"] not in parked:
            out.append(f"'{e['key']}': 02_parked.md has no item '{e['parked']}'")
        for page in e["where"]:
            path = os.path.join(docs, page)
            if not os.path.exists(path):
                out.append(f"'{e['key']}': the page {page} does not exist")
                continue
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if "issue" in e and not re.search(rf"#{e['issue']}\b", text):
                out.append(f"'{e['key']}': {page} does not carry #{e['issue']}")
    return out


def drop(text: str, closed: Set[int]) -> str:
    """The register's text less every entry whose own issue is in ``closed``. An
    entry that only lists a closed issue under ``also`` stays: it is edited by hand,
    and ``backlog_issues.py check`` says so."""
    head, *blocks = re.split(r"(?m)^(?=- key:)", text)
    kept = [b for b in blocks
            if not (m := re.search(r"(?m)^  issue: (\d+)\s*$", b)) or int(m.group(1)) not in closed]
    return head + "".join(kept)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    entries = load()
    page = render(entries)
    faults = problems(entries)
    for line in faults:
        print(line)
    if args.write:
        with open(PAGE, "w", encoding="utf-8") as fh:
            fh.write(page)
        print(f"wrote {os.path.relpath(PAGE, ROOT)}: {len(entries)} entries")
        return 1 if faults else 0
    with open(PAGE, encoding="utf-8") as fh:
        current = fh.read() == page
    print("docs/60_guide/LIMITATIONS.md is " + ("current" if current else "stale: run --write"))
    return 0 if current and not faults else 1


if __name__ == "__main__":
    sys.exit(main())
