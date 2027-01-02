"""The register of approved corrections and the code name the same corrections (design
note 91, D-91.9; gates G-91.6).

``docs/20_theory/02_approved_corrections.md`` is written by hand. SL-3 requires an
entry there for every deviation from the oracle, and until this guard nothing held the
two together: a correction could be registered and cited nowhere in the code, or cited
in the code and not registered.

**The citation.** Where the code departs from the source, a comment or a docstring
names the register and then the entry's key::

    # ... registered in ``docs/20_theory/02_approved_corrections.md`` §23.443(c).

The key is the second field of ``sloads/report/methods.APPROVED_CORRECTIONS``, the one
code owner of the approved corrections; ``tests/test_methods_stamp.py`` already holds
that tuple's headings to the register's, and this file holds its keys to the code.
Several keys may follow one mention (``§A, §B``). A mention of the register that names
no key is refused, unless it names the section it cites, ``under *Withdrawn from
scope*`` or ``under *Considered and declined*``: those entries are not deviations the
code carries.

Both ways:

* every entry under ``## Register`` is cited in ``sloads/`` by its key, except one whose
  heading carries the ``ships with`` marker, which is a promise the code does not carry
  yet and so may not be cited;
* every key the code cites is an entry's, and that entry is approved and not pending.

``sloads/report/methods.py`` is not read for citations: it defines the keys.
"""

from __future__ import annotations

import ast
import glob
import io
import os
import re
import sys
import tokenize
from typing import Dict, List, Sequence, Tuple

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import CORRECTIONS_REGISTER, register_entries  # noqa: E402
from sloads.report.methods import APPROVED_CORRECTIONS  # noqa: E402

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_OWNER = os.path.join("sloads", "report", "methods.py")

_MENTION = re.compile(r"02_approved_corrections\.md`*")
_KEYS = re.compile(r"\A(?:\s*(?:,|and)?\s*§\s?[^\s,;]+)+")
_KEY = re.compile(r"§\s?([^\s,;]+)")
_SECTION = re.compile(r"\A\s+under\s+\*(?:Withdrawn from scope|Considered and declined)\*")


def _trim(key: str) -> str:
    """A key as cited, less the sentence's punctuation and any bracket it closes."""
    key = key.rstrip(".:`'\"")
    while key.endswith(")") and key.count(")") > key.count("("):
        key = key[:-1].rstrip(".:`'\"")
    return key


def prose(source: str) -> List[Tuple[int, str]]:
    """``(line, text)`` of every comment block and docstring of a Python source: a run
    of comment lines is one block, its ``#`` and ``#:`` markers dropped."""
    blocks: List[Tuple[int, str]] = []
    run: List[str] = []
    start = last = 0
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type != tokenize.COMMENT:
            continue
        line = tok.start[0]
        if run and line != last + 1:
            blocks.append((start, " ".join(run)))
            run = []
        if not run:
            start = line
        run.append(tok.string.lstrip("#:").strip())
        last = line
    if run:
        blocks.append((start, " ".join(run)))
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                blocks.append((node.body[0].lineno, " ".join(doc.split())))
    return sorted(blocks)


def citations(sources: Dict[str, str]) -> Tuple[Dict[str, List[str]], List[str]]:
    """``({key: [where cited]}, [where the register is named with no entry])``."""
    cited: Dict[str, List[str]] = {}
    bare: List[str] = []
    for path, source in sorted(sources.items()):
        for line, text in prose(source):
            for mention in _MENTION.finditer(text):
                after = text[mention.end():]
                keys = _KEYS.match(after)
                if keys:
                    for key in _KEY.findall(keys.group(0)):
                        cited.setdefault(_trim(key), []).append(f"{path}:{line}")
                elif not _SECTION.match(after):
                    bare.append(f"{path}:{line}")
    return cited, bare


