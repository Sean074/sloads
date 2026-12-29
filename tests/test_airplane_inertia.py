"""One inertia for the loads analysis (design note 86 step 6, D-86.9, #487).

G-86.10: the Appendix A airplane is on ``rod_estimate``, so its printed SELECT loads
(``test_select.py``, ±0.1 %) are the gate; here, that the two bases are what they say.
G-86.11: SELECT, the engine-out march and the balanced case read one tensor per
loading, checked by the acceleration each case's own loads give the airplane. The yaw
half is ``test_engine_out_cases.py``'s G-66.9; the pitch half is here.
"""

import math
import os
from dataclasses import replace

import pytest

from sloads import io
from sloads.airplane_inertia import flight_inertias
from sloads.constants import LBIN2_PER_SLUGFT2, G
from sloads.derived_geometry import airplane_length_in
from sloads.export.lra_model import lra_model_bdf
from sloads.migrations import migrate
from sloads.models import MissingInputError
from sloads.models.report import default_spec
from sloads.modules import one_engine_out as oeo
from sloads.modules import select
from sloads.modules.balance import build_balanced_cases, skipped_conditions
from sloads.modules.weight_onecg import mass_basis
from sloads.report.oracle_content import build_oracle_document
from sloads.report.oracle_sections import _oei_state_table
from sloads.rigid_body import radians_per_s2
from sloads.units import UnitSystem
from sloads.validation import consistency_warnings

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_SPREAD = ("baron_58", "atr42_300", "concept_regional_jet")


def _project(name, basis=None):
    p = io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))
    if basis is not None:
        p.weight.inertia_basis = basis
    return p


def _critical(project, component):
    return {c.label: c for c in select.default_critical(project).conditions
            if c.component == component}


def _value(cond, key):
    return next(v.value for v in cond.loads if v.key == key)


# --- G-86.11 ----------------------------------------------------------------- #
@pytest.mark.parametrize("name", _SPREAD)
def test_every_reader_uses_the_balanced_cases_tensor(name):
    """The tensor each FLIGHT balanced case is closed with is the one SELECT and the march
    read for that loading, and SELECT's published inertia is that number."""
    project = _project(name)
    own = flight_inertias(project)
    seen = 0
    for case in build_balanced_cases(project):
        cg = case.case_ref.cg if case.case_ref else ""
        if cg in own and own[cg].iyy is not None:
            seen += 1
            t = case.closure_inertia
            assert math.isclose(t.iyy / LBIN2_PER_SLUGFT2, own[cg].iyy, rel_tol=1e-9), case.label
            assert math.isclose(t.izz / LBIN2_PER_SLUGFT2, own[cg].izz, rel_tol=1e-9), case.label
    assert seen > 10
    vn = select.vn_by_case(project)
    gust = _critical(project, "vtail")["SIDE GUST"]
    assert _value(gust, "yaw_inertia_izz") == own[vn[gust.case].cg].izz
    up = _critical(project, "htail")["CHECKED MAN UP"]
    assert _value(up, "pitch_inertia_iyy") == own[vn[up.case].cg].iyy
    assert "distributed mass model" in up.note and "distributed mass model" in gust.note


def _pitch_ratios(project):
    """Each checked case's closure pitch acceleration over 23.423(b)'s, and the ratio the
    method predicts: SELECT sizes the increment on the 50 % chord arm and applies it at 25 %."""
    vn, np_ = select.vn_by_case(project), select.design_inputs(project).n_pos
    ti, crit = select.effective_tail_inputs(project), _critical(project, "htail")
    cgs = {c.name: c for c in select.flight_cases(project)}
    out = []
    for case in build_balanced_cases(project):
        if not case.label.startswith("CHECKED"):
            continue
        point = vn[crit[case.label].case]
        wanted = 39.0 * np_ * (np_ - 1.5) / point.v_eas_kt
        got = radians_per_s2((0.0, case.q_dot, 0.0))[1]
        assert got * (-1.0 if "UP" in case.label else 1.0) > 0.0, case.label
        x = cgs[point.cg].xcg
        out.append((case.label, abs(got) / wanted, (ti.xt25 - x) / (ti.xt50 - x)))
    assert out
    return out


@pytest.mark.parametrize("name, band", [("baron_58", 0.02), ("atr42_300", 0.02),
                                        ("concept_regional_jet", 0.08)])
