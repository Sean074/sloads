"""The fuselage structure spread along the body, in the beam, the cases and the deck.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``) step 4, gate
G-86.9: a tagged row keeps its weight and CG, its shape is the outline's times one
exponential, and a row nobody tagged is still a point.
"""

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from helpers import APPTEST_TIMEOUT_S

from sloads import fuselage_panel as fp
from sloads import io, validation
from sloads import mass_distribution as md
from sloads import mass_points as mp
from sloads.export.lra_mass import lra_mass_fragment
from sloads.migrations import _hop_85, migrate
from sloads.models import (
    FuselageSection,
    FuselageStation,
    LoadingDefinition,
    MassComponent,
    MassItem,
    MassItemKind,
    MissingInputError,
    WingCarriage,
)
from sloads.models.report import default_spec
from sloads.modules.balance import build_balanced_cases
from sloads.modules.body_loads import build_body_loads, critical_fuselage_conditions
from sloads.modules.select import default_envelope
from sloads.report.oracle_content import REFUSED_REASON, build_oracle_document
from sloads.report.oracle_sections import _beam_provenance, _body_side_view
from sloads.units import UnitSystem

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: The one row of each example that is body shell, tagged by hand.
SHELL = {"atr42_300": "Fuselage structure", "baron_58": "Fuselage shell",
         "concept_regional_jet": "Fuselage structure", "ga6_normal": "Fuselage structure"}


def _load(example):
    return io.load_project(os.path.join(_ROOT, "examples", f"{example}.project.json"))


def _shell(project, example):
    return next(it for it in project.weight.items if it.name == SHELL[example])


def _gyration(placed):
    w = math.fsum(m.weight_lb for m in placed)
    x = math.fsum(m.weight_lb * m.x for m in placed) / w
    return math.sqrt(math.fsum(m.weight_lb * (m.x - x) ** 2 for m in placed) / w)


@pytest.mark.parametrize("example", SHELL)
def test_only_the_tagged_row_is_spread_and_it_keeps_its_weight_and_cg(example):
    p = _load(example)
    spread = [it.name for it in md.reacted_parts(p.weight.items, p) if md.is_spread_on_body(it, p)]
    assert spread == [SHELL[example]]
    row = _shell(p, example)
    placed = mp.place_rows([row], p)
    assert len(placed) == fp.FUSELAGE_STRIPS
    assert {m.source for m in placed} == {mp.BODY_INERTIA_SOURCE}
    got = mp.mass_properties(placed)
    assert got.weight_lb == pytest.approx(row.weight_lb, rel=1e-12)
    assert got.cg == pytest.approx((row.x, row.y, row.z), abs=1e-6)      # G-86.9
    assert all(m.weight_lb > 0.0 for m in placed)
    for it in p.weight.items:
        if md.component_of(it, p) is MassComponent.FUSELAGE and it is not row and it.weight_lb:
            assert not it.wing_fraction
            assert [(m.x, m.weight_lb) for m in mp.place_rows([it], p)] == [(it.x, it.weight_lb)]


def test_ga6s_spread_has_the_entered_rows_radius_of_gyration():
    """G-86.9, from outside the rule: Appendix A's row enters 1,131,020 lb-in^2 on
    250 lb, 67.3 in; the strips give 61.0."""
    p = _load("ga6_normal")
    row = _shell(p, "ga6_normal")
    entered = math.sqrt(row.iyy / row.weight_lb)
    assert _gyration(mp.place_rows([row], p)) == pytest.approx(
        entered, rel=0.10)  # band: gate G-86.9, an entered estimate against a modelling assumption


def test_a_constant_section_body_is_a_uniform_rod():
    """The closed form, no code shared: L^2/12, which N strips sampled at their middles
    read low by the factor 1 - 1/N^2; no tilt, because the CG is the middle."""
    p = _load("ga6_normal")
    p.geometry.fuselage.sections = [FuselageSection(0.0, 50.0, 60.0), FuselageSection(240.0, 50.0, 60.0)]
    n = fp.FUSELAGE_STRIPS
    row = MassItem("Tube", 480.0, x=120.0, component=MassComponent.FUSELAGE, carriage=WingCarriage.PANEL)
    placed = mp.place_rows([row], p)
    assert [m.weight_lb for m in placed] == pytest.approx([480.0 / n] * n)
    assert _gyration(placed) ** 2 == pytest.approx(240.0 ** 2 / 12.0 * (1.0 - 1.0 / n ** 2))


