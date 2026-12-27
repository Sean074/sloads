"""The distributed mass on the LRA grids is the mass the loads were made with.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``), gates
G-86.2 to G-86.5 and G-86.7. The solver legs compare sbeam's own mass
matrix, read from the exported text of both decks, with (a) the weight rows, (b)
the balanced case's inertia tensor and (c) the inertia loads the LRA deck
applies, node by node. sloads tells sbeam none of the three. The normal modes leg
solves both decks free-free and scores the frequencies outside sbeam's eigensolver.
"""

import math
import os
import sys
import tempfile
from dataclasses import replace
from functools import lru_cache

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from sloads import io
from sloads import mass_points as mp
from sloads.export import lra_mass as lm
from sloads.export import mass_cards as mc
from sloads.export.coordinates import to_force, to_moment
from sloads.export.deck_format import solver_units
from sloads.export.lra_model import LraRefusal, build_lra_model, lra_model_bdf, transferred_case_loads
from sloads.mass_distribution import derive_case_loadings, oew_items
from sloads.models import LoadingDefinition, MassComponent, MassItem, MassItemKind, WingCarriage
from sloads.modules.balance import build_balanced_cases
from sloads.modules.balance.applied import wing_inertia
from sloads.modules.balance.queries import is_ground
from sloads.units import UnitSystem

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: Every example with an LRA beam model.
EXAMPLES = ("atr42_300", "baron_58", "concept_regional_jet", "ga6_normal")
SYSTEMS = (UnitSystem.IMPERIAL, UnitSystem.SI)

#: Seven printed figures bound a mass or a CG read back from the cards; an
#: inertia is a small difference of large terms, so it keeps fewer.
REL = 1e-6
REL_INERTIA = 1e-5


def _load(example):
    return io.load_project(os.path.join(_ROOT, "examples", f"{example}.project.json"))


@lru_cache(maxsize=None)
def _project(example):
    return _load(example)


@lru_cache(maxsize=None)
def _cases(example):
    return tuple(build_balanced_cases(_project(example), []))


@lru_cache(maxsize=None)
def _deck(example):
    return lm.build_lra_mass(_project(example))


def _state(deck, index):
    """The placed masses of one mass state: ``None`` is the base alone."""
    out = [c.mass for c in deck.base]
    if index is not None:
        out += [c.mass for s in deck.sections_of(index) for c in s.cards]
    return out


def _states(deck):
    return [None, *range(len(deck.loadings))]


# --------------------------------------------------------------------------- #
# The placed masses
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", EXAMPLES)
def test_each_mass_state_weighs_and_balances_as_its_rows(example):
    """G-86.2, sloads' half: spreading a row moves neither its weight nor its CG."""
    deck = _deck(example)
    assert deck.loadings
    for index in _states(deck):
        rows = deck.base_rows if index is None else deck.loadings[index].items
        got = mp.mass_properties(_state(deck, index))
        w = math.fsum(it.weight_lb for it in rows)
        assert got.weight_lb == pytest.approx(w, rel=1e-12)
        for axis, value in zip("xyz", got.cg):
            want = math.fsum(it.weight_lb * getattr(it, axis) for it in rows) / w
            assert value == pytest.approx(want, rel=1e-9, abs=1e-6), (index, axis)


@pytest.mark.parametrize("example", EXAMPLES)
def test_each_payload_state_has_the_balanced_cases_tensor(example):
    """G-86.2: the tensor the closure solved with is the deck's, term by term."""
    deck = _deck(example)
    index = {ld.name: i for i, ld in enumerate(deck.loadings)}
    seen = 0
    for case in _cases(example):
        if case.cg not in index or not any(vars(case.closure_inertia).values()):
            continue
        got = mp.mass_properties(_state(deck, index[case.cg])).tensor
        for term, want in vars(case.closure_inertia).items():
            assert getattr(got, term) == pytest.approx(
                want, rel=1e-9, abs=1e-6 * case.closure_inertia.izz), (case.label, term)
        seen += 1
    assert seen


