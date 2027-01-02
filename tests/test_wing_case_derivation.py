"""Deriving the wing structural cases from SELECT (Step M4-2, decisions 2 and 7).

``WingMassInput.cases`` used to be a hand-authored second entry of conditions
SELECT had already searched the V-n matrix for. M4-2 makes SELECT the authority:
an empty ``cases`` list derives from ``envelope.critical``.

**The gate (decision 7).** There is no printed oracle for the derivation, so the
benchmark-first requirement is met by a *closure* check instead: derive
``ga6_normal``'s wing cases from its own envelope and compare them against the
hand-typed values in the fixture, which are the Appendix A worked example's
printed figures (Ref 1 p217-221). Derivation never fires for ga6 in normal use
(its ``cases`` list is non-empty, so the Appendix A oracles are untouched by
construction) -- this test exists to check that the two routes *agree*, i.e. that
turning derivation on for a project would not quietly change the loads.

What it locks, and what design note 52 changed
----------------------------------------------
Nz and Nx agree closely for every shared condition. The air-load CL/V agree for
the balanced picks (PHAA, TORS). ACRL used to be the one that did not: SELECT's
23.349(a)(2) pick is the AC ROLL point, balanced at the airplane-average factor,
whose own CL is the average of the two sides' -- while the manual's 100 % side
flies condition A (CL 1.55 at 116 kt in the worked example). D-29 accepted that
divergence on the premise that every fixture entered its ACRL; note 63 removed
the premise, and **note 52 D-52.10 closes it**: a derived ACRL takes its air
point from condition A (``rolling.condition_a_point``), its couple from
condition A's root bending (D-52.2), and ``ga6_normal``'s ACRL row is itself
derived since #306 (D-52.12) -- the Appendix A case 160 is held by a test-built
case in ``tests/test_rolling_conditions.py``.
"""

import math
import os
import sys
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import io
from sloads.models import MissingInputError, WingCaseEntry, WingMassInput
from sloads.modules.flight_envelope import build_envelope
from sloads.modules.net_loads import _air_cl_v
from sloads.modules.select import build_critical
from sloads.modules.wing_inertia import (
    _resolve_case,
    resolve_wing_cases,
    wing_case_ref,
)

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")

# Tolerances the derivation is held to, per quantity. Nz is the load factor
# itself and must land on the same V-n point; Nx = -DX/W is a small difference of
# larger numbers and is allowed more room; V is the point's own speed.
_NZ_TOL = 5e-3      # band: derived Nz against the hand-typed figure, -0.22 %
_NX_TOL = 5e-2      # band: Nx is a small difference of larger numbers, -2.6 %
_V_TOL = 1e-3

#: Conditions whose air-load CL/V the manual's user typed, so the two routes can
#: be compared (ACRL is derived since #306).
_AIR_LOAD_AGREES = ("PHAA", "TORS")


def _selected_project():
    """ga6 with its envelope and SELECT critical-load set computed and persisted."""
    project = io.load_project(_GA)
    project.envelope = build_envelope(project)
    project.envelope.critical = build_critical(project)
    return project


def _hand(project):
    """``{name: case}`` of the cases the manual's user typed (Reference 1
    Appendix A pp. 207, 221, 222): the figures these gates hold the derived ones
    to. A project cannot enter them since v91 (design note 92 D-92.7)."""
    from fixtures import manual_wing_cases

    return {c.name: c for c in manual_wing_cases(project) if c.name in _AIR_LOAD_AGREES}


def test_an_empty_case_list_derives_from_select():
    """Decision 2: no cases entered -> SELECT's wing conditions, by name."""
    project = _selected_project()
    derived = resolve_wing_cases(project, WingMassInput())
    assert derived, "SELECT produced no wing conditions to derive from"
    names = [c.name for c in derived]
    assert names == [c.label for c in project.envelope.critical.conditions
                     if c.component == "wing"]
    # Every derived case references a real V-n point, which is what lets
    # _resolve_case fill Nz/Nx and _air_cl_v fill the air-load condition.
    for c in derived:
        assert c.case is not None
        assert any(p.case == c.case for p in project.envelope.vn)