def problems(register: str, corrections: Sequence[Tuple[str, str, str, str]],
             sources: Dict[str, str]) -> List[str]:
    """What the register, the keys and the code do not agree on; empty when they do."""
    entries = register_entries(register, "Register")
    approved = [h for h, pending in entries if not pending]
    pending = [h for h, is_pending in entries if is_pending]
    key_of = {heading: key for heading, key, _, _ in corrections}
    heading_of = {key: heading for heading, key, _, _ in corrections}
    out: List[str] = []
    if len(heading_of) != len(corrections):
        out.append("APPROVED_CORRECTIONS gives two corrections one key")
    cited, bare = citations(sources)
    for heading in approved:
        key = key_of.get(heading)
        if key is None:
            out.append(f"the register's entry '{heading}' has no key in APPROVED_CORRECTIONS")
        elif key not in cited:
            out.append(f"the register's entry '{heading}' (§{key}) is cited nowhere in sloads/")
    for key, places in sorted(cited.items()):
        heading = heading_of.get(key)
        where = ", ".join(places)
        if heading is None:
            out.append(f"{where}: cites §{key}, which is no approved correction's key")
        elif heading in pending:
            out.append(f"{where}: cites §{key}, whose entry the register marks 'ships with' a "
                       "step that has not landed")
        elif heading not in approved:
            out.append(f"{where}: cites §{key}, whose entry '{heading}' is not in the register")
    out += [f"{where}: names the register and no entry: cite it as "
            "``02_approved_corrections.md`` §<key>" for where in bare]
    return out


def _register() -> str:
    with open(CORRECTIONS_REGISTER, encoding="utf-8") as fh:
        return fh.read()


def _sources() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for path in sorted(glob.glob(os.path.join(_ROOT, "sloads", "**", "*.py"), recursive=True)):
        rel = os.path.relpath(path, _ROOT)
        if rel != _OWNER:
            with open(path, encoding="utf-8") as fh:
                out[rel] = fh.read()
    return out


def _without_entry(register: str, heading: str) -> str:
    """The register's text less one ``### `` entry, heading to the next heading."""
    start = register.index(f"### {heading} *(")
    end = register.index("\n#", start + 4)
    return register[:start] + register[end + 1:]


def test_the_register_and_the_code_cite_the_same_corrections():
    """G-91.6's standing half: every approved correction is cited where the code departs,
    and every citation in the code is an approved correction."""
    assert problems(_register(), APPROVED_CORRECTIONS, _sources()) == []


def test_the_guard_reads_every_key_it_holds():
    """The guard cannot pass on nothing: the keys cited in the code are exactly the
    keys of the approved corrections, and there are as many as the register held when
    the guard landed."""
    cited, _ = citations(_sources())
    assert sorted(cited) == sorted(key for _, key, _, _ in APPROVED_CORRECTIONS)
    assert len(APPROVED_CORRECTIONS) >= 16


def test_the_guard_fails_when_an_entry_leaves_the_register():
    """G-91.6: an entry removed from the register, its citation left in the code."""
    heading, key, _, _ = next(c for c in APPROVED_CORRECTIONS if c[1] == "23.443(c)")
    register = _without_entry(_register(), heading)
    assert f"### {heading}" not in register
    found = problems(register, APPROVED_CORRECTIONS, _sources())
    assert found and all(f"§{key}" in p for p in found), found
    assert any("is not in the register" in p for p in found), found


def test_the_guard_fails_when_a_citation_leaves_the_code():
    """G-91.6: every citation of one correction removed from the code, the register
    unchanged."""
    heading, key, _, _ = next(c for c in APPROVED_CORRECTIONS if c[1] == "23.443(c)")
    sources = {path: re.sub(rf"\s?§{re.escape(key)}(?=[\s.,;)]|$)", "", text, flags=re.M)
               for path, text in _sources().items()}
    assert sources != _sources()
    found = problems(_register(), APPROVED_CORRECTIONS, sources)
    assert any(f"'{heading}' (§{key}) is cited nowhere" in p for p in found), found


def test_the_guard_refuses_a_pending_entry_s_citation():
    """An entry that ``ships with`` a step not yet landed is a promise: the code may not
    cite it as a departure it carries."""
    heading, key, _, _ = APPROVED_CORRECTIONS[-1]
    register = _register().replace(f"### {heading} *(", f"### {heading} *(ships with #0; ", 1)
    found = problems(register, APPROVED_CORRECTIONS, _sources())
    assert any(f"cites §{key}, whose entry the register marks 'ships with'" in p for p in found), found


def test_the_guard_refuses_a_mention_that_names_no_entry():
    """A comment that names the register and no key cannot be held to an entry."""
    sources = {"sloads/x.py": "# deviation registered in ``docs/20_theory/02_approved_corrections.md``.\n",
               "sloads/y.py": "# registered in ``02_approved_corrections.md`` under *Withdrawn from scope*.\n",
               "sloads/z.py": '"""Cites ``02_approved_corrections.md`` §23.443(c), §23.473(e))."""\n'}
    cited, bare = citations(sources)
    assert bare == ["sloads/x.py:1"]
    assert sorted(cited) == ["23.443(c)", "23.473(e)"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
