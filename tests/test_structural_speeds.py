"""Validate STRSPEED against the FAR 23 LOADS manual, Appendix A.

The 6-place single's structural speeds and load factors are printed in the
Appendix A V-n / geometry table: VA 121.3, VC 170, VD 212.5, VF 105.5 (KEAS);
limit load factor +3.8 / -1.52; and MC 0.323 / MD 0.403 at the 12000 ft shoulder
altitude. The maneuver speed VA = VS*sqrt(n) and flap speed VF = 1.8*VSF are
computed from the (input) clean/flap stall speeds, so they validate the equations
rather than echoing inputs; VC is chosen and VD is its 1.25 floor.

Per Decision 3 the figures are matched within ±0.1%; the wing area (read from the
WINGGEOM geometry slice, 2*13257/144 = 184.1 ft^2) is g-independent.

**Every assertion in this file holds at ``TOL`` unless its own line says why it
cannot (#175, review R-4).** A tolerance loosened without a stated reason reads,
to the next author, as the accuracy the method has -- and the reason is never
recoverable afterwards, because a passing assertion records no margin. Where the
manual prints fewer digits than ±0.1% resolves (MC/MD, 3 decimals => ±0.15%),
the honest statement is agreement *to the printed precision*, asserted by
rounding rather than by a wider band: it is both tighter than the band it
replaces and self-explaining.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import value_of

from sloads import AeroCoefficientsInput, Project, StructuralSpeedsInput, io
from sloads.constants import (
    cruise_speed_coefficient,
    dive_ratio_coefficient,
)
from sloads.modules import structural_speeds as calc
from sloads.units import UnitSystem

TOL = 1e-3  # ±0.1% relative


def _project_clmax(name, clmax_clean, clmax_flap):
    """A Project carrying only the CLmax (stall-speed source) on aero_coeffs -- the
    minimum STRSPEED needs to derive VS/VSF (M1-1b)."""
    return Project(name=name, aero_coeffs=AeroCoefficientsInput(
        clmax_clean=clmax_clean, clmax_flap=clmax_flap))

_EXAMPLE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples",
    "ga6_normal.project.json",
)


def results():
    project = io.load_project(_EXAMPLE)
    return calc.design_speeds(project, project.speeds)


def test_maneuver_load_factors():
    # W = 3400, normal: n = 2.1 + 24000/13400 = 3.891 -> capped 3.8; n_neg = -1.52.
    r = results()
    assert math.isclose(value_of(r, "limit_positive_load_factor"), 3.8, rel_tol=TOL)
    assert math.isclose(value_of(r, "limit_negative_load_factor"), -1.52, rel_tol=TOL)
    # 184.125 is the manual's hand figure (2*13257/144); WINGGEOM's polygon area is
    # 184.157, so the two targets differ by 1.7e-4 -- inside TOL, not outside it.
    assert math.isclose(value_of(r, "wing_loading_w_s"), 3400 / 184.125, rel_tol=TOL)


def test_design_speeds_match_manual():
    # Appendix A: VA 121.3, VC 170, VD 212.5, VF 105.5 (KEAS).
    r = results()
    assert math.isclose(value_of(r, "maneuver_speed_va"), 121.3, rel_tol=TOL)
    assert math.isclose(value_of(r, "cruise_speed_vc"), 170, rel_tol=TOL)
    assert math.isclose(value_of(r, "dive_speed_vd"), 212.5, rel_tol=TOL)
    assert math.isclose(value_of(r, "flap_speed_vf"), 105.5, rel_tol=TOL)


def test_vd_floor_no_chosen_speeds():
    # Appendix A p158, Cat N, no chosen speeds: FAR 23.335(b) requires
    # VD >= max(K_d*VCmin, 1.25*VC). Here K_d*VCmin = 1.40*141.8 = 198.53 kt
    # governs over 1.25*VCmin = 177.26. (Pre-fix code returned 177.26 -- 10.7%
    # non-conservative; STRSPEED.BAS V2DMIN=K2*V1CMIN, lines 380/390.)
    inp = StructuralSpeedsInput(category="N", weight_lb=3400, wing_area_sqft=184.125,
                                vh_kt=190)
    r = calc.design_speeds(_project_clmax("n", 1.4068, 1.5857), inp)
    assert math.isclose(value_of(r, "dive_speed_vd"), 198.53, rel_tol=TOL)          # p158
    assert math.isclose(value_of(r, "minimum_dive_vd_min"), 198.53, rel_tol=TOL)


def test_minimum_cruise_speed():
    # K_c = 33 (W/S = 18.47 < 20); VC(min) = 33*sqrt(18.47) = 141.8 kt.
    r = results()
    assert math.isclose(value_of(r, "minimum_cruise_vc_min"), 141.8, rel_tol=TOL)


def test_cruise_and_dive_mach_at_shoulder():
    # At 12000 ft: MC 0.323, MD 0.403 -- printed to three decimals, so the print
    # resolves only +/-0.0005 (+/-0.15% at MC) and TOL is finer than the oracle.
    # Asserted as agreement to that printed precision, which is the strongest
    # statement the figures support: computed 0.322643 / 0.403303 (#175, R-4).
    r = results()
    assert round(value_of(r, "cruise_mach_mc"), 3) == 0.323
    assert round(value_of(r, "dive_mach_md"), 3) == 0.403


def test_utility_and_acrobatic_caps():
    # Category caps: utility 4.4, acrobatic 6.0; negative -0.4n / -0.5n.
    base = dict(weight_lb=3400, wing_area_sqft=184.125, chosen_vc=170, chosen_vd=212.5)
    u = calc.design_speeds(_project_clmax("u", 1.4068, 1.5857),
                           StructuralSpeedsInput(category="U", **base))
    a = calc.design_speeds(_project_clmax("a", 1.4068, 1.5857),
                           StructuralSpeedsInput(category="A", **base))
    assert math.isclose(value_of(u, "limit_positive_load_factor"), 4.4, rel_tol=TOL)
    assert math.isclose(value_of(u, "limit_negative_load_factor"), -0.4 * 4.4, rel_tol=TOL)
    assert math.isclose(value_of(a, "limit_positive_load_factor"), 6.0, rel_tol=TOL)
    assert math.isclose(value_of(a, "limit_negative_load_factor"), -0.5 * 6.0, rel_tol=TOL)


def test_concept_bypasses_cap():
    # Category C (concept): the user's n / n_neg are used verbatim, with no
    # FAR 23.337 formula or cap -- even above the 12,500 lb GA band.
    inp = StructuralSpeedsInput(category="C", weight_lb=18000, wing_area_sqft=280,
                                chosen_vc=250, chosen_vd=312.5,
                                chosen_n=4.0, chosen_nneg=-2.0)
    r = calc.design_speeds(_project_clmax("c", 2.101, 2.821), inp)
    assert value_of(r, "limit_positive_load_factor") == 4.0
    assert value_of(r, "limit_negative_load_factor") == -2.0


def test_concept_requires_explicit_load_factors():
    # Concept mode without chosen_n/chosen_nneg is an error (there is no FAR floor
    # to fall back on).
    inp = StructuralSpeedsInput(category="C", weight_lb=18000, wing_area_sqft=280,
                                chosen_vc=250, chosen_vd=312.5)
    raised = False
    try:
        calc.design_speeds(_project_clmax("c", 2.101, 2.821), inp)
    except ValueError:
        raised = True
    assert raised


def test_speed_coefficients_clamp_at_wing_loading_100():
    # FAR 23.335 tabulates Kc/Kd only to W/S = 100 (28.6 / 1.35). Past 100 the
    # coefficients HOLD at those endpoints; prior code kept extrapolating the taper
    # (non-conservative for the heavy-concept band). M1-6 (review T9).
    for cat in ("N", "U", "A"):
        # Continuous at the boundary: the taper reaches the endpoint exactly at 100.
        assert math.isclose(cruise_speed_coefficient(cat, 100.0), 28.6, rel_tol=TOL)
        assert math.isclose(dive_ratio_coefficient(cat, 100.0), 1.35, rel_tol=TOL)
        # Clamped (not extrapolated below the endpoint) well past 100.
        assert cruise_speed_coefficient(cat, 180.0) == cruise_speed_coefficient(cat, 100.0)
        assert dive_ratio_coefficient(cat, 180.0) == dive_ratio_coefficient(cat, 100.0)
        assert math.isclose(cruise_speed_coefficient(cat, 180.0), 28.6, rel_tol=TOL)
        assert math.isclose(dive_ratio_coefficient(cat, 180.0), 1.35, rel_tol=TOL)


def test_out_of_band_note_above_wing_loading_100():
    # A concept with W/S > 100 gets an OUT-OF-BAND note on the design-speeds
    # condition; a GA aircraft (W/S ~ 20) does not. M1-6 (review T9).
    inp = StructuralSpeedsInput(category="C", weight_lb=40000, wing_area_sqft=280,
                                chosen_vc=300, chosen_vd=375,
                                chosen_n=4.0, chosen_nneg=-2.0)
    r = calc.design_speeds(_project_clmax("c", 2.101, 2.821), inp)
    speeds = next(c for c in r if c.title == "Structural design speeds")
    assert "OUT-OF-BAND" in speeds.note

    ga = next(c for c in results() if c.title == "Structural design speeds")
    assert ga.note == ""


def test_operational_placards_ga6():
    # Preliminary Subpart-G placards derived from the GA6 design speeds (M2-10).
    # VD 212.5, VC 170, VF 105.5, MC 0.3226, MD 0.4033 (Appendix A) =>
    # VNE = 0.9*VD = 191.25; VNO = min(VC, 0.89*VNE) = min(170, 170.21) = 170;
    # MNE = 0.9*MD = 0.363; VMO = VC = 170; MMO = MC; VFE = VF (14 CFR 23.1505/
    # 23.1511; Ref 1 p47; reference/14CFR_operating_limitations.md).
    project = io.load_project(_EXAMPLE)
    ds = calc.design_speed_values(project, project.speeds)
    p = calc.operational_placards(ds)
    assert math.isclose(p.vne, 0.9 * 212.5, rel_tol=TOL)
    assert math.isclose(p.vno, 170.0, rel_tol=TOL)
    assert math.isclose(p.vfe, ds.vf, rel_tol=TOL)
    assert math.isclose(p.mne, 0.9 * 0.4033, rel_tol=TOL)
    assert math.isclose(p.vmo, 170.0, rel_tol=TOL)
    assert math.isclose(p.mmo, ds.mc, rel_tol=TOL)


def test_operational_implications_shows_both_families():
    # The advisory condition always lists both placard families (M2-10 decision).
    project = io.load_project(_EXAMPLE)
    op = calc.operational_implications(project, project.speeds)
    placards = op[0]
    labels = [v.label for v in placards.values]
    assert any("VNE" in la for la in labels) and any("VNO" in la for la in labels)
    assert any("VMO" in la for la in labels) and any("MMO" in la for la in labels)
    assert any("VFE" in la for la in labels)
    # Advisory caption present; no targets set -> only the placard condition.
    assert "certification" in placards.note.lower()
    assert len(op) == 1


def test_operational_target_feasible_and_infeasible():
    # A target VNE achievable by the design speeds is feasible; one above 0.9*VD is not.
    project = io.load_project(_EXAMPLE)
    ds = calc.design_speed_values(project, project.speeds)  # VD 212.5 -> VNE cap 191.25
    inp = project.speeds
    inp.target_vne = 180.0                    # needs VD >= 200 (<= 212.5) -> feasible
    checks = calc.operational_target_checks(inp, ds)
    vne_check = next(c for c in checks if c.target_label == "VNE")
    assert vne_check.driver_label == "VD"
    assert math.isclose(vne_check.required, 180.0 / 0.9, rel_tol=TOL)
    assert vne_check.feasible

    inp.target_vne = 200.0                    # needs VD >= 222.2 (> 212.5) -> infeasible
    checks = calc.operational_target_checks(inp, ds)
    assert not next(c for c in checks if c.target_label == "VNE").feasible
    # The feasibility condition is emitted with an INFEASIBLE note.
    op = calc.operational_implications(project, inp)
    feas = next(c for c in op if c.title.startswith("Operational-target"))
    assert "INFEASIBLE" in feas.note


def test_operational_target_mmo_margin():
    """A turbine target MMO requires MD >= MMO + the *resolved* Mach margin.

    That margin was a hardcoded 0.05 in the ladder until F25-2; it is now
    ``resolve_mach_margin``'s answer, so the ladder and the dive-speed resolution
    can never disagree about one project's margin. The default is 0.07
    (25.335(b)(2) since Amdt 25-91; 23.335(b)(4)(iii) for commuter).
    """
    project = io.load_project(_EXAMPLE)
    ds = calc.design_speed_values(project, project.speeds)  # MD ~ 0.4033
    inp = project.speeds
    inp.target_mmo = 0.40                      # needs MD >= 0.47 (> 0.4033) -> infeasible
    check = next(c for c in calc.operational_target_checks(inp, ds) if c.target_label == "MMO")
    assert math.isclose(check.required, 0.47, rel_tol=TOL)
    assert not check.feasible


def test_operational_target_mmo_margin_follows_a_declared_margin():
    """A project that declared a reduced margin gets the ladder checked against
    *that* margin -- one authority, not two."""
    project = io.load_project(_EXAMPLE)
    inp = project.speeds
    inp.target_mmo = 0.40
    inp.mach_margin_min = 0.06
    inp.mach_margin_basis = "HSPF credited per 25.335(b)(2)"
    ds = calc.design_speed_values(project, inp)
    check = next(c for c in calc.operational_target_checks(inp, ds) if c.target_label == "MMO")
    assert math.isclose(check.required, 0.46, rel_tol=TOL)


def test_run_requires_speeds():
    raised = False
    try:
        calc.run(Project(name="empty"))
    except ValueError:
        raised = True
    assert raised


# --------------------------------------------------------------------------- #
# F25-2 -- the 25.335(b) Mach-margin dive-speed route
# --------------------------------------------------------------------------- #
# All numbers below are for examples/concept_regional_jet.project.json: VC 310 kt,
# shoulder 24,000 ft, where sqrt(sigma)*a = 411.19 kt per unit Mach, so
# MC = 310/411.19 = 0.75384 and MD = VD/411.19. The margins that follow:
#   VD 350    -> MD 0.85112, margin +0.09728   (the fixture's own intent)
#   VD 338.79 -> MD 0.82384, margin +0.07000   (exactly the default)
#   VD 335    -> MD 0.81471, margin +0.06087   (reduced band, needs a basis)
# Under the speed-ratio route the same fixture is forced to VD = 1.25*310 = 387.5,
# MD 0.94231, margin +0.18847 -- the defect F25-2 fixes.
_RJ = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "concept_regional_jet.project.json",
)


def _rj(**overrides):
    """The RJ fixture forced onto the Mach-margin route, with field overrides."""
    from sloads import VdBasis

    project = io.load_project(_RJ)
    project.speeds.vd_basis = VdBasis.MACH_MARGIN
    for k, v in overrides.items():
        setattr(project.speeds, k, v)
    return project


def test_margin_route_honours_a_compliant_chosen_vd():
    """The defect case. The fixture's own VD 350 clears 0.07 M and must survive;
    before F25-2 it was silently overridden to 1.25*VC = 387.5 kt, inflating every
    dive-speed load case."""
    ds = calc.design_speed_values(*(lambda p: (p, p.speeds))(_rj()))
    assert math.isclose(ds.vd, 350.0, rel_tol=TOL)
    assert math.isclose(ds.md, 0.85112, rel_tol=TOL)
    assert math.isclose(ds.mach_margin, 0.09728, rel_tol=TOL)
    assert ds.mach_margin_required == calc.MACH_MARGIN_DEFAULT
    assert not ds.mach_margin_reduced
    # And the route it did NOT take is still reported, so the difference is auditable.
    assert math.isclose(ds.vd_ratio_floor, 387.5, rel_tol=TOL)


def test_margin_route_raises_a_short_chosen_vd():
    """The 0.05 floor constrains what may be *declared*; a chosen VD that falls
    short of the requirement is raised, like every other design-speed minimum."""
    p = _rj(chosen_vd=320.0)
    ds = calc.design_speed_values(p, p.speeds)
    assert math.isclose(ds.vd, 338.79, rel_tol=TOL)
    assert math.isclose(ds.mach_margin, calc.MACH_MARGIN_DEFAULT, rel_tol=1e-6)


def test_reduced_margin_needs_a_written_basis():
    p = _rj(chosen_vd=335.0, mach_margin_min=0.06)
    try:
        calc.design_speed_values(p, p.speeds)
    except ValueError as exc:
        assert "rational" in str(exc).lower()
    else:
        raise AssertionError("a sub-0.07 margin with no basis must be refused")


def test_reduced_margin_with_a_basis_is_accepted_and_flagged():
    p = _rj(chosen_vd=335.0, mach_margin_min=0.06,
            mach_margin_basis="HSPF credited per 25.335(b)(2)")
    ds = calc.design_speed_values(p, p.speeds)
    assert math.isclose(ds.vd, 335.0, rel_tol=TOL)
    assert ds.mach_margin_reduced, "a reduced margin must be flagged, never silent"
    note = calc.design_speeds(p, p.speeds)[1].note
    assert "REDUCED MARGIN" in note
    assert "certification risk" in note
    assert "HSPF" in note, "the user's own basis text belongs in the record"


def test_a_margin_below_the_absolute_floor_is_refused():
    """0.05 M is 25.335(b)(2)'s 'in any case' floor -- not an input, at any price."""
    p = _rj(mach_margin_min=0.04, mach_margin_basis="we would really like to")
    try:
        calc.design_speed_values(p, p.speeds)
    except ValueError as exc:
        assert "floor" in str(exc).lower()
    else:
        raise AssertionError("a margin below 0.05 M must be refused")