def test_an_entered_list_is_a_filter_on_the_slots():
    """Decision 2 as narrowed by design note 63 D-63.7 (#292) and design note 92
    D-92.7 (#534): a non-empty list decides *which* slots run. Each entry is a
    name and takes the slot's delivered V-n point -- never a second source of
    points -- with the couple and the mass state it states. A name that is no
    slot is refused."""
    project = _selected_project()
    slots = {c.label: c.case for c in project.envelope.critical.conditions
             if c.component == "wing"}
    entered = project.wing_mass.cases
    got = resolve_wing_cases(project, project.wing_mass)
    assert [c.name for c in got] == [e.name for e in entered]
    assert [c.case for c in got] == [slots[e.name] for e in entered]
    # The one completion is the accelerated roll's, whose blanks the note 52
    # owners fill (D-52.2/D-52.10).
    acrl = next(c for c in got if c.name == "ACRL")
    assert acrl.cl is not None and acrl.v_eas_kt is not None and acrl.unbal_moment
    assert all(c.cl is None and c.v_eas_kt is None and c.nz is None and c.nx is None
               for c in got if c.name != "ACRL")
    # What an entry states is carried; one entry drops the other slots.
    one = resolve_wing_cases(project, replace(project.wing_mass, cases=[
        WingCaseEntry(name="TORS", cg="CG4")]))
    assert [(c.name, c.case, c.cg) for c in one] == [("TORS", slots["TORS"], "CG4")]
    with pytest.raises(MissingInputError, match=r"wing_mass\.cases\[\]\.name: 'HAND'"):
        resolve_wing_cases(project, replace(project.wing_mass, cases=[
            WingCaseEntry(name="PHAA"), WingCaseEntry(name="HAND")]))


def test_an_entered_wing_case_states_no_load_factor_speed_or_point():
    """Design note 92 D-92.7 (#534), held structurally: what a project enters for
    a wing case is a name, a couple and a mass state. A field added here is a
    second source of the case's flight condition (#527)."""
    assert list(WingCaseEntry.__dataclass_fields__) == ["name", "unbal_moment", "cg"]


def test_derived_load_factors_match_the_worked_example():
    """Decision 7's closure gate: the derived Nz/Nx reproduce the hand-typed
    Appendix A figures for every condition the fixture and SELECT share."""
    project = _selected_project()
    # The rows the manual's user typed (PHAA, TORS); ACRL is derived since #306,
    # and its factor is the amended one below.
    hand = _hand(project)
    assert set(hand) == {"PHAA", "TORS"}
    derived = [c for c in resolve_wing_cases(project, WingMassInput()) if c.name in hand]
    assert {c.name for c in derived} == set(hand), "fixture and SELECT name different conditions"
    acrl = next(c for c in resolve_wing_cases(project, WingMassInput()) if c.name == "ACRL")
    # 23.349(a)(2) as amended (D-52.11): (100 + 75)/200 * 3.8, not the printed 3.25.
    assert math.isclose(_resolve_case(project, acrl).nz, -0.875 * 3.8, rel_tol=_NZ_TOL)

    for case in derived:
        got = _resolve_case(project, case)
        want = _resolve_case(project, hand[case.name])
        assert math.isclose(got.nz, want.nz, rel_tol=_NZ_TOL), f"{case.name} Nz {got.nz} vs {want.nz}"
        assert math.isclose(got.nx, want.nx, rel_tol=_NX_TOL), f"{case.name} Nx {got.nx} vs {want.nx}"


def test_derived_air_load_matches_for_the_balanced_conditions():
    """The air-load half of the same gate, for the conditions where the two
    routes genuinely name the same point (see the module docstring for ACRL)."""
    project = _selected_project()
    hand = _hand(project)
    compared = 0
    for case in resolve_wing_cases(project, WingMassInput()):
        if case.name not in _AIR_LOAD_AGREES or case.name not in hand:
            continue
        cl, v = _air_cl_v(project, case)
        cl_want, v_want = _air_cl_v(project, hand[case.name])
        assert math.isclose(cl, cl_want, rel_tol=1e-3), f"{case.name} CL {cl} vs {cl_want}"
        assert math.isclose(v, v_want, rel_tol=_V_TOL), f"{case.name} V {v} vs {v_want}"
        compared += 1
    assert compared == len(_AIR_LOAD_AGREES)


def test_a_derived_acrl_flies_condition_a():
    """**G-52.10 on the derived route** (design note 52, D-52.10; supersedes the
    D-29 divergence pin this test replaced). A derived ACRL's air point is
    condition A -- ``STALL +N`` at the picked AC ROLL point's weight, altitude,
    CG and configuration -- not the roll point's airplane-average lift, and its
    couple is ``-(1 - p/100)`` of that point's root air bending."""
    from sloads.modules.rolling import condition_a_root_mxx

    project = _selected_project()
    vn = {p.case: p for p in project.envelope.vn}
    acrl = next(c for c in resolve_wing_cases(project, WingMassInput()) if c.name == "ACRL")
    pick = vn[acrl.case]
    assert pick.condition == "AC ROLL"
    cond_a = next(p for p in vn.values() if p.condition == "STALL +N" and p.cg == pick.cg
                  and p.config == pick.config and p.altitude_ft == pick.altitude_ft)
    assert _air_cl_v(project, acrl) == (cond_a.cl, cond_a.v_eas_kt)
    assert cond_a.cl > pick.cl, "the 100 % side carries more lift than the average"
    assert acrl.unbal_moment == -0.25 * condition_a_root_mxx(project, cond_a)


