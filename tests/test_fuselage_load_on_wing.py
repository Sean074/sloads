"""The body's load on the wing is one number per fuselage case (#519).

SELECT published ``LZW - NZ*WW`` with ``WW`` the wing's own weight (Reference 1 Ch 9
p. 198), which leaves the fuel in the wing and the engines on it on the body. The body
beam carries neither, so the report's 8.3 value stood 44 % (``atr42_300``) and 89 %
(``baron_58``) above the reaction of 8.4, and the case named MAX DOWN LOAD ON WING was
not the one with the largest reaction. Owner's ruling of 2026-12-31: every wing-carried
mass comes off, in the value and in that case's selection key; the manual's expression
is kept as the oracle gate (``tests/test_select.py``).

Scored against the body beam's own closure and an independent sum of the entered rows.
"""

from __future__ import annotations

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.mass_distribution import derive_case_loadings
from sloads.models import MassComponent
from sloads.modules import body_loads as bl
from sloads.modules import select

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = ["ga6_normal", "baron_58", "atr42_300", "concept_regional_jet", "concept_heavy"]


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


def _published(condition) -> float:
    return next(v.value for v in condition.loads if v.key == "fuselage_load_on_wing")


@pytest.mark.parametrize("name", _EXAMPLES)
def test_the_published_load_is_the_body_beam_s_reaction(name):
    """Subsection 8.3 against 8.4: the acceptance asks for 1 %, the two are one
    quantity and agree to rounding. ``atr42_300`` F-01 read 82,542 against 57,261 lb."""
    project = _project(name)
    conditions = {c.label: c for c in select.select_fuselage_all(project)}
    scored = 0
    for result in bl.build_body_loads(project):
        condition = conditions[result.case]
        if not any(v.key == "fuselage_load_on_wing" for v in condition.loads):
            continue                                    # GREATEST NZ publishes no load
        assert _published(condition) == pytest.approx(result.r_wing, rel=1e-6), (
            name, result.case)
        scored += 1
    assert scored >= 2, name


@pytest.mark.parametrize("name", _EXAMPLES)
def test_max_down_load_on_wing_has_the_largest_reaction(name):
    """The case of that name is the one where the body puts most on the wing. Before
    #519 ``baron_58``'s F-04 reaction was 45 % above its F-01's."""
    project = _project(name)
    reactions = {r.case: r.r_wing for r in bl.build_body_loads(project)}
    for label in ("MAX DOWN LOAD ON WING", "MAX DOWN LOAD ON WING-P"):
        if label in reactions:
            family = [v for k, v in reactions.items() if k.endswith("-P") == label.endswith("-P")]
            assert reactions[label] == pytest.approx(max(family), rel=1e-9), (name, label)


def test_the_wing_carried_weight_is_the_loading_s_own_wing_rows():
    """``atr42_300``, summed here from the entered rows: the wing group, the engines,
    propellers and nacelles on it, and the fuel each loading puts in the wing tanks."""
    project = _project("atr42_300")
    carried = select.wing_carried_weights(project)
    assert carried["mzfw fwd"] == (pytest.approx(6930.0), select.CARRIED_BY_LOADING)
    assert carried["aft gross"] == (pytest.approx(16804.0), select.CARRIED_BY_LOADING)
    empty = {"Wing": 3450.0, "Engine": 2 * 1026.0, "Propeller": 2 * 310.0, "Nacelle": 2 * 404.0}
    assert math.fsum(empty.values()) == 6930.0
    for loading in derive_case_loadings(project):
        wing_rows = [it for it in loading.items if it.component == MassComponent.WING]
        assert carried[loading.name][0] == pytest.approx(
            math.fsum(it.weight_lb for it in wing_rows)), loading.name


def test_a_loading_that_cannot_be_derived_says_what_it_took_off():
    """``baron_58``'s ``fwd regardless`` point has no loading of its own. Only the wing's
    empty rows come off, the condition says so, and its fuselage rows are withheld."""
    project = _project("baron_58")
    weight, basis = select.wing_carried_weights(project)["fwd regardless"]
    assert basis == select.CARRIED_EMPTY_ONLY
    assert weight == pytest.approx(select.derived_wing_weight(project))
    noted = [c for c in select.select_fuselage_all(project)
             if c.note == select.CARRIED_EMPTY_ONLY_NOTE]
    assert {c.label for c in noted} == {"AFT DOWN BENDING", "AFT DOWN BENDING-P"}
    delivered = {r.case for r in bl.build_body_loads(project)}
    assert not delivered & {c.label for c in noted}


def test_a_project_with_no_item_data_base_takes_the_entered_wing_weight():
    project = _project("ga6_normal")
    project.weight.items = []
    carried = select.wing_carried_weights(project)
    assert set(carried.values()) == {(306.0, select.CARRIED_ENTERED)}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
