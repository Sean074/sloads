"""Gate G5 — the reduced input set is real (design note 32, OG-C/OG-D).

The oracle GUI's claim is that it asks for **less** and still gets the original
suite's answers. Until this file existed that was an assertion: OG-C's registry
said which fields the second front-end offers, and nothing checked that a
project holding only those fields still runs, let alone still matches Appendix A.

The gate as the note words it — *"with only ``origin=original`` fields populated
from ``ga6_normal``, all oracle-page modules run and every Appendix A oracle test
still passes at ±0.1 %"* — is checked in three parts:

1. **It runs.** Every oracle-page module behaves on the reduced project exactly
   as it does on the full one: the same modules succeed, and the ones that
   correctly refuse (``one_engine_out`` has no case on a single-engine airplane,
   OG-12) refuse the same way. No exception list, because "the reduction changes
   nothing about what runs" is the stronger and simpler claim.
2. **The numbers are the same.** Every load value the reduced project produces
   agrees with the full project's within the oracle tolerance. This is what
   carries the *"every Appendix A oracle test still passes"* half: the tests that
   hold Appendix A's printed figures — ``test_weight_onecg`` (p137),
   ``test_wing_geometry`` (p141-142), ``test_flight_envelope`` (p179-181),
   ``test_weight_envelope``, ``test_structural_speeds`` (p158-159) — all run on
   ``ga6_normal``, so agreement with the full project transfers every one of them
   onto the reduced set without restating a single figure.
3. **A short Appendix A spine, restated anyway.** Part 2 would be satisfied by a
   reduction that broke the oracle *and* the full project identically, so a
   handful of printed figures are asserted directly against the reduced project,
   page-cited. They are deliberately the ones the reduction got wrong first.

**What building this found.** The first run of part 2 failed on three modules,
and every failure was a misclassified row in the registry rather than a problem
with the gate — per-item inertia, the WTONECG loading-hierarchy tag, the wing
edge polylines, the CG-case corners, WTESTIMA's engine-weight code and ENGLOADS'
engine type were all marked ``SLOADS`` and are all inputs of a named ``.BAS``
program (``models/inputs.py`` says so in its own docstrings; Appendix A p137's
IXX 1201.527 comes out 66.7 without the item inertias). Twelve rows moved to
``ORIGINAL``, and the fields the second front-end's input set cannot do without —
selectors, LANDLOAD's three loading roles — gained
:attr:`~sloads.field_registry.FieldEntry.supplied` rather than being quietly
folded into ``origin``, which answers a different question (who asked, not who
writes).

**What the 2026-08-22 review found (PB-3, #62).** The reduction never touched
the stored result slices or the records the GUI never creates, and part 2
compared only ``ModuleResult.conditions`` -- so a stored ``Project.mass``
carried every gate while the oracle GUI wrote none, the twins' turbine rotors
(a sloads model) sat inside "the oracle input set", and the three printed
station tables were never compared at all. Now the reduction drops all three
(:func:`~sloads.field_registry.reduce_to_oracle_inputs`) and re-derives what
the GUI would have written (:mod:`sloads.derived`), the station tables are
part of every comparison, and the one divergence that is *decided* rather
than discovered -- the rotor model -- is declared per example in
:data:`DECLARED_DIVERGENCES` and checked to be really exercised. The second
leg of the gate, a project **typed from blank through the GUI's own widgets**,
is ``tests/test_oracle_journey.py``.
"""

from __future__ import annotations

import glob
import math
import os
import re
from typing import Dict, NamedTuple, Tuple

import pytest

from oracle_app.results import STATION_TABLES
from sloads import UnitSystem, io, registry
from sloads import workflow as wf
from sloads.field_registry import (
    KEPT_BY_REDUCTION,
    kept_paths,
    oracle_input_paths,
    original_paths,
    reduce_to_oracle_inputs,
    schema_paths,
    supplied_paths,
)
from sloads.mass_distribution import mass_case_summary

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = os.path.join(_ROOT, "examples")

#: The oracle tolerance: the manual's printed figures are ±0.1 % (`CLAUDE.md`).
TOL = 1e-3

#: Examples the reduction must reproduce **exactly**. These are airplanes the
#: original suite could analyse, which is the oracle GUI's whole scope.
EXACT: Tuple[str, ...] = (
    "ga6_normal.project.json",       # the Appendix A GA-6 airplane; G5 as worded
    "baron_58.project.json",         # the guide's light twin (note 34 UG-9)
    "atr42_300.project.json",
    "concept_heavy.project.json",
)