def test_an_entered_acrl_couple_still_wins():
    """D-52.2: the derivation fills a blank couple only -- an entered one is the
    project's statement and is kept. The air point is condition A's either way:
    a project enters no CL or speed (design note 92 D-92.7)."""
    project = _selected_project()
    derived = next(c for c in resolve_wing_cases(project, WingMassInput()) if c.name == "ACRL")
    got = resolve_wing_cases(project, replace(project.wing_mass, cases=[
        WingCaseEntry(name="ACRL", unbal_moment=-149043.0)]))[0]
    assert got.unbal_moment == -149043.0 != derived.unbal_moment
    assert (got.cl, got.v_eas_kt) == (derived.cl, derived.v_eas_kt)


# --------------------------------------------------------------------------- #
# The row states the condition its numbers were computed at (user decision
# 2026-08-13, backlog priority 1)
# --------------------------------------------------------------------------- #
def _atr42_project():
    """ATR-42 with a persisted envelope + critical set."""
    project = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    project.envelope = build_envelope(project)
    project.envelope.critical = build_critical(project)
    return project


def _stated_at(project, name, speed_kt):
    """The resolved cases with ``name`` stated at ``speed_kt``: a case a caller
    hands to the wing builds at a speed of its own. A project cannot (v91); the
    Appendix A gates do, and the row rule below is theirs."""
    return [replace(c, v_eas_kt=speed_kt) if c.name == name else c
            for c in resolve_wing_cases(project, project.wing_mass)]


def test_every_wing_case_row_names_the_speed_its_loads_were_computed_at():
    """The gate for the decision: for every entered case on every fixture, the
    ``CaseRef`` speed is the speed ``net_loads`` built the air load from. Before
    this, a case SELECT had already named kept SELECT's V-n speed instead."""
    for name in sorted(f for f in os.listdir(_EXAMPLES) if f.endswith(".project.json")):
        project = io.load_project(os.path.join(_EXAMPLES, name))
        if project.wing_mass is None or not project.wing_mass.cases:
            continue
        if project.flight_loads is None:
            continue
        project.envelope = build_envelope(project)
        project.envelope.critical = build_critical(project)
        cases = resolve_wing_cases(project, project.wing_mass)
        for i, case in enumerate(cases):
            _, v = _air_cl_v(project, case)
            ref = wing_case_ref(project, i, case)
            assert ref.speed_kt is not None and math.isclose(ref.speed_kt, v, rel_tol=1e-12), (
                f"{name} {case.name}: row states {ref.speed_kt} kt, loads computed at {v} kt")


def test_the_case_id_stays_selects_when_the_speed_is_the_cases_own():
    """The other half of the decision: only the flight-condition fields move.
    ``case_id`` remains SELECT's (M4-2 decision 1 -- one ID per physical
    condition, which the case-index dedupe assumes), and CG / altitude / FAR stay
    SELECT's too, since the case states none of them."""
    project = _atr42_project()
    select_refs = {c.label: c.case_ref for c in project.envelope.critical.conditions
                   if c.component == "wing" and c.case_ref is not None}
    cases = _stated_at(project, "PHAA", 170.0)
    diverged = 0
    for i, case in enumerate(cases):
        want = select_refs.get(case.name)
        if want is None:
            continue
        ref = wing_case_ref(project, i, case)
        assert ref.case_id == want.case_id, case.name
        assert (ref.cg, ref.altitude_ft, ref.far_reference) == (
            want.cg, want.altitude_ft, want.far_reference), case.name
        if want.speed_kt is not None and case.v_eas_kt is not None \
                and not math.isclose(ref.speed_kt, want.speed_kt, rel_tol=1e-9):
            diverged += 1
        # SELECT's own CaseRef is never mutated -- the wing row takes a copy.
        assert want.speed_kt == select_refs[case.name].speed_kt
    assert diverged, "the 170 kt PHAA did not diverge from SELECT's pick"