def test_margin_policy_table():
    """:func:`resolve_mach_margin` is the single authority; this is its contract."""
    def margin(**kw):
        return calc.resolve_mach_margin(StructuralSpeedsInput(**kw))

    assert margin().required == calc.MACH_MARGIN_DEFAULT
    assert not margin().reduced
    assert margin(mach_margin_min=0.10).required == 0.10
    assert not margin(mach_margin_min=0.10).reduced
    assert margin(mach_margin_min=0.06, mach_margin_basis="HSPF").reduced
    for bad in (dict(mach_margin_min=0.06), dict(mach_margin_min=0.049),
                dict(mach_margin_min=0.0)):
        try:
            margin(**bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{bad} should not resolve")


def test_margin_route_is_part25_basis_only():
    """Design note 80 D-80.8: the 25.335(b) Mach-margin route is read on the
    basis, not the category. On Part 23 it is refused by the field's name, so
    the Appendix A oracles stay locked."""
    from sloads import CertificationBasis

    p = _rj()
    p.certification_basis = CertificationBasis.PART23
    try:
        calc.design_speed_values(p, p.speeds)
    except ValueError as exc:
        assert "certification_basis part25" in str(exc)
    else:
        raise AssertionError("the margin route must be refused on the Part 23 basis")


def test_margin_route_needs_a_shoulder_altitude_and_a_chosen_vd():
    for kw in (dict(shoulder_altitude_ft=0.0), dict(chosen_vd=None)):
        p = _rj(**kw)
        try:
            calc.design_speed_values(p, p.speeds)
        except ValueError:
            pass
        else:
            raise AssertionError(f"the margin route must refuse {kw}")


def test_margin_route_always_says_the_upset_term_is_missing():
    """25.335(b) wants the GREATER of the Mach margin and the (b)(1) upset-criterion
    speed increase. Only the Mach term exists here, so a clean margin is not a
    sufficiency demonstration and the output must never imply that it is."""
    p = _rj()
    note = calc.design_speeds(p, p.speeds)[1].note
    assert "NOT A SUFFICIENCY DEMONSTRATION" in note
    assert "upset" in note


def test_speed_ratio_route_reproduces_todays_numbers_on_every_example():
    """The reduction invariant: F25-2 must not move one number in any project that
    did not ask for the new route.

    Values read off the pre-F25-2 build (commit 5c7809b) and frozen here to full
    precision, so this is a real before/after comparison rather than a restatement
    of what the code now does. (VA/VF re-pinned 2026-08-17 when the dynamic
    pressure went from ``V^2/295`` to the exact ``V^2/295.237`` -- issue #26,
    register line in ``02_approved_corrections.md``; VD/VC do not depend on q.)
    VD/VC/VA/VF together cover every branch of the speed resolution. (Until
    #264, ``cessna_210`` also exercised the branch where the K_d*VCmin term
    governs VD (214.53) rather than the 1.25*VC floor (208.75); no surviving
    fixture rides that branch, which the unit tests of
    ``design_speed_values`` still cover.)
    """
    import glob

    frozen = {                       # name: (vd, vc, va, vf)
        # atr42_300 (#444, the one ATR fixture): VC 250 and VD 312.5 entered
        # (240 / 300 on the former build); VA = VS * sqrt(n) with n 2.61
        # (160.425 at n 2.5, the ratio sqrt(2.61 / 2.5)); VF 150 is
        # chosen since #491 (the flap limit speed; 145.859 computed).
        "atr42_300": (312.5, 250.0, 163.9166554788422, 150.0),
        "concept_heavy": (312.5, 250.0, 189.338480, 147.085572),
        "concept_regional_jet": (387.5, 310.0, 187.071106, 169.649611),
        # VA/VF re-pinned 2026-08-30 (register line in 02_approved_corrections):
        # both scale with sqrt(W/S), and the wing area moves 0.019 % under
        # closed-form planform integration -- VA 121.352521 -> 121.340758
        # (-0.0097 %), VF 105.544396 -> 105.534165. VC and VD are entered.
        "ga6_normal": (212.5, 170.0, 121.34075796089789, 105.53416467978909),
    }
    seen = set()
    for path in sorted(glob.glob(os.path.join(os.path.dirname(_RJ), "*.project.json"))):
        name = os.path.basename(path).replace(".project.json", "")
        project = io.load_project(path)
        if project.speeds is None or name not in frozen:
            continue
        # The RJ fixture ships on the margin route (F25-2 step 7); the invariant is
        # about the speed-ratio route, so force it back for the comparison.
        from sloads import VdBasis

        project.speeds.vd_basis = VdBasis.SPEED_RATIO
        ds = calc.design_speed_values(project, project.speeds)
        vd, vc, va, vf = frozen[name]
        assert math.isclose(ds.vd, vd, rel_tol=1e-6), f"{name} VD"
        assert math.isclose(ds.vc, vc, rel_tol=1e-6), f"{name} VC"
        assert math.isclose(ds.va, va, rel_tol=1e-6), f"{name} VA"
        assert math.isclose(ds.vf, vf, rel_tol=1e-6), f"{name} VF"
        seen.add(name)
    assert seen == set(frozen), f"a frozen example vanished: {set(frozen) - seen}"


def test_vb_is_input_only_and_checked_for_ordering():
    """D-5: VB is accepted and its 25.335(a) ordering checked; the +1.32*U_ref term
    needs the 25.341 gust schedule and is deferred to F25-1."""
    from sloads.validation import consistency_warnings

    p = _rj(vb_kt=400.0)                     # above VC 310 -> inverted
    codes = {w.code for w in consistency_warnings(p)}
    assert "vb_above_vc" in codes
    ok = _rj(vb_kt=250.0)
    assert "vb_above_vc" not in {w.code for w in consistency_warnings(ok)}
    # VB never moves a design speed.
    assert calc.design_speed_values(p, p.speeds).vd == calc.design_speed_values(
        _rj(), _rj().speeds).vd


def test_the_reduced_margin_reaches_the_dashboard():
    from sloads.validation import consistency_warnings

    p = _rj(chosen_vd=335.0, mach_margin_min=0.06, mach_margin_basis="HSPF credited")
    warnings = {w.code: w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(p)}
    assert "mach_margin_reduced" in warnings
    assert "certification risk" in warnings["mach_margin_reduced"]
    assert "mach_margin_below_ratio_floor" in warnings, (
        "VD below 1.25*VC is expected on this route, and must be stated rather "
        "than left for a reviewer to trip over")



def test_the_speed_derivation_refuses_by_name_and_never_divides_by_zero():
    """#365. ONENGOUT's VS read catches only ``MissingInputError`` and lets a
    ``ValueError`` become the family's ``family-refused`` record (#344); a
    ``ZeroDivisionError`` would escape both and crash the deck build. Every
    divisor here is refused upstream by name, so the narrow catch is complete:
    each degenerate wing area below is a named refusal, not a traceback."""
    import copy

    from sloads.models import MissingInputError

    base = io.load_project(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "examples", "baron_58.project.json"))

    def refusal(edit):
        project = copy.deepcopy(base)
        edit(project)
        try:
            calc.design_speed_values(project, project.speeds)
        except (MissingInputError, ValueError) as exc:
            return exc
        raise AssertionError("a degenerate wing area was not refused")

    def zero_area(p):
        wing = p.geometry.by_name("wing")
        wing.trailing_edge = list(wing.leading_edge)

    def no_wing(area):
        def edit(p):
            p.geometry.surfaces = [s for s in p.geometry.surfaces if s.name != "wing"]
            p.speeds.wing_area_sqft = area
        return edit

    assert "no planform area" in str(refusal(zero_area))
    assert isinstance(refusal(no_wing(0.0)), MissingInputError)
    assert "positive CLmax and wing area" in str(refusal(no_wing(-100.0)))
    for altitude in (-2.0e4, 1.0e6):   # the atmosphere stays positive
        project = copy.deepcopy(base)
        project.speeds.shoulder_altitude_ft = altitude
        assert calc.design_speed_values(project, project.speeds).mc > 0