def test_the_balanced_cases_spread_two_panel_rows_each_on_its_own_cg():
    """Two panel rows at different stations: the loads and the deck carry one set.
    (Before note 86 the balanced cases centred both rows on their joint CG.)"""
    p = _load("ga6_normal")
    wing = next(it for it in p.weight.items if it.component is MassComponent.WING)
    p.weight.items.append(MassItem("Aux panel", 60.0, x=wing.x + 20.0, z=wing.z + 5.0,
                                   kind=MassItemKind.EMPTY, component=MassComponent.WING))
    loading = derive_case_loadings(p)[0]
    strips = [ld for ld in wing_inertia(loading, p, 1.0)[0] if ld.weight_lb]
    placed = [m for m in mp.place_rows(loading.items, p)
              if m.source == mp.WING_INERTIA_SOURCE and m.side == "R"]
    assert [(ld.x, ld.y, ld.z, ld.weight_lb) for ld in strips] == \
        [(m.x, m.y, m.z, m.weight_lb) for m in placed]
    aux = [m for m in placed if m.name == "Aux panel"]
    assert math.fsum(m.weight_lb * m.x for m in aux) / 30.0 == pytest.approx(wing.x + 20.0)


def test_a_weightless_panel_increment_is_left_out():
    p = _load("ga6_normal")
    p.weight.items.append(MassItem("Placard", 0.0, ixx=100.0, kind=MassItemKind.DISCRETIONARY,
                                   component=MassComponent.WING))
    p.weight.cg_cases[0].loading = LoadingDefinition(aboard=["Placard"])
    assert any(it.name == "Placard" for ld in derive_case_loadings(p) for it in ld.items)
    lm.lra_mass_fragment(p)
    item = p.weight.items[-1]
    assert mp.place_rows([item], p) == []


def test_a_case_that_leaves_a_base_row_off_is_refused_by_name():
    """A combination can only add. The item-CG deck used to write such a case at
    the base weight, heavier than the loading it named."""
    p = _load("ga6_normal")
    loading = next(ld for ld in derive_case_loadings(p) if ld.derivable)
    base = [it for it in p.weight.items if it.kind is not MassItemKind.DISCRETIONARY]
    short = replace(loading, items=[it for it in loading.items if it is not base[0]])
    with pytest.raises(ValueError, match=f"leaves off {base[0].name}"):
        mc.mass_increments(p.weight.items, base, [short])


def test_a_wing_row_is_spread_on_its_own_cg_and_a_point_is_not():
    """A second panel row at another station is spread about its *own* CG, so the
    set is the sum of its rows' sets -- what lets a row be one mass increment."""
    p = _load("ga6_normal")
    a = next(it for it in p.weight.items if it.component is MassComponent.WING)
    b = MassItem("Aux panel", 60.0, x=a.x + 20.0, z=a.z + 5.0, component=MassComponent.WING)
    store = MassItem("Store", 50.0, x=90.0, y=-80.0, z=40.0,
                     component=MassComponent.WING, carriage=WingCarriage.POINT)
    keel = replace(store, name="Keel", y=0.0)
    both = mp.place_rows([a, b, store, keel], p)
    assert both == [m for it in (a, b, store, keel) for m in mp.place_rows([it], p)]
    spread = mp.mass_properties([m for m in both if m.name == b.name])
    assert spread.weight_lb == pytest.approx(60.0)
    assert spread.cg == pytest.approx((b.x, 0.0, b.z))
    assert [(m.y, m.side, m.weight_lb) for m in both if m.name == "Store"] == [(-80.0, "L", 50.0)]
    assert [(m.side, m.weight_lb) for m in both if m.name == "Keel"] == [("R", 25.0), ("L", 25.0)]


def test_a_panel_row_with_no_shape_to_spread_over_is_refused_by_name():
    p = _load("ga6_normal")
    p.wing_mass.panel_weight_override_lb = 0.0
    with pytest.raises(ValueError, match="Wing, outboard.*panel_weight_override_lb"):
        mp.place_rows(p.weight.items, p)