#: Examples the reduction is only required to keep *runnable*, with the reason.
#: An airplane the original suite has no method for is out of the oracle GUI's
#: scope by construction (OG-1/OG-6), so requiring the reduced project to
#: reproduce it would be claiming the second front-end covers ground the first
#: suite never did.
RUNS_ONLY: Dict[str, str] = {
    "concept_regional_jet.project.json":
        "FAR 25 concept airplane: the 25.335(b) Mach-margin dive-speed route "
        "(speeds.vd_basis, F25-2) and turbofan engine data have no counterpart "
        "in the original suite, so the reduced project falls back to the speed-"
        "ratio route and the recip/turboprop branch and diverges by design.",
}

#: Values the full project produces and the reduced one does not, with the
#: reason each is sloads-only output rather than a lost oracle quantity.
DECLARED_DROPS: Dict[str, str] = {
    "root_torsion_myy_lra":
        "torsion about the loads reference axis (note 24 R-7c). The axis is "
        "geometry.surfaces[].ref_axis_pct, sloads capability the original had "
        "no concept of; unset, every consumer reports about the original "
        "quarter-chord instead and this key is simply not emitted -- which is "
        "the refusal-to-assume the field was added for.",
    "ixx_rotor_1": "per-rotor inertia detail of the Step C9 turbine-rotor model "
                   "(engines[].rotors[]), a record the oracle GUI never creates; "
                   "see DECLARED_DIVERGENCES for the values it moves.",
    "ixx_rotor_2": "as ixx_rotor_1.",
}

#: Whole conditions the full project produces and the reduced one does not:
#: example -> (module, the title fragments, the reason). The 25.361
#: torque-with-1g and 25.371 gyroscopic engine-mount cases exist only with
#: the Part 25 basis (``Project.certification_basis``), which the original suite
#: never had, so the oracle GUI never sets it and the reduced project runs the Part 23 engine
#: cases alone. Every other number on the airplane still has to be identical.
DECLARED_CASE_DROPS: Dict[str, Tuple[str, Tuple[str, ...], str]] = {
    "atr42_300.project.json": (
        "engine",
        ("Gyroscopic loads on engine mount at max continuous RPM — Case",
         "Maximum engine acceleration torque with 1g level flight loads",
         "Sudden engine deceleration (stoppage) torque with 1g level flight loads"),
        "the Part 25 basis (Project.certification_basis): 25.361 and 25.371 "
        "engine-mount cases, sloads capability the original suite never had",
    ),
}


class Divergence(NamedTuple):
    """Values the reduced project is *allowed* to move, and why."""

    module: str
    key_prefixes: Tuple[str, ...]
    reason: str
    #: The conditions (or station tables) it may move; ``("",)`` is every one.
    case_prefixes: Tuple[str, ...] = ("",)


#: The Step C9 turbine-rotor model: ENGLOADS.BAS is propeller-centric (sudden
#: stoppage and 23.371 gyroscopics from the prop alone, ``engine.py`` §FAR 25
#: note), and ``engines[].rotors[]`` is sloads' addition for the turbine
#: spool. The oracle GUI replicates the original, so it never asks for rotors
#: and a twin turboprop typed through it gets the original's prop-only answer
#: -- about 16 % less mount torque on the DHC-8. Declared rather than rendered
#: (review 2026-08-22 PB-3, #62): a widget for data the original never took
#: would widen the oracle GUI past its scope to make a gate pass.
ROTOR_MODEL = Divergence(
    "engine",
    ("mx_mount_torque", "gyro_case", "myy_due_to", "mzz_due_to"),
    "sloads turbine-rotor model (Step C9) on top of the original's prop-only "
    "sudden-stoppage and gyroscopic loads; the oracle GUI never creates a rotor row",
)

#: The pilot-feather model (design note 74 D-74.3, #405): with
#: ``engines[].feather_travel_time_s`` entered, the failed propeller's drag
#: ramps from 2 s to Torenbeek's feathered value on the 23.367(a)(1) and
#: low-end cases, where ONENGOUT held the windmill drag. A sloads input the
#: oracle GUI never asks for, entered [E] on the twins (owner ruling Q3), so
#: the reduced project gets ONENGOUT's held drag: the march, the fin
#: chordwise rows it feeds and nothing else. The (a)(2) case is not credited
#: and does not move.
_FEATHER_REASON = (
    "sloads pilot-feather model (design note 74): engines[].feather_travel_time_s "
    "takes the failed propeller's drag to the feathered value from 2 s; ONENGOUT "
    "held the windmill drag, and the oracle GUI never asks for a feather time")
