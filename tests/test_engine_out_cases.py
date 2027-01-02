"""The one-engine-out fin in the assembled deck (design note 66, #285): G-66.8-16.

ONENGOUT's peak instant, assembled quasi-statically on a 1 g parent with the
live-thrust / windmill-drag pair; one engine's failure computed per speed and
the mirrored engine's as its reflected twin under its own id.
"""

import math
import os
import sys
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import io
from sloads.constants import LBIN2_PER_SLUGFT2
from sloads.modules.balance import (
    RESIDUAL_GATE,
    build_balanced_cases,
    is_engine_out,
    residual_gate_applies,
)
from sloads.modules.balance.closure import resultant6
from sloads.modules.balance.engine_out_cases import (
    OEI_L7_NOTE,
    OEI_PARENT,
    build_engine_out_cases,
    is_engine_out_condition,
)
from sloads.modules.one_engine_out import _moment, engine_forces_at, engine_thrust_and_drag, vtail_cases
from sloads.modules.select import default_critical
from sloads.rigid_body import radians_per_s2
from sloads.units import UnitSystem

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_TWINS = ("atr42_300", "baron_58")

#: G-66.8, measured: (computed id, twin id) per assembled speed. The ATR's VS
#: march does not recover on either engine (OR-174); the Baron's does.
_EXPECTED = {
    "atr42_300": [("VT-30", "VT-33"), ("VT-31", "VT-34"), ("VT-32", "VT-35")],   # VS recovers since #389
    "baron_58": [("VT-30", "VT-33"), ("VT-31", "VT-34"), ("VT-32", "VT-35")],
}

#: G-66.9's band: the yawing moment the closure reacts, ``Izz r_dot - Ixz p_dot``,
#: against ONENGOUT's ``Izz theta_2dot``. One airplane state since #487 (the march's
#: loading, CG and inertia are the case's own), so what is left is the fin's spanwise
#: arm: measured under 0.02 % on the ATR. The band was 5 % on ``r_dot`` alone while the
#: march flew another inertia; the cross product of inertia, which a one-axis march
#: does not have, moves ``r_dot`` itself by 0.5 % (Baron) to 10 % (ATR VS).
_YAW_BAND = 1e-3


def _project(name):
    return io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))


def _built(name):
    project = _project(name)
    skipped = []
    return project, build_balanced_cases(project, skipped), skipped


def _oei(cases):
    return [c for c in cases if is_engine_out(c)]


def _marches(project):
    return {f"ONE ENGINE OUT — {f.load_case.label}{f.engine_label}": f for f in vtail_cases(project)}


@pytest.mark.parametrize("name", _TWINS)
def test_each_speed_is_one_computed_case_and_its_twin(name):
    """**G-66.8**: per recovered speed, the first engine's failure is computed
    and the mirrored engine's is its reflected twin under its own id."""
    _, cases, _ = _built(name)
    ids = [c.case_ref.case_id for c in _oei(cases)]
    assert ids == [i for pair in _EXPECTED[name] for i in pair]


def test_an_airplane_without_a_failure_case_has_none():
    for name in ("ga6_normal", "concept_heavy"):
        _, cases, _ = _built(name)
        assert not _oei(cases), name


def _assert_closure_yaw_is_the_marchs(project, cases=None):
    cases = build_balanced_cases(project) if cases is None else cases
    marches = _marches(project)
    assert _oei(cases)
    for c in _oei(cases):
        if c.label not in marches:
            continue            # a twin, checked through its computed case
        fc = marches[c.label]
        p_dot, _, r_dot = (math.degrees(a) for a in radians_per_s2((c.p_dot, 0.0, c.r_dot)))
        tensor = c.closure_inertia
        assert math.isclose(tensor.izz / LBIN2_PER_SLUGFT2, fc.inputs.izz, rel_tol=1e-9), c.label
        scaled = r_dot - p_dot * tensor.ixz / tensor.izz
        march = -fc.sense * fc.peak.theta_2dot        # airplane axes, nose sense
        assert math.copysign(1.0, scaled) == math.copysign(1.0, march), c.label
        assert abs(scaled - march) <= _YAW_BAND * abs(march), (c.label, scaled, march)


