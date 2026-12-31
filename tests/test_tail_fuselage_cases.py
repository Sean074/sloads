"""Critical tail and fuselage conditions in the solver deck (design note 88, #490).

Until #490 the deck carried FAR 23.427(a) as its only h-tail condition and no
fuselage condition, and said the rest were "already in every case, as the trim
tail load". They were not: on four of five airplanes no case loaded the tail
upward by more than a tenth of SELECT's own critical load. The gates here are
note 88 §5's; the solve (G-88.3) is ``test_sbeam_roundtrip.py``'s, over every case
of the same decks, and the package (G-88.9) ``test_package_matches_deck.py``'s.
"""

import functools
import math
import os
import sys
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fixtures import clean_project

import sloads.modules  # noqa: F401
from sloads import io
from sloads.case_ids import FLAPS_DOWN_SLOTS, SUBSTITUTE_BANDS, band_last
from sloads.cg_cases import flight_cases
from sloads.export.lra_model import _member_key, build_lra_model, lra_model_bdf
from sloads.mass_distribution import derive_case_loadings
from sloads.modules.balance import (
    assemble,
    build_balanced_cases,
    is_fuselage_condition,
    is_symmetric_htail,
    skipped_condition_lines,
)
from sloads.modules.balance.constants import CHECKED_INERTIA_NOTE
from sloads.modules.select import (
    default_critical,
    default_envelope,
    flaps_by_config_name,
    substitute_conditions,
)
from sloads.power import (
    family_label,
    is_power_on,
    is_substitute,
    substitute_label,
    substituted_label,
)
from sloads.units import UnitSystem

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
#: The projects with a horizontal tail SELECT computes conditions for.
_TAILED = ("ga6_normal", "baron_58", "atr42_300", "concept_regional_jet")
_ALL = _TAILED + ("concept_heavy",)