def test_the_atr42_phaa_divergence_is_pinned():
    """The measured instance behind the decision: the fixture enters PHAA at
    170 kt, SELECT's PHAA point is 153.53 kt. The row now reads 170.

    SELECT's pick moved from 185.85 kt with Pri 5 / D-26: PHAA is flown at
    ``CGmid``, whose station and waterline are now its loading's own rather than
    an unreachable corner point, so the balanced V-n point behind it moved with
    them. **And back to 185.36 kt with D-27 (2026-08-17):** the flight cases are
    the WTENV limit points now, PHAA is flown at ``fwd gross`` (MTOW at the
    forward-gross limit), and the balanced point moved with the case once more.
    The divergence the decision exists for is unchanged in kind and in sign.
    **Since #292 the shipped fixture enters a filter** (note 63 D-63.7: its
    PHAA carries no speed of its own), so the 170 kt entry is restated here in
    memory -- the mechanism is the fixture's to use, and this pins it. **And
    147.55 kt since #260 (2026-09-21):** the fixture's wing was redrawn to the
    type's area and its CLmax re-entered, so the STALL +N point moved; the
    shipped table is now empty and the PHAA row is entered here. **147.75 kt
    since #424** (design note 75 D-75.8): PHAA flies at `mzfw aft`, which lost
    its 700 lb reserve and sits 2.2 in further forward, at 33,434 lb.
    **153.53 kt since #444** (the one ATR fixture): PHAA flies at `mzfw fwd`,
    33,510 lb on the forward corner, at n 2.61. **Since v91** (design note 92
    D-92.7) a project enters no speed: the 170 kt is stated on the resolved case.
    """
    project = _atr42_project()
    cases = _stated_at(project, "PHAA", 170.0)
    phaa = next(((i, c) for i, c in enumerate(cases) if c.name == "PHAA"), None)
    assert phaa is not None, "atr42_300 no longer runs a PHAA wing case"
    i, case = phaa
    select_ref = next(c.case_ref for c in project.envelope.critical.conditions
                      if c.component == "wing" and c.label == "PHAA")
    assert math.isclose(case.v_eas_kt, 170.0, rel_tol=1e-9)
    assert math.isclose(select_ref.speed_kt, 153.53, rel_tol=1e-3), select_ref.speed_kt
    assert math.isclose(wing_case_ref(project, i, case).speed_kt, 170.0, rel_tol=1e-9)


def test_the_wing_files_name_the_conditions_the_filter_leaves_out():
    """**#529 item 17.** ``ga6_normal`` enters PHAA, TORS and ACRL, so its
    wing files and Appendix B hold W-01, W-05 and W-06 of the thirteen wing
    conditions SELECT picked, while W-03 PMAA's root bending is 11 % above
    W-01's (505,187 against 455,140 lb-in, measured with every slot entered).
    The files said nothing. The owner names every condition left out by id;
    a project that enters no list (``atr42_300``) runs all and is silent."""
    from sloads.input_statements import wing_case_filter_statement
    from sloads.modules.wing_inertia import wing_case_sources

    project = io.load_project(_GA)
    said = wing_case_filter_statement(project)
    assert said is not None
    picked = [c for c in wing_case_sources(project).wing_conditions
              if c.case is not None]
    run = {c.name for c in resolve_wing_cases(project, project.wing_mass)}
    left = [c for c in picked if c.label not in run]
    assert left and "W-03 PMAA" in said
    for c in left:
        assert f"{c.case_ref.case_id} {c.label}" in said, c.label
    for c in picked:
        if c.label in run:
            assert f"{c.case_ref.case_id} {c.label}," not in said, c.label
    assert f"{len(picked) - len(left)} of the {len(picked)} wing conditions" in said
    full = replace(project, wing_mass=replace(project.wing_mass, cases=[]))
    assert wing_case_filter_statement(full) is None
    atr = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    assert wing_case_filter_statement(atr) is None


def test_a_wing_case_title_names_the_load_factor_and_its_inertia_sign():
    """**#529 item 19.** The wing files labelled PHAA "Nz=-2.61" -- WINGINER's
    inertia-sign factor -- where ``select.csv`` gives the load factor 2.609.
    The title states both, each named."""
    from sloads import registry

    project = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    titles = {c.case_ref.case_id: c.title
              for c in registry.get("net_loads")(project).conditions}
    assert titles["W-01"] == "Net wing loads: PHAA (Nz=2.61, inertia factor -2.61, Nx=0.67)"
    inertia = {c.case_ref.case_id: c.title
               for c in registry.get("wing_inertia")(project).conditions}
    assert inertia["W-01"].endswith("(Nz=2.61, inertia factor -2.61, Nx=0.67)")


if __name__ == "__main__":
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
