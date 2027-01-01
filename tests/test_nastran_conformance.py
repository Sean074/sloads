"""Every exported deck is standard NASTRAN bulk data (design note 81, #436).

Two layers. The **text rules** need nothing installed and run everywhere: they
hold what pyNastran is too lenient to refuse (a ``SUBCASE`` out of order). The
**cross-read** hands each deck to pyNastran and compares what it read with the
model sloads wrote from -- not with the deck text, which would let one
misunderstanding of a card agree with itself.

Rules are cited to the MSC Nastran 2024.1 Quick Reference Guide ("QRG", printed
pages). pyNastran stores the bulk ``MASSSET`` unread, so those fields are gated
by sbeam's mass recovery instead (``test_sbeam_roundtrip.py``, G-81.4).
"""

import os
import re
import sys
from functools import lru_cache

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from sloads import io
from sloads.export import mass_cards as mc
from sloads.export.balanced_deck import balanced_deck, case_sids
from sloads.export.coordinates import to_force, to_grid, to_moment
from sloads.export.deck_format import solver_units
from sloads.export.lra_model import (
    LraRefusal,
    build_lra_model,
    lra_model_bdf,
    transferred_case_loads,
)
from sloads.mass_distribution import oew_items
from sloads.modules.balance import build_balanced_cases
from sloads.modules.flight_envelope import build_envelope
from sloads.modules.select import build_critical
from sloads.units import UnitSystem

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = sorted(f for f in os.listdir(os.path.join(_ROOT, "examples"))
                  if f.endswith(".project.json"))
SYSTEMS = (UnitSystem.IMPERIAL, UnitSystem.SI)

#: Seven printed figures bound every comparison with a card.
REL = 1e-6


@lru_cache(maxsize=None)
def _project(example):
    p = io.load_project(os.path.join(_ROOT, "examples", example))
    if p.envelope is None:
        p.envelope = build_envelope(p)
    if p.envelope.critical is None:
        p.envelope.critical = build_critical(p)
    return p


@lru_cache(maxsize=None)
def _cases(example):
    return tuple(build_balanced_cases(_project(example), []))


@lru_cache(maxsize=None)
def _decks(example, system):
    """``{artifact: text}`` -- every bulk-data file this project exports."""
    p = _project(example)
    out = {"mass": mc.conm2_fragment(p, system=system),
           "mass_check": mc.mass_check_deck(p, system=system),
           "oew": mc.oew_fragment(p, system=system)}
    try:
        out["lra"] = lra_model_bdf(p, system=system, cases=_cases(example))
    except LraRefusal:
        assert example == "concept_heavy.project.json", "a new fixture lost its deck"
    return out


def _subcase_ids(text):
    return [int(n) for n in re.findall(r"^SUBCASE (\d+)", text, re.M)]


def _descents(text):
    ids = _subcase_ids(text)
    return [(a, b) for a, b in zip(ids, ids[1:]) if b <= a]


# --------------------------------------------------------------------------- #
# The text rules
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", EXAMPLES)
def test_subcase_ids_strictly_ascend(example):
    """G-81.3: each id is greater than all before it (QRG p. 619), and none moved."""
    decks = _decks(example, UnitSystem.IMPERIAL)
    for name in ("lra", "mass_check"):
        if name in decks:
            assert _subcase_ids(decks[name]), f"{example} {name}: no subcase"
            assert not _descents(decks[name]), f"{example} {name}"
    cases = _cases(example)
    if "lra" in decks:
        assert set(_subcase_ids(decks["lra"])) == set(case_sids(cases))
    if cases:
        assert not _descents(balanced_deck(_project(example), cases=cases))


def test_swapping_two_subcases_is_seen():
    """G-81.8: the mutation the ordering gate exists for."""
    text = _decks("ga6_normal.project.json", UnitSystem.IMPERIAL)["lra"]
    a, b = _subcase_ids(text)[:2]
    swapped = (text.replace(f"SUBCASE {a}\n", "SUBCASE @\n")
               .replace(f"SUBCASE {b}\n", f"SUBCASE {a}\n")
               .replace("SUBCASE @\n", f"SUBCASE {b}\n"))
    assert _descents(swapped)