PILOT_FEATHER = (
    Divergence("one_engine_out", ("",), _FEATHER_REASON,
               ("One engine out — VD", "One engine out — VS")),
    Divergence("taildist", ("",), _FEATHER_REASON,
               ("Chordwise vtail load: ONE ENGINE OUT — VD",
                "Chordwise vtail load: ONE ENGINE OUT — VS",
                "station table tail_chordwise")),
)

#: Example -> the divergences it is allowed. Every entry must be exercised (the
#: reduction really moves a value it names) or the declaration is stale.
DECLARED_DIVERGENCES: Dict[str, Tuple[Divergence, ...]] = {
    "atr42_300.project.json": (ROTOR_MODEL, *PILOT_FEATHER),
    "baron_58.project.json": PILOT_FEATHER,
}


def _allowed(example: str, key: Tuple[str, str, str]) -> bool:
    module, case, value_key = key
    return any(module == d.module and case.startswith(d.case_prefixes)
               and value_key.startswith(d.key_prefixes)
               for d in DECLARED_DIVERGENCES.get(example, ()))


def _oracle_modules() -> Tuple[str, ...]:
    """Calc modules behind the oracle page set, derived (OG-2 as amended).

    ``FOLDED_MODULES`` are contributors without a page of their own; every one
    of them today folds onto an oracle page (WINGGEOM onto Geometry, AIRLOADS /
    WINGINER onto Wing Loads, BALLOADS onto Tail Loads, WTESTIMA / WTENV onto
    Weight & Mass, MACHLIM onto Structural Speeds, SELECT onto the V-n page), so
    they are part of what the oracle GUI runs.
    """
    named = {s.module for s in wf.oracle_steps() if s.module}
    return tuple(sorted(named | set(wf.FOLDED_MODULES)))


def _outcomes(project) -> Tuple[Dict[str, str], Dict[Tuple[str, str, str], object]]:
    """``({module: "ok" | exception name}, {(module, case, key): value})``.

    The three printed station tables (``oracle_app.results.STATION_TABLES``:
    wing, fuselage, chordwise tail) are folded in as ``(module, "station table
    <stem>", "<row>:<column>")`` -- they are what the oracle pages download,
    and the 2026-08-22 review found a −16 % twin mount torque this function
    could not see while it compared load cases alone (PB-3).
    """
    ran: Dict[str, str] = {}
    values: Dict[Tuple[str, str, str], object] = {}
    # The power-on cases (``"... -P"``, design note 21 §10) are sloads output:
    # ``power_cases`` is a sloads input the oracle GUI never asks for, so the
    # reduced airplane runs power-off -- McMaster's only state. Declared here,
    # as the rotor model is below, and compared power-off.
    def power_on_row(text: object) -> bool:
        return isinstance(text, str) and bool(_POWER_ON.search(text))

    for name in _oracle_modules():
        try:
            result = registry.get(name)(project)
        except Exception as exc:
            ran[name] = type(exc).__name__
            continue
        ran[name] = "ok"
        for condition in result.conditions:
            if power_on_row(condition.title):
                continue
            for value in condition.values:
                values.setdefault((name, condition.title, value.key), value.value)
        if name in STATION_TABLES:
            spec = STATION_TABLES[name]
            try:
                rows = spec.rows(spec.build(project), UnitSystem.IMPERIAL)
            except Exception as exc:
                ran[f"{name} stations"] = type(exc).__name__
                continue
            ran[f"{name} stations"] = "ok"
            rows = [row for row in rows
                    if not any(power_on_row(cell) for cell in row.values())]
            for i, row in enumerate(rows):
                for column, cell in row.items():
                    values[(name, f"station table {spec.stem}", f"{i}:{column}")] = cell
    return ran, values


def _load(example: str):
    return io.load_project(os.path.join(_EXAMPLES, example))


#: A power-on label in a condition title or a station-table cell.
_POWER_ON = re.compile(r"-P(?![A-Za-z0-9])")


def _both(example: str):
    project = _load(example)
    return _outcomes(project), _outcomes(reduce_to_oracle_inputs(project))


# --- G5, part 1: the reduced project runs ------------------------------------ #


