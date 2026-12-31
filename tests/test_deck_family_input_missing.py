"""A case family an absent input empties is stated in the deck and by the command line (#523).

Taking the landing gear out of ``ga6_normal`` dropped its 27 ground subcases from the LRA
deck (67 to 40) with no line under CONDITIONS NOT ASSEMBLED and no word from the command
line; taking ``one_engine_out`` out of a twin dropped its six engine-out cases the same
way. The package already named the missing field. Now the deck's record does too.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.export.deliverables import families_without_input
from sloads.export.lra_model import lra_model_bdf
from sloads.modules.balance import skipped_conditions
from sloads.modules.balance.skipped import FAMILY_INPUT_MISSING

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _path(name: str) -> str:
    return os.path.join(_ROOT, "examples", f"{name}.project.json")


def _record_block(deck: str) -> str:
    """The deck's ``$`` comment lines as one unwrapped string."""
    return " ".join(ln[1:].strip() for ln in deck.splitlines() if ln.startswith("$"))


def _subcases(deck: str) -> int:
    return sum(ln.startswith("SUBCASE") for ln in deck.splitlines())


def test_the_shipped_oracle_airplane_lacks_no_family():
    project = io.load_project(_path("ga6_normal"))
    assert families_without_input(project) == []      # one engine: 23.367 does not apply


def test_no_landing_gear_is_named_with_its_field_in_the_deck():
    project = io.load_project(_path("ga6_normal"))
    whole = _subcases(lra_model_bdf(project))
    project.geometry.landing_gear = None
    deck = lra_model_bdf(project)
    assert (whole, _subcases(deck)) == (67, 40)
    block = _record_block(deck)
    assert "CONDITIONS NOT ASSEMBLED" in block
    assert "GROUND cases -- " in block and "geometry.landing_gear" in block
    assert "NO case of this deck covers it" in block


@pytest.mark.parametrize("name, gone", [("baron_58", 6), ("atr42_300", 6)])
def test_no_engine_out_slice_on_a_twin_is_named_in_the_deck(name, gone):
    project = io.load_project(_path(name))
    whole = _subcases(lra_model_bdf(project))
    project.one_engine_out = None
    deck = lra_model_bdf(project)
    assert whole - _subcases(deck) == gone
    entries = [s for s in skipped_conditions(project) if s.code == FAMILY_INPUT_MISSING]
    assert [s.label for s in entries] == ["ONE ENGINE OUT cases"]
    assert "ONE ENGINE OUT cases -- " in _record_block(deck)
    assert "one_engine_out" in _record_block(deck)


def test_the_command_line_says_which_family_is_missing(tmp_path):
    with open(_path("ga6_normal"), encoding="utf-8") as handle:
        data = json.load(handle)
    del data["geometry"]["landing_gear"]
    source = tmp_path / "no_gear.project.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, os.path.join(_ROOT, "cli.py"), "--export-sbeam",
         str(tmp_path / "out"), "--export-target", "lra", str(source)],
        capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert "Wrote the LRA beam model" in done.stdout
    assert "warning: GROUND cases are not in this deck" in done.stderr
    assert "geometry.landing_gear" in done.stderr


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
