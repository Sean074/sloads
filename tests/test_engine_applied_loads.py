"""The engine mount's applied-load file states what the deck's cards state (#504, #505).

``engine_applied_loads.csv`` is the file a structures model is built from. The whole-program
review of 0.13.0 found it wrong in two ways while the deck and the report's table were
right: three of every four gyroscopic rows had no couple, and thrust, vertical load and
torque were in the module's thrust-line senses under a header of airplane axes. Every
check here is scored against the deck's own cards or a printed figure, never against the
function that writes the file.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads.export.lra_model import lra_model_bdf
from sloads.io import load_project
from sloads.models import ConditionResult, LoadValue
from sloads.report import applied as ap
from sloads.report.render import point_load_records

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_FORWARD = (-1.0, 0.0, 0.0)


@pytest.fixture(scope="module", params=["ga6_normal", "atr42_300", "concept_regional_jet"])
def airplane(request):
    project = load_project(os.path.join(_EXAMPLES, f"{request.param}.project.json"))
    return request.param, project, ap.engine_applied_load_rows(project), _cards(project)


def _cards(project):
    """``{(sid, grid): (kind, x, y, z)}`` for the deck's cards at the engine grids."""
    out = {}
    for line in lra_model_bdf(project).splitlines():
        if line.startswith(("FORCE,", "MOMENT,")):
            f = [c.strip() for c in line.split(",")]
            if f[2].startswith("29"):
                out[(int(f[1]), int(f[2]), f[0])] = tuple(float(c) for c in f[5:8])
    return out


def _engine_of(rows, row, engines):
    """Which engine a row is, 0-based: the module lists one engine's cases, then the next."""
    return rows.index(row) // (len(rows) // engines)


def test_every_row_is_the_deck_s_card_for_its_case(airplane):
    """Each case the deck assembles carries its moment at the engine's mount grid and its
    thrust at the hub grid. The file's Mx, My, Mz and Fx for that case id are those
    cards, sign and value (the deck leaves the vertical to the airplane's inertia)."""
    name, project, rows, cards = airplane
    scored = 0
    for row in rows:
        sid = 5500 + int(row.case_id.split("-")[1])
        k = _engine_of(rows, row, len(project.engines) or 1)
        moment = cards.get((sid, 29001 + 2 * k, "MOMENT"))
        if moment is None:
            continue
        scored += 1
        got = (row.mxx_free, row.myy_free, row.mzz_free)
        assert got == pytest.approx(moment, rel=1e-6, abs=0.5), (name, row.case_id)
        thrust = cards.get((sid, 29002 + 2 * k, "FORCE"))
        if thrust is not None:
            assert row.fx == pytest.approx(thrust[0], rel=1e-6), (name, row.case_id)
    assert scored >= 2, name


def test_the_four_gyroscopic_combinations_each_carry_their_couple():
    """ATR, 23.371(b): |My| = 367,084 and |Mz| = 146,833 lb-in on every combination (the
    deck's cards for EM-06 to EM-09), in the four sign pairs. Three of the four were zero."""
    project = load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    rows = {r.case_id: r for r in ap.engine_applied_load_rows(project)}
    signs = set()
    for case_id in ("EM-06", "EM-07", "EM-08", "EM-09"):
        row = rows[case_id]
        assert abs(row.myy_free) == pytest.approx(367084, rel=1e-5), case_id
        assert abs(row.mzz_free) == pytest.approx(146833, rel=1e-5), case_id
        assert row.fx == pytest.approx(-8202.5, rel=1e-4), case_id      # thrust acts forward
        assert row.fz == pytest.approx(-3340.0, rel=1e-4), case_id      # 2.5 g, downward
        signs.add((row.myy_free > 0, row.mzz_free > 0))
    assert len(signs) == 4
    gyro = [r for r in rows.values() if "yroscopic" in r.case]
    assert len(gyro) == 16 and all(r.myy_free and r.mzz_free for r in gyro)


def test_the_vertical_load_acts_downward_and_the_torque_rolls_the_airplane_left():
    """ga6, 23.361(a)(1). Reference 1 Appendix A p. 229 prints VERTICAL DOWN LOAD, LBS
    1650.15: a downward load is a negative Fz on a z-up axis. The deck's card for the case
    is ``MOMENT, 5501, 29001, 0, 1.0, 8.848060E+03, 0, 0``."""
    project = load_project(os.path.join(_EXAMPLES, "ga6_normal.project.json"))
    row = next(r for r in ap.engine_applied_load_rows(project) if r.case_id == "EM-01")
    assert row.fz == pytest.approx(-1650.15, rel=1e-3)
    assert row.mxx_free == pytest.approx(8848.06, rel=1e-5)
    assert row.fx == 0.0 and str(row.fx) == "0.0"      # no negative zero reaches the file