@pytest.mark.parametrize("example", SHELL)
def test_the_shape_is_the_outline_times_one_exponential(example):
    """D-86.7: ln(weight / outline size) is a straight line along the body."""
    p = _load(example)
    s = sorted(p.geometry.fuselage.sections, key=lambda q: q.x)

    def size(x):
        a, b = next((a, b) for a, b in zip(s, s[1:]) if a.x <= x <= b.x)
        return a.width + a.height + (b.width + b.height - a.width - a.height) * (x - a.x) / (b.x - a.x)

    logs = [(x, math.log(w / size(x))) for x, w in fp.fuselage_strips(_shell(p, example), p)]
    slopes = [(b - a) / (x1 - x0) for (x0, a), (x1, b) in zip(logs, logs[1:])]
    assert slopes == pytest.approx([slopes[0]] * len(slopes), rel=1e-6, abs=1e-12)


@pytest.mark.parametrize("example", SHELL)
def test_the_strip_count_is_a_mesh_and_not_a_load(example, monkeypatch):
    p = _load(example)
    row = _shell(p, example)
    base = _gyration(mp.place_rows([row], p))
    monkeypatch.setattr(fp, "FUSELAGE_STRIPS", 4 * fp.FUSELAGE_STRIPS)
    assert _gyration(mp.place_rows([row], p)) == pytest.approx(
        base, rel=0.005)  # band: mesh convergence of the strip sum, 24 against 96


@pytest.mark.parametrize("example", SHELL)
def test_the_beam_the_cases_and_the_deck_read_the_same_strips(example):
    p = _load(example)
    strips = fp.fuselage_strips(_shell(p, example), p)
    stations = {round(s.x, 6): s.weight_lb for s in md.derived_fuselage_stations(p)}
    for x, w in strips:
        assert any(abs(x - at) <= md.STATION_MERGE_TOL and got >= w - 1e-9
                   for at, got in stations.items()), x
    assert md.partition_closes(p).ok
    want = {(round(x, 6), round(w, 6)) for x, w in strips}
    for case in build_balanced_cases(p, []):
        assert want <= {(round(ld.x, 6), round(ld.weight_lb, 6)) for ld in case.loads
                        if ld.source == mp.BODY_INERTIA_SOURCE}, case.label
    for ld in md.derive_case_loadings(p):
        if ld.derivable:
            # The tail is a lump on this beam and spread on its own members: left out.
            rows = [it for it in ld.items if it.component not in (MassComponent.HTAIL, MassComponent.VTAIL)]
            beam = md.derived_fuselage_stations(p, rows)
            placed = [m for m in mp.place_rows(rows, p) if m.source == mp.BODY_INERTIA_SOURCE]
            for power in (0, 1, 2):
                assert math.fsum(s.weight_lb * s.x ** power for s in beam) == pytest.approx(
                    math.fsum(m.weight_lb * m.x ** power for m in placed), rel=1e-6), (ld.name, power)
    flat = " ".join(line.lstrip("$ ") for line in lra_mass_fragment(p).splitlines()
                    if line.startswith("$"))
    assert f"own CG is kept; a modelling assumption, not a cited method): {SHELL[example]}." in flat