@pytest.mark.parametrize("example", EXACT + tuple(RUNS_ONLY))
def test_the_reduction_changes_nothing_about_what_runs(example):
    """Every oracle-page module succeeds, or refuses, exactly as it did.

    ``one_engine_out`` refusing on a single-engine airplane is the correct
    behaviour and not a gap (OG-12), so the assertion is equality of outcome
    rather than universal success — that way an oracle module that starts
    refusing *because* of the reduction cannot hide behind an exemption.
    """
    (full_ran, _), (reduced_ran, _) = _both(example)
    changed = {m: (full_ran[m], reduced_ran[m])
               for m in full_ran if full_ran[m] != reduced_ran[m]}
    assert not changed, (
        f"{example}: the oracle input set is not sufficient — these modules "
        f"behave differently on it (full -> reduced): {changed}. Either a field "
        "they need is misclassified in sloads/field_registry.py, or it is really "
        "SLOADS and the module has no business on an oracle page."
    )


# --- G5, part 2: the numbers are the same ------------------------------------ #


@pytest.mark.parametrize("example", EXACT)
def test_the_reduced_project_reproduces_every_number(example):
    """Every load value is *identical*, which carries the Appendix A oracles.

    Every ga6-based oracle test asserts against the *full* project; if the
    reduced one agrees with it everywhere, each of those oracles holds on the
    reduced set too, without this file restating a single printed figure.

    Gated at exact equality, not at the note-32 ±0.1 %: dropping a field that is
    genuinely not an input runs the identical arithmetic on the identical floats,
    so the reduction is an identity and not an oracle comparison. Anything the
    tolerance would have absorbed is a real dependence on a dropped field --
    a misclassified registry row -- and the whole point of this gate is to name
    it. ±0.1 % remains the note's floor; this exceeds it (CR-B-2, rule 4).
    """
    (_, full), (_, reduced) = _both(example)
    moved = [key for key in sorted(set(full) & set(reduced)) if full[key] != reduced[key]]
    off = [f"{key}: {full[key]!r} -> {reduced[key]!r}"
           for key in moved if not _allowed(example, key)]
    assert not off, (
        f"{example}: {len(off)} value(s) move when the sloads-only fields are "
        "dropped, so one of them is really an input of a .BAS program:\n  "
        + "\n  ".join(off[:20])
    )
    for divergence in DECLARED_DIVERGENCES.get(example, ()):
        assert any(k[0] == divergence.module and k[1].startswith(divergence.case_prefixes)
                   and k[2].startswith(divergence.key_prefixes)
                   for k in moved), (
            f"{example}: {divergence.module} declares a divergence the reduction no "
            "longer produces -- retire the declaration"
        )


@pytest.mark.parametrize("example", EXACT)
def test_what_the_reduction_drops_is_declared(example):
    """A quantity that disappears must be sloads-only output, said out loud.

    Silence here is how an oracle quantity would go missing without a single
    number moving: nothing compares values that are not there.
    """
    (_, full), (_, reduced) = _both(example)
    missing = set(full) - set(reduced)
    module, fragments, _reason = DECLARED_CASE_DROPS.get(example, ("", (), ""))
    whole = {key for key in missing
             if key[0] == module and any(f in key[1] for f in fragments)}
    for fragment in fragments:
        assert any(fragment in key[1] for key in whole), (
            f"{example}: the reduction no longer drops {fragment!r} -- retire the declaration")
    dropped = {key[2] for key in missing - whole}
    assert not (dropped - set(DECLARED_DROPS)), sorted(dropped - set(DECLARED_DROPS))
    assert not set(reduced) - set(full), sorted(set(reduced) - set(full))[:10]


# --- G5, part 3: Appendix A, restated on the reduced project ----------------- #


def _value(module, case_contains, key):
    project = reduce_to_oracle_inputs(_load("ga6_normal.project.json"))
    for condition in registry.get(module)(project).conditions:
        if case_contains in condition.title:
            for value in condition.values:
                if value.key == key:
                    return value.value
    raise KeyError(f"{module}/{case_contains}/{key}")


def test_appendix_a_inertias_hold_on_the_reduced_project():
    """Appendix A p137, slug-ft²: IXX 1201.527, IYY 2058.209, IZZ 3022.766.

    The figure that caught the registry's largest error: with the weight
    database's per-item inertias treated as sloads capability and dropped, IXX
    came out 66.7 — the parallel-axis transfer of a centreline point-mass
    database, which is not what WTONECG prints.
    """
    assert math.isclose(_value("weight_onecg", "Database ceiling", "ixx"),
                        1201.527, rel_tol=TOL)
    assert math.isclose(_value("weight_onecg", "Database ceiling", "iyy"),
                        2058.209, rel_tol=TOL)
    assert math.isclose(_value("weight_onecg", "Database ceiling", "izz"),
                        3022.766, rel_tol=TOL)