def test_a_combination_without_its_couple_is_refused_by_name():
    """A gyroscopic condition is read by the number in its own keys. One that holds half a
    couple raises and names the missing key; it was read as zero."""
    values = [LoadValue("Applied at X", 1.0, "in", key="loc_x"),
              LoadValue("Applied at Y", 0.0, "in", key="loc_y"),
              LoadValue("Applied at Z", 0.0, "in", key="loc_z"),
              LoadValue("Case 3 (-Myy, +Mzz): Myy", -10.0, "ft-lb", key="gyro_case3_myy")]
    with pytest.raises(ValueError, match="gyro_case3_mzz"):
        point_load_records([ConditionResult(title="Gyroscopic", far_reference="23.371(b)",
                                            values=values, load_type="GYROSCOPIC")],
                           [_FORWARD])
    values.append(LoadValue("Case 3 (-Myy, +Mzz): Mzz", 4.0, "ft-lb", key="gyro_case3_mzz"))
    record, = point_load_records([ConditionResult(title="Gyroscopic", far_reference="23.371(b)",
                                                  values=values, load_type="GYROSCOPIC")],
                                 [_FORWARD])
    assert (record.my, record.mz) == (-120.0, 48.0)
    with pytest.raises(ValueError, match="thrust axes"):
        point_load_records([ConditionResult(title="x", far_reference="y", values=[])], [])


def test_the_file_says_what_its_rows_are():
    text = ap._APPLIED_CSV_WHAT["engine"]
    assert "what the engine applies to the airframe" in text
    assert "mount reaction torque" not in text


def test_the_gyroscopic_ids_are_named_from_the_rows():
    """**#529 item 15.** The header promised an a/b/c/d suffix on every file,
    a reciprocating single's included; it now names the runs of consecutive
    ids the rows hold, and says nothing where they hold none."""
    assert ap.consecutive_id_runs(["EM-06", "EM-07", "EM-08", "EM-09", "EM-52",
                                   "EM-53", "EM-15"]) == [
        "EM-06 to EM-09", "EM-52 to EM-53", "EM-15"]
    ga6 = load_project(os.path.join(_EXAMPLES, "ga6_normal.project.json"))
    text = ap.applied_load_csv(None, component="engine", project=ga6)
    assert "gyroscopic" not in text.lower() and "a/b/c/d" not in text


def test_the_engine_mount_file_states_the_sense_the_resolution_uses():
    """**#529 item 16.** ``load_cases/engine_mount.csv`` carried thrust-line
    scalars under an AXES stanza of airplane axes and never named their senses.
    Each clause of the sentence it now carries is checked against
    ``engine_applied_load`` -- the one owner of how those scalars become
    airplane-axis loads -- by resolving one unit scalar per column about the
    forward axis.
    """
    from sloads.export.coordinates import ENGINE_MOUNT_SENSES, engine_applied_load

    said = " ".join(ENGINE_MOUNT_SENSES.split())

    def load(**kw):
        return engine_applied_load(_FORWARD, **kw)

    (_, _, fz), _m = load(vertical_down=1.0)
    assert fz == -1.0 and "Vertical load is positive DOWN (airplane -z)" in said
    (_, fy, _), _m = load(side=1.0)
    assert fy == 1.0 and "Side load is positive to the RIGHT (airplane +y)" in said
    (fx, _, _), _m = load(thrust=1.0)
    assert fx == -1.0 and "positive FORWARD" in said           # x is aft
    _f, (mx, _, _) = load(torque=1.0)
    # +1 about the forward axis is -1 about aft-positive x: right-handed about
    # the FORWARD thrust line, clockwise as the pilot looking forward sees it.
    assert mx == -1.0
    assert "right-handed about the FORWARD-pointing thrust line" in said
    assert "clockwise as the pilot sees it looking forward" in said
    _f, (_, my, mz) = load(myy=1.0, mzz=1.0)
    assert (my, mz) == (1.0, 1.0)
    assert "about the airplane y and z axes" in said
    assert "engine_applied_loads.csv" in said


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