@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("example", EXAMPLES)
def test_every_line_fits_the_format(example, system):
    """Case control in 72 columns (QRG p. 177); bulk cards in 80, and at most
    nine fields to a free-field line, so no card runs over into a field its
    entry leaves blank -- the ``CONM2`` defect, as a class."""
    for name, text in _decks(example, system).items():
        control, _, bulk = text.rpartition("BEGIN BULK\n")
        if control:
            assert "\nCEND\n" in control, f"{example} {name}: no CEND"
        for line in control.splitlines():
            if not line.startswith("$"):
                assert len(line) <= 72 and not line.endswith(","), f"{name}: {line}"
        for line in bulk.splitlines():
            if not line.startswith("$"):
                assert len(line) <= 80 and line.count(",") <= 8, f"{name}: {line}"


@pytest.mark.parametrize("example", EXAMPLES)
def test_mass_increments_close_the_file(example):
    """D-81.3: everything after a ``BEGIN MASSID`` belongs to that section."""
    for name in ("mass", "mass_check"):
        text = _decks(example, UnitSystem.IMPERIAL)[name]
        _, marker, tail = text.partition("\nBEGIN MASSID")
        if marker:
            cards = {ln.split(",")[0].split(" ")[0] for ln in tail.splitlines()[1:]
                     if not ln.startswith("$")}
            assert cards <= {"CONM2", "+", "BEGIN", "ENDDATA"}, f"{example} {name}: {cards}"


# --------------------------------------------------------------------------- #
# The cross-read
# --------------------------------------------------------------------------- #
def _read(BDF, text, tmp_path):
    """A deck as pyNastran reads it. A fragment is wrapped in the least a reader needs."""
    if "BEGIN BULK" not in text:
        text = f"SOL 101\nCEND\nBEGIN BULK\n{text}ENDDATA\n"
    path = tmp_path / "deck.bdf"
    path.write_text(text, encoding="utf-8")
    model = BDF(debug=None)
    # BEGIN MASSID is read only by pyNastran's newer deck parser, off by default.
    model.use_new_deck_parser = True
    model.read_bdf(str(path), xref=False, validate=False)
    return model


def _close(got, want):
    scale = max((abs(float(w)) for w in want), default=0.0)
    return [float(g) for g in got] == pytest.approx(
        [float(w) for w in want], rel=REL, abs=REL * scale + 1e-9)


def _assert_masses(masses, cards, units, where):
    """Mass, zero offset and all six inertias of each card, against its item."""
    assert set(masses) == {c.eid for c in cards}, where
    k = units.mass_inertia.factor
    for card in cards:
        got, item = masses[card.eid], card.item
        assert got.nid == card.gid, f"{where} {card.eid}"
        assert _close([got.mass], [item.weight_lb * units.mass.factor]), f"{where} {card.eid}"
        assert _close(got.X, [0.0, 0.0, 0.0]), f"{where} {card.eid}"
        assert _close(got.I, [item.ixx * k, 0.0, item.iyy * k, 0.0, 0.0, item.izz * k]), \
            f"{where} {card.eid} {item.name}: inertia read as {list(got.I)}"


def _assert_mass_deck(model, project, units, where):
    cards, loadings = mc.mass_cards(project)
    assert dict(model.reject_count) == ({"MASSSET": len(loadings)} if loadings else {}), where
    _assert_masses(model.masses, [c for c in cards if not c.overlay], units, where)
    sections = {key[1]: sub for key, sub in model.superelement_models.items()}
    assert set(sections) == {c.eid for c in cards if c.overlay}, where
    for card in cards:
        assert _close(model.nodes[card.gid].xyz,
                      to_grid(card.item.x, card.item.y, card.item.z, units)), where
        if card.overlay:
            _assert_masses(sections[card.eid].masses, [card], units, where)