#: The suite's atmosphere (McMaster's curve fit) against the 1976 standard,
#: measured 2026-12-06 over 0-35,000 ft: speed of sound -0.097 to -0.104 %,
#: density ratio 0 to -0.125 %, so ``a * sqrt(sigma)`` -- the EAS-to-Mach
#: conversion -- within 0.167 %. Above its tropopause (35,332 ft, the standard's
#: is 36,089 ft) the two part further; no shipped shoulder altitude is there.
ATMOSPHERE_BAND = 2e-3  # band: the suite's atmosphere fit vs U.S. Standard Atmosphere 1976: a*sqrt(sigma) measured within 0.167 % below 35,000 ft


def test_the_design_mach_numbers_close_on_the_1976_standard_atmosphere():
    """**Closure gate (#406).** MC and MD are VC and VD (equivalent airspeed)
    converted to Mach at the shoulder altitude: ``M = V_EAS / (a * sqrt(sigma))``
    with ``a`` and ``sigma`` from the U.S. Standard Atmosphere 1976, written
    from its defining constants (``helpers.isa_1976``), not from the suite's own
    fit. Every shipped project with a shoulder altitude below 35,000 ft.
    """
    import glob

    from helpers import isa_1976

    checked = 0
    for path in sorted(glob.glob(os.path.join(os.path.dirname(_EXAMPLE), "*.project.json"))):
        project = io.load_project(path)
        if project.speeds is None:
            continue
        r = calc.design_speeds(project, project.speeds)
        h = value_of(r, "shoulder_altitude")
        if h > 35000.0:
            continue
        a, sigma = isa_1976(h)
        for v, m in (("cruise_speed_vc", "cruise_mach_mc"), ("dive_speed_vd", "dive_mach_md")):
            expected = value_of(r, v) / (a * math.sqrt(sigma))
            assert math.isclose(value_of(r, m), expected, rel_tol=ATMOSPHERE_BAND), (path, m)
        checked += 1
    assert checked >= 2