def test_appendix_a_wing_planform_holds_on_the_reduced_project():
    """Appendix A p141 wing: AREA/SIDE 13257, MAC 69.246, XLE(MAC) 63.641.

    The registry said the oracle GUI would offer the parametric scalars and
    never the edge polylines; ``SurfaceInput`` says the polylines are entered
    "exactly as the original program prompts for them", and this is the figure
    that settles which is right.
    """
    assert math.isclose(_value("wing_geometry", "wing", "area_per_side"), 13257, rel_tol=TOL)
    assert math.isclose(_value("wing_geometry", "wing", "mac"), 69.246, rel_tol=TOL)
    assert math.isclose(_value("wing_geometry", "wing", "xle_mac_station_of_mac_le"),
                        63.641, rel_tol=TOL)


def test_appendix_a_aileron_stays_single_sided_on_the_reduced_project():
    """Appendix A p142 aileron: AREA/SIDE 932, MAC 11.645 (±2 %, as p142 is not
    tabulated to the element count). Dropping ``symmetric`` mirrored the aileron
    and doubled both, which is why the field is ``supplied``."""
    assert math.isclose(_value("wing_geometry", "aileron", "area_per_side"), 932, rel_tol=1e-3)
    assert math.isclose(_value("wing_geometry", "aileron", "mac"), 11.645, rel_tol=1e-3)


def test_appendix_a_ballast_holds_on_the_reduced_project():
    """Appendix A: aft-gross ballast 78 lb (`PROGRAM_SPEC.md`, WTENV Validation).

    WTENV's ballast exists only if the weight database says which rows are
    discretionary, so this is the figure behind ``weight.items[].kind`` being an
    input of WTONECG.BAS rather than sloads' mass-model tagging: without it every
    loading weighs the full 3400 lb and the ballast falls to zero.
    """
    assert math.isclose(_value("weight_envelope", "Ballast", "aft_gross_ballast_weight"),
                        78.0, rel_tol=TOL)


# --- the reduction is a reduction, and the example set stays honest ---------- #


def test_the_reduction_actually_removes_fields():
    """Otherwise every assertion above passes on a no-op."""
    project = _load("ga6_normal.project.json")
    assert reduce_to_oracle_inputs(project) != project
    omitted = schema_paths() - oracle_input_paths()
    assert len(omitted) > 50, f"only {len(omitted)} fields omitted — that is not a reduction"


def test_the_supplied_set_stays_small_against_the_asked_set():
    """``supplied`` is the escape hatch in this gate: anything can be made to
    pass by marking it supplied, so it stays small beside the fields the
    original asked for, or the reduction is being faked. 15 % since #98: the
    row-selector and sentinel-default classes (nine marks, each demonstrated
    below or guarded in ``test_field_registry.py``) took the set past the old
    10 % line — the dial moved with the reason, and it still binds.

    **16 % since design note 53** (2026-09-07), and the reason again: the
    engine's thrust line is two stations and its rotation is one enum, and all
    three change a *published* number if the oracle projection cannot see them
    — an entered thrust line would be invisible to the section that exists to
    resolve loads about it, and a counter-rotating engine's report would state
    the wrong rotation while the analysis used the right one. Each is
    demonstrated below.

    **17 % since design note 63** (2026-09-17), for one field: ``carriage``
    is the tag that makes a WING row a WINGINER concentrated mass instead of
    panel mass (D-63.3), and the reduction dropping it would smear the Baron's
    engines, gear and fuel along the span -- the closure-locked twin's wing
    loads would not reproduce.

    **18 % since design note 69** (2026-10-16), for one field and a smaller
    denominator: ``geometry.surfaces[].hinge_line`` is the boundary line the
    blank SELECT hinge areas derive from, and three examples now enter their
    elevator and rudder with it and type no scalar (D-69.17), so a reduction
    that dropped it would size every tail hinge area at 0; and the same note
    deleted six ORIGINAL rows (the five parametric wing scalars and the
    fuselage length, D-69.2/D-69.3), which the original asked for and the
    stored planform now answers. The dial has moved four times in the
    project's life, each time with a class of field behind it and never to
    close a failure.

    **19 % since design note 71** (2026-10-18), for two fields: the engine and
    propeller row selectors (``engines[].engine_mass_item`` /
    ``prop_mass_item``), through which every fixture's engine and propeller
    weight derives since the typed copies were blanked (D-71.3, the owner's
    ruling Q2) -- a reduction that dropped the link would hand ENGLOADS an
    engine of no mass, and the Appendix A mount loads would not reproduce.

    **20 % since design note 92** (2026-12-31, #534), for a smaller denominator
    alone: five ORIGINAL rows left the registry (a wing case's typed ``nz``,
    ``nx``, ``cl``, ``v_eas_kt`` and ``case``, D-92.7), which the original asked
    for and SELECT's V-n point now answers. No field became supplied."""
    assert len(supplied_paths()) < 0.20 * len(original_paths())