@pytest.mark.parametrize("name", _TWINS)
def test_the_closure_yaw_is_onengouts(name):
    """**G-66.9** (D-66.12): with the engine pair beside the fin, the closure's
    yawing moment is ONENGOUT's at the peak -- fin moment less engine moment --
    on the march's own yaw inertia (G-86.11), inside :data:`_YAW_BAND`, and with
    its sign."""
    _assert_closure_yaw_is_the_marchs(_project(name))


@pytest.mark.parametrize("name", _TWINS)
def test_build_engine_out_cases_by_name_yaws_as_onengout(name):
    """``build_engine_out_cases`` called directly, on what ``build_balanced_cases``
    hands it (SELECT's 23.367 conditions, the V-n points, CG cases, loadings and
    fin distributions): one computed case and its twin per recovered speed
    (G-66.8's :data:`_EXPECTED`), and each computed case's closure yaw is
    ONENGOUT's ``Izz theta_2dot`` at the peak, with its sign, inside
    :data:`_YAW_BAND` (G-66.9) -- the march integrates the yaw on its own, so
    the closure is scored outside the assembly."""
    from sloads.cg_cases import flight_cases
    from sloads.mass_distribution import derive_case_loadings
    from sloads.modules.balance.air import _vtail_distributions
    from sloads.modules.select import default_envelope

    project = _project(name)
    envelope = default_envelope(project)
    conditions = [c for c in default_critical(project, envelope).conditions
                  if is_engine_out_condition(c)]
    cases = build_engine_out_cases(
        project, conditions, {p.case: p for p in envelope.vn},
        {c.name: c for c in flight_cases(project)},
        {ld.name: ld for ld in derive_case_loadings(project)},
        _vtail_distributions(project), [])
    assert [c.case_ref.case_id for c in cases] == [i for pair in _EXPECTED[name] for i in pair]
    _assert_closure_yaw_is_the_marchs(project, cases)

@pytest.mark.parametrize("name", _TWINS)
def test_the_fin_opposes_the_engine(name):
    """The sign D-66.12 turned up: the fin's yawing moment opposes the engine
    pair's, and a positive yaw angle (nose left, SELECT's convention) carries a
    negative fin load, as SELECT's static fin conditions do."""
    project, cases, _ = _built(name)
    for c in _oei(cases):
        ref = (c.cg_x, 0.0, c.cg_z)
        fin = resultant6([ld for ld in c.loads if ld.source == "vtail-air"], ref)
        pair = resultant6([ld for ld in c.loads if ld.source.startswith("engine-out-")], ref)
        assert fin[5] * pair[5] < 0, c.label
    crit = {x.label: x for x in default_critical(project).conditions if x.component == "vtail"}
    for label, cond in crit.items():
        if label.startswith("ONE ENGINE OUT") and cond.beta_deg:
            assert cond.beta_deg * cond.lt25 < 0, label


def _load_key(ld):
    return (ld.source, round(ld.x, 6), round(ld.y, 6), round(ld.z, 6))