@pytest.mark.nastran
@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("example", EXAMPLES)
def test_pynastran_reads_every_mass_file_as_written(pynastran, example, system, tmp_path):
    """G-81.1/G-81.2 on the mass, mass-check and OEW files."""
    project, units = _project(example), solver_units(system)
    decks = _decks(example, system)
    for name in ("mass", "mass_check"):
        model = _read(pynastran, decks[name], tmp_path)
        _assert_mass_deck(model, project, units, f"{example} {system.value} {name}")
    loadings = mc.mass_cards(project)[1]
    ids = [mc.MASSSET_SID_BASE + i for i in range(len(loadings))]
    assert [n for n in sorted(model.subcases) if n] == ids
    assert [model.subcases[n]["MASSSET"][0] for n in ids] == ids

    oew = _read(pynastran, decks["oew"], tmp_path)
    assert not oew.reject_count
    cards = [mc.MassCard(eid=mc.MASS_EID_BASELINE + i, gid=mc.mass_cg_gid(i),
                         item=item, overlay=False)
             for i, item in enumerate(oew_items(project).kept)]
    _assert_masses(oew.masses, cards, units, f"{example} {system.value} oew")


@pytest.mark.nastran
@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("example", EXAMPLES)
def test_pynastran_reads_the_beam_deck_as_written(pynastran, example, system, tmp_path):
    """G-81.1/G-81.2 on the LRA deck: grids, elements, ties and every load card."""
    text = _decks(example, system).get("lra")
    if text is None:
        pytest.skip("this project is refused an LRA deck by design")
    project, units, cases = _project(example), solver_units(system), _cases(example)
    model = _read(pynastran, text, tmp_path)
    assert not model.reject_count

    lra = build_lra_model(project)
    assert set(model.nodes) == {n.gid for n in lra.nodes}
    for node in lra.nodes:
        assert _close(model.nodes[node.gid].xyz, to_grid(*node.pos, units=units)), node.gid
    assert [(e.ga, e.gb) for _, e in sorted(model.elements.items())] == list(lra.cbars)
    ties = [e for _, e in sorted(model.rigid_elements.items())]
    assert [(e.gn, str(e.cm), list(e.Gmi)) for e in ties] == \
        [(gn, str(cm), list(gms)) for gn, cm, gms, _ in lra.rbe2s]

    sids = case_sids(cases)
    assert [n for n in sorted(model.subcases) if n] == sorted(sids)
    for sid, case in zip(sids, cases):
        assert model.subcases[sid]["LOAD"][0] == sid
        got = {(c.type, c.node_id): [c.mag * v for v in c.xyz] for c in model.loads[sid]}
        for gid, (force, moment) in transferred_case_loads(case, lra).items():
            for kind, want in (("FORCE", to_force(*force, units)),
                               ("MOMENT", to_moment(*moment, units))):
                # A component set under the writer's floor is not emitted.
                read = got.pop((kind, gid), [0.0, 0.0, 0.0])
                assert _close(read, want), f"{example} SUBCASE {sid} {kind} {gid}"
        assert not got, f"{example} SUBCASE {sid}: cards no load accounts for"


@pytest.mark.nastran
def test_an_inertia_in_field_nine_is_seen(pynastran, tmp_path):
    """G-81.8: the shipped defect (note 81 M-2), put back, fails the cross-read."""
    example = "ga6_normal.project.json"
    text = _decks(example, UnitSystem.IMPERIAL)["mass"]
    broken = re.sub(r"^(CONM2,.*)\n\+, ", r"\1, ", text, flags=re.M)
    assert broken != text
    with pytest.raises(AssertionError, match="inertia read as"):
        _assert_mass_deck(_read(pynastran, broken, tmp_path), _project(example),
                          solver_units(UnitSystem.IMPERIAL), example)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