def test_the_atr_front_spar_bending_rises_by_the_shells_own_moment():
    """Rule 7: the size of the change, from statics, at the V-n point's own load
    factor. The spread moves only the shell, so the bending at the front spar changes
    by n times the difference between the strips' moment ahead of it and the lump's;
    the lump sat 16 in ahead of it."""
    p, q = _load("atr42_300"), _load("atr42_300")
    row = _shell(q, "atr42_300")
    strips = fp.fuselage_strips(row, q)
    row.carriage = None
    vn = {v.case: v.nz for v in default_envelope(p).vn}
    before = {b.case: b for b in build_body_loads(q)}
    for new in build_body_loads(p):
        a, b = (min((s for s in r.stations if s.source == "root"), key=lambda s: s.x)
                for r in (new, before[new.case]))
        n = vn[next(c.case for c in critical_fuselage_conditions(p) if c.label == new.case)]
        ahead = [(b.x - x, w) for x, w in strips if x < b.x]
        shear = math.fsum(w for _, w in ahead) - row.weight_lb
        moment = math.fsum(arm * w for arm, w in ahead) - row.weight_lb * (b.x - row.x)
        assert a.sz - b.sz == pytest.approx(-n * shear, rel=1e-6), new.case
        # The remainder is the shell's axial inertia about the beam line.
        assert a.myy - b.myy == pytest.approx(
            -n * moment, rel=0.01), new.case  # band: the axial couple, not in this prediction


def test_the_tail_row_is_at_the_tail_joint_and_never_on_a_strip():
    """The tail load enters at the tail's joint (#509), whatever the shell's carriage
    and whether or not the 25 % MAC station is entered: no strip of a spread row, and
    no row's CG, decides where the body receives it."""
    from sloads.modules.body_loads import tail_entry

    p, q = _load("ga6_normal"), _load("ga6_normal")
    _shell(q, "ga6_normal").carriage = None
    q.tail_loads.xt25 = 0.0
    at = [{s.x for s in build_body_loads(project)[0].stations if "tail" in s.source}
          for project in (p, q)]
    assert at[0] == at[1] == {tail_entry(p).x}


@pytest.mark.parametrize("override", [False, True])
def test_an_unspreadable_row_leaves_the_pages_that_fix_it_open(override):
    """The checks are what the Weight page and every page's warnings read."""
    from streamlit.testing.v1 import AppTest

    p = _load("ga6_normal")
    p.fuselage_mass.stations = [FuselageStation(x=60.0, weight_lb=1000.0),
                                FuselageStation(x=150.0, weight_lb=900.0)]
    p.fuselage_mass.stations_are_override = override
    p.geometry.fuselage.sections = [s for s in p.geometry.fuselage.sections if s.x > 99.0]
    assert "fuselage_row_not_spreadable" in {w.code for w in validation.consistency_warnings(p)}
    check = md.partition_closes(p)
    assert not check.ok and "Fuselage structure" in check.detail
    assert "none derived" in md.fuselage_reconciliation(p).detail
    for key in ("weight_mass", "configuration_layout", "fuselage_loads"):
        at = AppTest.from_string(f"from oracle_app.form import render_step\nrender_step({key!r})\n",
                                 default_timeout=APPTEST_TIMEOUT_S)
        at.session_state["project"] = p
        at.run()
        assert not at.exception, (key, [e.message for e in at.exception])
        assert at.number_input or key == "fuselage_loads", key


@pytest.mark.parametrize("name", ["Pilot", "Nose gear structure", "Unusable fuel", "ballast"])
def test_a_spread_tag_on_people_gear_fuel_or_ballast_is_named(name):
    p = _load("ga6_normal")
    codes = {w.code for w in validation.consistency_warnings(p)}
    assert "fuselage_spread_not_structure" not in codes
    if name == "ballast":
        p.weight.cg_cases[0].loading = LoadingDefinition(
            aboard=[], ballast=MassItem("Ballast", 50.0, x=100.0, kind=MassItemKind.DISCRETIONARY,
                                        component=MassComponent.FUSELAGE, carriage=WingCarriage.PANEL))
    else:
        row = next(it for it in p.weight.items if it.name == name)
        row.carriage = WingCarriage.PANEL
        if name == "Unusable fuel":
            row.usable_fuel = True
    assert "fuselage_spread_not_structure" in {w.code for w in validation.consistency_warnings(p)}


def test_the_report_states_the_spread_and_a_refusal_in_its_own_words():
    p = _load("ga6_normal")
    said = _beam_provenance(p, UnitSystem.IMPERIAL)
    assert "Fuselage structure is spread along the body outline as 24 strips" in said
    assert "a modelling assumption and not a cited method" in said
    p.geometry.fuselage.sections = []
    assert "no outline to spread it over" in _beam_provenance(p, UnitSystem.IMPERIAL)
    assert "no outline to spread it over" in _body_side_view(p, UnitSystem.IMPERIAL).absent_reason