@functools.lru_cache(maxsize=None)
def _run(name):
    """``(project, cases, record, critical, V-n points)`` -- read, never changed.
    ``"clean"`` is ``ga6_normal`` with its landing data removed."""
    project = (clean_project() if name == "clean" else
               io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json")))
    record = []
    cases = build_balanced_cases(project, record)
    return (project, cases, record, default_critical(project),
            {p.case: p for p in default_envelope(project).vn})


@functools.lru_cache(maxsize=None)
def _deck(name, system=UnitSystem.IMPERIAL):
    project, cases, record, _, _ = _run(name)
    return lra_model_bdf(project, system=system, cases=cases, skipped=record)


def _select_total(name, label):
    """SELECT's own total tail load for an h-tail condition."""
    return next(c for c in _run(name)[3].conditions
                if c.component == "htail" and c.label == label).loads[0].value


def _tail_node_fz(name):
    """``{case id + hand: sum of FORCE fz on the h-tail's own grids}``, off the
    deck's text -- not off the load set that wrote it."""
    model = build_lra_model(_run(name)[0])
    tail = {n.gid for n in model.members["htail"]}
    text, label_of, sums = _deck(name), {}, {}
    sid = None
    for line in text.splitlines():
        if line.startswith("SUBCASE "):
            sid = int(line.split()[1])
        elif line.strip().startswith("LABEL =") and sid is not None:
            label_of[sid] = line.split("=")[1].strip()
        elif line.startswith("FORCE,"):
            f = [x.strip() for x in line.split(",")]
            if int(f[2]) in tail:
                sums.setdefault(int(f[1]), []).append(float(f[4]) * float(f[7]))
    return {label_of[s]: math.fsum(v) for s, v in sums.items()}


def _tail_inertia_fz(name, case):
    """The case's fz on the h-tail member that is not air load: the tail's mass."""
    members = build_lra_model(_run(name)[0]).members
    return math.fsum(ld.fz for ld in case.loads
                     if ld.source != "htail-air" and _member_key(ld, members) == "htail")


@pytest.mark.parametrize("name", _TAILED)
def test_the_deck_s_tail_load_is_select_s(name):
    """G-88.1 and G-88.8. What the tail's grids carry in the deck, less the
    tail's own inertia, is SELECT's total -- the member ssize sizes on sees it."""
    on_grids = _tail_node_fz(name)
    checked = 0
    for case in _run(name)[1]:
        if not is_symmetric_htail(case):
            continue
        air = on_grids[case.case_ref.case_id] - _tail_inertia_fz(name, case)
        assert air == pytest.approx(_select_total(name, case.label), rel=1e-3), case.label
        checked += 1
    # Flaps-retracted: balancing, unchecked, checked and gust, up and down.
    assert checked >= 8


@pytest.mark.parametrize("name", _TAILED)
def test_the_tail_is_loaded_both_ways_to_its_critical_load(name):
    """The defect itself: the deck reaches SELECT's largest up and down tail load
    (or, on ``baron_58``, its substitute's: 2.5 % short, stated)."""
    _, cases, _, critical, _ = _run(name)
    want = [c.loads[0].value for c in critical.conditions
            if c.component == "htail" and family_label(c.label) != "UNSYMMETRICAL"
            and not c.label.endswith("EXTENDED")]
    got = [math.fsum(ld.fz for ld in c.loads if ld.source in ("htail-air", "tail-air"))
           for c in cases]
    assert max(got) == pytest.approx(max(want), rel=1e-6)
    if name == "baron_58":
        assert min(got) == pytest.approx(-4464.0, abs=1.0)      # against -4,582 lb
    else:
        assert min(got) == pytest.approx(min(want), rel=1e-6)


def _pitch_ratio(case, stated):
    """The closure's pitching moment over SELECT's unbalanced one."""
    return abs(case.residual_my) / abs(stated)


def _unchecked(name):
    for case in _run(name)[1]:
        if is_symmetric_htail(case) and family_label(case.label).startswith("UNCHECKED"):
            cond = next(c for c in _run(name)[3].conditions
                        if c.component == "htail" and c.label == case.label)
            yield case, next(v.value for v in cond.loads
                             if v.label == "Unbalanced moment about CG")


@pytest.mark.parametrize("name", _TAILED)
def test_the_unchecked_closure_is_the_moment_select_found(name):
    """G-88.2. Two routes to one number: SELECT multiplies the elevator increment
    by its arm; the closure sums every load of the assembled airplane."""
    pairs = list(_unchecked(name))
    assert len(pairs) >= 2
    for case, stated in pairs:
        assert 0.97 <= _pitch_ratio(case, stated) <= 1.01, case.label


def test_the_trim_load_in_its_place_fails_both_gates():
    """G-88.10. The defect put back: the same case with the V-n point's trim load."""
    project, _, _, _, vn = _run("ga6_normal")
    cgs = {c.name: c for c in flight_cases(project)}
    loadings = {ld.name: ld for ld in derive_case_loadings(project)}
    for case, stated in _unchecked("ga6_normal"):
        point = vn[case.vn_case]
        wrong = assemble(project, case.label, point, loadings[point.cg], cgs[point.cg])
        assert _pitch_ratio(wrong, stated) < 0.1
        assert abs(point.lt) < 0.5 * abs(_select_total("ga6_normal", case.label))


@pytest.mark.parametrize("name", _ALL)
def test_every_tail_and_fuselage_condition_is_accounted_for_truly(name):
    """G-88.4: a case, a named covering case, a substitute, or a true reason."""
    _, cases, record, critical, vn = _run(name)
    built = {(c.case_ref.component, c.label) for c in cases if c.case_ref}
    ids = {c.case_ref.case_id.rstrip("LR") for c in cases if c.case_ref}
    entries = {(s.component, s.label): s for s in record}
    derivable = {ld.name for ld in derive_case_loadings(_run(name)[0]) if ld.derivable}
    flapped = flaps_by_config_name(_run(name)[0])
    for cond in critical.conditions:
        if cond.component not in ("htail", "fuselage"):
            continue
        key = (cond.component, cond.label)
        assert (key in built) != (key in entries), key
        if key in built:
            continue
        entry, on = entries[key], vn[cond.case].cg in derivable
        text = entry.text()
        if entry.code == "same-condition":
            twin = next(c for c in cases if f"= {c.case_ref.case_id} {c.label}," in text)
            assert twin.vn_case == cond.case and not twin.hand
        elif entry.code == "substituted":
            assert not on
            # The case named last before the loading is one the deck solves.
            named = text.split(" -> ")[1].split(" on '")[0].replace(",", "").split()
            assert (named[3] if "which" in named else named[0]) in ids, text
        elif entry.code == "flaps-extended":
            assert " lb" in text and (cond.label.endswith("EXTENDED") or flapped[vn[cond.case].config])
        else:
            assert entry.code == "loading-not-derivable" and not on, text


def test_no_reason_says_the_trim_load_covers_a_tail_condition():
    for name in _ALL:
        assert "already in every balanced" not in " ".join(skipped_condition_lines(_run(name)[2]))


@pytest.mark.parametrize("name", _ALL)
def test_a_mapped_fuselage_condition_has_its_covering_case_s_loads(name):
    """G-88.6: assembled anyway, load by load."""
    project, cases, record, _, vn = _run(name)
    cgs = {c.name: c for c in flight_cases(project)}
    loadings = {ld.name: ld for ld in derive_case_loadings(project)}
    mapped = [s for s in record if s.code == "same-condition"]
    assert mapped
    for entry in mapped:
        point = vn[entry.case]
        twin = next(c for c in cases if f"= {c.case_ref.case_id} {c.label}," in entry.text())
        again = assemble(project, entry.label, point, loadings[point.cg], cgs[point.cg])
        assert again.loads == twin.loads, entry.label


def test_the_new_cases_follow_every_earlier_flight_case():
    """D-88.8: nothing that shipped before moved, in order or in id."""
    for name in _ALL:
        flight = [c for c in _run(name)[1] if c.case_ref.component in ("wing", "htail", "vtail", "fuselage")
                  and not c.label.startswith("ONE ENGINE OUT")]
        new = [is_symmetric_htail(c) or is_fuselage_condition(c) or is_substitute(c.label)
               or c.label in FLAPS_DOWN_SLOTS for c in flight]
        assert new == sorted(new), name


def test_the_baron_s_substitutes_are_the_worst_derivable_conditions():
    """G-88.7, note 88 §3: which conditions, at which V-n point, how far short."""
    _, cases, _, critical, vn = _run("baron_58")
    subs = {c.label: c for c in critical.conditions if is_substitute(c.label)}
    want = {("htail", "UNCHECKED MAN DN"): (74, "mzfw aft", -4464),
            ("htail", "GUST DN RETRACTED"): (155, "fwd gross", -2302),
            ("htail", "BAL DN RETRACTED"): (192, "mzfw aft", -612)}
    for (_, label), (case, cg, lt) in want.items():
        c = subs[substitute_label(label)]
        assert (c.case, vn[c.case].cg) == (case, cg)
        assert c.loads[0].value == pytest.approx(lt, abs=1.0)
        assert f"SUBSTITUTE for {label}, whose" in c.note
    assert vn[subs["PNZ SUBSTITUTE"].case].nz == pytest.approx(4.204, abs=5e-4)
    # Never worse than what it stands in for, by construction of the search.
    originals = {(c.component, c.label): c for c in critical.conditions}
    for label, c in subs.items():
        if c.component == "htail":
            assert abs(c.loads[0].value) < abs(
                originals["htail", substituted_label(label)].loads[0].value)
    # GREATEST NZ's power-off substitute is another case's point; its power-on one, at
    # `full fuel aft` since #111, is its own.
    assert {c.label for c in cases if is_substitute(c.label)} == {
        label for label in subs if label != "GREATEST NZ SUBSTITUTE"}


def test_a_project_whose_loadings_all_derive_has_no_substitute():
    for name in ("ga6_normal", "atr42_300", "concept_regional_jet"):
        assert not [c for c in _run(name)[3].conditions if is_substitute(c.label)], name


def test_a_substitute_s_id_is_in_its_own_band():
    """D-88.6: the wing one through ``wing_case_ref`` too, not a hand-authored id."""
    from sloads.modules.wing_inertia import resolve_wing_cases, wing_case_ref

    project = _run("baron_58")[0]
    refs = [(c.component, c.label, c.case_ref.case_id) for c in _run("baron_58")[3].conditions
            if is_substitute(c.label)]
    # Its entered case list is a filter (D-63.7) and names no PNZ; without it
    # every slot runs, and so does each slot's substitute.
    wing = resolve_wing_cases(project, replace(project.wing_mass, cases=[]))
    assert not [c for c in resolve_wing_cases(project, project.wing_mass) if is_substitute(c.name)]
    refs += [("wing", c.name, wing_case_ref(project, i, c).case_id)
             for i, c in enumerate(wing) if is_substitute(c.name)]
    assert sum(r[0] == "wing" for r in refs) == 4          # PNZ and PNZ-P, by both routes
    for component, label, case_id in refs:
        band = SUBSTITUTE_BANDS[component][is_power_on(label)]
        assert band <= int(case_id.split("-")[1]) <= band_last(component, band), case_id


def test_a_flaps_extended_condition_says_nothing_covers_it():
    """D-88.7, on a set that names one for a wing with no landing section data."""
    project, _, _, critical, _ = _run("clean")
    cond = next(c for c in critical.conditions if c.label == "BAL DN RETRACTED")
    with_flaps = replace(critical, conditions=[
        *critical.conditions, replace(cond, label="BAL DN EXTENDED")])
    envelope = replace(default_envelope(project), critical=with_flaps)
    record = []
    build_balanced_cases(replace(project, envelope=envelope), record)
    entry = next(s for s in record if s.label == "BAL DN EXTENDED")
    assert entry.code == "flaps-extended" and "NO case of this deck covers it" in entry.reason
    assert entry.text().endswith("-- tail load -613 lb")
    assert entry.text(UnitSystem.SI).endswith(" N") and "lb" not in entry.text(UnitSystem.SI)


def test_a_fuselage_condition_at_a_flaps_down_point_is_not_paired_with_a_clean_wing():
    """D-88.7 off the examples: SELECT searches the flaps-down points too."""
    project, _, _, critical, vn = _run("clean")
    cond = next(c for c in critical.conditions if c.label == "AFT DOWN BENDING")
    envelope = replace(default_envelope(project), critical=critical, vn=[
        replace(p, config="FLAPS") if p.case == cond.case else p for p in vn.values()])
    aero = replace(project.aero_coeffs, flaps_down=replace(project.aero_coeffs.cruise, name="FLAPS"))
    record = []
    cases = build_balanced_cases(replace(project, envelope=envelope, aero_coeffs=aero), record)
    entry = next(s for s in record if s.label == cond.label)
    assert entry.code == "flaps-extended" and " lb" in entry.text()
    assert cond.label not in {c.label for c in cases}


def test_a_substitute_never_stands_on_a_flaps_down_point():
    project, _, _, critical, vn = _run("baron_58")
    alt = next(c for c in critical.conditions if c.label == "AFT DOWN BENDING SUBSTITUTE")
    aero = replace(project.aero_coeffs, flaps_down=replace(project.aero_coeffs.cruise, name="FLAPS"))
    env = replace(default_envelope(project), vn=[
        replace(p, config="FLAPS") if p.case == alt.case else p for p in vn.values()])
    again = substitute_conditions(replace(project, aero_coeffs=aero), env,
                                  [c for c in critical.conditions if not is_substitute(c.label)])
    other = next(c for c in again if c.label == alt.label)
    assert other.case != alt.case


def test_a_condition_past_the_substitute_band_says_so():
    """Five wing ids a power state for the flaps-up slots: ``ga6_normal`` losing CG1
    loses six of them. The flaps-down slots have places of their own (#495)."""
    project = io.load_project(os.path.join(_EXAMPLES, "ga6_normal.project.json"))
    cg = next(c for c in project.weight.cg_cases if c.name == "CG1")
    cg.loading, cg.xcg = None, cg.xcg - 12.0
    record = []
    cases = build_balanced_cases(project, record)
    codes = {s.label: s.code for s in record if s.component == "wing"}
    flaps_down = {label: codes.pop(label) for label in list(codes) if label in FLAPS_DOWN_SLOTS}
    assert sum(code == "substituted" for code in codes.values()) == 5
    assert codes["NHAA"] == "substitute-band-full"
    assert flaps_down == {"FDUP": "substituted", "FDTN": "same-point", "FDAF": "substituted"}
    assert sorted(c.case_ref.case_id.rstrip("LR") for c in cases
                  if c.case_ref.component == "wing" and is_substitute(c.label)
                  and c.hand != "L") == [f"W-3{i}" for i in range(5)] + ["W-76", "W-79"]


def test_a_condition_no_search_names_is_not_blamed_on_the_band():
    """Both reasons on one set: the band full, and no candidate at all."""
    project = io.load_project(os.path.join(_EXAMPLES, "ga6_normal.project.json"))
    for cg in project.weight.cg_cases:
        if cg.name in ("CG2", "CG4"):
            cg.loading, cg.xcg = None, cg.xcg - 6.0
    record = []
    build_balanced_cases(project, record)
    assert next(s.code for s in record if s.label == "NNZ") == "loading-not-derivable"
    assert "substitute-band-full" in {s.code for s in record}


def test_the_report_and_the_index_state_the_substitutes():
    """D-88.5: both loads, both loadings and the difference, on both surfaces."""
    from sloads.models.report import default_spec
    from sloads.report.oracle_content import build_oracle_document
    from sloads.report.oracle_latex import render_oracle_document

    doc = build_oracle_document(_run("baron_58")[0], default_spec())
    index = next(f.content for f in doc.data if f.name == "data/case_index.csv")
    stated = " ".join(index.replace("\n#", " ").split())
    assert ("HT-03 UNCHECKED MAN DN: substitute HT-62 on 'mzfw aft' in place of "
            "'fwd regardless', tail load -4464 lb against -4579 lb, difference 114") in stated
    # F-33 is not a deck case: the wing case at its point carries it.
    assert "F-33, which is W-02 PLAA, on 'mzfw fwd'" in stated
    tex = render_oracle_document(doc)
    assert "F-33 (the deck's W-02 PLAA)" in tex
    assert tex.count("Substitute conditions") >= 3          # wing, fuselage, h-tail
    assert "stands in for the" in tex


def test_the_deck_states_the_limits_and_follows_its_units():
    """Note 88 §6, in the deck that ships; loads in the deck's own system."""
    flat = " ".join(_deck("baron_58").replace("\n$", " ").split())
    assert CHECKED_INERTIA_NOTE not in flat                  # one inertia since #487
    rods = " ".join(_deck("ga6_normal").replace("\n$", " ").split())
    assert rods.count(CHECKED_INERTIA_NOTE) == 2            # the rod basis still has two
    assert "SELECT, found by a different method" not in flat
    assert "a balancing condition's tail load is SELECT's" in flat
    assert "SUBSTITUTE for UNCHECKED MAN DN, a critical condition" in flat
    si = _deck("baron_58", UnitSystem.SI)
    block = si[si.index("CONDITIONS NOT ASSEMBLED"):]
    assert "against -20367 N, difference 509 N" in " ".join(block.replace("\n$", " ").split())   # -4,579 lb in N
    assert " lb" not in block.split("LANDLOAD")[0]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