# --------------------------------------------------------------------------- #
# The deck's structure
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", EXAMPLES)
def test_the_base_is_the_operating_empty_weight_and_every_increment_is_used(example):
    deck, project = _deck(example), _project(example)
    assert deck.base_rows == oew_items(project).kept
    assert not any(it.usable_fuel or it.kind is MassItemKind.DISCRETIONARY
                   for it in deck.base_rows)
    named = {s.section_id for i in range(len(deck.loadings)) for s in deck.sections_of(i)}
    assert named == {s.section_id for s in deck.sections}
    eids = [c.eid for c in deck.base] + [c.eid for s in deck.sections for c in s.cards]
    assert len(set(eids)) == len(eids)


def test_usable_fuel_in_the_minimum_weight_is_an_increment():
    """D-86.4: a reserve-fuel row flies in every case and is still not empty weight."""
    p = _load("ga6_normal")
    reserve = next(it for it in p.weight.items if it.kind is MassItemKind.MINIMUM)
    reserve.usable_fuel = True
    deck = lm.build_lra_mass(p)
    section, = [s for s in deck.sections if s.increment.item is reserve]
    assert reserve not in deck.base_rows
    assert all(section in deck.sections_of(i) for i in range(len(deck.loadings)))


@pytest.mark.parametrize("example", EXAMPLES)
def test_the_text_defines_no_grid_and_puts_every_section_last(example):
    text = lm.lra_mass_fragment(_project(example))
    cards = [ln for ln in text.splitlines() if not ln.startswith("$")]
    assert not [ln for ln in cards if ln.startswith(("GRID", "RBE2", "FORCE", "MOMENT", "ENDDATA"))]
    first = next(i for i, ln in enumerate(cards) if ln.startswith("BEGIN MASSID"))
    assert all(ln.startswith(("BEGIN MASSID", "CONM2", "+")) for ln in cards[first:])
    assert not any(ln.startswith("BEGIN") for ln in cards[:first])


def test_a_project_with_no_beam_model_is_refused_with_its_reason():
    with pytest.raises(LraRefusal, match="side of body"):
        lm.lra_mass_fragment(_load("concept_heavy"))


# --------------------------------------------------------------------------- #
# sbeam reads both files and weighs the airplane
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=None)
def _beam_text(example, system):
    return lra_model_bdf(_project(example), system=system, cases=_cases(example), skipped=[])


def _bulk(example, system, fragment):
    """The beam deck with the mass included last, as a recipient would run it."""
    from sbeam.parser.bdf_reader import parse_bdf

    beam = _beam_text(example, system)
    assert beam.endswith("ENDDATA\n")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "deck.bdf")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(beam[:-len("ENDDATA\n")] + fragment + "ENDDATA\n")
        return parse_bdf(path)[1]


def _mass_sid(index):
    return None if index is None else mc.MASSSET_SID_BASE + index


def _rigid_body(bulk, sid):
    """``(mass, cg, inertia about the cg)`` of sbeam's assembled mass matrix."""
    import numpy as np
    from sbeam.assembly.mass_matrix import assemble_global_mass
    from sbeam.gpwg import reduce_rigid_body_mass

    d = np.zeros((6 * len(bulk.grids), 6))
    for i, gid in enumerate(sorted(bulk.grids)):
        g = bulk.grids[gid]
        d[6 * i:6 * i + 6] = np.eye(6)
        d[6 * i:6 * i + 3, 3:] = [[0.0, g.z, -g.y], [-g.z, 0.0, g.x], [g.y, -g.x, 0.0]]
    table = reduce_rigid_body_mass(d.T @ (assemble_global_mass(bulk, sid) @ d), 0)
    cg = (table.cg[1][0], table.cg[0][1], table.cg[0][2])
    return table.mass[0], cg, table.i_s