def test_a_spread_row_keeps_its_roll_inertia_and_only_that():
    p = _load("ga6_normal")
    row = _shell(p, "ga6_normal")
    row.ixx = 5000.0
    placed = mp.place_rows([row], p)
    assert math.fsum(m.inertia.ixx for m in placed) == pytest.approx(5000.0)
    assert not any(m.inertia.iyy or m.inertia.izz for m in placed)


@pytest.mark.parametrize("change", ["no outline", "flat outline", "off the body"])
def test_a_row_that_cannot_be_spread_is_refused_by_name_and_named_by_validation(change):
    p = _load("ga6_normal")
    assert "fuselage_row_not_spreadable" not in {w.code for w in validation.consistency_warnings(p)}
    row = _shell(p, "ga6_normal")
    if change == "no outline":
        p.geometry.fuselage.sections = []
    elif change == "flat outline":
        for s in p.geometry.fuselage.sections:
            s.width = s.height = 0.0
    else:
        row.x = 900.0
    # An outline that is absent is a missing input; a CG off it is one that is refused.
    kind = ValueError if change == "off the body" else MissingInputError
    with pytest.raises(kind, match=r"Fuselage structure.*carriage PANEL") as refused:
        mp.place_rows([row], p)
    assert refused.type is kind
    with pytest.raises(kind, match="Fuselage structure"):
        md.derived_fuselage_stations(p)
    assert "fuselage_row_not_spreadable" in {w.code for w in validation.consistency_warnings(p)}
    row.carriage = None                                          # the stated way out
    assert len(mp.place_rows([row], p)) == 1


def test_a_tail_row_tagged_point_is_one():
    p = _load("ga6_normal")
    row = next(it for it in p.weight.items if it.component is MassComponent.HTAIL)
    row.carriage = WingCarriage.POINT
    mass, = mp.place_rows([row], p)
    assert (mass.x, mass.source) == (row.x, mp.HTAIL_INERTIA_SOURCE)
    assert [why for _, why in mp.unspread_tail_rows([row], p)] == ["on the tail: its carriage is POINT"]


def test_the_v86_hop_spreads_nothing_by_itself():
    """A v85 file says ``panel`` on every row, read on wing rows only."""
    with open(os.path.join(_ROOT, "examples", "baron_58.project.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    d["schema_version"] = 85
    for it in d["weight"]["items"]:
        it["carriage"] = it["carriage"] or "panel"
    d["weight"]["items"][0]["wing_fraction"] = 0.0
    d["weight"]["cg_cases"][0]["loading"] = {
        "aboard": [], "ballast": {"name": "Ballast", "weight_lb": 10.0, "x": 50.0,
                                  "component": "fuselage", "carriage": "panel"}}
    out = migrate(d)
    for it in out["weight"]["items"]:
        assert (it["carriage"] is None) is (it["component"] != "wing"), it["name"]
    assert out["weight"]["cg_cases"][0]["loading"]["ballast"]["carriage"] is None
    p = io.project_from_dict(out)
    assert not any(md.is_spread_on_body(it, p) for it in p.weight.items)
    again = io.project_from_dict(io.project_to_dict(p))
    assert [it.carriage for it in again.weight.items] == [it.carriage for it in p.weight.items]


def test_the_issued_document_says_why_there_is_no_fuselage_section():
    """A CG off the outline is an input that is present and refused, not one absent."""
    p = _load("ga6_normal")
    p.geometry.fuselage.sections = [s for s in p.geometry.fuselage.sections if s.x > 99.0]
    document = str(build_oracle_document(p, default_spec()))
    assert f"{REFUSED_REASON} 'Fuselage structure'" in document.replace('\\"', '"')
    assert "off the body outline" in document


def test_the_v86_hop_names_a_tail_row_whose_wing_share_loses_its_point_tag():
    row = {"name": "Fin tank", "component": "vtail", "carriage": "point", "wing_fraction": 0.5}
    out = _hop_85({"weight": {"items": [row]}})
    assert row["carriage"] is None or out["weight"]["items"][0]["carriage"] is None
    assert any("Fin tank" in note for note in out["migration_notes"])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
