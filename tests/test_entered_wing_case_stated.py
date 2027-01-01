"""An entered wing case value the deck does not fly is stated (#527).

The wing load files are computed at a wing case's entered speed, CL and inertia
factors (user decision 2026-08-13); the balanced deck and SELECT compute the
same case id at its V-n point. Until a release id names exactly one run (#531)
the difference is a consistency warning, a line in the case index header and a
note under the deck's case header, all from ``wing_inertia.entered_departures``.
"""
import copy
import json
import os

import pytest

from sloads import io
from sloads.export.lra_model import lra_model_bdf
from sloads.modules.wing_inertia import ENTERED_PREFIX, entered_departures
from sloads.models.report import default_spec
from sloads.report.oracle_content import build_oracle_document
from sloads.units import UnitSystem
from sloads.validation import consistency_warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = "wing_case_entry_not_in_deck"


def _example(name):
    with open(os.path.join(ROOT, "examples", f"{name}.project.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _ga6(**phaa):
    """``ga6_normal`` with the PHAA wing case's entries replaced by ``phaa``."""
    d = _example("ga6_normal")
    case = next(c for c in d["wing_mass"]["cases"] if c["name"] == "PHAA")
    case.update(phaa)
    return io.project_from_dict(d)


def _warnings(project):
    return [w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(project)
            if w.code == CODE]


def test_an_entered_speed_is_warned_and_stated_in_the_deck_and_the_index():
    """The issue's acceptance test: PHAA entered at 130 kt on ``ga6_normal``.

    The deck's cards do not move (the V-n point is 117.5 kt), so the warning,
    the deck's case header and the case index must each say so, with the size.
    """
    project = _ga6(v_eas_kt=130.0)
    # The V-n point flies 117.5 kt: 130 / 117.5 - 1 = +10.6 %.
    d = next(d for d in entered_departures(project)
             if d.case == "PHAA" and d.quantity.startswith("speed"))
    assert d.case_id == "W-01" and d.entered == 130.0
    assert d.flown == pytest.approx(117.5, abs=0.1)
    assert d.relative == pytest.approx(130.0 / d.flown - 1.0)

    (warning,) = [w for w in _warnings(project) if "W-01 PHAA" in w]
    assert "130.0 entered, 117.5 at the V-n point (+10.6" in warning
    assert "deck" in warning

    deck = lra_model_bdf(project)
    unedited = lra_model_bdf(_ga6())
    note = " ".join(ln[1:].strip() for ln in deck.splitlines() if ln.startswith("$"))
    assert f"NOTE: {ENTERED_PREFIX} W-01 PHAA" in note
    assert "130.0 entered, 117.5 at the V-n point (+10.6" in note
    # The cards are the V-n point's in both decks: only comment lines differ.
    cards = lambda text: [ln for ln in text.splitlines() if not ln.startswith("$")]
    assert cards(deck) == cards(unedited)

    doc = build_oracle_document(project, default_spec())
    index = next(f.content for f in doc.data if f.name == "data/case_index.csv")
    header = " ".join(ln[1:].strip() for ln in index.splitlines() if ln.startswith("#"))
    assert "W-01 PHAA: the wing load files are computed at the entered values" in header
    assert "130.0 entered, 117.5 at the V-n point" in header


def test_an_entered_cl_is_warned_though_the_index_row_does_not_move():
    project = _ga6(cl=1.70)
    (warning,) = [w for w in _warnings(project) if "W-01 PHAA" in w]
    assert "CL 1.700 entered, 1.519 at the V-n point (+11.9" in warning


def test_an_entry_within_the_oracle_tolerance_is_stated_and_not_warned():
    """117.4 kt, CL 1.52 and nz -3.8 against 117.5, 1.519 and 3.8016: the
    manual's rounded inputs for its case 22 (Reference 1 Appendix A p. 207, p. 222)."""
    project = _ga6(v_eas_kt=117.4, cl=1.52, nz=-3.8)
    assert not [w for w in _warnings(project) if "W-01 PHAA" in w]
    stated = {d.quantity for d in entered_departures(project) if d.case == "PHAA"}
    assert {"CL", "inertia factor nz"} <= stated
    assert all(not d.warns for d in entered_departures(project) if d.case == "PHAA")


def test_a_case_that_enters_nothing_has_nothing_to_state():
    project = _ga6()
    assert entered_departures(project) == []
    assert not _warnings(project)
    assert ENTERED_PREFIX not in lra_model_bdf(project)


@pytest.mark.parametrize("name", ["ga6_normal", "baron_58", "atr42_300", "concept_heavy",
                                  "concept_regional_jet"])
def test_no_shipped_example_enters_a_wing_case_value(name):
    """Each shipped wing case is a name, so its wing files and its deck case are
    computed at one V-n point. ``ga6_normal`` entered the manual's rounded
    inputs until #527; the oracle gates feed those to the functions directly
    (``test_net_loads.py``, ``test_wing_inertia.py``)."""
    project = io.project_from_dict(copy.deepcopy(_example(name)))
    assert entered_departures(project) == []


def test_the_accelerated_roll_is_left_to_its_own_resolver():
    """ACRL's CL and speed are condition A's, read by both paths through
    ``rolling.complete_rolling_case``; they are not compared with the V-n point."""
    d = _example("ga6_normal")
    acrl = next(c for c in d["wing_mass"]["cases"] if c["name"] == "ACRL")
    acrl.update(cl=0.9, v_eas_kt=150.0)
    project = io.project_from_dict(d)
    assert not [x for x in entered_departures(project) if x.case == "ACRL"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
