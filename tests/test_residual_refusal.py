"""A balanced case past the force-residual acceptance is refused by name (#529 item 1).

``FORCE_RESIDUAL_ACCEPTANCE`` was read only by the deck's closure sentence, so a
deck whose case did not balance was written beside "(ceiling 2.5 %)" with exit 0.
The fixture is ``atr42_300`` with the ``min weight`` CG case's weight alone raised
10 % (23,550 to 25,905 lb): the case is then balanced at a weight the modelled mass
does not hold, and W-09 comes out at 8.54 % of n*W.
"""

import copy
import json
import os
import sys

import pytest

from sloads import io
from sloads.export.lra_model import LraRefusal, lra_model_bdf
from sloads.export.report_package import build_package
from sloads.models.report import ReportSpec
from sloads.modules.balance import build_balanced_cases
from sloads.modules.balance.constants import FORCE_RESIDUAL_ACCEPTANCE
from sloads.modules.balance.queries import over_residual_acceptance

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ATR = os.path.join(_REPO, "examples", "atr42_300.project.json")


def _heavy_min_weight(tmp_path):
    with open(_ATR, encoding="utf-8") as fh:
        data = json.load(fh)
    data = copy.deepcopy(data)
    row = next(c for c in data["weight"]["cg_cases"] if c["name"] == "min weight")
    assert row["weight_lb"] == 23550.0
    row["weight_lb"] = 25905.0
    path = tmp_path / "atr_heavy_min_weight.project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return io.load_project(str(path))


@pytest.fixture(scope="module")
def heavy(tmp_path_factory):
    return _heavy_min_weight(tmp_path_factory.mktemp("residual"))


def test_the_owner_finds_the_case_past_the_acceptance(heavy):
    over = over_residual_acceptance(build_balanced_cases(heavy))
    ids = {c.case_ref.case_id for c in over if c.case_ref}
    assert "W-09" in ids
    w09 = next(c for c in over if c.case_ref and c.case_ref.case_id == "W-09")
    assert w09.cg == "min weight"
    assert abs(w09.force_residual_fraction) > FORCE_RESIDUAL_ACCEPTANCE
    assert f"{100.0 * abs(w09.force_residual_fraction):.2f}" == "8.54"   # the printed figure


def test_the_lra_deck_refuses_it_by_name(heavy):
    with pytest.raises(LraRefusal) as exc:
        lra_model_bdf(heavy)
    message = str(exc.value)
    assert "W-09" in message and "'min weight'" in message
    assert "8.54 % of n*W" in message
    assert "2.5 % force-residual acceptance" in message


def test_the_package_refuses_it_by_name(heavy, tmp_path):
    with pytest.raises(ValueError) as exc:
        build_package(heavy, ReportSpec(), root=str(tmp_path), built="2027-01-01",
                      version="test")
    assert "W-09" in str(exc.value) and "8.54 % of n*W" in str(exc.value)
    assert not any(tmp_path.iterdir()), "a refused package writes nothing"


def test_no_shipped_atr_case_is_refused():
    """The shipped ATR's largest gated residual (W-40, 2.42 %) is inside it."""
    cases = build_balanced_cases(io.load_project(_ATR))
    assert over_residual_acceptance(cases) == []


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__), "-q"]))