def _state_errors(example, system, fragment):
    """Every mass state sbeam weighs differently from sloads, by name."""
    u, deck = solver_units(system), _deck(example)
    bulk = _bulk(example, system, fragment)
    out = []
    for index in _states(deck):
        want = mp.mass_properties(_state(deck, index))
        mass, cg, inertia = _rigid_body(bulk, _mass_sid(index))
        span = max(abs(c) for c in want.cg) * u.length.factor
        if mass != pytest.approx(want.weight_lb * u.mass.factor, rel=REL):
            out.append((index, "mass"))
        if list(cg) != pytest.approx([c * u.length.factor for c in want.cg], abs=REL * span):
            out.append((index, "cg"))
        k, t = u.mass_inertia.factor, want.tensor
        if [inertia[0, 0], inertia[1, 1], inertia[2, 2], inertia[0, 2]] != pytest.approx(
                [t.ixx * k, t.iyy * k, t.izz * k, t.ixz * k], rel=REL_INERTIA,
                abs=REL_INERTIA * t.iyy * k):
            out.append((index, "inertia"))
    return out


@pytest.mark.roundtrip
@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("example", EXAMPLES)
def test_sbeam_weighs_every_mass_state(sbeam, example, system):
    """G-86.2: weight, CG and inertia of each state, from the text of the decks."""
    fragment = lm.lra_mass_fragment(_project(example), system=system)
    assert _state_errors(example, system, fragment) == []


def _inertia_errors(example, system, fragment):
    """``[(case, gid)]`` where mass x acceleration is not the applied inertia load."""
    import numpy as np
    from sbeam.assembly.mass_matrix import assemble_global_mass

    u, deck, model = solver_units(system), _deck(example), build_lra_model(_project(example))
    bulk = _bulk(example, system, fragment)
    gids = sorted(bulk.grids)
    index = {ld.name: i for i, ld in enumerate(deck.loadings)}
    matrices = {}
    out, checked = [], 0
    for case in _cases(example):
        if is_ground(case) or case.cg not in index:
            continue
        i = index[case.cg]
        if i not in matrices:
            centre = mp.mass_properties(_state(deck, i)).cg
            matrices[i] = assemble_global_mass(bulk, _mass_sid(i)), np.array(centre)
        matrix, centre = matrices[i]
        n = np.array([case.delta_nx, case.delta_ny, case.nz + case.delta_n])
        omega = np.array([case.p_dot, case.q_dot, case.r_dot])     # 1/in, weight space
        accel = np.zeros(6 * len(gids))
        for k, gid in enumerate(gids):
            g = bulk.grids[gid]
            r = np.array([g.x, g.y, g.z]) / u.length.factor - centre
            accel[6 * k:6 * k + 3] = (n + np.cross(omega, r)) * u.gravity
            accel[6 * k + 3:6 * k + 6] = omega * u.gravity / u.length.factor
        got = -(matrix @ accel).reshape(-1, 6)
        inertia = [ld for ld in case.loads
                   if ld.weight_lb or ld.source.startswith("closure-")]
        want = transferred_case_loads(replace(case, loads=inertia), model)
        force = to_force(case.weight_lb * max(1.0, abs(n[2])), 0.0, 0.0, u)[0]
        moment = to_moment(0.0, case.weight_lb * max(1.0, abs(n[2])) * case.mac, 0.0, u)[1]
        for k, gid in enumerate(gids):
            f, m = want.get(gid, ((0.0,) * 3, (0.0,) * 3))
            if (np.abs(got[k, :3] - to_force(*f, u)).max() > 1e-5 * force
                    or np.abs(got[k, 3:] - to_moment(*m, u)).max() > 1e-5 * moment):
                out.append((case.label, gid))
        checked += 1
    assert checked, f"{example}: no flight case on an exported loading"
    return out


@pytest.mark.roundtrip
@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("example", EXAMPLES)
def test_mass_times_acceleration_is_the_applied_inertia_node_by_node(sbeam, example, system):
    """G-86.3: accelerate sbeam's mass matrix at each flight case's own rigid-body
    acceleration, and every grid reads the inertia force and moment the LRA deck
    applies there. A mass tied to the wrong grid keeps every total and fails here."""
    fragment = lm.lra_mass_fragment(_project(example), system=system)
    assert _inertia_errors(example, system, fragment) == []