@pytest.mark.parametrize("name", _TWINS)
def test_each_twin_is_the_other_engines_own_condition(name, monkeypatch):
    """**G-66.10** (D-66.13): the reflected twin reproduces the mirrored
    engine's own condition, load for load at rel 1e-9 -- fin strips, engine
    pair, relief -- against that engine's case **built directly** from its own
    ONENGOUT march with the reflection switched off, and its engine pair is
    ``engine_forces_at`` of that march at that engine's hub. Before #318 the
    gate compared one sum (the fin's ``fy``) and the id."""
    from sloads.modules.balance import engine_out_cases
    from sloads.modules.balance.engine_out_cases import (
        OEI_FAILED_ENGINE_SOURCE,
        OEI_LIVE_THRUST_SOURCE,
    )
    from sloads.modules.engine import resolved_engines

    project, cases, _ = _built(name)
    crit = {x.label: x for x in default_critical(project).conditions if x.component == "vtail"}
    computed = {c.label for c in _oei(cases)[::2]}
    twins = [c for c in _oei(cases) if c.label not in computed]
    assert twins, "no reflected twin: the gate proves nothing"
    monkeypatch.setattr(engine_out_cases, "_mirror_of", lambda *_a, **_kw: None)
    direct = {c.label: c for c in _oei(build_balanced_cases(_project(name)))}
    marches = _marches(project)
    for twin in twins:
        own = direct[twin.label]
        assert twin.case_ref.case_id == own.case_ref.case_id == crit[twin.label].case_ref.case_id
        assert twin.hand == own.hand
        got, want = sorted(twin.loads, key=_load_key), sorted(own.loads, key=_load_key)
        assert [_load_key(ld) for ld in got] == [_load_key(ld) for ld in want], twin.label
        for a, b in zip(got, want, strict=True):
            for q in ("fx", "fy", "fz", "mx", "my", "mz"):
                assert getattr(a, q) == pytest.approx(getattr(b, q), rel=1e-9, abs=1e-9), \
                    (twin.label, a.source, q)
        for q in ("p_dot", "q_dot", "r_dot", "delta_ny"):
            assert getattr(twin, q) == pytest.approx(getattr(own, q), rel=1e-9, abs=1e-12), q
        fc = marches[twin.label]
        eng = resolved_engines(project)[fc.engine_index]
        hub = eng.prop_cg if any(eng.prop_cg) else eng.engine_cg
        live, remaining, windmill = engine_forces_at(fc.peak.time, fc.inputs)
        pair = {ld.source: ld for ld in twin.loads
                if ld.source in (OEI_LIVE_THRUST_SOURCE, OEI_FAILED_ENGINE_SOURCE)}
        failed, alive = pair[OEI_FAILED_ENGINE_SOURCE], pair[OEI_LIVE_THRUST_SOURCE]
        assert (failed.y, alive.y) == pytest.approx((hub[1], -hub[1]))
        assert failed.fx == pytest.approx(-remaining + windmill, rel=1e-9)
        assert alive.fx == pytest.approx(-live, rel=1e-9)


def test_an_unrecovered_march_is_recorded():
    """**G-66.11**: a VS march that does not recover (OR-174) is never a
    SELECT condition, and the record names it for the deck. On the ATR with
    its rudder throw cut to 8 deg (``fixtures.unrecovered_turboprop``; the
    shipped ATR recovers at every speed since #389)."""
    from fixtures import unrecovered_turboprop
    project = unrecovered_turboprop()
    skipped = []
    build_balanced_cases(project, skipped)
    recorded = [s.label for s in skipped if s.code == "not-recovered"]
    assert recorded == ["ONE ENGINE OUT — VS (engine 1)", "ONE ENGINE OUT — VS (engine 2)"]
    # #333 ruling 2: and with what it reached -- speed, take-off altitude and
    # fin incidence after the name, never in the label (the label is identity).
    for s in (s for s in skipped if s.code == "not-recovered"):
        assert s.detail.startswith(" (101.5 KEAS at 0") and "deg fin incidence" in s.detail
        assert s.detail in s.name


@pytest.mark.parametrize("name", _TWINS)
def test_the_ultimate_cases_state_one(name):
    """**G-66.14** (D-66.1): 23.367(a)(2) is already ultimate -- SF 1.0 -- and
    every other one-engine-out case 1.5."""
    _, cases, _ = _built(name)
    for c in _oei(cases):
        want = 1.0 if c.case_ref.far_reference in ("23.367(a)(2)", "25.367(a)(2)") else 1.5
        assert c.safety_factor == want, c.label


@pytest.mark.parametrize("name", _TWINS)
def test_no_l7_term_and_the_case_says_so(name):
    """**G-66.15** (D-66.15): no body side force is applied, and the case
    states why."""
    _, cases, _ = _built(name)
    for c in _oei(cases):
        assert not [ld for ld in c.loads if ld.source == "body-aero"], c.label
        assert OEI_L7_NOTE in c.notes, c.label


