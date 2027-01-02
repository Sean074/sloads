"""Each refusal the guide's *When sloads stops* page lists is still one the program gives
(design note 91, D-91.11; #541).

``docs/60_guide/C_when_sloads_stops.md`` names each family of refusal by the words of its
message that stay the same, on a line ``*Message:* `<words>```. A ``…`` in the words stands
for the part the program fills in (a unit, a field's path). Each must be found, in order,
on one line of the code that raises or shows it: ``sloads/``, ``app_shell/``,
``oracle_app/`` or ``cli.py``. A message reworded in the code fails here until the page
follows it.
"""

from __future__ import annotations

import functools
import glob
import os
import re

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(_ROOT, "docs", "60_guide", "C_when_sloads_stops.md")
_MESSAGE = re.compile(r"\*Message:\*\s*`([^`]+)`")
_CODE = ("sloads/**/*.py", "app_shell/**/*.py", "oracle_app/**/*.py", "cli.py")


def listed(text: str) -> list:
    return _MESSAGE.findall(" ".join(text.split()))


@functools.lru_cache(maxsize=1)
def _lines():
    out = []
    for pattern in _CODE:
        for path in sorted(glob.glob(os.path.join(_ROOT, pattern), recursive=True)):
            with open(path, encoding="utf-8") as fh:
                out += [(os.path.relpath(path, _ROOT), line) for line in fh]
    return tuple(out)


def found(words: str, lines) -> list:
    """Where ``words`` stands on one line of code, ``…`` matching anything."""
    pattern = re.compile(".*?".join(re.escape(part.strip()) for part in words.split("…")))
    return [path for path, line in lines if pattern.search(line)]


with open(PAGE, encoding="utf-8") as _fh:
    _LISTED = listed(_fh.read())


def test_the_page_lists_the_refusals():
    assert len(_LISTED) >= 20, _LISTED
    assert len(set(_LISTED)) == len(_LISTED), "a message is listed twice"


@pytest.mark.parametrize("words", _LISTED)
def test_each_listed_message_is_one_the_code_gives(words):
    assert found(words, _lines()), (
        f"'{words}' is on {os.path.relpath(PAGE, _ROOT)} and in no message of the code: "
        "the message was reworded or removed; make the page say what the program says")


def test_a_message_the_code_does_not_give_is_caught():
    lines = [("x.py", 'raise ValueError(f"a delivered {units} cell is {value!r}")\n')]
    assert found("a delivered … cell is", lines) == ["x.py"]
    assert found("a delivered … cell was", lines) == []
    assert listed("*Message:*\n  `two words`") == ["two words"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
