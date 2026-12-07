"""Which test is each registered module's benchmark-first gate (#186, R-16).

**The defect class this closes.** `CLAUDE.md` rule 2 makes an oracle test
(±0.1 %, page-cited) or a stated physics-closure gate in CI the definition of
done for every module — and until this manifest existed, nothing asserted that a
registered module *had* one. The rule lived in prose, which is precisely what
practice 3 says a cross-cutting convention may never be: a module could register,
ship, and appear in every front end with no gate at all, and the suite would stay
green. The 2026-09-04 project review found the coverage complete by inspection
(R-16) — inspection is not a guard, and the next module is the one nobody
inspects.

**One row per registered module, and the registry is the other half.**
``tests/test_module_gates.py`` walks :func:`sloads.registry.available` and
requires the two sets to match exactly, so a module that registers without a row
fails at the moment it is added rather than at the next review. A row whose
module stops registering fails the same way: a manifest that outlives its
subject is how the statement and the code come apart.

**Two kinds, because the manual gives two.** ``ORACLE`` is Reference 1's printed
figures — Appendix A (the 6-place GA single, p131), or the Ch 9 worked hand-calc
— matched within ±0.1 % with the printed number and its page kept in the test.
``CLOSURE`` is rule 2's substitute where no printed figure exists: a stated
physics invariant. The split is not a quality ranking and must not be read as
one — ``tail_span``'s analytic closures are stronger evidence than a
three-significant-figure page match — it records *what the evidence is*, which is
what a reviewer needs and what `20_theory/00_theory_sources.md`'s Oracle-status
section states in prose. **The prose stays normative; this is its machine-readable
half**, and the guard checks each ORACLE row's citation actually appears in the
test file, so a citation deleted from a test fails here rather than going unnoticed.

Appendix B (the 10-place twin turboprop) is **absent** from the available
copy, `reference/FAR23Loads_Code.pdf`, so no module has a printed twin oracle; the
twin-only paths are closure-locked by that fact and not by preference
(`00_theory_sources.md` § Oracle status).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

#: A printed figure in Reference 1, matched within ±0.1 % (Decision 3).
ORACLE = "oracle"

#: Rule 2's substitute where no printed figure exists: a stated physics closure.
CLOSURE = "closure"


@dataclass(frozen=True)
class Gate:
    """One module's benchmark-first gate.

    ``tests`` are function names in ``tests/test_<module>.py`` — the file is
    derived from the module name rather than stored, so the two cannot disagree.
    ``cites`` is the printed source for an :data:`ORACLE` (the guard requires one
    of its page/appendix tokens to appear in the test file) or the invariant in
    words for a :data:`CLOSURE`. An :data:`ORACLE` also names its ``closures``
    and their ``invariant``, or states ``no_closure``.
    """

    kind: str
    tests: Tuple[str, ...]
    cites: str
    #: An ORACLE module's independent physics closure, beside its printed
    #: figure (#406): the tests, and the invariant they hold in words.
    closures: Tuple[str, ...] = ()
    invariant: str = ""
    #: Why an ORACLE module has no closure, stated instead of one -- the only
    #: way a printed figure may stand alone.
    no_closure: str = ""
    #: **Validation** (#443): tests that compare the module with a source sloads
    #: does not contain, and that source in words. An oracle or a closure is
    #: verification -- the method is implemented as stated, and its loads
    #: balance. Neither shows the method is right for the airplane; this does,
    #: for the quantity it names and no other.
    validations: Tuple[str, ...] = ()
    validated_against: str = ""


#: Module name -> its gate. Keys must match ``registry.available()`` exactly.
GATES: Dict[str, Gate] = {
    # -- Oracle-locked: Appendix A prints the figures ----------------------- #
    "weight_estimate": Gate(
        ORACLE, ("test_summary_matches_manual", "test_structure_group_matches_manual"),
        "Appendix A p134 — the 6-place GA weight statement, group by group",
        no_closure=("a statistical regression (Ref 1 Ch 2): its figures are fits to a "
                    "fleet, so no physical law constrains them, and no load reads them -- "
                    "they reach the mass data base only when the user seeds it "
                    "(test_the_advisory_says_nothing_reads_the_estimate)")),
    "weight_onecg": Gate(
        ORACLE, ("test_weight_and_cg_match_manual", "test_inertias_airplane_axes_match_manual"),
        "Appendix A p137 — weight, CG and the airplane-axes inertias",
        closures=("test_the_mass_properties_close_on_the_rows_and_the_principal_invariants",),
        invariant=("first moments and the parallel-axis transfer rebuilt from the rows; the "
                   "principal moments keep the xz trace and determinant")),
    "weight_envelope": Gate(
        ORACLE, ("test_both_edges_reproduce_appendix_a_p139", "test_structural_limit_stations"),
        "Appendix A p139 — all 16 printed rows on both envelope edges (note 45 WE-5)",
        closures=("test_every_envelope_vertex_is_the_weight_and_cg_of_a_real_loading",),
        invariant=("every vertex of both edges is WTONECG's weight and CG for the loading "
                   "it stands for")),
    "wing_geometry": Gate(
        ORACLE, ("test_wing_matches_manual",),
        "Appendix A p141 — MAC 69.246, XLEMAC 63.641 and the per-surface tables",
        closures=("test_rectangular_wing_closed_form",),
        invariant="a rectangular wing's MAC, aspect ratio and MAC station in closed form"),
    "structural_speeds": Gate(
        ORACLE, ("test_design_speeds_match_manual", "test_vd_floor_no_chosen_speeds"),
        "Appendix A — VA 121.3, VC 170, VD 212.5, VF 105.5 KEAS; n +3.8/-1.52",
        closures=("test_the_design_mach_numbers_close_on_the_1976_standard_atmosphere",),
        invariant=("MC and MD are VC and VD converted at the shoulder altitude in the U.S. "
                   "Standard Atmosphere 1976")),
    "mach_limit": Gate(
        ORACLE, ("test_mne", "test_line_at_shoulder_altitude"),
        "Appendix A p160 — MNE 0.3627 and the Mach-limited equivalent airspeeds",
        closures=("test_every_line_closes_on_the_1976_standard_atmosphere",),
        invariant="each row's V_EAS is M * a * sqrt(sigma) in the U.S. Standard Atmosphere 1976"),
    "airloads": Gate(
        ORACLE, ("test_additive_distribution_matches_appendix_a",
                 "test_basic_distribution_matches_appendix_a"),
        "Appendix A p161-163 — the additive and basic spanwise tables",
        closures=("test_untwisted_wing_has_zero_basic_lift",
                  "test_concept_closure_recovers_target_cl",
                  "test_swept_closure_recovers_target_cl"),
        invariant=("the span load integrates back to the wing CL, and an untwisted wing "
                   "carries no basic lift"),
        validations=("test_the_span_load_matches_vspaero_on_the_atr_wing",),
        validated_against=("the span-load shape on the atr42_300 wing against OpenVSP's "
                           "VSPAERO, a vortex-lattice solver: centre of lift within 5 %, "
                           "local loading within 10 % (wing alone, Mach 0; "
                           "ch04_wing_loads.md)")),
    "flight_envelope": Gate(
        ORACLE, ("test_design_speeds_match_appendix_a", "test_cg1_corner_speeds_and_load_factors"),
        "Appendix A p179-180 — the cruise balanced V-n matrix per CG case",
        closures=("test_balance_zeroes_pitching_moment_about_cg",),
        invariant="the balancing tail load zeroes the pitching moment about the CG"),
    "select": Gate(
        ORACLE, ("test_critical_wing_conditions_match_appendix_a",
                 "test_critical_htail_balancing_match_appendix_a"),
        "Appendix A — the printed critical wing / h-tail / v-tail / fuselage summaries",
        closures=("test_the_negative_triad_and_load_factor_invariants",),
        invariant=("G-62.1: each delivered slot is the largest resultant of its eligible "
                   "points, and the load-factor extremes are delivered")),
    "balloads": Gate(
        ORACLE, ("test_case_202_up_balancing_load", "test_matches_select_balancing"),
        "Reference 1 Ch 9 case-202 hand-calc — LT 519.845, LT25 +907.62, LT50 -387.78",
        closures=("test_the_rational_load_at_its_own_station_closes_the_pitching_moment",),
        invariant=("the rational tail load at its own station zeroes the pitching moment "
                   "about the CG")),
    "wing_inertia": Gate(
        ORACLE, ("test_root_tip_density_match_appendix_a",
                 "test_combined_torsion_case_matches_appendix_a"),
        "Appendix A p217-221 — root/tip density and the combined case 138",
        closures=("test_every_station_carries_the_strips_outboard_of_it",
                  "test_concentrated_weight_adds_inboard_shear"),
        invariant=("statics at every cut: shear and bending are the strips outboard, summed "
                   "directly")),
    "net_loads": Gate(
        ORACLE, ("test_net_loads_case22_matches_appendix_a",
                 "test_air_load_distribution_matches_appendix_a"),
        "Appendix A p222 — net loads case 22 PHAA, the algebraic sum of p207 and the inertia",
        closures=("test_root_bending_matches_trapezoidal_schrenk",
                  "test_the_applied_strip_set_reproduces_the_cumulative_loads"),
        invariant=("root bending is the integral of the span load; the applied strip set "
                   "sums to the internal loads")),
    "taildist": Gate(
        ORACLE, ("test_horizontal_chordwise_oracle", "test_vertical_chordwise_oracle"),
        "Appendix A p237 + p245 — 13 horizontal and 4 vertical PSI(X1..X5) rows",
        closures=("test_the_profile_carries_lt25_at_quarter_chord_and_lt50_at_half_chord",),
        invariant=("the chordwise profile integrates to LT25 + LT50 with LT25 at 25 % and "
                   "LT50 at 50 % chord")),
    "aileron": Gate(
        ORACLE, ("test_aileron_oracle",),
        "Appendix A p200 — critical aileron loads, down 271.44 / up -180.96 lb at 170 kt",
        closures=("test_the_chordwise_profile_integrates_to_the_load",),
        invariant="the delivered chordwise profile integrated over the aileron area is the load"),
    "flap": Gate(
        ORACLE, ("test_flap_clf_oracle", "test_flap_critical_load_oracle"),
        "Appendix A p201 — CLf, the 629 lb critical load, slipstream and gust factors",
        closures=("test_the_chordwise_profile_integrates_to_the_load",),
        invariant="each delivered profile integrated over the flap area is its load"),
    "tab": Gate(
        ORACLE, ("test_tab_oracle",),
        "Appendix A p202 — h-tail tab E 0.17735, LTAB 84.62 lb",
        closures=("test_the_chordwise_profile_integrates_to_the_load",),
        invariant="the delivered chordwise profile integrated over the tab area is the load"),
    "engine": Gate(
        ORACLE, ("test_361_a1", "test_derived_quantities"),
        "Appendix A p229 (Continental IO-520-BB) — with the 23.361 approved corrections",
        closures=("test_361_b1_closes_on_the_angular_momentum_formula",
                  "test_gyro_thrust_never_exceeds_the_ideal_disc_bound"),
        invariant=("the stoppage torque is the rotors' angular momentum over the stop time; "
                   "the gyro thrust is within the ideal-disc bound")),
    "landing": Gate(
        ORACLE, ("test_landload_p231_ground_line_table", "test_landload_p232_airplane_datum_table",
                 "test_landload_p233_unbalanced_moments_table", "test_lgfactor_oracle"),
        "Appendix A p231/p232/p233 — every printed cell of all 33 cases, plus p236 LGFACTOR",
        closures=("test_g72_1_energy_balance_closure_the_ratio_is_the_gear_factor",),
        invariant=("G-72.1: the drop's energy balance recovers the gear factor from a "
                   "simulated drop")),

    # -- Closure-locked: no printed figure exists (rule 2's substitute) ----- #
    "configuration": Gate(
        CLOSURE, ("test_mac_matches_closed_form", "test_the_planform_reported_is_the_stored_wings"),
        "a modern addition with no manual oracle: the stored planform's MAC/XLEMAC/"
        "Y_MAC equal the trapezoid closed form, and Appendix A p141's wing is "
        "reported from its own polylines (note 69 D-69.2), XLEMAC 63.62"),
    "body_loads": Gate(
        CLOSURE, ("test_the_two_cantilevers_and_the_box_close_the_free_body",
                  "test_a_positive_load_factor_bends_both_bodies_down"),
        "Ch 15 ships no program and no printed station table (Ref 1 p103), so the "
        "gate is equilibrium: the forward body's terminal at the front spar, the "
        "aft body's at the rear spar, the box's applied rows and the wing reaction "
        "at the wing station sum to zero force and zero moment, and a positive load "
        "factor bends both bodies down (design note 64 gates 4 and 5)"),
    "one_engine_out": Gate(
        CLOSURE, ("test_thrust_and_windmill_drag_formula", "test_time_history_matches_case",
                  "test_the_shipped_turboprops_execute_onengout",
                  "test_the_rudder_chart_closes_on_dommasch_fig_12_3"),
        "the printed Appendix B twin oracle is absent from the available copy, so "
        "the gate is sub-formula exactness against ONENGOUT.BAS 205-208 plus "
        "integration closure, with the twin oracle recorded as a deferred item"),
    "tail_span": Gate(
        CLOSURE, ("test_the_strip_loads_sum_to_the_select_total_plus_the_inertia",
                  "test_the_root_bending_is_the_half_load_times_the_area_centroid",
                  "test_the_symmetric_cases_roll_the_centreline_by_nothing",
                  "test_the_torsion_is_the_area_weighted_closed_form",
                  "test_the_inertia_sums_to_minus_n_times_the_surface_weight"),
        "Appendix A stops at the totals (SELECT) and the chordwise profile "
        "(TAILDIST), so the gate is plan 09 section 4's five analytic closures: "
        "force, bending, centreline rolling, torsion and inertia"),
    "balance": Gate(
        CLOSURE, ("test_the_case_closes_in_all_six_dof",
                  "test_the_case_closes_in_all_three_symmetric_dof",
                  "test_the_deck_balances_from_its_own_cards"),
        "a full-airplane assembly no appendix prints: every balanced case closes in "
        "all six DOF within RESIDUAL_GATE (1 % of n*W / n*W*MAC), and the exported "
        "deck re-closes from its own card text"),
}