@pytest.mark.parametrize("name", _TWINS)
def test_the_one_g_half_closes_inside_the_gate(name):
    """**G-66.16**: take the fin, the engine pair and the relief away and the 1 g
    parent closes inside :data:`RESIDUAL_GATE`; the pitch residual the case
    reports is the pair's own couple in full, hence its exemption."""
    _, cases, _ = _built(name)
    over = {}
    for c in _oei(cases):
        assert not residual_gate_applies(c)
        half = [ld for ld in c.loads if ld.source != "vtail-air"
                and not ld.source.startswith(("engine-out-", "closure"))]
        fx, fy, fz, mx, my, mz = resultant6(half, (c.cg_x, 0.0, c.cg_z))
        n_w = c.nz * c.weight_lb
        if abs(fz) / n_w >= RESIDUAL_GATE:
            over[c.label] = fz / n_w
        assert abs(my) / (n_w * c.mac) < RESIDUAL_GATE, c.label
        assert c.vn_case and c.label[len("ONE ENGINE OUT — "):][:2] in OEI_PARENT
    # The one stated exceedance, pinned so it cannot drift or spread: the ATR's
    # VS case, delivered since #389 gave the fixture the airplane's fin, is
    # parented on the 1 g stall point, where this fixture's distributed wing
    # lift closes 2.1 % short of the balanced point's (0.979 at alpha 20.7 deg
    # on every stall-parented ATR case; 0.3 % on ga6 at 14.8 deg, 1 % on the
    # Baron at 11.9 deg) -- a fixture-wide high-alpha closure trait, not the
    # engine-out case's own. VC and VD close at 0.1-0.5 %. Measured at #391
    # (2026-10-20) and stated in CONVENTIONS.md (the residual bullets): the
    # strips match the point's lift; the gap is the non-wing drag's normal
    # component (1.9 %) and the strip-vs-polar angle (0.4 %), parked under
    # rule 6 with the number that parks it.
    known = {"atr42_300": {"ONE ENGINE OUT — VS (engine 1)": -0.0189,
                           "ONE ENGINE OUT — VS (engine 2)": -0.0189}}.get(name, {})
    assert set(over) == set(known), over
    for label, want in known.items():
        assert over[label] == pytest.approx(want, abs=5e-4), (label, over[label])


@pytest.mark.parametrize("name", _TWINS)
def test_the_engine_schedule_is_the_marchs(name):
    """``engine_forces_at`` is the schedule ``_moment`` builds its engine term
    from, at every instant of every march: ``(live - remaining + drag) * arm``."""
    project = _project(name)
    for fc in vtail_cases(project):
        c = fc.inputs
        thrust, drag, _ = engine_thrust_and_drag(c)
        for t in (0.0, 0.5 * c.time2decay, c.time2decay,
                  0.5 * (c.time2decay + c.time2drag), c.time2drag, fc.peak.time):
            live, remaining, windmill = engine_forces_at(t, c)
            want = _moment(t, c, thrust * c.bleng, drag * c.bleng, 0.0, 0.0)
            assert (live - remaining + windmill) * c.bleng == pytest.approx(want, abs=1e-6)


def _with_cd(project, cds):
    """``project`` with ``windmill_drag_cd`` entered per engine (``None`` keeps
    the bound)."""
    return replace(project, engines=[replace(e, windmill_drag_cd=cd)
                                     for e, cd in zip(project.engines, cds, strict=True)])


def _pair(case):
    from sloads.modules.balance.engine_out_cases import OEI_FAILED_ENGINE_SOURCE
    return next(ld for ld in case.loads if ld.source == OEI_FAILED_ENGINE_SOURCE)


