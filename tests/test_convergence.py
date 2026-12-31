"""#33 -- an iterative solve says how it ended, or it does not return.

The defect class: a bounded search that ``break``s when it succeeds and falls out
of the loop when it does not, returning the last iterate either way. The caller
cannot tell the two apart, and in this suite the caller is every V-n point, every
SELECT pick, every balanced case and every exported deck. This file is the gate
that the class stays closed:

* a **source sweep** -- no bounded search in ``sloads/`` may fall out silently;
* the **behaviour** at the three sites the sweep found (the balance's two loops,
  the wing panel density, the flap slipstream);
* the **clamp** -- the one non-converged outcome that is a real flight state, and
  the fixed-point property that makes exiting on it arithmetically free.

Run standalone: ``python tests/test_convergence.py``.
"""
from __future__ import annotations

import ast
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import io
from sloads.convergence import SolverFailure, SolveState
from sloads.modules import flight_envelope as fe
from sloads.modules.flap import _slipstream_velocity
from sloads.wing_panel import _root_density

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "examples")
_PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sloads")


def _project(name):
    return io.load_project(os.path.join(_EXAMPLES, name))


def _examples():
    return sorted(f for f in os.listdir(_EXAMPLES) if f.endswith(".project.json"))


# --------------------------------------------------------------------------- #
# The drift guard: no bounded search falls out of its loop in silence
# --------------------------------------------------------------------------- #
#: Loops that ``break`` but need no refusal, each with the reason it is not the
#: defect class. Keyed by ``module:function``.
_NO_REFUSAL_NEEDED = {
    "modules/one_engine_out.py:simulate":
        "a time march to a fixed end time, not a search: running out of steps is "
        "the normal end of the simulation and 'recovered' already states whether "
        "the airplane came back before it",
    "modules/weight_estimate.py:estimate":
        "WTESTIMA's 1 % take-off-weight inflation has no trip bound to exhaust -- "
        "options/misc grows without limit while the structural fractions sum to "
        "less than one, so the loop ends or the fraction table is degenerate",
    "export/report_package.py:browse_start":
        "a walk up the filesystem to the nearest directory that exists, not a "
        "numerical search: the loop is bounded by the path's own depth and "
        "falling out at the filesystem root is the correct answer, which is the "
        "value it then returns",
}


def _is_trip_counted(node):
    """Is this loop an *iteration*, as opposed to a walk over a collection?

    The class is the fixed-point search: a trip counter (``for _ in range(N)``)
    or a condition (``while ...``). A loop over ``zip``/``enumerate``/a list that
    breaks on a match is a lookup -- falling off the end of a collection means
    "not there", which is a fact, not an unconverged answer.
    """
    if isinstance(node, ast.While):
        return True
    return (isinstance(node.iter, ast.Call)
            and isinstance(node.iter.func, ast.Name)
            and node.iter.func.id == "range")


def _loops_that_can_fall_out():
    """Every bounded *iteration* in ``sloads/`` that ``break``s, with its function."""
    found = []
    for root, _dirs, files in os.walk(_PKG):
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, _PKG)
            tree = ast.parse(open(path, encoding="utf-8").read(), path)
            for func in ast.walk(tree):
                if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for node in ast.walk(func):
                    if not isinstance(node, (ast.For, ast.While)):
                        continue
                    if not _is_trip_counted(node):
                        continue
                    breaks = any(isinstance(n, ast.Break) for n in ast.walk(node)
                                 if not isinstance(n, (ast.For, ast.While))
                                 or n is node)
                    if not breaks:
                        continue          # runs to completion by design
                    raises = any(isinstance(n, ast.Raise) for n in node.orelse)
                    found.append((f"{rel}:{func.name}", raises))
    return found