def test_a_checked_manoeuvre_accelerates_the_airplane_as_the_rule_says(name, band):
    """The independent physics: 23.423(b) prescribes a pitch acceleration, SELECT turns it
    into a tail load through Iyy, and the balanced case turns that load back into an
    acceleration through its own masses. With one Iyy the two agree but for the arm ratio
    (0.94-0.97, predicted case by case). The jet's band is its data: it
    enters ``xt50`` 28 in aft of ``xt25`` where its drawn tail's quarter chord is 16.5 in,
    so SELECT's 50 % chord load acts 11.5 in forward of the station SELECT sized it on."""
    for label, got, predicted in _pitch_ratios(_project(name)):
        assert got == pytest.approx(predicted, abs=band), label


def test_the_rod_estimate_over_accelerates_the_appendix_a_airplane():
    """The same check on ``rod_estimate`` states what the original's Iyy is worth: 28 and
    38 % more pitch acceleration than the rule asks, its rod being 35 to 45 % over the masses."""
    got = {label: ratio for label, ratio, _ in _pitch_ratios(_project("ga6_normal"))}
    assert got["CHECKED MAN UP"] == pytest.approx(1.281, abs=5e-4)
    assert got["CHECKED MAN DN"] == pytest.approx(1.375, abs=5e-4)


# --- the rod basis is the original program's --------------------------------- #
def test_the_atr_on_the_rod_basis_returns_the_loads_it_had():
    """Nothing but the basis moved the ATR: on ``rod_estimate`` the march is the one
    WTONECG loading's and gives the loads of #111, and the side gust uses SELECT's rods."""
    project = _project("atr42_300", "rod_estimate")
    marches = {fc.load_case.label[:2]: fc for fc in oeo.vtail_cases(project)}
    for speed, want in (("VC", 14_998.0), ("VD", 21_331.0), ("VS", 6_319.0)):
        fc = marches[speed]
        assert fc.summary.max_tail_load_lb == pytest.approx(want, rel=1e-3)
        assert (fc.mass_case, fc.loadings_marched, fc.loading_note) == ("aft gross", 1, "")
    gust = _critical(project, "vtail")["SIDE GUST"]
    assert _value(gust, "yaw_inertia_izz") == select.default_side_gust_izz(project)
    assert "rod estimate" in gust.note


# --- owner's ruling 1: every FLIGHT payload case ----------------------------- #
@pytest.mark.parametrize("name", ["baron_58", "atr42_300"])
def test_the_governing_engine_out_load_is_taken_over_every_flight_loading(name):
    """Each case is the largest peak of its FLIGHT loadings marched one at a time, names
    that loading, and the deck assembles it there."""
    project = _project(name)
    states = oeo.march_states(project)
    assert {s.loading for s in states} == {c.name for c in select.flight_cases(project)}
    assert states[0].loading == mass_basis(project)[0].name
    cases = oeo.vtail_cases(project)
    for fc in cases:
        peaks = {s.loading: oeo._swept(
            replace(fc.inputs, izz=s.izz, xcg=s.xcg, v_kt=fc.load_case.v_hi_kt),
            fc.load_case, project.one_engine_out)[2].max_tail_load_lb for s in states}
        assert fc.summary.max_tail_load_lb == pytest.approx(max(peaks.values()), rel=1e-9)
        assert peaks[fc.mass_case] == pytest.approx(max(peaks.values()), rel=1e-6)
        assert f"'{fc.mass_case}' governs" in fc.loading_note
    deck = {c.label: c for c in build_balanced_cases(project)}
    for cond in oeo.vtail_conditions(project):
        assert cond.case_ref.cg and deck[cond.label].case_ref.cg == cond.case_ref.cg


def test_a_loading_that_does_not_recover_is_named_and_sets_no_load(monkeypatch):
    """One loading lost out of eight: the case is delivered from the others, and the loss
    is on the case, in the warnings and in the deck's case."""
    project = _project("atr42_300")
    lost = next(s for s in oeo.march_states(project) if s.loading == "aft gross")
    real = oeo.simulate

    def one_lost(c, *args, **kwargs):
        rows, summary = real(c, *args, **kwargs)
        return rows, (replace(summary, recovered=False) if c.izz == lost.izz else summary)

    monkeypatch.setattr(oeo, "simulate", one_lost)
    for fc in oeo.vtail_cases(project):
        assert fc.recovered and fc.mass_case != "aft gross"
        assert fc.not_recovered_at == ("aft gross",) and "NOT recover" in fc.loading_note
    warned = [w for w in consistency_warnings(project) if w.code == "oei_case_not_recovered"]
    assert len(warned) == 6 and all("aft gross" in w.message.render(UnitSystem.IMPERIAL) for w in warned)
    noted = [c for c in build_balanced_cases(project) if c.label.startswith("ONE ENGINE OUT")]
    assert noted and all(any("NOT recover" in n for n in c.notes) for c in noted)
    deck = " ".join(lra_model_bdf(project).replace("\n$", " ").split())
    assert deck.count("The yaw did NOT recover at loading 'aft gross'") == len(noted)


