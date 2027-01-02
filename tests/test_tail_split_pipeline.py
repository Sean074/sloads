"""The tail load split SELECT hands TAILDIST is the printed one, end to end (#506).

Appendix A p. 237, "Chordwise Distribution of Tail Loads", prints for each horizontal
tail condition the load at the 25 % chord (LT25), the load at the 50 % chord (LT50) and
the five pressures that follow. ``tests/test_taildist.py`` feeds the printed LT25 and
LT50 to the pressure routine, which proves the routine and nothing upstream of it. Here
the project file goes in and the page is compared with what SELECT itself hands on, so
the stage boundary is crossed (P1 rule 2).

The checked manoeuvre of 23.423(b) was the miss: its increment was added at the 25 %
chord where Reference 1 puts it at the 50 % ("T = the unbalanced load increment times
the distance of the cg to .5 mac of the tail", Ch 9 p. 74; ``LT50UNBALH7CASE`` and
``LT50UNBALH8CASE`` in SELECT.BAS, Appendix C p. 436).

Three rows of the page are not scored against it, each for a stated reason:

* conditions 5 and 6, the unchecked manoeuvre. The page prints LT50 -1227.79 and
  1072.70 where SELECT's own printout, p. 196, prints the increment -1346.496 and
  1161.45. The pipeline follows p. 196, and is scored against it below;
* condition 13, the unsymmetrical load, which the page takes from the down gust and
  sloads from the largest symmetric load (``reference/23_427_unsymmetrical_candidate_set.md``).
"""

from __future__ import annotations

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.modules.select import select_htail_maneuver
from sloads.modules.taildist import build_tail_chordwise

_GA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "examples", "ga6_normal.project.json")

#: Appendix A p. 237: condition -> (LT25, LT50, PSI(X1..X5)), as printed.
_PAGE = {
    "BAL UP RETRACTED": (907.62, -387.77, [0.682, 0.095, 0.000, 0.015, -0.030]),
    "BAL DN RETRACTED": (217.58, -831.50, [0.164, -0.122, 0.000, -0.228, -0.239]),
    "BAL UP EXTENDED": (-34.76, -62.09, [-0.026, -0.019, 0.000, -0.025, -0.023]),
    "BAL DN EXTENDED": (-532.85, -496.12, [-0.401, -0.197, 0.000, -0.236, -0.209]),
    "CHECKED MAN DN": (-458.46, -218.34, [-0.345, -0.129, 0.000, -0.137, -0.114]),
    "CHECKED MAN UP": (700.30, 87.48, [0.527, 0.149, 0.000, 0.133, 0.098]),
    "GUST UP RETRACTED": (843.46, 65.04, [0.634, 0.171, 0.000, 0.147, 0.105]),
    "GUST DN RETRACTED": (-1186.70, -106.00, [-0.892, -0.244, 0.000, -0.212, -0.152]),
    "GUST UP EXTENDED": (-478.67, 3.52, [-0.360, -0.089, 0.000, -0.071, -0.047]),
    "GUST DN EXTENDED": (-1087.52, -161.30, [-0.818, -0.236, 0.000, -0.214, -0.160]),
}

#: The balanced LT50 the page leaves out of condition 7 and keeps in condition 8:
#: balanced total -453.1169 (p. 196) less the printed LT25 -458.46.
_BALANCED_LT50_CONDITION_7 = -453.1169 - (-458.46)


@pytest.fixture(scope="module")
def project():
    return io.load_project(_GA)


@pytest.fixture(scope="module")
def chordwise(project):
    return {r.case: r for r in build_tail_chordwise(project) if r.component == "htail"}


@pytest.fixture(scope="module")
def manoeuvre(project):
    return {c.label: c for c in select_htail_maneuver(project)}


def _load(condition, key):
    return next(v.value for v in condition.loads if v.key == key)


@pytest.mark.parametrize("name", sorted(_PAGE))
def test_the_pipeline_s_split_and_pressures_are_the_printed_page_s(chordwise, name):
    """Ten conditions of p. 237, from the project file. The band is the pounds the
    approved corrections already record on the balanced tail loads these are built from
    (``02_approved_corrections.md``: 0.71 and 1.66 lb on two of them, 0.5 % on the
    checked up total), and for condition 7 the 5.34 lb of balanced LT50 the page omits."""
    lt25, lt50, psi = _PAGE[name]
    got = chordwise[name]
    extra = _BALANCED_LT50_CONDITION_7 if name == "CHECKED MAN DN" else 0.0
    assert got.lt25 == pytest.approx(lt25, abs=2.5), name  # band: the approved balanced-load gaps, up to 2.2 lb here
    assert got.lt50 == pytest.approx(lt50 + extra, abs=2.5), name  # band: the same gaps on the 50 % chord share
    for station, printed in zip(got.stations, psi):
        assert station.psi == pytest.approx(printed, abs=0.002), (name, station.x)  # band: 2.5 lb over the tail is 0.002 lb/in^2