@pytest.mark.parametrize("name", _TWINS)
def test_an_entered_windmill_coefficient_is_delivered_and_the_bound_otherwise(name):
    """**D-66.12b** (#334): blank, the failed hub carries ONENGOUT's Glauert
    drag and the case states it as the method's upper bound (C_D,disc 0.50,
    manual Ch 11 p88); entered, it carries ``C_D * q * pi D^2 / 4`` on the same
    ramp, stated as the entered coefficient -- and the march that sets the fin
    load is forced by that same drag, so the fin load is smaller with it."""
    from sloads.modules.one_engine_out import disc_drag_coefficient, windmill_drag

    project = _project(name)
    with_cd = _with_cd(project, [0.25, 0.25])
    bound = {c.label: c for c in _oei(build_balanced_cases(project))}
    entered = {c.label: c for c in _oei(build_balanced_cases(with_cd))}
    marches, marches_cd = _marches(project), _marches(with_cd)
    assert bound.keys() == entered.keys()
    for label, b in bound.items():
        e = entered[label]
        assert any("upper bound" in n and "0.50" in n and "can not be more than" in n
                   for n in b.notes), label
        assert any("entered disc drag coefficient 0.25" in n and "same drag" in n
                   for n in e.notes), label
        fc, fc_cd = marches.get(label), marches_cd.get(label)
        if fc is not None:
            assert fc.inputs.windmill_cd is None and fc_cd.inputs.windmill_cd == 0.25
            assert disc_drag_coefficient(fc.inputs, windmill_drag(fc.inputs)) == pytest.approx(
                0.502, abs=5e-4)
            assert disc_drag_coefficient(fc_cd.inputs, windmill_drag(fc_cd.inputs)) == pytest.approx(
                0.25, rel=1e-12)
            assert fc_cd.summary.windmill_drag_lb == pytest.approx(windmill_drag(fc_cd.inputs))
            for case, march in ((b, fc), (e, fc_cd)):
                live, remaining, windmill = engine_forces_at(march.peak.time, march.inputs)
                assert _pair(case).fx == pytest.approx(-remaining + windmill, rel=1e-12)
            assert fc_cd.summary.max_tail_load_lb < fc.summary.max_tail_load_lb, label
        fin_b = sum(ld.fy for ld in b.loads if ld.source == "vtail-air")
        fin_e = sum(ld.fy for ld in e.loads if ld.source == "vtail-air")
        assert abs(fin_e) < abs(fin_b), label


@pytest.mark.parametrize("name", _TWINS)
def test_an_entered_coefficient_keeps_the_closure_yaw_onengouts(name):
    """**G-66.9** as amended (D-66.12b, #334): the march is forced by the
    entered drag too, so the closure's yaw is ONENGOUT's with no ``delta M``
    term -- the same band and sign as on the bound."""
    _assert_closure_yaw_is_the_marchs(_with_cd(_project(name), [0.25, 0.25]))


@pytest.mark.parametrize("cd, want", [(None, 23_651.0), (0.25, 18_442.0), (0.10, 14_726.0)])
def test_the_atr_vd_fin_load_follows_the_entered_coefficient(cd, want):
    """Note 66 §13's gate (D-66.12b): on a constructed ATR copy the VD peak fin
    load, each engine, is the bound's 23,651 lb blank and 18,442 / 14,726 lb at
    an entered C_D,disc of 0.25 / 0.10 -- re-measured 2026-12-28 on the distributed
    yaw inertia (#487; 21,331 / 16,560 / 13,722 on WTONECG's, 2026-12-27 with the fuel in its
    tank, a yaw inertia 3.3 % lower, #111; 21,467 / 16,669 / 13,814 with it a point at
    BL 250, 2026-12-07 on the one
    ATR fixture, #444: VD 312.5, the sized fin; 20,413 / 15,590 / 12,470 on
    the former build with ONENGOUT.BAS's own large-deflection chart, #453;
    19,079 / 14,257 / 11,388 on SELECT.BAS's, 2026-11-02, with the
    fixture's pilot feather from 2 s over 1.0 s [E], design note 74 D-74.3,
    #405; 19,568 / 14,497 / 11,480 without it, 2026-11-01 on the certified CG
    limits, #420; 19,368 / 14,362 / 11,385 at #389 on the airplane's fin,
    16,040 / 11,196 / 8,314 on the statistical one), ±0.1 %. The shipped ATR
    enters no coefficient (owner: no cited value), so its own loads hold."""
    project = _with_cd(_project("atr42_300"), [cd, cd])
    vd = [fc for fc in vtail_cases(project) if fc.load_case.label.startswith("VD")]
    assert len(vd) == 2
    for fc in vd:
        assert fc.summary.max_tail_load_lb == pytest.approx(want, rel=1e-3), fc.title