def test_no_bounded_search_in_the_package_falls_out_in_silence():
    """The #33 class, closed structurally rather than by prose.

    A loop that ``break``s on success and has no ``else: raise`` returns its last
    iterate when the search fails -- the shape this step removed from three sites.
    A new one has to either refuse or be classified here, with its reason.
    """
    silent = sorted({where for where, raises in _loops_that_can_fall_out()
                     if not raises and where not in _NO_REFUSAL_NEEDED})
    assert not silent, (
        "bounded search with no refusal on exhaustion (add 'else: raise "
        "solver_failure(...)' or classify it in _NO_REFUSAL_NEEDED): "
        + ", ".join(silent))


def test_the_classified_loops_still_exist():
    """An allowlist that outlives its entries stops meaning anything."""
    present = {where for where, _ in _loops_that_can_fall_out()}
    stale = sorted(set(_NO_REFUSAL_NEEDED) - present)
    assert not stale, f"_NO_REFUSAL_NEEDED names loops that are gone: {stale}"


# --------------------------------------------------------------------------- #
# The balance: what the shipped fixtures actually do
# --------------------------------------------------------------------------- #
#: Every V-n row on a shipped fixture whose balance clamps at the Mach cap --
#: measured 2026-08-22, and the same nine rows decision **D-30** ruled ordinary
#: stall-limited flight. Nothing else in the suite reaches a non-converged state.
_CLAMPED: dict = {
    # Empty since #260 (2026-09-21): the ATR fixture's wing was redrawn to the
    # type's 586 sq ft (it was 18 % small), and at the true wing loading none
    # of its 25,000 ft manoeuvre points is Mach-capped any more. The clamped
    # state is exercised on ``_clamped_atr()`` below instead.
    # #331 (2026-10-03): the Baron at its POH limit of 4.2 g cannot reach
    # corner A at 20,000 ft at `fwd gross` -- the Mach cap pins the speed and
    # the point is stall-limited, D-30's ordinary flight (V-n cases 223/224,
    # CL 1.274). SELECT governs on neither.
    # #337 (design note 75): the Baron's `full fuel aft` corner is a second
    # MTOW case and caps at the same two points, as the ATR's did (#292).
    "baron_58.project.json": {
        ("MAN A", "fwd gross", 20000.0), ("MAN C", "fwd gross", 20000.0),
        ("MAN A", "full fuel aft", 20000.0), ("MAN C", "full fuel aft", 20000.0),
        # #226 (design note 21 §10): the power-on twins fly the same capped
        # speed and clamp with them.
        ("MAN A-P", "fwd gross", 20000.0), ("MAN C-P", "fwd gross", 20000.0),
        ("MAN A-P", "full fuel aft", 20000.0), ("MAN C-P", "full fuel aft", 20000.0),
    },
}
_CLAMPED_BEFORE_260 = {
    "atr42_300.project.json": {
        ("MAN A", "aft gross", 25000.0), ("MAN C", "aft gross", 25000.0),
        ("AC ROLL", "aft gross", 25000.0),
        ("MAN A", "fwd gross", 25000.0), ("MAN C", "fwd gross", 25000.0),
        ("AC ROLL", "fwd gross", 25000.0),
        ("MAN A", "mid gross", 25000.0), ("MAN C", "mid gross", 25000.0),
        ("AC ROLL", "mid gross", 25000.0),
        # The seeded `full fuel aft` case (#292, note 63 D-63.5) is a fourth
        # MTOW case and caps at the same three points.
        ("MAN A", "full fuel aft", 25000.0), ("MAN C", "full fuel aft", 25000.0),
        ("AC ROLL", "full fuel aft", 25000.0),
    },
}