def test_the_checked_pull_up_puts_its_increment_on_the_50_per_cent_chord(manoeuvre):
    """Condition 7. LT25 is the balanced share alone, -458.46 lb, and the increment,
    -218.34 lb (p. 196: "UNBALANCED INCREMENT OF TAIL LOAD = -218.3436"), is in LT50.
    Before #506 LT25 was -676.7: the increment sat on the 25 % chord."""
    c = manoeuvre["CHECKED MAN DN"]
    increment = _load(c, "maneuver_load_increment")
    assert math.isclose(c.lt25, -458.46, rel_tol=1e-3)
    assert math.isclose(increment, -218.3436, rel_tol=1e-3)
    assert c.lt25 + c.lt50 == pytest.approx(_load(c, "total_tail_load"), abs=1e-6)
    # the balanced LT50 rides with the increment (ruling of 2026-12-31): the page
    # prints -218.34, the increment alone, 5.34 lb from what is delivered
    assert c.lt50 - increment == pytest.approx(_BALANCED_LT50_CONDITION_7, abs=0.2)  # band: a 5 lb difference of two 450 lb figures


def test_the_checked_push_over_puts_its_increment_on_the_50_per_cent_chord(manoeuvre):
    """Condition 8. The page's LT50, 87.48 lb, is the increment 398.64 plus the balanced
    LT50 -311.16; LT25 is the balanced share, 700.30. Before #506 LT25 was 1102.0."""
    c = manoeuvre["CHECKED MAN UP"]
    increment = _load(c, "maneuver_load_increment")
    assert math.isclose(c.lt25, 700.30, rel_tol=3.5e-3)  # band: the approved 0.5 % of this condition's total (wing MAC, g, FLTLOADS' NZ)
    assert math.isclose(increment, 398.64, rel_tol=3.5e-3)  # band: the same approved gap
    assert c.lt50 == pytest.approx(87.48, abs=2.5)  # band: the difference of 398.64 and -311.16, each inside that gap
    assert c.lt25 + c.lt50 == pytest.approx(_load(c, "total_tail_load"), abs=1e-6)


def test_the_unchecked_split_follows_select_s_own_printout(manoeuvre):
    """Conditions 5 and 6 follow p. 196 (LT50 increments -1346.496 and 1161.45), not the
    -1227.79 and 1072.70 of p. 237: the two printed pages disagree, and the delivered
    split is the one SELECT prints with the total it belongs to."""
    assert math.isclose(manoeuvre["UNCHECKED MAN DN"].lt50, -1346.496, rel_tol=1e-3)
    assert math.isclose(manoeuvre["UNCHECKED MAN UP"].lt50, 1161.45, rel_tol=1e-3)


def test_the_elevator_load_of_a_checked_manoeuvre_follows_the_50_per_cent_split(manoeuvre):
    """The elevator carries its share of the 50 % chord load, so moving the increment
    moves it: -147.1 and 128.8 lb where the 25 % chord split gave -86.7 and 18.3. The
    sign is the increment's, which the earlier split lost on the push-over."""
    dn = _load(manoeuvre["CHECKED MAN DN"], "elevator_load")
    up = _load(manoeuvre["CHECKED MAN UP"], "elevator_load")
    assert dn < -100.0 and up > 100.0
    for c, load in ((manoeuvre["CHECKED MAN DN"], dn), (manoeuvre["CHECKED MAN UP"], up)):
        assert math.copysign(1.0, load) == math.copysign(1.0, _load(c, "maneuver_load_increment"))


def test_select_s_unbalanced_moment_is_the_printed_one(manoeuvre):
    """p. 196: "UNBALANCED MOMENT ABOUT CG = -43170.23" for the checked pull-up and
    243203.5 for the unchecked one. ``tests/test_oracle_report_fuselage.py`` repeats the
    page's arithmetic on typed figures; this scores what SELECT publishes.

    DEVIATION, registered (``02_approved_corrections.md``, #529 item 23): the checked
    moment is delivered nose-up positive, as the unchecked one already is, so it is
    the printed magnitude with the sign corrected. Manual: -43170.23."""
    checked = _load(manoeuvre["CHECKED MAN DN"], "unbalanced_moment_about_cg")
    unchecked = _load(manoeuvre["UNCHECKED MAN DN"], "unbalanced_moment_about_cg")
    assert math.isclose(checked, +43170.23, rel_tol=1e-3)   # printed -43170.23
    assert math.isclose(unchecked, 243203.5, rel_tol=3.5e-3)  # band: the pick is the sea-level point where the page's is 18,000 ft (0.24 %)



def test_a_down_tail_load_pitches_the_nose_up_in_every_case(manoeuvre):
    """+My is nose up (sstandards CONVENTIONS): the two pull-ups (down increments)
    give a positive moment and the two push-overs a negative one, checked or not.
    SELECT.BAS 5410/5560 gave the checked pair the opposite sign (#529 item 23)."""
    for label, sign in (("UNCHECKED MAN DN", +1.0), ("CHECKED MAN DN", +1.0),
                        ("UNCHECKED MAN UP", -1.0), ("CHECKED MAN UP", -1.0)):
        assert math.copysign(1.0, _load(manoeuvre[label], "unbalanced_moment_about_cg")) == sign, label


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