def test_every_shipped_example_is_classified():
    """A new example must be declared exact or excused, never silently skipped."""
    shipped = {os.path.basename(p)
               for p in glob.glob(os.path.join(_EXAMPLES, "*.project.json"))}
    covered = set(EXACT) | set(RUNS_ONLY)
    assert shipped == covered, (
        f"undeclared: {sorted(shipped - covered)}; stale: {sorted(covered - shipped)}"
    )


def test_every_excused_example_states_a_reason():
    for example, reason in RUNS_ONLY.items():
        assert len(reason) > 40, f"{example}: excused with no real reason"
    for key, reason in DECLARED_DROPS.items():
        assert len(reason) > 40 or reason.startswith("as "), f"{key}: dropped with no real reason"
    for example, (_module, _fragments, reason) in DECLARED_CASE_DROPS.items():
        assert example in EXACT and len(reason) > 40, example
    for example, divergences in DECLARED_DIVERGENCES.items():
        assert example in EXACT, f"{example}: a divergence is declared on an excused example"
        for d in divergences:
            assert len(d.reason) > 40, f"{example}/{d.module}: diverges with no real reason"


def test_the_reduction_drops_the_stored_slices_and_rederives_the_mass():
    """PB-3's mechanism: ``mass`` goes and comes back from the items; a rotor
    row goes and stays gone; the CG-case ``loading`` records are **kept**
    (#221, ``KEPT_BY_REDUCTION``) -- until then this asserted they went."""
    full = _load("atr42_300.project.json")
    assert full.weight.cg_cases[0].loading is not None
    reduced = reduce_to_oracle_inputs(full)
    assert reduced.envelope is None and reduced.loads == type(full.loads)()
    assert reduced.mass is not None and reduced.mass == full.mass
    assert any(e.rotors for e in full.engines) and not any(e.rotors for e in reduced.engines)
    assert [c.loading for c in reduced.weight.cg_cases] == [c.loading for c in full.weight.cg_cases]


def test_the_kept_set_is_declared_with_reasons_and_stays_out_of_the_tiers():
    """#221: each ``KEPT_BY_REDUCTION`` key names at least one registry path and
    a reason, and none of them is already kept on another ground -- the kept set
    is not a second way to mark a field supplied, so the GUI tiers and the
    supplied-set dial above cannot move through it."""
    for key, why in KEPT_BY_REDUCTION.items():
        assert len(why) > 40, f"{key}: kept with no real reason"
        assert any(p == key or p.startswith(key + ".") for p in kept_paths()), (
            f"KEPT_BY_REDUCTION names no registry path: {key}")
    assert not kept_paths() & oracle_input_paths()


@pytest.mark.parametrize("example", sorted(EXACT) + sorted(RUNS_ONLY))
def test_the_reduction_keeps_every_case_mass_state(example):
    """#221: the reduced project states the same mass state on every case as
    the full one -- the same fuel, payload and ballast, and an entered loading
    still entered. The oracle report and its fingerprint are built from the
    reduction, so a field it resets here makes the document describe a loading
    the analysis did not fly. Measured before the fix on ``atr42_300``: every
    case's fuel 0 (9,874 lb at MTOW) and 8 entered loadings searched instead.
    The module comparison above cannot see this -- fuel reclassified as
    payload moves no oracle-page value -- which is how it stayed open."""
    full = _load(example)
    assert mass_case_summary(reduce_to_oracle_inputs(full)) == mass_case_summary(full)


# --- G5 demonstrations for the #98 supplied marks ---------------------------- #
# SUPPLIED_RULE ground 2 says a mark is earned by *demonstration*: omitting the
# field (leaving its default) visibly moves or removes a deliverable. Each of
# the nine rows marked supplied at #98 (the C210-46/49 hidden-field family and
# its rule-4 sweep) has its demonstration here, so the marks are never
# speculative.


