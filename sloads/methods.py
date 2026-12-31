"""The methods of sloads, by name: the list the method map is collected from
(design note 91, D-91.5, D-91.6).

A *method* is a calculation a reader of the theory manual would look up: an
equation of the source, a search, a balance, a distribution. The method map
(``docs/20_theory/METHODS.md``, written by ``scripts/methods.py``) has one row
for each registered module's ``run`` and one for each function named here. For
each it gives what the function's own description cites, the chapter section
that names it on a ``Code:`` line and the tests that call it.

This module is data only. A name is the dotted path below ``sloads``; a name
that does not resolve to a function fails ``tests/test_methods.py``.
"""

from __future__ import annotations

from typing import Tuple

#: The calculation owners beyond each registered module's ``run``, in the order
#: of the analysis.
METHODS: Tuple[str, ...] = (
    # Atmosphere, speeds and the envelope
    "constants.standard_atmosphere",
    "constants.dynamic_pressure_psf",
    "constants.gust_alleviation_factor",
    "constants.gust_ude_fps",
    "modules.structural_speeds.maneuver_load_factors",
    "modules.structural_speeds.design_speed_values",
    "modules.mach_limit.mach_limit_lines",
    "aero_curves.lift_cl",
    "aero_curves.drag_cd",
    "aero_curves.moment_cm",
    "aero_curves.stall_limits",
    "modules.flight_envelope.build_envelope",
    "modules.flight_envelope.gust_at_vf",
    # Weights and the mass model
    "modules.weight_estimate.estimate",
    "modules.weight_onecg.case_mass_properties",
    "modules.weight_envelope.envelope",
    "mass_distribution.derive_case_loadings",
    "mass_distribution.payload_corner",
    "mass_distribution.fuel_vector",
    "fuel_tanks.tank_strips",
    "airplane_inertia.flight_inertias",
    # The wing
    "modules.wing_geometry.geometry_properties",
    "modules.airloads.schrenk_distribution",
    "modules.airloads.air_load_distribution",
    "modules.wing_inertia.wing_inertia_distribution",
    "modules.net_loads.build_net_loads",
    "modules.net_loads.to_loads_ref_axis",
    "modules.rolling.complete_rolling_case",
    "modules.rolling.steady_roll_deflection",
    "modules.rolling.aileron_cm_increment",
    "modules.select.select_wing",
    "modules.wing_variants.wing_variant_table",
    "modules.wing_variants.flaps_down_picks",
    # The empennage
    "modules.select.select_htail",
    "modules.select.elevator_load",
    "modules.select.select_vtail",
    "modules.select.rudder_load_parts",
    "modules.select.vtail_sideslip_derivatives",
    "modules._vtail.lift_curve_slope",
    "modules._vtail.rudder_effectiveness",
    "modules._vtail.large_deflection_factor",
    "modules.tail_span.build_tail_span",
    "modules.tail_span.induced_roll_moment",
    "modules.taildist.chordwise_pressures",
    # The fuselage
    "modules.select.select_fuselage",
    "modules.select.substitute_conditions",
    "modules.body_loads.body_distribution",
    "fuselage_moment.munk_slope_per_rad",
    # Control surfaces
    "modules.aileron.aileron_loads",
    "modules.flap.flap_loads",
    "modules.tab.tab_load",
    # Engines
    "modules.engine.gyro_thrust",
    "modules.engine.ideal_static_thrust",
    "modules.one_engine_out.windmill_drag",
    "modules.one_engine_out.march_states",
    "modules.one_engine_out.vtail_cases",
    # Ground
    "modules.landing.drop_energy_ratio",
    "modules.landing.governing_load_factors",
    "modules.landing.landing_reactions",
    "gear_loads.gear_case_loads",
    # The balanced airplane and the deck
    "modules.balance.air.assemble",
    "modules.balance.air.build_balanced_cases",
    "modules.balance.lateral.lateral_aero_terms",
    "modules.balance.ground.build_ground_cases",
    "modules.balance.engine_cases.build_engine_cases",
    "modules.balance.engine_out_cases.build_engine_out_cases",
    "export.lra_model.build_lra_model",
)