# --- owner's ruling 2: an entered inertia acts on the rods only -------------- #
def test_an_entered_yaw_inertia_acts_on_the_rod_basis_only_and_is_never_silent():
    def loads(project):
        return ([fc.summary.max_tail_load_lb for fc in oeo.vtail_cases(project)],
                _value(_critical(project, "vtail")["SIDE GUST"], "yaw_inertia_izz"))

    for basis, acts in (("distributed", False), ("rod_estimate", True)):
        plain, typed = _project("atr42_300", basis), _project("atr42_300", basis)
        typed.one_engine_out.izz_slugft2 = 500_000.0
        typed.vtail_loads.izz_slugft2 = 500_000.0
        assert (loads(plain) != loads(typed)) is acts, basis
        named = [w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(typed)
                 if w.code == "entered_inertia_ignored"]
        assert len(named) == (0 if acts else 2), basis
        if named:
            assert "geometry.empennage.vtail.izz_slugft2" in named[0]
            assert "one_engine_out.izz_slugft2" in named[1]


# --- Q4: a loading that cannot be derived ------------------------------------ #
def test_an_underivable_loading_takes_the_rod_estimate_and_says_so():
    """The Baron's ``fwd regardless``: SELECT and the march use the rods, the condition
    and one warning name it."""
    project = _project("baron_58")
    own = flight_inertias(project)["fwd regardless"]
    assert own.iyy is None and own.why_none
    down = _critical(project, "htail")["CHECKED MAN DN"]
    weight = next(c.weight_lb for c in select.flight_cases(project) if c.name == "fwd regardless")
    rod = 0.44 * weight * (airplane_length_in(project) / 12.0) ** 2 / G / 12.0    # Ref 1 p75
    assert _value(down, "pitch_inertia_iyy") == pytest.approx(rod, rel=1e-12)
    assert "fwd regardless" in down.note and "rod estimate" in down.note
    state = next(s for s in oeo.march_states(project) if s.loading == "fwd regardless")
    assert state.izz == select.default_side_gust_izz(project)
    warned = [w for w in consistency_warnings(project) if w.code == "inertia_rod_fallback"]
    assert len(warned) == 1 and "fwd regardless" in warned[0].message.render(UnitSystem.IMPERIAL)


def _full_fuel_underivable():
    """The Baron with its governing loading put where no loading of the rows can reach."""
    project = _project("baron_58")
    for cg in project.weight.cg_cases:
        if cg.name == "full fuel aft":
            cg.loading, cg.zcg = None, cg.zcg + 25.0
    return project


def test_a_governing_loading_the_deck_cannot_build_gets_a_substitute():
    """Note 88 D-88.5: the governing fin load is delivered, the deck carries the largest
    over the loadings the items can produce, under its own id, and states both."""
    project = _full_fuel_underivable()
    marches = oeo.vtail_cases(project)
    own, subs = marches[:6], marches[6:]
    assert [fc.case_id for fc in marches] == [f"VT-{n}" for n in range(30, 42)]
    assert all(fc.mass_case == "full fuel aft" for fc in own)
    states = [s for s in oeo.march_states(project) if s.derivable]
    assert len(states) == 4
    for fc, alt in zip(own, subs):
        assert alt.stands_in_for.case_id == fc.case_id and alt.case_label.endswith(" SUBSTITUTE")
        want = max(oeo._swept(replace(fc.inputs, izz=s.izz, xcg=s.xcg, v_kt=fc.load_case.v_hi_kt),
                              fc.load_case, project.one_engine_out)[2].max_tail_load_lb
                   for s in states)
        assert alt.summary.max_tail_load_lb == pytest.approx(want, rel=1e-9)
        assert alt.summary.max_tail_load_lb < fc.summary.max_tail_load_lb
    record = []
    cases = [c for c in build_balanced_cases(project, record)
             if c.label.startswith("ONE ENGINE OUT")]
    assert {c.case_ref.case_id for c in cases} == {fc.case_id for fc in subs}
    for c in cases:
        alt = next(fc for fc in subs if fc.case_id == c.case_ref.case_id)
        assert c.case_ref.cg == alt.mass_case and c.label.endswith(" SUBSTITUTE")
        fin = math.fsum(ld.fy for ld in c.loads if ld.source.startswith("vtail"))
        assert fin == pytest.approx(alt.sense * alt.summary.max_tail_load_lb, rel=1e-6)
    stated = [s.text() for s in record if s.label.startswith("ONE ENGINE OUT")]
    assert len(stated) == 6 and all("in place of 'full fuel aft', fin load" in s for s in stated)
    deck = " ".join(lra_model_bdf(project).replace("\n$", " ").split())
    assert "VT-37 on 'aft gross' in place of 'full fuel aft'" in deck
    assert "SUBSTITUTE for ONE ENGINE OUT" in deck
    assert "SUBSTITUTE for VT-" not in deck                 # the twin carries the same note
    index = " ".join(next(f.content for f in build_oracle_document(project, default_spec()).data
                          if f.name == "data/case_index.csv").replace("\n#", " ").split())
    assert "VT-37 on 'aft gross' in place of 'full fuel aft', fin load -2204 lb against" in index
    note = _oei_state_table(project, marches, UnitSystem.IMPERIAL).note
    assert "VT-36 stands in for VT-30" in note and "'aft gross'" in note