def test_a_twin_needs_both_engines_to_windmill_alike():
    """D-66.12a: the twin reflects the failed hub's drag, so it stands only when
    both engines enter the same coefficient; otherwise the mirrored engine's
    failure is computed on its own, with its own (here, the bound's) drag."""
    project = _with_cd(_project("baron_58"), [0.25, None])
    cases = _oei(build_balanced_cases(project))
    marches = _marches(project)
    assert {c.label for c in cases} == set(marches)     # the Baron recovers at every speed
    for c in cases:
        fc = marches[c.label]
        assert fc.inputs.windmill_cd == project.engines[fc.engine_index].windmill_drag_cd
        live, remaining, windmill = engine_forces_at(fc.peak.time, fc.inputs)
        assert _pair(c).fx == pytest.approx(-remaining + windmill, rel=1e-9), c.label


@pytest.mark.parametrize("bad", [0.0, -0.25])
@pytest.mark.parametrize("index", [0, 1])
def test_a_windmill_coefficient_that_is_not_positive_is_refused_by_name(bad, index):
    """#343. A negative coefficient turned the failed hub's drag into a forward
    thrust and zero delivered none, and either closed as cleanly as a right
    one. Refused by name out of the balanced build -- not swallowed into an
    empty family by the march's ``except`` -- and warned on the engine page."""
    from sloads.validation import consistency_warnings

    cds = [None, None]
    cds[index] = bad
    project = _with_cd(_project("baron_58"), cds)
    with pytest.raises(ValueError, match=rf"engine {index + 1}.*: windmill_drag_cd is .*must be positive"):
        build_balanced_cases(project)
    warned = [w for w in consistency_warnings(project) if w.code == "windmill_drag_cd_range"]
    assert len(warned) == 1 and warned[0].page == "engine_mount"
    assert warned[0].message.render(UnitSystem.IMPERIAL).startswith(f"engine {index + 1}") and "refuse" in warned[0].message.render(UnitSystem.IMPERIAL)


def test_a_windmill_coefficient_above_the_bound_is_delivered_and_warned():
    """#343. Above the Glauert bound the manual says the drag cannot exceed,
    an entry is legal -- it only adds drag at the failed hub -- so it is
    delivered as entered and warned with both numbers. Inside the bound, and
    blank, nothing is said."""
    from sloads.modules.one_engine_out import GLAUERT_DISC_CD_BOUND, disc_drag_coefficient
    from sloads.validation import consistency_warnings

    def warned(project):
        return [w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(project) if w.code == "windmill_drag_cd_range"]

    base = _project("baron_58")
    fc = vtail_cases(base)[0]
    assert GLAUERT_DISC_CD_BOUND == pytest.approx(
        disc_drag_coefficient(fc.inputs, engine_thrust_and_drag(fc.inputs)[1]), rel=1e-12)
    high = _with_cd(base, [0.6, 0.6])
    assert {c.label for c in _oei(build_balanced_cases(high))} == {c.label for c in _oei(build_balanced_cases(base))}
    messages = warned(high)
    assert len(messages) == 2
    assert all("0.600" in m and "0.502" in m and "delivered as entered" in m for m in messages)
    assert warned(base) == [] and warned(_with_cd(base, [0.25, GLAUERT_DISC_CD_BOUND])) == []