def test_the_thrust_line_and_rotation_are_invisible_to_the_report_if_omitted():
    """Design note 53, the G5 demonstration for its three ``supplied`` marks.

    The report is a function of the oracle projection (OR-21), so a field the
    projection drops is a field section 10 cannot see. Omitted, an engine that
    states a thrust line has its loads resolved about the *assumed* axis
    instead, and a counter-clockwise engine's torque is published with the wrong
    sign — in a document whose whole subject is which axis the loads act about.
    """
    from dataclasses import replace

    from sloads.export.coordinates import engine_thrust_axis
    from sloads.models.enums import RotorDirection
    from sloads.modules.engine import run_all, torque_sense

    project = _load("ga6_normal.project.json")
    project.engines = [
        replace(e, thrust_line_aft=(30.0, 0.0, 90.0),
                thrust_line_fwd=(-10.0, 0.0, 120.0),
                prop_direction=RotorDirection.COUNTERCLOCKWISE)
        for e in project.engines]
    reduced = reduce_to_oracle_inputs(project)

    stated, reduced_engine = project.engines[0], reduced.engines[0]
    assert engine_thrust_axis(stated) == engine_thrust_axis(reduced_engine), (
        "the oracle projection dropped the thrust line, so the report would "
        "resolve every engine-mount moment about an axis the user did not state")
    assert torque_sense(stated) == torque_sense(reduced_engine), (
        "the oracle projection dropped the rotation, so the report would "
        "publish this engine's torque with the wrong sign")
    assert (_torque(run_all(stated)) == _torque(run_all(reduced_engine)))


def _torque(conditions):
    """The first published engine-mount torque in a condition list."""
    from sloads.load_keys import MX_MOUNT_TORQUE

    for condition in conditions:
        for value in condition.values:
            if value.key == MX_MOUNT_TORQUE:
                return value.value
    return None


def test_tab_surface_routes_the_case_and_its_absence_would_misroute_it():
    """C210-46: ``tab_loads.tabs[].surface`` picks the case-ID band, the
    exported component tag and the condition text. Hidden, every tab silently
    defaulted to the h-tail; rendered, a v-tail (rudder) tab is enterable and
    files under the v-tail."""
    from sloads.modules.tab import build_tabs

    project = _load("ga6_normal.project.json")
    htail = build_tabs(project)[0]
    project.tab_loads.tabs[0].surface = "vtail"
    vtail = build_tabs(project)[0]
    assert htail.case_ref.component == "htail" and vtail.case_ref.component == "vtail"
    assert htail.case_ref.case_id != vtail.case_ref.case_id
    assert vtail.surface == "tab:vtail" and vtail.case_ref.condition == "vtail tab"


def test_tail_mass_surface_routes_the_override_to_its_surface():
    """A ``tail_mass`` row's override reaches exactly the surface it names;
    hidden, the row was pinned to the default h-tail and a v-tail override was
    unenterable (the unknown-name refusal is in ``test_selectors.py``)."""
    from sloads.mass_distribution import tail_surface_weight
    from sloads.models import TailMassInput

    project = _load("ga6_normal.project.json")
    base_h = tail_surface_weight(project, "htail")
    base_v = tail_surface_weight(project, "vtail")
    project.tail_mass = [TailMassInput(surface="vtail", panel_weight_lb=99.0,
                                       weight_is_override=True)]
    assert tail_surface_weight(project, "vtail") == 99.0 != base_v
    assert tail_surface_weight(project, "htail") == base_h


def test_aero_surface_name_pairs_the_row_and_is_refused_unmatched():
    """The aero row's ``name`` is how AIRLOADS finds its planform (note 36
    OV-8). Unmatched it is refused by name -- a defect the user could not even
    see, let alone fix, while the field was filtered off the page."""
    project = _load("ga6_normal.project.json")
    project.aero.surfaces[0].name = "wingx"
    with pytest.raises(ValueError, match="'wingx' has no matching geometry surface"):
        registry.get("airloads")(project)