def test_an_entered_design_value_that_is_replaced_is_stated():
    """#477 (P1 rule 9): a chosen speed below its minimum is raised to it, and
    nothing said so. ``concept_regional_jet`` enters VF 160 kt where
    max(1.4 VS, 1.8 VSF) is 169.6 kt, so 169.6 kt is delivered: named in the
    result's note and in a consistency warning, with both numbers. Its VA of
    187 kt is the 187.07 kt minimum typed rounded (inside ``ROUNDING``) and is
    not a replacement. ``ga6_normal`` enters nothing its minimums replace."""
    from dataclasses import replace

    from sloads.validation import consistency_warnings

    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
    jet = io.load_project(os.path.join(root, "concept_regional_jet.project.json"))
    sv = calc.design_speed_values(jet, jet.speeds)
    assert jet.speeds.chosen_vf == 160 and math.isclose(sv.vf, 169.65, abs_tol=0.01)
    assert math.isclose(sv.vf, max(1.4 * sv.vs, 1.8 * sv.vsf), rel_tol=1e-12)
    said = calc.replaced_entries(jet.speeds, sv)
    assert len(said) == 1 and said[0].startswith("speeds.chosen_vf: the entered 160 kt")
    assert "169.6 kt" in said[0]
    warned = [c.message.render(UnitSystem.IMPERIAL) for c in consistency_warnings(jet)
              if c.code == "chosen_value_replaced"]
    assert warned == [f"Design speeds: {said[0]}."]
    speeds = next(c for c in calc.run(jet).conditions if c.title == "Structural design speeds")
    assert said[0] in speeds.note

    ga6 = io.load_project(os.path.join(root, "ga6_normal.project.json"))
    assert calc.replaced_entries(ga6.speeds, calc.design_speed_values(ga6, ga6.speeds)) == []
    # A chosen VC below its minimum, and a blank or zero entry (which is no entry).
    low = replace(ga6, speeds=replace(ga6.speeds, chosen_vc=100.0))
    named = calc.replaced_entries(low.speeds, calc.design_speed_values(low, low.speeds))
    assert [s.split(":")[0] for s in named] == ["speeds.chosen_vc"]
    for blank in (None, 0.0):
        none = replace(ga6, speeds=replace(ga6.speeds, chosen_vc=blank))
        assert calc.replaced_entries(none.speeds, calc.design_speed_values(none, none.speeds)) == []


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