def test_the_windmill_coefficient_has_one_reader_in_the_calc():
    """#343 drift guard. Inside ``sloads/modules`` the entered coefficient is
    read only by ``one_engine_out.entered_windmill_cd``, the function that
    refuses it -- so no load can reach the hub around the refusal."""
    import ast
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1] / "sloads" / "modules"
    readers = set()
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Attribute) and node.attr == "windmill_drag_cd":
                        readers.add(f"{path.relative_to(root)}::{fn.name}")
    assert readers == {"one_engine_out.py::entered_windmill_cd"}, readers


def test_a_refused_engine_out_family_is_recorded_not_swallowed(monkeypatch):
    """#344. ONENGOUT refusing a present-but-invalid input used to empty the
    one-engine-out family with nothing said. It is now one ``family-refused``
    entry quoting the refusal; a 23.367 condition that does not exist (a
    ``MissingInputError``) stays silent."""
    from sloads.models import MissingInputError
    from sloads.modules import one_engine_out

    project = _project("baron_58")

    def refuse(_project):
        raise ValueError("a stubbed ONENGOUT refusal")
    monkeypatch.setattr(one_engine_out, "vtail_cases", refuse)
    skipped = []
    assert not _oei(build_balanced_cases(project, skipped))
    refused = [s for s in skipped if s.code == "family-refused"]
    assert len(refused) == 1 and refused[0].component == "vtail", refused
    assert "a stubbed ONENGOUT refusal" in refused[0].name

    def absent(_project):
        raise MissingInputError("one_engine_out needs the 'one_engine_out' input slice")
    monkeypatch.setattr(one_engine_out, "vtail_cases", absent)
    skipped = []
    build_balanced_cases(project, skipped)
    assert not [s for s in skipped if s.code == "family-refused"]


def test_a_hub_off_the_engines_butt_line_is_recorded():
    """#321 (note 66 §12 riders): the march's arm is the engine's butt line and
    the pair lands at the hub, so a hub off that line is recorded by name
    instead of carrying a yaw the fin load was never found against."""
    project = _project("baron_58")
    eng = project.engines[0]
    x, y, z = eng.prop_cg
    moved = replace(project, engines=[replace(eng, prop_cg=(x, y + 3.0, z)), project.engines[1]])
    skipped = []
    cases = _oei(build_balanced_cases(moved, skipped))
    off = [s for s in skipped if s.code == "hub-off-arm"]
    assert off and all("(engine 1)" in s.label for s in off)
    assert all("(engine 1)" not in c.label or c.hand for c in cases)



def test_an_entered_vmc_reaches_the_deck_on_the_stall_point():
    """#367 (from #333's closure): an entered ``vmc_kt`` was tested at the
    module, never through the deck. On the Baron (published VMC 84 KIAS) it
    replaces VS as the low-end case, both engines recover, and each pair is
    assembled on the same 1 g stall point VS was -- ``_parent_name`` matches
    ``"VMC"`` by ``startswith``, so it must not fall to ``"VC"``'s BAL C -- and
    the deck carries it."""
    from sloads.export.balanced_deck import balanced_deck

    blank = _project("baron_58")
    project = replace(blank, one_engine_out=replace(blank.one_engine_out, vmc_kt=84.0))
    cases = _oei(build_balanced_cases(project))
    vmc = [c for c in cases if " — VMC " in c.label]
    vs = [c for c in _oei(build_balanced_cases(blank)) if " — VS " in c.label]
    assert len(vmc) == len(vs) == 2 and not [c for c in cases if " — VS " in c.label]
    assert {(c.vn_case, c.cg) for c in vmc} == {(c.vn_case, c.cg) for c in vs}
    assert OEI_PARENT["VMC"] == OEI_PARENT["VS"] != OEI_PARENT["VC"]
    deck = balanced_deck(project, cases=build_balanced_cases(project))
    # Deck text is ASCII (#529 item 5): the em dash is spelled "--" there.
    assert sum("ONE ENGINE OUT -- VMC" in line for line in deck.splitlines()) >= 2

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