def test_a_full_id_band_cuts_the_smallest_substitutes_and_says_so(monkeypatch):
    """Eight ids for six governing cases: the two VD cases, the largest, keep theirs."""
    monkeypatch.setattr(oeo, "band_last", lambda _component, start: start + 7)
    project = _full_fuel_underivable()
    marches = oeo.vtail_cases(project)
    kept = [(c.load_case.label, s.case_id) for c, s in oeo.substitutes(marches)]
    assert kept == [("VD (limit)", "VT-36"), ("VD (limit)", "VT-37")]
    codes = [s.code for s in skipped_conditions(project) if s.label.startswith("ONE ENGINE OUT")]
    assert sorted(codes) == ["substitute-band-full"] * 4 + ["substituted"] * 2
    note = _oei_state_table(project, marches, UnitSystem.IMPERIAL).note
    assert "no case of the deck covers VT-30, VT-32, VT-33, VT-35" in note


def test_a_substitute_names_the_loadings_that_did_not_recover(monkeypatch):
    project = _full_fuel_underivable()
    lost = next(s for s in oeo.march_states(project) if s.loading == "aft gross")
    real = oeo.simulate

    def one_lost(c, *args, **kwargs):
        rows, summary = real(c, *args, **kwargs)
        return rows, (replace(summary, recovered=False) if c.izz == lost.izz else summary)

    monkeypatch.setattr(oeo, "simulate", one_lost)
    subs = [s for _, s in oeo.substitutes(oeo.vtail_cases(project))]
    assert len(subs) == 6
    assert all("NOT recover at loading 'aft gross'" in s.loading_note for s in subs)


def test_with_no_loading_the_items_can_produce_the_deck_says_so(monkeypatch):
    """No derivable march to stand in: the fin load is delivered, the deck has no case."""
    project = _project("baron_58")
    real = oeo.march_states
    monkeypatch.setattr(oeo, "march_states", lambda p: [
        s for s in real(p) if s.loading == "fwd regardless"])
    cases, skipped = build_balanced_cases(project), skipped_conditions(project)
    assert not [c for c in cases if c.label.startswith("ONE ENGINE OUT")]
    assert len([s for s in skipped if s.label.startswith("ONE ENGINE OUT")
                and s.code == "loading-not-derivable"]) == 6


# --- refusals and the migration ---------------------------------------------- #
def test_the_distributed_basis_needs_weight_items():
    """D-86.10: an error naming the fields, never the rods in silence."""
    project = _project("atr42_300")
    project.weight.items = []
    with pytest.raises(MissingInputError, match=r"weight\.items.*inertia_basis"):
        flight_inertias(project)


def test_a_null_basis_is_refused_when_the_file_is_read():
    raw = io.project_to_dict(_project("atr42_300"))
    raw["weight"]["inertia_basis"] = None
    with pytest.raises(ValueError, match=r"weight\.inertia_basis is null"):
        io.project_from_dict(raw)


def test_an_unknown_basis_is_refused_by_name():
    with pytest.raises(ValueError, match=r"weight\.inertia_basis 'rods'"):
        flight_inertias(_project("atr42_300", "rods"))


def test_the_migration_keeps_the_appendix_a_airplane_on_the_rods():
    for name, basis in (("ga6_normal", "rod_estimate"), ("baron_58", "distributed")):
        old = io.project_to_dict(_project(name))
        old["schema_version"] = 87
        del old["weight"]["inertia_basis"]
        out = migrate(old)
        assert out["weight"]["inertia_basis"] == basis
        assert bool([n for n in out.get("migration_notes", []) if "inertia_basis" in n]) is (
            basis == "distributed"), name


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