def _without_first_strip(text):
    lines = text.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("CONM2"))
    return "\n".join(lines[:i] + lines[i + 2:]) + "\n"


def _without_offsets(text):
    out = []
    for ln in text.splitlines():
        if ln.startswith("CONM2"):
            ln = ", ".join(ln.split(", ")[:5] + ["0.0", "0.0", "0.0"])
        out.append(ln)
    return "\n".join(out) + "\n"


def _on_the_next_grid(text):
    """The first strip re-tied to the wing tip grid, its offset corrected exactly."""
    model = build_lra_model(_project("ga6_normal"))
    card = _deck("ga6_normal").base[0]
    chain = [n for n in model.members["wing-R"] if n.gid != card.node.gid]
    moved = replace(card, node=chain[-1])
    u = solver_units(UnitSystem.IMPERIAL)
    old, new = ("\n".join(lm._card_lines(c, u)) for c in (card, moved))
    assert old in text
    return text.replace(old, new)


@pytest.mark.roundtrip
@pytest.mark.parametrize("mutate, seen_by_totals", [
    (_without_first_strip, True), (_without_offsets, True), (_on_the_next_grid, False)])
def test_the_gates_see_a_wrong_deck(sbeam, mutate, seen_by_totals):
    """G-86.5. The re-tied strip is the one the totals cannot see."""
    text = mutate(lm.lra_mass_fragment(_project("ga6_normal")))
    assert bool(_state_errors("ga6_normal", UnitSystem.IMPERIAL, text)) is seen_by_totals
    assert _inertia_errors("ga6_normal", UnitSystem.IMPERIAL, text)


# --------------------------------------------------------------------------- #
# Free-free normal modes (G-86.4)
# --------------------------------------------------------------------------- #
#: Modes asked for: the six rigid-body ones and six elastic.
N_MODES = 12
#: A rigid-body mode's frequency against the first elastic one (worst seen 3e-5).
RIGID = 1e-3


def _modes(example, system, fragment=None):
    """``[(sbeam's frequencies, reference frequencies)]`` per mass state, in Hz.

    Both decks as delivered; only the case control is this test's own. No SPC is
    selected, so the airplane is free.
    """
    from sbeam.parser.bdf_reader import parse_bdf
    from sbeam.solver.sol103 import run_sol103

    if fragment is None:
        fragment = lm.lra_mass_fragment(_project(example), system=system)
    control = ["SOL 103", "CEND"]
    states = _states(_deck(example))
    for k, index in enumerate(states):
        control += [f"SUBCASE {k + 1}", "  METHOD = 1"]
        control += [] if index is None else [f"  MASSSET = {_mass_sid(index)}"]
    beam = _beam_text(example, system).split("BEGIN BULK\n", 1)[1][:-len("ENDDATA\n")]
    text = "\n".join([*control, "BEGIN BULK", f"EIGRL,1,,,{N_MODES}", ""]) + beam + fragment
    case_control, bulk = parse_bdf("modes.bdf", text=text + "ENDDATA\n")
    assert len(case_control.subcases) == len(states)
    return [(sorted(run_sol103(bulk, sub).frequencies_hz), _reference_hz(bulk, sub.massset_sid))
            for sub in case_control.subcases]


def _reference_hz(bulk, sid):
    """The frequencies by another route than sbeam's: no massless motion removed.

    With ``M = F F^T`` the values ``1 / (w^2 + s)`` are the eigenvalues of
    ``F^T (K + s M)^-1 F`` for any shift ``s > 0``, singular ``M`` or not: K + s M is
    regular when every motion has mass or stiffness.
    """
    import numpy as np
    from sbeam.assembly.load_vector import build_grid_index
    from sbeam.assembly.mass_matrix import assemble_global_mass
    from sbeam.assembly.reduction import reduce_to_aset
    from sbeam.assembly.stiffness import assemble_global_stiffness

    red = reduce_to_aset(bulk, build_grid_index(bulk), None)
    k, m = (np.asarray(a.toarray() if hasattr(a, "toarray") else a) for a in (
        red.reduce_matrix(assemble_global_stiffness(bulk)),
        red.reduce_matrix(assemble_global_mass(bulk, sid))))
    scale = np.sqrt(np.where(np.diag(m) > 0.0, np.diag(m), 1.0))
    lam, vec = np.linalg.eigh(m / np.outer(scale, scale))
    real = lam > 1e-7                  # round-off is below 1e-11, real mass above 1e-4
    f = scale[:, None] * vec[:, real] * np.sqrt(lam[real])
    shift = 1.0                                                          # rad^2/s^2
    a = k + shift * m
    d = 1.0 / np.sqrt(np.diag(a))
    fd = d[:, None] * f
    mu = np.linalg.eigvalsh(fd.T @ np.linalg.solve(a * np.outer(d, d), fd))[::-1][:N_MODES]
    return np.sqrt(np.abs(1.0 / mu - shift)) / (2.0 * math.pi)