def _clamped_atr():
    """The ATR balanced at 35,000 ft: the Mach cap pins the true airspeed
    there and 41 of the 480 rows clamp (D-30's stall-limited flight), every
    one at 35,000 ft: eight on each of `fwd gross`, `full fuel fwd` (#111; the other
    33 of 420 rows as before it) and `mid gross`, six on
    `aft gross`, four on each MZFW corner and three on `fwd regardless`. The
    shipped fixture stopped clamping at #260; this is the same physics on the
    same airplane, at an altitude it does not ship with. Power-off: its
    power-on twins (#226) clamp with their points and are pinned on the Baron
    above."""
    project = _project("atr42_300.project.json")
    project.aero_coeffs.flaps_down = None       # flaps-up rows only: that set flies at sea level
    project.aero_coeffs.power_cases = "off"
    project.flight_loads.altitudes_ft = [0.0, 12000.0, 35000.0]
    project.speeds.mach_limit.max_operating_altitude_ft = 35000
    return project


@pytest.mark.parametrize("example", _examples())
def test_every_shipped_fixture_balances_or_says_why(example):
    """No shipped fixture reaches the ``FAILED`` state: the refusals added here
    are dead paths on the delivered data, which is the point of adding them."""
    env = fe.build_envelope(_project(example))
    clamped = {(p.condition, p.cg, p.altitude_ft) for p in env.vn if env.is_clamped(p)}
    assert clamped == _CLAMPED.get(example, set())


def test_the_clamped_rows_are_the_mach_capped_corner_and_nothing_else():
    """Pinned by count as well as identity: a tenth clamped row on this fixture
    is a physics change, not a rounding difference, and #32's marker will publish
    exactly this set."""
    env = fe.build_envelope(_clamped_atr())
    assert len(env.vn) == 480          # eight FLIGHT cases
    assert len(env.clamped_cases) == 41     # #111 adds eight on `full fuel fwd`; #444: the one ATR fixture (45 on the former build, eight cases)
    assert all(env.is_clamped(p) == (p.case in env.clamped_cases) for p in env.vn)


def test_a_clamped_solve_is_a_fixed_point_not_an_abandoned_search():
    """Why breaking on the clamp costs nothing.

    The Mach cap pins the true airspeed, so every further trip of the
    dynamic-pressure loop re-solves the identical inner problem from the identical
    ``q``. Demonstrated as the fixed point itself: re-balancing the clamped point
    *from its own converged speed* reproduces it bit-for-bit, so the 199 trips the
    exit skips could not have changed the answer. (The whole-fixture check is the
    frozen digest and the SELECT pins, which did not move when this landed.)
    """
    project = _clamped_atr()
    env = fe.build_envelope(project)
    point = next(p for p in env.vn if env.is_clamped(p) and p.condition == "MAN A")

    fl = project.flight_loads
    wr = fe.require_wing_reference(project)
    di = fe.design_inputs(project)
    cruise = next(c for c in fe.balance_configs(project.aero_coeffs) if not c.flaps_down)
    cg = next(c for c in fe.flight_cases(project) if c.name == point.cg)

    again = fe._balance(point.nz, point.v_eas_kt, di.mc, cruise, cg, fl, wr,
                        point.altitude_ft)
    assert again.state is SolveState.CLAMPED
    assert again.v_eas == point.v_eas_kt
    assert again.lt == point.lt
    assert again.cl == point.cl

    # And the speed it is pinned at is the Mach cap's own, not a search result.
    sig = fe.density_ratio(point.altitude_ft)
    capped = di.mc * fe._speed_of_sound(point.altitude_ft) * math.sqrt(sig)
    assert math.isclose(point.v_eas_kt, capped, rel_tol=1e-12)


def test_the_clamped_set_is_the_rows_the_published_numbers_also_flag():
    """One state, two ways of seeing it -- pinned to agree.

    ``aero_curves.curve_closure`` finds the same corner from the *outside*: it
    recovers each published point's CL and compares it with the Mach-adjusted
    stall CL (the Aerodynamic Data page's stall-clamp margin, and the predicate
    #32's marker would otherwise re-derive). ``clamped_cases`` is the same fact
    from the inside, stated by the solver that hit it. They must name the same
    rows: if they ever diverge, one of them is describing something else.
    """
    from sloads.aero_curves import STALL_CLOSURE_TOL, recovered_cl, stall_limits

    project = _clamped_atr()
    env = fe.build_envelope(project)
    wr = fe.require_wing_reference(project)
    config = fe.balance_configs(project.aero_coeffs)[0]

    outside = set()
    for p in env.vn:
        rec = recovered_cl(p, wr.s_sqft)
        pos, neg = stall_limits(config, p.g_corr, project.flight_loads.mn)
        if max(rec - pos, neg - rec) > STALL_CLOSURE_TOL:
            outside.add(p.case)
    assert outside == set(env.clamped_cases)


