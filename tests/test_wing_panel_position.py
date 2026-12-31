"""The wing files and the deck put the wing panel mass in one place (#508).

WINGINER models the panel mass on the 50 % chord line (Reference 1 Ch 13 p. 91). The
balanced set centres the same strips on the entered wing row's own CG, because the item
owns where the mass is (design note 86 D-86.5). The wing chain kept the 50 % chord, so
one case id carried two root torsions: 81,706 lb-in apart on ``atr42_300`` W-01, with
the sign reversed. Owner's ruling of 2026-12-31: the wing chain takes the entered item's
position, and two gates prove the departure from the printed oracle comes from the input.

1. With the panel on the 50 % chord, the oracle's input, the printed torsion is
   reproduced: ``tests/test_wing_inertia.py`` scores ``inertia_units`` against Appendix A
   at +/-0.1 %, and :func:`test_the_default_fold_is_the_manual_s_half_chord_line` holds
   that entry on the manual's line.
2. The delivered difference is the panel weight times the shift, predicted here from the
   entered row and the strip table and not from the fold.
"""

from __future__ import annotations

import math
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.derived_geometry import wing_plane
from sloads.export.lra_model import lra_model_bdf
from sloads.mass_distribution import panel_weight, wing_mass_state, wing_parts
from sloads.mass_points import WING_INERTIA_SOURCE, panel_mass_offset, place_rows
from sloads.models import WingCarriage, WingLoadCase
from sloads.modules import wing_inertia as wi
from sloads.modules.net_loads import build_net_loads
from sloads.report import applied as ap
from sloads.wing_panel import panel_shape

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DECKED = ["ga6_normal", "baron_58", "atr42_300", "concept_regional_jet"]


def _project(name: str):
    return io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))


def _shape(project):
    wm = project.wing_mass
    return panel_shape(project.geometry.by_name(wm.surface), wm,
                       *wing_plane(project, wm.surface), panel_weight(project))


# --- gate 1: the oracle's input still gives the manual's line ----------------- #
def test_the_default_fold_is_the_manual_s_half_chord_line():
    project = _project("ga6_normal")
    shape = _shape(project)
    units = wi.fold_units(shape, 165.0)
    assert wi.ON_HALF_CHORD == (0.0, 0.0)
    assert units.c50x == list(shape.c50x) and units.mass_dz == 0.0


# --- gate 2: the departure is the panel weight times the shift ---------------- #
@pytest.mark.parametrize("name, dx, dz", [
    # entered wing row CG less the strip table's own centre, in (examples/*.project.json)
    ("ga6_normal", 97.87 - 98.53, 87.73 - 89.22),
    ("atr42_300", 384.0 - 401.76, 170.0 - 180.71),
])
def test_the_root_torsion_moves_by_the_panel_weight_times_the_shift(name, dx, dz):
    project = _project(name)
    shape = _shape(project)
    state = wing_mass_state(project, None)
    offset = panel_mass_offset(state.items, project, shape)
    assert offset == pytest.approx((dx, dz), abs=0.005)
    manual = wi.fold_units(shape, state.panel_weight_lb, state.point_masses)
    entered = wi.state_units(project, shape, state)
    panel = math.fsum(manual.w)
    # 1 g vertical: the panel's weight, moved aft by dx, is nose-down by W dx
    assert entered.tyy_v[0] - manual.tyy_v[0] == pytest.approx(-panel * offset[0], rel=1e-9)
    # 1 g fore-and-aft: the same weight, raised by dz
    assert entered.tvyy_d[0] - manual.tvyy_d[0] == pytest.approx(panel * offset[1], rel=1e-9)
    # nothing else moves: shear and bending do not know the chordwise position
    assert entered.sz_v == manual.sz_v and entered.mxx_v == manual.mxx_v
    assert entered.mzz_d == manual.mzz_d and entered.w == manual.w


def test_the_applied_strip_moment_carries_the_shift():
    """The file's per-strip free moment is the strip's weight through its arm from the
    25 % chord axis to the mass line, and through the line's height in a drag case."""
    project = _project("atr42_300")
    shape = _shape(project)
    state = wing_mass_state(project, None)
    units = wi.state_units(project, shape, state)
    dx, dz = panel_mass_offset(state.items, project, shape)
    result = wi.wing_inertia_distribution(WingLoadCase("t", nz=2.5, nx=0.2), units)
    for i, station in enumerate(result.stations):
        arm = shape.c50x[i] + dx - shape.c25x[i]
        assert station.myy_free == pytest.approx(
            -2.5 * units.w[i] * arm + 0.2 * units.w[i] * dz, rel=1e-9, abs=1e-9)