@pytest.mark.roundtrip
@pytest.mark.parametrize("example", EXAMPLES)
def test_every_mass_state_has_six_rigid_modes_then_the_elastic_ones(sbeam, example):
    """G-86.4: SOL 103, free-free, per MASSSET, in both unit systems. The stiffness is
    the beam deck's placeholder, so the frequencies are a check and not a result."""
    runs = {system: _modes(example, system) for system in SYSTEMS}
    for system, states in runs.items():
        for index, (got, want) in enumerate(states):
            assert got[5] < RIGID * got[6], (system, index)
            assert got[6:] == pytest.approx(list(want[6:]), rel=1e-5), (system, index)
    for imperial, si in zip(*(runs[system] for system in SYSTEMS)):
        assert imperial[0][6:] == pytest.approx(si[0][6:], rel=1e-5)
    # A payload on a node of one mode leaves that mode alone, so all six are read. A
    # minimum weight case with no usable fuel in it is the empty airplane itself.
    empty, *loaded = (got[6:] for got, _want in runs[UnitSystem.IMPERIAL])
    for index, got in enumerate(loaded):
        same = got == pytest.approx(empty, rel=1e-4)
        assert same is not bool(_deck(example).sections_of(index)), (index, "MASSSET not read")


# --------------------------------------------------------------------------- #
# pyNastran, the second reader (G-86.7)
# --------------------------------------------------------------------------- #
@pytest.mark.nastran
@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("example", EXAMPLES)
def test_pynastran_reads_the_distributed_mass_as_written(pynastran, example, system, tmp_path):
    u, deck = solver_units(system), _deck(example)
    path = tmp_path / "deck.bdf"
    path.write_text("SOL 103\nCEND\nBEGIN BULK\n"
                    + lm.lra_mass_fragment(_project(example), system=system) + "ENDDATA\n",
                    encoding="utf-8")
    model = pynastran(debug=None)
    model.use_new_deck_parser = True
    model.read_bdf(str(path), xref=False, validate=False)
    assert dict(model.reject_count) == {"MASSSET": len(deck.loadings)}
    sections = {key[1]: sub for key, sub in model.superelement_models.items()}
    assert set(sections) == {s.section_id for s in deck.sections}
    groups = [(model.masses, deck.base)]
    groups += [(sections[s.section_id].masses, s.cards) for s in deck.sections]
    for masses, cards in groups:
        assert set(masses) == {c.eid for c in cards}
        for c in cards:
            got, k = masses[c.eid], u.mass_inertia.factor
            assert got.nid == c.node.gid
            assert got.mass == pytest.approx(c.mass.weight_lb * u.mass.factor, rel=REL)
            assert list(got.X) == pytest.approx(
                [v * u.length.factor for v in c.offset], rel=REL, abs=1e-9)
            i = c.mass.inertia
            assert list(got.I) == pytest.approx(
                [i.ixx * k, 0.0, i.iyy * k, 0.0, 0.0, i.izz * k], rel=REL)


def test_every_derivable_case_is_in_the_deck():
    for example in EXAMPLES:
        want = [ld.name for ld in derive_case_loadings(_project(example)) if ld.derivable]
        assert [ld.name for ld in _deck(example).loadings] == want


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