def test_a_clamped_row_carries_its_state_no_further_than_memory():
    """``clamped_cases`` is derived, not persisted (no schema hop): a project
    round-tripped through JSON comes back with the list empty rather than stale."""
    project = _clamped_atr()
    project.envelope = fe.build_envelope(project)
    assert project.envelope.clamped_cases
    # The loader does not read a stored result slice (#514); the slice's own
    # converter is what reads the written form.
    reloaded = io.envelope_from_dict(io.project_to_dict(project)["envelope"])
    assert len(reloaded.vn) == 480
    assert reloaded.clamped_cases == []


# --------------------------------------------------------------------------- #
# The refusals
# --------------------------------------------------------------------------- #
def test_an_unreachable_load_factor_is_refused_instead_of_reported():
    """The masked defect, made visible.

    A CG 40 in ahead of the forwardmost mass in the airplane cannot be trimmed to
    1 g at any angle of attack. The balance used to report the angle it gave up
    at -- NZ 0.658 presented as a 1-g point, on into SELECT and the decks. Now it
    refuses, and the message carries the condition rather than a stack trace.
    """
    project = _project("concept_regional_jet.project.json")
    case = next(c for c in project.weight.cg_cases if c.name == "fwd gross")
    case.loading = None
    case.xcg = min(it.x for it in project.weight.items) - 40.0
    with pytest.raises(SolverFailure) as excinfo:
        fe.build_envelope(project)
    message = str(excinfo.value)
    assert "angle-of-attack iteration" in message
    assert "fwd gross" in message and "CRUISE" in message
    assert "target n=" in message and "reached NZ=" in message


def test_the_wing_panel_density_refuses_rather_than_returning_its_last_step(monkeypatch):
    """A panel weight the taper cannot reach: the density walks its whole range
    without the integrated mass entering the ±1 % band."""
    monkeypatch.setattr("sloads.wing_panel._DENSITY_TRIPS", 500)
    project = _project("ga6_normal.project.json")
    wm = project.wing_mass
    ye = [10.0, 20.0, 30.0]
    with pytest.raises(SolverFailure) as excinfo:
        _root_density([100.0] * 3, ye, [50.0] * 3, 10.0, 30.0, wm, 0, 1.0e9)
    assert "root-density iteration" in str(excinfo.value)
    assert "500 iterations" in str(excinfo.value)


def test_the_slipstream_search_refuses_a_disk_that_cannot_absorb_the_power():
    """It used to return the guard value: a 100,000 ft/s slipstream, and the flap
    load amplified by its square, delivered as a result."""
    with pytest.raises(SolverFailure) as excinfo:
        _slipstream_velocity(100.0, maxhp=1.0e12, pdia_in=1.0)
    assert "slipstream-velocity search" in str(excinfo.value)


def test_a_solver_failure_is_a_value_error_so_run_all_cannot_swallow_it():
    """The error contract: ``MissingInputError`` means 'not my turn' and is
    skipped by ``run_all_modules``; a calc that cannot close is a defect and must
    stay visible (`00_program_overview.md`)."""
    from sloads.models import MissingInputError

    assert issubclass(SolverFailure, ValueError)
    assert not issubclass(SolverFailure, MissingInputError)


if __name__ == "__main__":  # zero-dependency self-runner
    raise SystemExit(pytest.main([__file__, "-q"]))
