# The Method Map

> **Generated file — do not edit by hand.** Produced by [`scripts/methods.py`](../../scripts/methods.py) from the code, the tests and this manual.

One row a method. *What it is* is the first sentence of the function's own description and *Cites* the sources that description names: a key of the [citation register](01_citation_register.md), a chapter or page of Reference 1 ([MCMASTER-1996]), a listing, a paragraph of 14 CFR. *Explained in* is every section of this manual that names the function on a line beginning `Code:`. *Tests* counts the test functions that name it, themselves or through a helper of their own file. A name is the path below `sloads`.

## The registered modules

Each analysis module's entry, with the name it is registered and run under. Its description is the module's own.

| Method | What it is | Cites | Explained in | Tests |
|---|---|---|---|---|
| `modules.structural_speeds.run` (structural_speeds) | Structural design speeds & limit maneuver load factors, from STRSPEED.BAS | STRSPEED.BAS; 23.335; 23.337; Ch 6; 23.335(b); Appendix A p158; and 5 more | [Method](ch03_airspeeds_envelope.md) | 5 |
| `modules.aileron.run` (aileron) | Aileron loads, from AILERON.BAS (Reference 1 Ch 16) | AILERON.BAS; Ch 16; 23.455(a)(2); Ch 16 p105; 23.455(a)(2)(ii); 23.455(a)(iii); and 3 more | [Method](ch11_control_surfaces.md) | 3 |
| `modules.wing_geometry.run` (wing_geometry) | Aerodynamic surface geometry, ported from WINGGEOM.BAS (Hal C. McMaster) | WINGGEOM.BAS; Ch 5; WINGGEOM.BAS lines 510-940; Appendix A p141 | [Method](ch04_wing_loads.md) | 2 |
| `modules.airloads.run` (airloads) | Spanwise wing airloads by Schrenk's method, from AIRLOADS.BAS + TAU.BAS | AIRLOADS.BAS; TAU.BAS; Ch 7, p46-47; Ch 7 p46-47; Appendix A p161-163 | [Method](ch04_wing_loads.md) | 3 |
| `modules.flight_envelope.run` (flight_envelope) | Flight envelope (V-n diagram) + balancing tail loads, from FLTLOADS.BAS | FLTLOADS.BAS; 23.333; Ch 8; FLTLOADS.BAS subroutine 3900; Ch 7; 23.341; and 2 more | [Method](ch03_airspeeds_envelope.md) | 5 |
| `modules.select.run` (select) | Critical-load selection (SELECT.BAS, Reference 1 Ch 9) | SELECT.BAS; Ch 9; SELECT.BAS subroutine 3000; 23.333(b); 23.333(c); 23.349(a); and 10 more | [Method](ch04_wing_loads.md) | 9 |
| `modules.balloads.run` (balloads) | Balanced-tail-load verification utility (BALLOADS.BAS, Reference 1 Ch 8-9) | BALLOADS.BAS; Ch 8; Ch 9 | [Checking the balancing tail load's centre of pressure](ch09_balanced_airplane.md) | 1 |
| `modules.landing.run` (landing) | Landing / ground loads, from LGFACTOR.BAS and LANDLOAD.BAS (Reference 1 Ch 20) | LGFACTOR.BAS; LANDLOAD.BAS; Ch 20; 23.473(d); 23.473(e); 23.473(g); and 5 more | [Method](ch08_ground_loads.md) | 16 |
| `modules.tail_span.run` (tail_span) | Spanwise empennage load distribution -- the tail's structural deliverable | Ch 10; 23.427(a) | [Method](ch05_empennage_loads.md) | 3 |
| `modules.wing_inertia.run` (wing_inertia) | Wing inertia loads along the 25% chord, from WINGINER.BAS | WINGINER.BAS; 23.301(b); WINGINER.BAS lines 690-880; Appendix C p455-458; Ch 13 | [Method](ch04_wing_loads.md) | 3 |
| `modules.balance.run` (balance) | Balanced free-free airplane cases -- wing tip to wing tip, nose to tail | 23.349; 23.427(a) | [Method](ch09_balanced_airplane.md) | 3 |
| `modules.body_loads.run` (body_loads) | Net fuselage loads -- the body analogue of NETLOADS (Reference 1 Ch 15) | Ch 15 | [Method](ch06_body_loads.md) | 4 |
| `modules.configuration.run` (configuration) | General configuration & layout (modern addition -- no original `.BAS`) | Ch 5; Ch 8 | [The configuration summary](ch10_mass_model.md) | 3 |
| `modules.engine.run` (engine) | Pure engine-mount load calculations, ported from ENGLOADS.BAS | ENGLOADS.BAS | [Method](ch07_engine_loads.md) | 28 |
| `modules.flap.run` (flap) | Flap loads, from FLAPLOAD.BAS (Reference 1 Ch 17) | FLAPLOAD.BAS; Ch 17; 23.345; 23.457(a); 23.345(a); 23.457(b); and 4 more | [Method](ch11_control_surfaces.md) | 7 |
| `modules.mach_limit.run` (mach_limit) | Mach-limit lines for the flight-limits diagram, ported from MACHLIM.BAS | MACHLIM.BAS; Ch 6; 23.629; 25.253; Appendix A p160 | [Method](ch03_airspeeds_envelope.md) | 3 |
| `modules.net_loads.run` (net_loads) | Net wing loads along the 25% chord, from NETLOADS.BAS | NETLOADS.BAS; 23.301(b); NETLOADS.BAS lines 1560; Appendix C p461-463; Ch 14 | [Method](ch04_wing_loads.md) | 6 |
| `modules.weight_onecg.run` (weight_onecg) | Weight, centre of gravity and inertia for one loading -- WTONECG.BAS | WTONECG.BAS; WTONECG.BAS lines 780-860; Appendix C p377-381; Appendix A p137 | [Method](ch10_mass_model.md) | 6 |
| `modules.one_engine_out.run` (one_engine_out) | One-engine-out vertical-tail loads (ONENGOUT.BAS, Reference 1 Ch 11) | ONENGOUT.BAS; Ch 11; 23.367; 23.367(b); Ch 11 p. 88; Ch 22 | [Method](ch05_empennage_loads.md) | 16 |
| `modules.tab.run` (tab) | Control-surface tab loads, from TABLOADS.BAS (Reference 1 Ch 18) | TABLOADS.BAS; Ch 18; NACA TN 353; Appendix C p490-491; Ch 18 p113-114; 23.409 | [Method](ch11_control_surfaces.md) | 2 |
| `modules.taildist.run` (taildist) | Chordwise tail-load distribution, from TAILDIST.BAS (Reference 1 Ch 10) | TAILDIST.BAS; Ch 10; TAILDIST.BAS subroutine 3000; TAILDIST.BAS 3010-3145; Ch 10 p82-84 | [Method](ch05_empennage_loads.md) | 6 |
| `modules.weight_envelope.run` (weight_envelope) | Weight vs CG envelope of useful loadings, ported from WTENV.BAS (H. C. McMaster) | WTENV.BAS; Ch 3; Ch 3 p21-22; Appendix C p382-383; Appendix A p139 | [The weight and CG envelope](ch10_mass_model.md) | 4 |
| `modules.weight_estimate.run` (weight_estimate) | Statistical weight estimation, ported from WTESTIMA.BAS (Hal C. McMaster) | WTESTIMA.BAS; Ch 2; Appendix C p374-376; Appendix A p134 | [The statistical weight estimate](ch10_mass_model.md) | 5 |

## The calculation owners

The functions `sloads/methods.py` names, in the order of the analysis.

| Method | What it is | Cites | Explained in | Tests |
|---|---|---|---|---|
| `constants.standard_atmosphere` | Speed of sound (knots) and density ratio sigma at an altitude | Ch 6 | [Atmosphere and the cruise and dive Mach numbers](ch03_airspeeds_envelope.md) | 7 |
| `constants.dynamic_pressure_psf` | `q = 1/2 rho_0 V^2` (lb/ft^2) of an equivalent airspeed in knots | FLTLOADS.BAS line 3915; Appendix C p. 428 | [Stall speeds VS and VSF](ch03_airspeeds_envelope.md) | 11 |
| `constants.gust_alleviation_factor` | `Kg = 0.88*mu / (5.3 + mu)` of the airplane (or tail) mass ratio, 23.341(c) | 23.341(c) | [Gust load factors](ch03_airspeeds_envelope.md) | 2 |
| `constants.gust_ude_fps` | Derived gust velocity Ude (fps): 50 at VC, 25 at VD and VF, tapering linearly above 20,000 ft to half at 50,000 ft (14 CFR 23.333(c); FLTLOADS subroutine 4864) | 23.333(c); 23.443(c) | [Gust load factors](ch03_airspeeds_envelope.md) | 1 |
| `modules.structural_speeds.maneuver_load_factors` | Limit positive and negative maneuver load factors (FAR 23.337) | 23.337 | [Limit maneuver load factors (FAR 23.337)](ch03_airspeeds_envelope.md) | 1 |
| `modules.structural_speeds.design_speed_values` | Compute the scalar STRSPEED design speeds + maneuver load factors | Ch 6 pp. 37-39; STRSPEED.BAS lines 64-496; Appendix C pp. 390-392; 23.335; 23.337; 25.335(b) | [The design speeds (FAR 23.335, 23.345(b))](ch03_airspeeds_envelope.md) | 34 |
| `modules.mach_limit.mach_limit_lines` | The MNE Mach number and the per-altitude Mach-limited EAS table | MACHLIM.BAS; Appendix C pp. 393-394; Ch 6 pp. 39-41 | [Mach-limit lines (MACHLIM; FAR 23.335(b))](ch03_airspeeds_envelope.md) | 7 |
| `aero_curves.lift_cl` | Airplane-less-tail `CL` at `alpha_deg` (deg), Glauert-scaled by `g/gmn` | FLTLOADS.BAS subroutine 3900 | [The airplane-less-tail coefficients](ch03_airspeeds_envelope.md) | 3 |
| `aero_curves.drag_cd` | Airplane-less-tail `CD` at lift coefficient `cl` (the drag polar) | FLTLOADS.BAS line 4030; Appendix C p. 428 | [The airplane-less-tail coefficients](ch03_airspeeds_envelope.md) | 1 |
| `aero_curves.moment_cm` | Airplane-less-tail `CM` at `alpha_deg` (deg), Glauert-scaled by `g/gmn` | FLTLOADS.BAS line 4040; Appendix C p. 428 | [The airplane-less-tail coefficients](ch03_airspeeds_envelope.md) | 1 |
| `aero_curves.stall_limits` | The (positive, negative) Mach-adjusted stall CL the balance clamps to | FLTLOADS.BAS lines 3960-3977; Appendix C p. 428; Ch 8 p. 65 | [The airplane-less-tail coefficients](ch03_airspeeds_envelope.md) | 1 |
| `modules.flight_envelope.build_envelope` | Compute the full balanced V-n matrix + balancing tail loads (the `EnvelopeResult` payload for `Project.envelope`) | Ch 8 pp. 59-66; FLTLOADS.BAS; Appendix C pp. 421-431; 23.333; 23.341; 23.345 | [The V-n envelope and its balance (FLTLOADS; FAR 23.333, 23.341)](ch03_airspeeds_envelope.md) | 182 |
| `modules.flight_envelope.gust_at_vf` | The flaps-extended gust load factor NG the envelope itself computes at its GUST VF corner, or `None` when the envelope cannot answer (note 36, OV-6; C210-39, owner directive) | FLTLOADS.BAS line 3000; Chapter 3 | [Gust load factors](ch03_airspeeds_envelope.md) | 2 |
| `modules.weight_estimate.estimate` | Estimate take-off, empty and component weights for the airplane | Ch 2 pp. 15-17; WTESTIMA.BAS; Appendix C pp. 374-376 | [The statistical weight estimate](ch10_mass_model.md) | 6 |
| `modules.weight_onecg.case_mass_properties` | The mass properties of every loading of record, and of the ceiling | Ch 4 pp. 25-26; WTONECG.BAS; Appendix C pp. 377-381 | [The mass properties of a loading](ch10_mass_model.md) | 5 |
| `modules.weight_envelope.envelope` | Compute the weight/CG envelope, structural limits and ballast | Ch 3 pp. 19-22; WTENV.BAS; Appendix C pp. 382-386 | [The weight and CG envelope](ch10_mass_model.md) | 15 |
| `mass_distribution.derive_case_loadings` | One `CaseLoading` per weight/CG case | Ch 3 p. 20; Ch 3 p. 19; 23.473(b) | [The loading behind each CG case](ch10_mass_model.md) | 60 |
| `mass_distribution.payload_corner` | A note 75 §2 corner: `weight_lb` and `fuel_lb` with the CG on the `edge` limit at the weight the rows reach, else the rows' extreme nearest it (design note 76 D-76.1/D-76.2) | Derived by hand | [The loading behind each CG case](ch10_mass_model.md) | 1 |
| `mass_distribution.fuel_vector` | The CG path from `case`'s zero-fuel loading to the case, as `[(weight_lb, x)]` (design note 76 D-76.4, #423, review C5) | Derived by hand | [The loading behind each CG case](ch10_mass_model.md) | 3 |
| `fuel_tanks.tank_strips` | One side's strips of `tank` (all of a body tank) | Derived by hand | [Fuel in its tank](ch10_mass_model.md) | 1 |
| `airplane_inertia.flight_inertias` | `{FLIGHT case: its inertia}`, or `None` on the rod basis | Derived by hand | [One inertia for the loads analysis](ch10_mass_model.md) | 4 |
| `modules.wing_geometry.geometry_properties` | Geometric properties for every surface, plus engine stations if applicable | Ch 5 pp. 31-32; WINGGEOM.BAS lines 670-850; Appendix C p. 388 | [The planform geometry (WINGGEOM)](ch04_wing_loads.md) | 3 |
| `modules.airloads.schrenk_distribution` | Spanwise Schrenk additive + basic + combined distribution for one surface | Ch 7 pp. 45-46; AIRLOADS.BAS; Appendix C p. 397; TAU.BAS | [The Schrenk span load (AIRLOADS)](ch04_wing_loads.md) | 24 |
| `modules.airloads.air_load_distribution` | Air-load shear / bending / torsion along the 25% chord (AIRLOADS.BAS 4500-5060) | AIRLOADS.BAS 4500-5060; AIRLOADS.BAS subroutine 4500 | [The air-load distribution along the quarter chord](ch04_wing_loads.md) | 8 |
| `modules.wing_inertia.wing_inertia_distribution` | Combine the unit inertia distributions for one condition's Nz/Nx/UNB | WINGINER.BAS lines 1740-1820; Appendix C p. 458; Ch 13 pp. 95-96 | [Spanwise inertia (WINGINER)](ch04_wing_loads.md) | 10 |
| `modules.net_loads.build_net_loads` | Compute the air, inertia and net wing-load distributions for every case | Ch 14 p. 99; NETLOADS.BAS line 869; Appendix C p. 462 | [Net loads and the loads reference axis (NETLOADS)](ch04_wing_loads.md) | 94 |
| `modules.net_loads.to_loads_ref_axis` | Transfer cumulative torsion from the 25% chord to the surface's LRA | WINGINER.BAS | [Net loads and the loads reference axis (NETLOADS)](ch04_wing_loads.md) | 1 |
| `modules.rolling.complete_rolling_case` | `case` with its accelerated-roll quantities filled from the owners | 23.349(a); Ch 12 pp. 91-92; Ch 13 p. 96; 23.349(a)(2) | [The rolling conditions](ch04_wing_loads.md) | 1 |
| `modules.rolling.steady_roll_deflection` | The down-aileron deflection (deg) at steady-roll point `point` -- SELECT's own schedule value, which the applied increment also uses | SELECT.BAS line 3410; Appendix C p. 434; Ch 12 pp. 92-93; 23.349(b); 23.455(a)(2) | [The rolling conditions](ch04_wing_loads.md) | 1 |
| `modules.rolling.aileron_cm_increment` | `section_cm` with `Δcm = -0.01 * delta_deg` added over the aileron span `[inboard_y, outboard_y]` (23.349(b), Ref 1 Ch 12 p | 23.349(b); Ch 12 p. 93 | [The rolling conditions](ch04_wing_loads.md) | 1 |
| `modules.select.select_wing` | The delivered critical wing conditions: each slot's **net-governing run** (design note 63, D-63.7) | SELECT.BAS 3000 | [Selecting the critical wing conditions (SELECT)](ch04_wing_loads.md) | 4 |
| `modules.wing_variants.wing_variant_table` | Assess every wing slot at every FLIGHT case (D-63.7) | SELECT.BAS subroutine 3000; Appendix C pp. 433-434; Ch 9 p. 68 | [Selecting the critical wing conditions (SELECT)](ch04_wing_loads.md) | 7 |
| `modules.wing_variants.flaps_down_picks` | The critical flaps-down wing conditions: each slot of `case_ids.FLAPS_DOWN_SLOTS` is the extreme of its own root load over every flaps-down point of `vn` at that point's own loading (D-89.5) | 23.345(a); Ch 17 p. 109; SELECT.BAS | [The flaps-down wing conditions](ch04_wing_loads.md) | 4 |
| `modules.select.select_htail` | All horizontal-tail critical loads: balancing (23.421), unchecked/checked maneuver (23.423), gust (23.425(a)(1)) and the unsymmetrical load taken over all of them (23.427(a)); then, where the matrix has a flaps-down envelope, the flaps-extended balancing and gust (23.425(a)(2)) loads | 23.421; 23.423; 23.425(a)(1); 23.427(a); 23.425(a)(2) | [The horizontal-tail conditions](ch05_empennage_loads.md) | 1 |
| `modules.select.elevator_load` | Load carried by the elevator: the camber-load share aft of the hinge plus the angle-of-attack-load share (SELECT.BAS 5216-5218) | SELECT.BAS 5216-5218 | [The elevator and rudder loads](ch05_empennage_loads.md) | 1 |
| `modules.select.select_vtail` | The four critical vertical-tail loads (FAR 23.441 maneuver / 23.443 gust), searched over the V-n `BAL A` (VA) and `BAL C` (VC) points | 23.441; 23.443 | [The vertical-tail conditions](ch05_empennage_loads.md) | 2 |
| `modules.select.rudder_load_parts` | `(camber share, angle-of-attack share)` of the load carried by the rudder | SELECT.BAS lines 8520; Appendix C p. 446; Ch 9 p. 77 | [The elevator and rudder loads](ch05_empennage_loads.md) | 1 |
| `modules.select.vtail_sideslip_derivatives` | The fin's `(Cy_beta, Cn_beta)` **per degree, suite sign, about `xw`** (L-7, decision L-7.11) -- built from the very `AVT`, `S_v` and arm that make SELECT's sideslip loads, so `balance`'s static-stability gate (note 19 G3) sums the fin's and the body's derivatives from their owners | SELECT.BAS line 8690; Appendix C p. 446 | [The vertical-tail conditions](ch05_empennage_loads.md) | 1 |
| `modules._vtail.lift_curve_slope` | Finite-surface lift-curve slope 2*pi/(1 + 2/AR) (per radian) | Ch 9 | [The shared aerodynamic terms](ch05_empennage_loads.md) | 4 |
| `modules._vtail.rudder_effectiveness` | Rudder effectiveness EFFECTV, a cubic in the rudder/tail area ratio SR/SV (SELECT.BAS / ONENGOUT.BAS) -- the dalpha/ddelta chart fit (small deflections) | SELECT.BAS; ONENGOUT.BAS | [The shared aerodynamic terms](ch05_empennage_loads.md) | 5 |
| `modules._vtail.large_deflection_factor` | Large-deflection effectiveness factor EF(deflection, control/surface area ratio) -- subroutine 10000 of SELECT.BAS (`surface="elevator"`) and ONENGOUT.BAS (`surface="rudder"`), each on its own listing's curves (`EF_CURVES`) | SELECT.BAS; ONENGOUT.BAS | [The shared aerodynamic terms](ch05_empennage_loads.md) | 5 |
| `modules.tail_span.build_tail_span` | `{"htail": [...], "vtail": [...]}` -- one result per critical condition | Ch 10 p. 81; 23.427; Ch 9 p. 76 | [The spanwise distribution](ch05_empennage_loads.md) | 89 |
| `modules.tail_span.induced_roll_moment` | The AC 23-9 ¶5a induced rolling moment of one T-tail fin condition | AC 23-9 | [The T-tail induced rolling moment](ch05_empennage_loads.md) | 1 |
| `modules.taildist.chordwise_pressures` | The five chordwise pressure stations for one tail load (TAILDIST.BAS 3000) | TAILDIST.BAS 3000 | [The chordwise distribution](ch05_empennage_loads.md) | 5 |
| `modules.select.select_fuselage` | The critical fuselage *conditions* (Ch 9): the fuselage load reacted at the wing, the aft-fuselage down/up bending (largest signed product of the manual's `LZW - NZ*WW` and the tail load), and the greatest vertical inertia factor for concentrated-weight installations | Ch 9 | [The critical fuselage conditions](ch06_body_loads.md) | 1 |
| `modules.select.substitute_conditions` | One stand-in for each wing, h-tail and fuselage condition of `conditions` whose loading the weight items cannot produce (design note 88 D-88.5, #490) | SELECT.BAS; Appendix C pp. 432-449; Ch 9 pp. 67-80 | [The critical fuselage conditions](ch06_body_loads.md) | 1 |
| `modules.body_loads.body_distribution` | The two body cantilevers for one condition (Ref 1 Ch 15 p103, note 64) | Ch 15 p103 | [The two cantilevers off the wing station](ch06_body_loads.md) | 3 |
| `fuselage_moment.munk_slope_per_rad` | **The single owner of Munk's apparent-mass moment slope** (L-7 decision L-7.7): `(k2 - k1) Vol / (S l_ref)` per radian -- the free couple a closed slender body carries per unit angle of incidence in ideal flow, the same integrand whether the angle is `alpha` (`l_ref = mac`, the G4 pitch estimator `estimate`) or `beta` (`l_ref = b`, `munk_yaw_slope_per_deg`) | [NACA-R-184] Eq. (22) p. 13 | [The body's free moment](ch06_body_loads.md) | 1 |
| `modules.aileron.aileron_loads` | Critical up/down aileron loads (AILERON.BAS lines 56-205) | AILERON.BAS lines 56-205 | [The aileron load](ch11_control_surfaces.md) | 1 |
| `modules.flap.flap_loads` | Critical flap load + slipstream/gust amplifications (FLAPLOAD.BAS) | FLAPLOAD.BAS | [The flap load](ch11_control_surfaces.md) | 5 |
| `modules.tab.tab_load` | One tab's load and chordwise pressures (TABLOADS.BAS lines 250-330) | TABLOADS.BAS lines 250-330 | [The tab load](ch11_control_surfaces.md) | 1 |
| `modules.engine.gyro_thrust` | The thrust 23.371(b) / 25.371 combine with the gyro couples: `(lb, label, note sentence)`, one owner for both conditions (#408) | 23.371(b); 25.371 | [The gyroscopic thrust](ch07_engine_loads.md) | 1 |
| `modules.engine.ideal_static_thrust` | The most thrust a propeller disc can make from a shaft power, lb (#408) | FLAPLOAD.BAS | [The gyroscopic thrust](ch07_engine_loads.md) | 2 |
| `modules.one_engine_out.windmill_drag` | The failed engine's full windmill drag, lb, at the case's speed -- the one owner of the drag the march is forced by (`simulate`) and the balanced case applies at the hub (`engine_forces_at`) | 23.367(a) | [The one-engine-out transient](ch05_empennage_loads.md) | 3 |
| `modules.one_engine_out.march_states` | The loadings the transient is marched at, the mass basis first | ONENGOUT.BAS; Appendix C p. 492 | [The one-engine-out transient](ch05_empennage_loads.md) | 6 |
| `modules.one_engine_out.vtail_cases` | Every engine's failure at every speed, recovered or not -- the public face of `_vtail_cases` the balanced one-engine-out family reads (design note 66): the same enumeration `run` and `vtail_conditions` walk, so the deck cannot see a different set | ONENGOUT.BAS; Appendix C pp. 492-494; Ch 11 pp. 87-88; 23.367(a) | [The one-engine-out transient](ch05_empennage_loads.md) | 34 |
| `modules.landing.drop_energy_ratio` | LGFACTOR's work-energy balance (LGFACTOR.BAS line 120, Ref 1 p483): the peak gear force over the weight | LGFACTOR.BAS line 120; 23.473(e); 23.473(f) | [The landing load factor from the drop energy](ch08_ground_loads.md) | 1 |
| `modules.landing.governing_load_factors` | The governing `(N, NLG)` the reaction solve runs at (note 37, LF-1/LF-3) | 23.473(e); Ch 20 p. 125; LANDLOAD.BAS lines 80-110; Appendix C p. 468; Appendix A p. 230; Appendix A p. 236 | [The governing factors](ch08_ground_loads.md) | 4 |
| `modules.landing.landing_reactions` | The 24 main-wheel + 33 nose-wheel ground-condition reactions (LANDLOAD.BAS) | LANDLOAD.BAS; 23.473(b) | [The wheel reactions](ch08_ground_loads.md) | 11 |
| `gear_loads.gear_case_loads` | Every LANDLOAD case as a gear free body -- **all 33** (G-6's amendment) | 23.499 | [The gear as a free body](ch08_ground_loads.md) | 24 |
| `modules.balance.air.assemble` | Assemble one balanced case and close its residual | 23.349; 23.441; 23.443; 23.427(a) | [The applied set](ch09_balanced_airplane.md) | 4 |
| `modules.balance.air.build_balanced_cases` | One `BalancedCaseResult` per condition SELECT picked -- **two** for a condition that has a hand | Derived by hand; Ch 9 pp. 67-80 | [Method](ch09_balanced_airplane.md) | 221 |
| `modules.balance.lateral.lateral_aero_terms` | The L-7 wing-body term for one lateral case (design note 19 §6) | DATCOM 5.2.1.1; DATCOM 5.2.3.1; SELECT.BAS line 8690; Appendix C p. 446 | [The lateral balance: the empennage cases](ch09_balanced_airplane.md) | 2 |
| `modules.balance.ground.build_ground_cases` | The ground/landing conditions as assembled balanced cases (G-1) | 23.485; 23.499 | [The ground families: FAR 23.471 to 23.499](ch09_balanced_airplane.md) | 1 |
| `modules.balance.engine_cases.build_engine_cases` | The EM family: one balanced case per ENGLOADS condition that pairs with a flight state, per engine, in ENGLOADS's own order (note 66 D-66.4) | 23.361(a); 23.371(b); Ch 19 pp. 117-118; 25.361(a)(3); 25.371 | [The engine-mount cases](ch09_balanced_airplane.md) | 1 |
| `modules.balance.engine_out_cases.build_engine_out_cases` | The one-engine-out family, per speed: one computed case and its reflected twin (note 66 D-66.10…D-66.16) | 23.367 | [The one-engine-out cases](ch09_balanced_airplane.md) | 1 |
| `export.lra_model.build_lra_model` | Build the skeleton (geometry + topology; no loads, no units) | Derived by hand | [Method](ch12_export_sbeam.md) | 43 |

## Rows to complete

Every method is to have all three: a citation, a section of the manual and a test (design note 91, D-91.7; #503). The gates block, so each list below is empty.

**No citation in the function's description:** 0 of 90. none.

**No section of the manual names it:** 0 of 90. none.

**No test names it:** 0 of 90. none.
