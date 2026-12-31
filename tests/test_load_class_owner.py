"""LIMIT or ULTIMATE is the load type's class, never the value of the factor (#516).

Any positive factor may be entered against a load type (design note 90 D-90.4). The
deck's basis sentence, the ``-ULT`` marker and the report's banner asked whether the
factor was 1.0: PHAA edited to 1.0 was delivered as "ALREADY ULTIMATE", and the
23.367(a)(2) engine failure edited to 1.5 as a LIMIT load. The class is
``load_types.LoadType.load_class``, read through ``safety_factors.is_ultimate``.
"""

from __future__ import annotations

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io, load_types
from sloads.export.lra_model import lra_model_bdf
from sloads.models import SafetyFactorOverride, SafetyFactorPolicyInput
from sloads.models.report import default_spec
from sloads.report.oracle_content import build_oracle_document

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BASIS = "Agreed with the authority."


def _project(name: str, **factors: float):
    project = io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))
    project.safety_factors = SafetyFactorPolicyInput(
        [SafetyFactorOverride(key.replace("_", " "), factor, _BASIS)
         for key, factor in factors.items()])
    return project


def _header(deck: str, case_id: str) -> str:
    lines = deck.splitlines()
    start = next(i for i, ln in enumerate(lines)
                 if ln.startswith(f"$ LRA model case {case_id} --"))
    block = []
    for ln in lines[start:]:
        if not ln.startswith("$"):
            break
        block.append(ln[1:].strip())
    return " ".join(block)


def test_a_limit_type_edited_to_one_is_still_limit_in_the_deck():
    assert load_types.get("PHAA").load_class == load_types.LIMIT
    header = _header(lra_model_bdf(_project("ga6_normal", PHAA=1.0)), "W-01")
    # An entered factor is stated as entered, and the class is the load type's.
    assert "Loads are LIMIT. The entered safety factor SF=1.0 (an edit of the" in header
    assert "is NOT applied here" in header
    assert "ULTIMATE" not in header


def test_a_limit_type_edited_to_one_carries_no_ult_marker_in_the_package():
    project = _project("ga6_normal", PHAA=1.0, AILERON_DOWN=1.0, AILERON_UP=1.0)
    doc = build_oracle_document(project, default_spec(), fingerprint="test",
                                fingerprint_version=1)
    files = {f.name: f.content for f in doc.data}
    aileron = files["data/load_cases/aileron_loads.csv"]
    rows = [ln for ln in aileron.splitlines()
            if ",Critical down aileron load,wing,Critical down aileron load," in ln]
    assert rows == ["W-50,23.455,Critical down aileron load,wing,"
                    "Critical down aileron load,272,lb,1.000"]
    marked = {name for name, text in files.items()
              if any("-ULT" in ln for ln in text.splitlines() if not ln.startswith("#"))}
    assert not marked, sorted(marked)       # ga6 delivers no ULTIMATE load type


def test_an_ultimate_type_edited_away_from_one_is_still_ultimate_in_the_deck():
    key = load_types.ENGINE_FAILURE["mechanical"]
    assert load_types.get(key).load_class == load_types.ULTIMATE
    deck = lra_model_bdf(_project("atr42_300", **{key.replace(" ", "_"): 1.5}))
    header = _header(deck, "VT-30")
    assert ("Loads are ULTIMATE as the regulation prescribes them. The entered "
            "safety factor SF=1.5 is NOT applied here.") in header
    assert "Loads are LIMIT" not in header


#: A comparison with the literal 1.0, or with a set holding only it.
_COMPARES_WITH_ONE = re.compile(r"(==|!=)\s*\{?\s*1\.0\b|\b1\.0\s*\}?\s*(==|!=)")


@pytest.mark.parametrize("folder", ["export", "report"])
def test_no_exporter_or_renderer_compares_anything_with_one(folder):
    """The class has one owner, so nothing here may decide it from a value. A
    comparison with 1.0 that is not about a factor says so on its line:
    ``# not a factor: <what it is>``."""
    offenders = []
    base = os.path.join(_ROOT, "sloads", folder)
    for file in sorted(os.listdir(base)):
        if not file.endswith(".py"):
            continue
        with open(os.path.join(base, file), encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                code, _, remark = line.partition("#")
                if _COMPARES_WITH_ONE.search(code) and "not a factor:" not in remark:
                    offenders.append(f"sloads/{folder}/{file}:{number}: {line.strip()}")
    assert not offenders, offenders


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