# --- one place: the wing chain's strips are the balanced set's ---------------- #
@pytest.mark.parametrize("name", _DECKED + ["concept_heavy"])
def test_the_wing_chain_s_panel_is_where_the_balanced_set_puts_it(name):
    project = _project(name)
    state = wing_mass_state(project, None)
    units = wi.state_units(project, _shape(project), state)
    panel_rows = {it.name for it in wing_parts(state.items, project, WingCarriage.PANEL)}
    assert len(panel_rows) == 1                 # every shipped example enters one wing row
    placed = sorted((m for m in place_rows(state.items, project)
                     if m.source == WING_INERTIA_SOURCE and m.side == "R"
                     and m.name in panel_rows), key=lambda m: m.y)
    chain = [(units.c50x[i], units.ye[i], units.z[i] + units.mass_dz)
             for i, w in enumerate(units.w) if w]
    assert len(placed) == len(chain) > 0
    for mass, (x, y, z) in zip(placed, chain):
        assert (mass.x, mass.y, mass.z) == pytest.approx((x, y, z), abs=1e-9)


# --- end to end: the delivered file against the deck's cards ------------------ #
def _root_torsions(project):
    """``{case id: (file Fz, file My, deck Fz, deck My)}`` outboard of the side-of-body
    grid, about that grid, right-handed (lb, lb-in), from the rows and from the cards."""
    deck = lra_model_bdf(project).splitlines()
    grids = {}
    for line in deck:
        if line.startswith("GRID,"):
            f = [c.strip() for c in line.split(",")]
            grids[int(f[1])] = (float(f[3]), float(f[4]), float(f[5]))
    wing = [g for g in grids if g // 1000 == 20]
    sob = min(wing, key=lambda g: grids[g][1])
    x0, _y0, z0 = grids[sob]
    cards, case = {}, None
    for line in deck:
        if line.startswith("$ LRA model case "):
            case = line.split()[4]
        if case and line.startswith(("FORCE,", "MOMENT,")):
            f = [c.strip() for c in line.split(",")]
            gid = int(f[2])
            if gid not in wing or gid == sob:
                continue
            v = [float(c) for c in f[5:8]]
            x, _y, z = grids[gid]
            total = cards.setdefault(case, [0.0, 0.0])
            if f[0] == "FORCE":
                total[0] += v[2]
                total[1] += (z - z0) * v[0] - (x - x0) * v[2]
            else:
                total[1] += v[1]
    files = {}
    for row in ap.applied_loads("wing", build_net_loads(project).wing_net, project):
        if row.gid not in wing or row.gid == sob:
            continue
        x, _y, z = grids[row.gid]
        total = files.setdefault(row.case_id, [0.0, 0.0])
        total[0] += row.fz
        total[1] += ap.applied_body_moments(row)[1] + (z - z0) * row.fx - (x - x0) * row.fz
    return {cid: (*files[cid], *cards[cid]) for cid in files if cid in cards}


@pytest.mark.parametrize("name", _DECKED)
def test_the_wing_file_and_the_deck_carry_one_root_torsion(name):
    """What is left between the two is the deck's closure field, which the file does not
    carry: a small vertical load spread over the masses, so it moves the torsion by no
    more than its own size through the root chord. Before #508 ``atr42_300`` W-01
    differed by 81,706 lb-in with 150 lb between the shears."""
    project = _project(name)
    root_chord = _shape(project).chord[0]
    compared = _root_torsions(project)
    assert compared, name
    for cid, (file_fz, file_my, deck_fz, deck_my) in compared.items():
        allowed = abs(deck_fz - file_fz) * root_chord + 0.005 * abs(file_my)
        assert abs(deck_my - file_my) <= allowed, (name, cid, file_my, deck_my)


def test_atr_w01_no_longer_reverses_sign_between_the_file_and_the_deck():
    file_fz, file_my, deck_fz, deck_my = _root_torsions(_project("atr42_300"))["W-01"]
    assert file_my * deck_my > 0.0
    assert abs(deck_my - file_my) < 0.1 * 81_706.0      # band: a tenth of the defect, the closure field


# --- structural: one fold for a project's run --------------------------------- #
def test_no_module_folds_a_project_s_state_off_the_one_owner():
    """A project's run folds through ``wing_inertia.state_units``. A direct
    ``fold_units`` call elsewhere would put that module's panel back on the 50 % chord."""
    package = os.path.join(_ROOT, "sloads")
    offenders = []
    for folder, _dirs, files in os.walk(package):
        for file in files:
            path = os.path.join(folder, file)
            if not file.endswith(".py") or path.endswith(os.path.join("modules", "wing_inertia.py")):
                continue
            with open(path, encoding="utf-8") as handle:
                if re.search(r"\bfold_units\(", handle.read()):
                    offenders.append(os.path.relpath(path, _ROOT))
    assert not offenders, offenders


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))