def test_an_entered_spar_station_reaches_the_fuselage_fitting_loads():
    """**G-OR-76** (design note 50 OR-121): the G5 demonstration that earns the
    ``supplied`` mark on the carry-through pair.

    ``SUPPLIED_RULE`` route 2 is *demonstrably load-bearing* -- dropping the
    entered value changes an oracle-page result on a shipped example -- and the
    demonstration has to be here, or the mark is speculative. It is also OR-97's
    finding run from the other side: before the mark, ``reduce_to_oracle_inputs``
    stripped the field, so every fitting load the oracle report could print came
    from the estimator whatever the project held.
    """
    from sloads.modules.body_loads import build_body_loads

    project = _load("ga6_normal.project.json")
    assumed = build_body_loads(project)[0]
    assert assumed.spars_assumed

    wing = project.geometry.by_name("wing")
    wing.front_spar_x_in, wing.rear_spar_x_in = 70.0, 100.0
    entered = build_body_loads(project)[0]
    assert not entered.spars_assumed
    assert (entered.x_front, entered.x_rear) == (70.0, 100.0)
    assert abs(entered.r_front - assumed.r_front) > 1.0, "the mark would be speculative"


def test_the_spar_station_survives_the_oracle_projection():
    """**G-OR-75**: a project that enters a station reports *that* station after
    ``reduce_to_oracle_inputs``, not the estimator's.

    OR-97's finding was verified by entering 20 %/60 % on ``ga6_normal`` and
    watching the projection revert the carry-through to the default. This is
    that experiment, kept as a gate and run the other way round -- and asserted
    **through the projection**, so no future reducer change can turn an entered
    station back into an assumed one (**G-OR-77**).
    """
    from sloads.derived_geometry import carry_through

    project = _load("ga6_normal.project.json")
    wing = project.geometry.by_name("wing")
    wing.front_spar_x_in, wing.rear_spar_x_in = 70.0, 100.0

    reduced = reduce_to_oracle_inputs(project)
    ct = carry_through(reduced)
    assert ct is not None and not ct.assumed
    assert (ct.x_f, ct.x_r) == (70.0, 100.0)

    # And the two-state provenance holds through the projection in the other
    # direction: not entered stays assumed, never quietly promoted.
    blank = reduce_to_oracle_inputs(_load("ga6_normal.project.json"))
    assert carry_through(blank).assumed


def test_gear_carrier_default_is_a_sentinel_the_project_warns_about():
    """C210-49: ``carrier`` has no working default -- ``None`` means "not
    stated" and the consistency channel says ground cases cannot be exported
    without it. Asking for it is the only way an oracle-built project can
    ever be free of the warning."""
    from sloads.validation import consistency_warnings

    project = _load("ga6_normal.project.json")
    codes = {w.code for w in consistency_warnings(project)}
    assert "gear_carrier_unset" not in codes
    project.geometry.landing_gear.main_gear.carrier = None
    codes = {w.code for w in consistency_warnings(project)}
    assert "gear_carrier_unset" in codes


def test_gear_attach_default_removes_the_leg_from_the_free_free_model():
    """C210-49: with ``attach`` at its (0, 0, 0) default the leg's trunnion
    node is omitted from the LRA model -- no ground case is deliverable for
    that leg, silently, while the field was hidden."""
    from sloads.export.lra_model import build_lra_model

    project = _load("ga6_normal.project.json")
    with_attach = len(build_lra_model(project).nodes)
    project.geometry.landing_gear.main_gear.attach = (0.0, 0.0, 0.0)
    without = len(build_lra_model(project).nodes)
    assert without < with_attach


def test_gear_weight_default_leaves_the_free_body_open():
    """C210-49: ``weight_lb`` 0 is "not stated" -- the gear report's inertia
    term goes blank (``net_of_inertia`` is ``None``) and the two ends of the
    leg no longer reconcile."""
    from sloads.gear_loads import gear_case_loads
    from sloads.models import GearLeg

    project = _load("ga6_normal.project.json")
    leg = gear_case_loads(project)[0].legs[0]
    assert leg.leg_weight_lb and leg.net_of_inertia is not None
    # Not stated by either route (#384): the typed value blank *and* no row
    # tagged for the leg -- the fixture derives its 77.5 lb from two tagged rows.
    project.geometry.landing_gear.main_gear.weight_lb = 0.0
    for row in project.weight.items:
        if row.gear is GearLeg.MAIN:
            row.gear = None
    leg0 = gear_case_loads(project)[0].legs[0]
    assert leg0.leg_weight_lb is None and leg0.net_of_inertia is None


if __name__ == "__main__":  # zero-dependency self-runner
    import sys

    sys.exit(pytest.main([__file__, "-n", "0", "-q"]))
