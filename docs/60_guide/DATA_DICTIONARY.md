# `project.json` Input Data Dictionary

> **Generated file — do not edit by hand.** Produced by [`scripts/generate_data_dict.py`](../../scripts/generate_data_dict.py) from the `sloads/models/` dataclasses. Regenerate after any schema change: `.venv/bin/python scripts/generate_data_dict.py`.

Schema version: **90**.

This dictionary covers the **input** slices of `Project` (`sloads/models/project.py`) — the fields that make up a `project.json`. The result slices (`envelope`, `mass`, `loads`) are computed outputs and are out of scope.

**Column meaning & caveats:**

- *Type* / *Default* are introspected from the dataclass (`typing.get_type_hints` / `dataclasses.fields`) — authoritative.
- *Unit* is the unit the value is **stored** in, always Imperial; in a pair, `-` marks a member that does not convert.
- *Class* is what a value supplied in a file does: **required** (the record cannot be read without it), **input**, **override** (blank takes the owner's value, an entry governs) or **ignored** (the owner's value always governs). A default is what a missing key is read as, not a statement that the key is safe to omit: 0 or blank often means *not entered*.
- *Notes* reproduces the field's inline `# comment`.
- The same facts for a tool are in [`schema/project.schema.json`](../../schema/project.schema.json), which also names the owner of each override.
- *Owning page* and *Consumed by* are **slice-level**, not per-field: `workflow.py` tracks data flow per slice, so every field inherits its root slice's page and consumer list. Owning page is the workflow step that `produces` the slice (with a small override table in the generator for slices workflow doesn't attribute); *Consumed by* lists the calc modules whose source reads `.<slice>`.

## Project slice map

The top-level `Project` fields. `name`/`engineer`/`date` are free-text metadata; `schema_version` is set by `io.py`. The rest are the input slices detailed below.

| Slice | Type | Owning page | Consumed by | Role |
| --- | --- | --- | --- | --- |
| `engines` | `List[EngineInput]` | Engine Mount Loads / Geometry | `balance`, `engine`, `flap`, `one_engine_out`, `weight_estimate`, `wing_geometry` | Engine-mount inputs (one per engine) |
| `engine_layout` | `Optional[EngineLayout] (enum)` | Geometry | `wing_geometry` | Engine layout constraint (enum) |
| `weight` | `Optional[WeightInput]` | Weight & Mass Properties | `configuration`, `select`, `weight_envelope`, `weight_estimate`, `weight_onecg` | Weight database (WTESTIMA / WTONECG / WTENV) |
| `geometry` | `Optional[GeometryInput]` | Aerodynamic Data / Geometry / Weight & Mass Properties | `airloads`, `balance`, `configuration`, `flap`, `landing`, `net_loads`, `rolling`, `tail_span`, `weight_envelope`, `wing_geometry`, `wing_inertia`, `wing_variants` | Geometry single-source (WINGGEOM + fuselage + empennage) |
| `speeds` | `Optional[StructuralSpeedsInput]` | Structural Speeds | `aileron`, `engine`, `flap`, `flight_envelope`, `mach_limit`, `one_engine_out`, `rolling`, `structural_speeds`, `tab` | Structural design speeds & load factors (STRSPEED) |
| `aero` | `Optional[AeroInput]` | Wing Loads | `airloads`, `balance`, `net_loads`, `rolling`, `wing_variants` | Spanwise airload inputs (AIRLOADS) |
| `aero_coeffs` | `Optional[AeroCoefficientsInput]` | Aerodynamic Data | `balance`, `flight_envelope`, `one_engine_out`, `select`, `structural_speeds`, `wing_variants` | Airplane-less-tail aero coefficients (FLTLOADS input) |
| `flight_loads` | `Optional[FlightLoadsInput]` | Flight Envelope (V-n) | `balance`, `balloads`, `body_loads`, `flight_envelope`, `select`, `tail_span` | Flight envelope / balancing tail loads (FLTLOADS) |
| `wing_mass` | `Optional[WingMassInput]` | Weight & Mass Properties / Wing Loads | `balance`, `net_loads`, `rolling`, `wing_inertia`, `wing_variants` | Wing-mass distribution & load cases (WINGINER) |
| `fuselage_mass` | `Optional[FuselageMassInput]` | Weight & Mass Properties | `body_loads` | Fuselage mass distribution (SELECT / Ch 15) |
| `tail_mass` | `List[TailMassInput]` | Weight & Mass Properties | `tail_span` | Empennage surface mass override — derived from the component-tagged weight.items by default (plan 09 T-3) |
| `select_input` | `Optional[SelectInput]` | Aerodynamic Data / Geometry / Weight & Mass Properties | `select` | Critical-load selection inputs (SELECT) |
| `tail_loads` | `TailLoadsInput` | Aerodynamic Data / Geometry | `balloads`, `body_loads`, `select`, `tail_span`, `taildist` | Rational horizontal-tail inputs (via geometry.empennage) |
| `vtail_loads` | `VTailLoadsInput` | Geometry / Weight & Mass Properties | `balance`, `one_engine_out`, `select`, `tail_span`, `taildist` | Rational vertical-tail inputs (via geometry.empennage) |
| `aileron_loads` | `Optional[AileronLoadsInput]` | Aileron Loads / Geometry | `aileron`, `rolling`, `select` | Aileron simplified loads (AILERON) |
| `flap_loads` | `Optional[FlapLoadsInput]` | Flap Loads / Geometry | `flap` | Flap simplified loads (FLAPLOAD) |
| `tab_loads` | `Optional[TabLoadsInput]` | Tab Loads | `tab` | Tab simplified loads (TABLOADS) |
| `one_engine_out` | `Optional[OneEngineOutInput]` | One Engine Out | `balance`, `one_engine_out`, `select`, `tail_span` | One-engine-out v-tail loads (ONENGOUT) |
| `landing` | `Optional[LandingInput]` | Landing Loads | `balance`, `landing` | Landing loads (LANDLOAD / GEARLOAD) |
| `lra_mesh` | `Optional[LraMeshInput]` | Beam Model | — | LRA beam mesh: node count per member (design note 56 D-56.4) |
| `certification_basis` | `CertificationBasis (enum)` | Structural Speeds | — | Certification basis: part23 (default) or part25 (design note 80) |

## Field tables

One table per input dataclass, in slice order (nested types follow the slice that first references them). A field typed as another dataclass is detailed in that dataclass's own table.

### `EngineInput`

Complete input set for an engine-mount loads run.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `engine_designation` | `str` |  | input | `''` | e.g. "CONTINENTAL IO-520-BB" |
| `prop_designation` | `str` |  | input | `''` | e.g. "HAM STD 1803" |
| `engine_type` | `EngineType` |  | input | `EngineType.RECIPROCATING` |  |
| `limit_load_factor` | `float` | a load factor, in g | override | `0.0` | LIMNZ |
| `engine_weight_lb` | `float` | lb | override | `0.0` | ENGWT |
| `engine_cg` | `Tuple[float, float, float]` | in | override | `(0.0, 0.0, 0.0)` | XENG, YENG, ZENG |
| `prop_weight_lb` | `float` | lb | override | `0.0` | PROPWT |
| `prop_diameter_in` | `float` | in | input | `0.0` | PROPDIA |
| `prop_inertia` | `Optional[float]` | slug-ft² | input | `None` | measured propeller polar inertia, slug-ft^2 (overrides geometry) |
| `prop_blades` | `int` | a blade count | input | `0` | NOBLADES |
| `takeoff_rpm` | `float` | rev/min | input | `0.0` | TORPM |
| `max_cont_rpm` | `float` | rev/min | input | `0.0` | CONTRPM |
| `prop_cg` | `Tuple[float, float, float]` | in | override | `(0.0, 0.0, 0.0)` | XPROP, YPROP, ZPROP |
| `takeoff_hp` | `Optional[float]` | hp | input | `None` | TOHP |
| `max_cont_hp` | `Optional[float]` | hp | input | `None` | MAXCONTHP |
| `cylinders` | `Optional[int]` | a cylinder count | input | `None` | CYL |
| `max_engine_torque` | `Optional[float]` | ft-lb | input | `None` | ENGTORQ, ft-lb |
| `cruise_torque` | `Optional[float]` | ft-lb | input | `None` | CRUZTORQ, ft-lb |
| `hub_weight_lb` | `Optional[float]` | lb | input | `None` | HUBWT |
| `stop_time_s` | `Optional[float]` | s | input | `None` | DT, sudden-stoppage time |
| `rotors` | `List[Rotor]` |  |  | `[] (factory)` |  |
| `max_accel_torque` | `Optional[float]` | ft-lb | input | `None` | FAR 25.361(a)(3)(ii) max accelerating torque, ft-lb |
| `thrust_lb` | `Optional[float]` | lbf | input | `None` |  |
| `design_yaw_rate_rad_s` | `Optional[float]` | rad/s | input | `None` | concept real yaw rate (25.371) |
| `design_pitch_rate_rad_s` | `Optional[float]` | rad/s | input | `None` | concept real pitch rate (25.371) |
| `engine_mass_item` | `str` |  | input | `''` |  |
| `prop_mass_item` | `str` |  | input | `''` |  |
| `thrust_line_aft` | `Tuple[float, float, float]` | in | input | `(0.0, 0.0, 0.0)` |  |
| `thrust_line_fwd` | `Tuple[float, float, float]` | in | input | `(0.0, 0.0, 0.0)` |  |
| `prop_direction` | `RotorDirection` |  | input | `RotorDirection.CLOCKWISE` |  |
| `mounted_on` | `Optional[str]` |  | input | `None` | "fuselage" \| "wing" |
| `windmill_drag_cd` | `Optional[float]` | a disc drag coefficient (note 66 D-66.12a) | input | `None` |  |
| `feather_travel_time_s` | `Optional[float]` | s | input | `None` |  |

### `Rotor`

A turbine or compressor rotor, used for sudden-stoppage and gyro loads.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `diameter_in` | `float` | in | required | `**required**` | rotor diameter, inches |
| `weight_lb` | `float` | lb | required | `**required**` | rotor weight, lb |
| `max_rpm` | `float` | rev/min | required | `**required**` | signed; clockwise (pilot's view) is positive |
| `rotor_type` | `RotorType` |  | input | `RotorType.TURBINE` |  |
| `inertia` | `Optional[float]` | slug-ft² | input | `None` | measured polar inertia, slug-ft^2 (overrides geometry) |

### `WeightInput`

The single shared weight database read by every mass-properties module.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `estimation` | `Optional[WeightEstimationInput]` |  |  | `None` |  |
| `items` | `List[MassItem]` |  |  | `[] (factory)` |  |
| `envelope` | `Optional[WeightEnvelopeInput]` |  |  | `None` |  |
| `cg_cases` | `List[CgCase]` |  |  | `[] (factory)` |  |
| `max_landing_weight_lb` | `float` | lb | input | `0.0` | MLW -- SSOT (G-4); moved off LandingInput |
| `max_takeoff_weight_lb` | `float` | lb | input | `0.0` | MTOW -- SSOT (G-14); a single CG-independent |
| `max_zero_fuel_weight_lb` | `float` | lb | input | `0.0` | MZFW -- SSOT (note 63 D-63.5); 0 = not entered. |
| `inertia_basis` | `str` |  | input | `'distributed'` | Iyy, IZZ for 23.423(b), 23.443(b) and 23.367: |

### `WeightEstimationInput`

Mission inputs for WTESTIMA (the statistical weight estimate).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `airplane` | `str` |  | input | `''` |  |
| `max_continuous_hp` | `float` | hp | override | `0.0` | HP -- combined total; override value (see class doc) |
| `override_max_continuous_hp` | `bool` |  | input | `False` | use the stored total instead of the engine sum |
| `engine_count` | `int` | an engine count | override | `0` | NOENGS; 0 = derive from len(Project.engines) (#385, OV-1) |
| `seats` | `int` | a seat count | input | `1` | SEATS (170 lb each) -- total occupant seats |
| `crew` | `int` | a head count | input | `1` | flight crew (170 lb each); part of the operating |
| `cruise_hours` | `float` | an endurance in hours | input | `0.0` | HOURS on full tanks at cruise power |
| `baggage_lb` | `float` | lb | input | `0.0` | BAG |
| `pressurized` | `bool` |  | input | `False` | P$ = "P" |
| `engine_weight_type` | `EngineWeightType` |  | input | `EngineWeightType.RECIP_4CYCLE` |  |

### `MassItem`

One row of the weight database: a component's weight and station.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | required | `**required**` |  |
| `weight_lb` | `float` | lb | required | `**required**` |  |
| `x` | `float` | in | input | `0.0` |  |
| `y` | `float` | in | input | `0.0` |  |
| `z` | `float` | in | input | `0.0` |  |
| `ixx` | `float` | lb-in² | input | `0.0` |  |
| `iyy` | `float` | lb-in² | input | `0.0` |  |
| `izz` | `float` | lb-in² | input | `0.0` |  |
| `kind` | `MassItemKind` |  | input | `MassItemKind.EMPTY` |  |
| `component` | `Optional[MassComponent]` |  | input | `None` |  |
| `consumable` | `bool` |  | input | `False` |  |
| `usable_fuel` | `bool` |  | input | `False` |  |
| `wing_fraction` | `float` | a fraction of the ballast carried by the wing | input | `0.0` |  |
| `carriage` | `Optional[WingCarriage]` |  | input | `None` |  |
| `gear` | `Optional[GearLeg]` |  | input | `None` |  |
| `required_crew` | `bool` |  | input | `False` |  |
| `tank` | `str` |  | input | `''` |  |

### `WeightEnvelopeInput`

Structural weight/CG limits for WTENV (the discretionary-loading envelope).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `gross_weight` | `float` | lb | override | `0.0` |  |
| `aft_gross_pct_mac` | `float` | % | input | `0.0` |  |
| `fwd_gross_pct_mac` | `float` | % | input | `0.0` |  |
| `fwd_regardless_pct_mac` | `float` | % | input | `0.0` |  |
| `fwd_regardless_weight` | `float` | lb | input | `0.0` |  |
| `wing_surface` | `str` |  | input | `'wing'` |  |
| `xlemac` | `Optional[float]` | in | override | `None` |  |
| `mac` | `Optional[float]` | in | override | `None` |  |
| `fuselage_nose_x` | `Optional[float]` | in | override | `None` |  |
| `fuselage_tail_x` | `Optional[float]` | in | override | `None` |  |

### `CgCase`

One weight / centre-of-gravity case balanced over the flight envelope.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | required | `**required**` |  |
| `weight_lb` | `float` | lb | required | `**required**` |  |
| `xcg` | `float` | in | required | `**required**` |  |
| `zcg` | `float` | in | required | `**required**` |  |
| `analyses` | `set[AnalysisKind]` |  | input | `{<AnalysisKind.FLIGHT: 'flight'>} (factory)` |  |
| `role` | `Optional[GroundCaseRole]` |  | input | `None` |  |
| `loading` | `Optional[LoadingDefinition]` |  |  | `None` |  |

### `LoadingDefinition`

Which useful load is aboard for one weight/CG case (decision **D-25**).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `aboard` | `List[str]` |  | input | `[] (factory)` |  |
| `fractions` | `dict[str, float]` | the fraction of each named item aboard | input | `{} (factory)` |  |
| `ballast` | `Optional[MassItem]` |  |  | `None` |  |

### `GeometryInput`

The single geometry source of truth (Step G1): parametric layout, the WINGGEOM lifting-surface planforms, and the fuselage outline.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `surfaces` | `List[SurfaceInput]` |  |  | `[] (factory)` |  |
| `parametric` | `Optional[LayoutInput]` |  |  | `None` |  |
| `fuselage` | `Optional[FuselageOutline]` |  |  | `None` |  |
| `empennage` | `Optional[EmpennageInput]` |  |  | `None` |  |
| `landing_gear` | `Optional[LandingGearGeometry]` |  |  | `None` |  |
| `tanks` | `List[FuelTank]` |  |  | `[] (factory)` |  |

### `SurfaceInput`

One aerodynamic surface for WINGGEOM, defined by its edge polylines.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | required | `**required**` |  |
| `leading_edge` | `List[Tuple[float, float]]` | in, in | required | `**required**` |  |
| `trailing_edge` | `List[Tuple[float, float]]` | in, in | required | `**required**` |  |
| `symmetric` | `bool` |  | input | `True` |  |
| `elements` | `int` | a strip count (WINGGEOM's H) | input | `20` |  |
| `tip_cap_width_in` | `float` | in | input | `0.0` | rounded tip-cap width, in; 0 = square tip (OV-4) |
| `ref_axis_pct` | `Optional[float]` | % | input | `None` | fraction of chord; None -> not entered (R-7c) |
| `front_spar_x_in` | `Optional[float]` | in | override | `None` | fuselage station, in; None -> derived default (OR-121) |
| `rear_spar_x_in` | `Optional[float]` | in | override | `None` | fuselage station, in; None -> derived default (OR-121) |
| `sob_y_in` | `Optional[float]` | in | input | `None` | side-of-body butt line, in; None -> assumed fallback (BM-1) |
| `hinge_line` | `List[Tuple[float, float]]` | in, in | input | `[] (factory)` | control hinge axis; empty = not entered (D-54.1) |
| `control_load_mode` | `str` |  | input | `'smeared'` |  |
| `hinges_span_in` | `List[float]` | in | input | `[] (factory)` |  |
| `actuator_span_in` | `float` | in | input | `0.0` |  |

### `LayoutInput`

General configuration & layout: what the polylines cannot carry.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `datum_x` | `float` | in | input | `0.0` | fuselage station of the nose datum reference, in |
| `dihedral_deg` | `float` | deg | input | `0.0` | geometric dihedral |
| `root_waterline_z` | `float` | in | input | `0.0` | waterline of the root chord (25% MAC reference), in |
| `tail_type` | `TailType` |  | input | `TailType.CONVENTIONAL` | empennage arrangement |
| `h_tail_z` | `float` | in | input | `0.0` | h-tail vertical offset from root_waterline_z, in |
| `htail_dihedral_deg` | `float` | deg | input | `0.0` | declared stabilizer dihedral, deg (physics deferred, D-54.8) |

### `FuselageOutline`

The fuselage body outline: cross-sections ordered nose -> tail (Step G1).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `sections` | `List[FuselageSection]` |  |  | `[] (factory)` |  |
| `body_drag_waterline_z` | `float` | in | input | `0.0` | 0 -> derived (zw), marked assumed |
| `airplane_length_in` | `float` | in | override | `0.0` | LF; 0 -> derived from the outline length |
| `beam_waterline_z` | `float` | in | input | `0.0` |  |

### `EmpennageInput`

Single-source empennage + control-surface geometry (Step G6).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `htail` | `Optional[TailLoadsInput]` |  |  | `None` |  |
| `vtail` | `Optional[VTailLoadsInput]` |  |  | `None` |  |

### `LandingGearGeometry`

Single-source landing-gear geometry (Step G6b).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `main_gear` | `LandingGearInput` |  |  | `LandingGearInput() (factory)` |  |
| `nose_gear` | `LandingGearInput` |  |  | `LandingGearInput() (factory)` |  |
| `tread_in` | `float` | in | input | `0.0` | TREAD (distance between main wheels) |

### `FuelTank`

One fuel tank: where it starts and ends (design note 86 D-86.14, #111).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | required | `**required**` |  |
| `carrier` | `MassComponent` |  | input | `MassComponent.WING` |  |
| `inboard_y_in` | `float` | in | input | `0.0` |  |
| `outboard_y_in` | `float` | in | input | `0.0` |  |
| `front_chord_frac` | `float` | chord fraction | input | `0.0` |  |
| `rear_chord_frac` | `float` | chord fraction | input | `0.0` |  |
| `forward_x_in` | `float` | in | input | `0.0` |  |
| `aft_x_in` | `float` | in | input | `0.0` |  |
| `capacity_lb` | `float` | lb | input | `0.0` |  |
| `extents_assumed` | `bool` |  | input | `False` |  |

### `FuselageSection`

One fuselage cross-section station for the body outline (Step G1).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `x` | `float` | in | required | `**required**` |  |
| `width` | `float` | in | required | `**required**` |  |
| `height` | `float` | in | required | `**required**` |  |
| `z_centre` | `Optional[float]` | in | input | `None` |  |

### `TailLoadsInput`

Geometry/aero inputs for SELECT's rational horizontal-tail loads (Ch 9).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `aspect_ratio_wing` | `float` | an aspect ratio | override | `0.0` | [D] ARW (downwash; from the wing planform) |
| `aspect_ratio_htail` | `float` | an aspect ratio | input | `0.0` | [D] ARHT (tail lift slope) |
| `htail_area_sqft` | `float` | ft² | input | `0.0` | [D] ST |
| `htail_semispan_in` | `float` | in | input | `0.0` | [D] BLHTAIL (tail semi-span, inches) |
| `xt25` | `float` | in | input | `0.0` | [D] fuselage station of 25% tail MAC |
| `xt50` | `float` | in | input | `0.0` | [D] fuselage station of 50% tail MAC |
| `elevator_area_sqft` | `float` | ft² | override | `0.0` | [D] SE (total elevator area) |
| `elevator_fwd_hinge_sqft` | `float` | ft² | input | `0.0` | [D] SEFWDHL |
| `elevator_aft_hinge_sqft` | `float` | ft² | input | `0.0` | [D] SEAFTHL |
| `tail_incidence_deg` | `float` | deg | input | `0.0` | IT (WL to tail chord) |
| `wing_zero_lift_cruise_deg` | `float` | deg | input | `0.0` | IW, cruise config |
| `wing_zero_lift_enroute_deg` | `float` | deg | input | `0.0` | IW, enroute config |
| `wing_zero_lift_landing_deg` | `float` | deg | input | `0.0` | IW, landing config |
| `elevator_effectiveness` | `float` | a fraction of the tail lift slope | input | `0.0` | dalpha/ddelta_e as a fraction of AHT |
| `elevator_te_up_deg` | `float` | deg | input | `0.0` | EUP (full trailing-edge-up) |
| `elevator_te_down_deg` | `float` | deg | input | `0.0` | EDN (full trailing-edge-down) |
| `wing_lift_slope_per_rad` | `float` | a lift-curve slope, per radian | override | `0.0` | AW (gust downwash relief 1 - 36*aw/ARW) |
| `stabiliser` | `str` |  | input | `'F'` | STABILISER_TYPES code |
| `stabiliser_incidence_nu_deg` | `Optional[float]` | deg | input | `None` | required unless F (fixed) |
| `stabiliser_incidence_nd_deg` | `Optional[float]` | deg | input | `None` | required unless F (fixed) |
| `tail_stall_alpha_deg` | `float` | deg | input | `14.32` | \|alpha_tail\| limit (Torenbeek p326) |
| `clh_max` | `Optional[float]` | a lift coefficient (the h-tail's, design note 73) | input | `None` | \|C_L,h\| limit; blank -> Roskam Pt VII p44 by type |

### `VTailLoadsInput`

Geometry/aero inputs for SELECT's rational vertical-tail loads (Ch 9).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `vtail_area_sqft` | `float` | ft² | input | `0.0` | [D] SV |
| `vtail_span_in` | `float` | in | input | `0.0` | [D] BLHTAIL (vertical-tail span, inches) |
| `vtail_mac_in` | `float` | in | input | `0.0` | [D] VMAC (inches; VMAC_ft = VMAC_in/12) |
| `aspect_ratio_vtail` | `float` | an aspect ratio | input | `0.0` | [D] ARVT |
| `xv25` | `float` | in | input | `0.0` | [D] fuselage station of 25% vtail MAC |
| `xv50` | `float` | in | input | `0.0` | [D] fuselage station of 50% vtail MAC (ONENGOUT camber load) |
| `rudder_area_sqft` | `float` | ft² | override | `0.0` | [D] SR |
| `rudder_fwd_hinge_sqft` | `float` | ft² | input | `0.0` | [D] SRFWDHL |
| `rudder_aft_hinge_sqft` | `float` | ft² | input | `0.0` | [D] SRAFTHL |
| `wing_span_in` | `float` | in | override | `0.0` | [D] B (inches; IZZ uses B_ft = B_in/12; from the wing planform) |
| `rudder_deflection_deg` | `float` | deg | input | `0.0` | RD (full rudder) |
| `rudder_large_deflection_factor` | `float` | a chart factor (EFV) | input | `1.0` | EFV, entered (not the chart; #453) |
| `izz_slugft2` | `float` | slug-ft² | override | `0.0` | read on inertia_basis rod_estimate only; 0 -> the rods |
| `vtail_root_waterline_z` | `float` | in | input | `0.0` | 0 -> derived, marked assumed |
| `vtail_stall_alpha_deg` | `Optional[float]` | deg | input | `None` | \|alpha_vtail\| limit, deg |

### `LandingGearInput`

One landing-gear leg's strut geometry for LANDLOAD (tricycle gear only).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `axle_compressed` | `Tuple[float, float]` | in | input | `(0.0, 0.0)` | (X, Z) at 25% (oleo) / 100% (spring) deflection |
| `axle_static` | `Tuple[float, float]` | in | input | `(0.0, 0.0)` | (X, Z) static |
| `axle_extended` | `Tuple[float, float]` | in | input | `(0.0, 0.0)` | (X, Z) fully extended (reference) |
| `rolling_radius_in` | `float` | in | input | `0.0` | RM / RN |
| `strut` | `str` |  | input | `'O'` | a STRUT_TYPES code; normalised in __post_init__ |
| `carrier` | `Optional[GearCarrier]` |  | input | `None` | BODY \| WING -- no default (G-2) |
| `attach` | `Tuple[float, float, float]` | in | input | `(0.0, 0.0, 0.0)` | (X, Y, Z) trunnion / airframe node, in |
| `weight_lb` | `float` | lb | override | `0.0` | whole leg, trunnion down (G-12a) |

### `StructuralSpeedsInput`

Inputs for STRSPEED (design speeds & limit maneuver load factors).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `category` | `str` |  | input | `'N'` | a CATEGORIES code; normalised in __post_init__ |
| `weight_lb` | `float` | lb | override | `0.0` |  |
| `occupants` | `Optional[int]` | a head count | input | `None` | total souls on board; the FAR 23 seat-limit |
| `wing_area_sqft` | `Optional[float]` | ft² | ignored | `None` | else read from geometry wing |
| `vh_kt` | `float` | KEAS | input | `0.0` | max speed at sea level (KEAS) |
| `shoulder_altitude_ft` | `float` | ft | input | `0.0` | for the MC/MD Mach numbers AND the |
| `wing_surface` | `str` |  | input | `'wing'` |  |
| `chosen_vc` | `Optional[float]` | KEAS | input | `None` |  |
| `chosen_vd` | `Optional[float]` | KEAS | input | `None` |  |
| `chosen_va` | `Optional[float]` | KEAS | input | `None` |  |
| `chosen_vf` | `Optional[float]` | KEAS | input | `None` |  |
| `chosen_n` | `Optional[float]` | a load factor, in g | input | `None` | chosen positive maneuver load factor |
| `chosen_nneg` | `Optional[float]` | a load factor, in g | input | `None` | chosen negative maneuver load factor |
| `mach_limit` | `Optional[MachLimitInput]` |  |  | `None` | MACHLIM inputs (Project.speeds.mach_limit) |
| `vd_basis` | `VdBasis` |  | input | `VdBasis.SPEED_RATIO` |  |
| `mach_margin_min` | `Optional[float]` | Mach | input | `None` | None -> MACH_MARGIN_DEFAULT (0.07) |
| `mach_margin_basis` | `Optional[str]` |  | input | `None` | rational-analysis / HSPF justification |
| `vb_kt` | `Optional[float]` | KEAS | input | `None` |  |
| `no_yellow_arc` | `bool` |  | input | `False` | turbine / 23.335(b)(4): use VMO/MMO |
| `target_vne` | `Optional[float]` | KEAS | input | `None` | desired never-exceed VNE (KEAS) |
| `target_vno` | `Optional[float]` | KEAS | input | `None` | desired max structural cruise VNO (KEAS) |
| `target_vmo` | `Optional[float]` | KEAS | input | `None` | desired max operating VMO (KEAS, turbine) |
| `target_mmo` | `Optional[float]` | a Mach number (the concept MMO target) | input | `None` | desired max operating MMO (Mach, turbine) |
| `target_vfe` | `Optional[float]` | KEAS | input | `None` | desired flap extended VFE (KEAS) |

### `MachLimitInput`

Inputs for MACHLIM (the Mach-limit lines on the flight-limits diagram).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `max_operating_altitude_ft` | `float` | ft | input | `0.0` |  |
| `increment_ft` | `float` | ft | input | `1000.0` |  |

### `AeroInput`

The aerodynamic-input database read by AIRLOADS (one entry per surface).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `surfaces` | `List[AeroSurfaceInput]` |  |  | `[] (factory)` |  |

### `AeroSurfaceInput`

Per-surface aerodynamic inputs AIRLOADS needs on top of the WINGGEOM planform.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | input | `'wing'` |  |
| `section_slope` | `float` | a section lift-curve slope, per degree | input | `0.1075` | mo, section lift-curve slope, per degree |
| `taper_ratio` | `float` | ratio | override | `0.0` | tip chord / centreline chord (for TAU) |
| `tip_ratio` | `float` | ratio | override | `0.0` | rounded-tip width / semi-span (for TAU) |
| `tau` | `Optional[float]` | the Schrenk tip-shape factor | input | `None` | override; else computed from taper/tip ratio |
| `twist` | `List[Tuple[float, float]]` | in, - | input | `[] (factory)` | (Y, zero-lift angle deg), inboard->outboard |
| `target_cl` | `float` | a lift coefficient | input | `1.0` | wing CL the combined distribution is evaluated at |
| `profile_drag` | `List[Tuple[float, float]]` | in, - | input | `[] (factory)` | (Y, CDO) |
| `section_cm` | `List[Tuple[float, float]]` | in, - | input | `[] (factory)` | (Y, CM) |
| `sweep_deg` | `float` | deg | input | `0.0` |  |
| `design_mach` | `float` | Mach | input | `0.0` |  |
| `flaps_down` | `Optional[FlapsDownSectionInput]` |  |  | `None` |  |

### `FlapsDownSectionInput`

The wing's section data with the flaps in the landing position (design note 89 D-89.1, #491): AIRLOADS' own three spanwise tables, entered a second time for the landing run (Ref 1 pp. 49, 51; Appendix A pp. 171-179).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `twist` | `List[Tuple[float, float]]` | in, - | input | `[] (factory)` | (Y, zero-lift angle deg), flaps down |
| `profile_drag` | `List[Tuple[float, float]]` | in, - | input | `[] (factory)` | (Y, CDO), flaps down |
| `section_cm` | `List[Tuple[float, float]]` | in, - | input | `[] (factory)` | (Y, CM about 25 % chord), flaps down |

### `AeroCoefficientsInput`

Airplane-less-tail aerodynamic coefficient sets -- ``Project.aero_coeffs``.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `cruise` | `Optional[AeroCoeffSet]` |  |  | `None` |  |
| `flaps_down` | `Optional[AeroCoeffSet]` |  |  | `None` |  |
| `fuselage_moment` | `Optional[FuselageMomentInput]` |  |  | `None` |  |
| `lateral_body_aero` | `Optional[LateralBodyAeroInput]` |  |  | `None` | v54, L-7 |
| `clmax_clean` | `float` | a lift coefficient | input | `0.0` |  |
| `clmax_clean_neg` | `float` | a lift coefficient | input | `0.0` |  |
| `clmax_flap` | `float` | a lift coefficient | input | `0.0` |  |
| `power_cases` | `str` |  | input | `'off'` |  |

### `AeroCoeffSet`

One configuration's airplane-less-tail aerodynamic coefficients.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | required | `**required**` | "CRUISE" \| "LANDING" \| "ENROUTE" |
| `lift` | `Tuple[float, float, float, float, float]` | the C0..C4 polynomial coefficients of CL vs alpha | required | `**required**` | C0..C4 (CL vs alpha deg) |
| `drag` | `Tuple[float, float, float, float, float]` | the D0..D4 polynomial coefficients of CD vs CL | required | `**required**` | D0..D4 (CD vs CL) |
| `moment` | `Tuple[float, float, float, float, float]` | the M0..M4 polynomial coefficients of CM vs alpha | required | `**required**` | M0..M4 (CM vs alpha deg) |
| `stall_cl` | `float` | a lift coefficient | override | `0.0` |  |
| `neg_stall_cl` | `float` | a lift coefficient | input / override | `0.0` |  |
| `flaps_down` | `bool` |  | input | `False` |  |

### `FuselageMomentInput`

Munk slender-body fuselage pitching-moment increment (Step G4).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `enabled` | `bool` |  | input | `False` |  |
| `d_cm_dalpha` | `float` | a moment-coefficient slope, per degree | input | `0.0` | per degree; added to the airplane-less-tail M1 |

### `LateralBodyAeroInput`

Lumped wing-body lateral aero in sideslip -- ``Cy_beta`` / ``Cn_beta`` (L-7).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `enabled` | `bool` |  | input | `False` |  |
| `cy_beta` | `Optional[float]` | a side-force derivative, per degree | input | `None` | per degree; None -> DATCOM 5.2.1.1 |
| `cn_beta` | `Optional[float]` | a yawing-moment derivative, per degree | input | `None` | per degree about xw; None -> DATCOM 5.2.3.1 |

### `FlightLoadsInput`

Inputs for FLTLOADS (the V-n flight envelope + balancing tail loads).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `xtc` | `float` | in | input | `0.0` |  |
| `xtf` | `float` | in | input | `0.0` |  |
| `mn` | `float` | a Mach number | input | `0.1` |  |
| `altitudes_ft` | `List[float]` | ft | input | `[0.0] (factory)` |  |

### `WingMassInput`

Inputs for WINGINER (the spanwise wing-mass *shape* + load cases).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `tip_root_density_ratio` | `float` | ratio | input | `1.0` |  |
| `inboard_rib_y` | `float` | in | input | `0.0` |  |
| `surface` | `str` |  | input | `'wing'` |  |
| `panel_weight_override_lb` | `Optional[float]` | lb | override | `None` |  |
| `cases` | `List[WingLoadCase]` |  |  | `[] (factory)` |  |

### `WingLoadCase`

One critical wing condition WINGINER/NETLOADS evaluate (WINGINER.BAS 1660-1710).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `name` | `str` |  | required | `**required**` | "PHAA" / "ACRL" / "TORS" / ... |
| `case` | `Optional[int]` | a case index | input | `None` |  |
| `nz` | `Optional[float]` | a load factor, in g | input | `None` |  |
| `nx` | `Optional[float]` | a load factor, in g | input | `None` |  |
| `unbal_moment` | `Optional[float]` | lb-in | input | `None` | blank = derived on ACRL (D-52.2, v69) |
| `cl` | `Optional[float]` | a lift coefficient | input | `None` |  |
| `v_eas_kt` | `Optional[float]` | KEAS | input | `None` |  |
| `cg` | `Optional[str]` |  | input | `None` | mass state: a FLIGHT CG case name (D-63.6) |

### `FuselageMassInput`

Inputs for the fuselage net-load distribution (SELECT / Ref 1 Ch 15).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `stations` | `List[FuselageStation]` |  |  | `[] (factory)` |  |
| `stations_are_override` | `bool` |  | input | `False` |  |

### `FuselageStation`

One longitudinal fuselage reference station for the net-load integration.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `x` | `float` | in | required | `**required**` |  |
| `weight_lb` | `float` | lb | input | `0.0` |  |
| `y` | `float` | in | input | `0.0` |  |
| `z` | `float` | in | input | `0.0` |  |

### `TailMassInput`

Surface mass for one empennage surface's distributed inertia (plan 09 T-3).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `surface` | `str` |  | input | `'htail'` | "htail" \| "vtail" |
| `panel_weight_lb` | `float` | lb | input | `0.0` | whole surface (both sides for the h-tail) |
| `weight_is_override` | `bool` |  | input | `False` |  |

### `SelectInput`

Inputs for SELECT's critical-load search (Ch 9) beyond the V-n matrix.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `full_down_aileron_deg` | `float` | deg | override | `0.0` |  |
| `basic_airfoil_cm` | `float` | a moment coefficient | input | `0.0` |  |
| `wing_weight_lb` | `float` | lb | override | `0.0` |  |

### `AileronLoadsInput`

Inputs for AILERON (FAR 23.349 / 23.455 / CAM 3.222), Ref 1 Ch 16.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `down_deflection_deg` | `float` | deg | input | `0.0` | ADEG (full trailing-edge-down, +) |
| `up_deflection_deg` | `float` | deg | input | `0.0` | AUPDEG (full trailing-edge-up, magnitude) |
| `area_fwd_hinge_sqft` | `float` | ft² | override | `0.0` | SAFWD |
| `area_aft_hinge_sqft` | `float` | ft² | override | `0.0` | SAAFT |
| `surface` | `str` |  | input | `'aileron'` |  |
| `inboard_y_in` | `Optional[float]` | in | input | `None` | surface inboard butt line, in |
| `outboard_y_in` | `Optional[float]` | in | input | `None` | surface outboard butt line, in |
| `hinges_span_in` | `List[float]` | in | input | `[] (factory)` | hinge butt lines, in |
| `actuator_span_in` | `float` | in | input | `0.0` | actuator butt line, in; 0 = not entered |

### `FlapLoadsInput`

Inputs for FLAPLOAD (FAR 23.345 / 23.457), Ref 1 Ch 17.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `gust_load_factor` | `float` | a load factor, in g | override | `0.0` | NG (flaps-extended gust limit factor) |
| `flap_area_one_side_sqft` | `float` | ft² | override | `0.0` | SF |
| `flap_deflection_deg` | `float` | deg | input | `0.0` | DELTA |
| `flap_chord_ratio` | `float` | ratio | input | `0.0` | E = flap chord / wing chord |
| `nacelle_frontal_area_sqft` | `float` | ft² | input | `0.0` | AF (nacelle or fuselage frontal area) |
| `engine_butt_line_in` | `float` | in | input | `0.0` | BLPROP (0 -> fuselage-mounted) |
| `surface` | `str` |  | input | `'flap'` |  |
| `inboard_y_in` | `Optional[float]` | in | input | `None` | surface inboard butt line, in |
| `outboard_y_in` | `Optional[float]` | in | input | `None` | surface outboard butt line, in |
| `hinges_span_in` | `List[float]` | in | input | `[] (factory)` | hinge butt lines, in |
| `actuator_span_in` | `float` | in | input | `0.0` | actuator butt line, in; 0 = not entered |

### `TabLoadsInput`

Inputs for TABLOADS: the set of control-surface tabs to size (Ref 1 Ch 18).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `tabs` | `List[TabSpec]` |  |  | `[] (factory)` |  |

### `TabSpec`

One control-surface tab for TABLOADS (FAR 23.409 / CAM 3.224), Ref 1 Ch 18.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `surface` | `str` |  | input | `'htail'` | host surface (wing/htail/vtail) |
| `mac_in` | `float` | in | input | `0.0` | MACTAB (tab MAC chord, in) |
| `area_sqft` | `float` | ft² | input | `0.0` | STAB (tab area, sq ft; STAB_in = area_sqft*144) |
| `station_in` | `float` | in | input | `0.0` | BL (wing/htail) or WL (vtail) of tab MAC |
| `airfoil_chord_in` | `float` | in | input | `0.0` | CAIRFOIL (host-airfoil chord at the tab MAC, in) |
| `deflection_deg` | `float` | deg | input | `0.0` | DELTATAB (max tab deflection, deg) |

### `OneEngineOutInput`

Inputs for ONENGOUT (FAR 23.367, Reference 1 Ch 11; ONENGOUT.BAS).

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `thrust_decay_time_s` | `float` | s | input | `0.0` | TIME2DECAY (thrust -> 0) |
| `windmill_drag_time_s` | `float` | s | input | `0.0` | TIME2DRAG (windmill drag -> max) |
| `rudder_travel_time_s` | `float` | s | input | `0.0` | INCTIMERUD (time to full rudder) |
| `time_step_s` | `float` | s | input | `0.05` | DT (Euler step; program suggests 0.05) |
| `failed_engine_index` | `int` | an index into Project.engines | input | `0` | which Project.engines[] entry fails |
| `use_takeoff_power` | `bool` |  | input | `False` | MAXHP = take-off HP (else max-continuous) |
| `altitude_ft` | `Optional[float]` | ft | input | `None` | VC/VD; default: Project.speeds.shoulder_altitude_ft |
| `speeds_kt` | `List[float]` | KEAS | input | `[] (factory)` | default: [VC, VD, VMC or VS] from speeds |
| `izz_slugft2` | `float` | slug-ft² | input | `0.0` | read on inertia_basis rod_estimate only; 0 -> from the loading |
| `xcg_in` | `float` | in | input | `0.0` | 0 -> from each FLIGHT loading marched |
| `vmc_kt` | `Optional[float]` | KEAS | input | `None` | minimum control speed, KEAS, cited; blank -> VS substituted |
| `takeoff_altitude_ft` | `float` | ft | input | `0.0` | the low-end (VMC/VS) case's altitude |
| `mech_failure_decay_time_s` | `float` | s | input | `0.02` |  |

### `LandingInput`

Inputs for the ground-load conditions (LGFACTOR + LANDLOAD), Ref 1 Ch 20.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `strut_stroke_in` | `float` | in | input | `0.0` | SSTRUT (fully extended -> compressed) |
| `tire_od_in` | `float` | in | input | `0.0` | OD (outer diameter of tyre) |
| `hub_diameter_in` | `float` | in | input | `0.0` | ID (hub diameter) |
| `lift_factor` | `float` | a fraction of the airplane weight carried by the wing | input | `0.667` | L (wing lift factor; 0.667 FAR 23.473, 1.0 FAR 25.473) |
| `tail_down_angle_deg` | `float` | deg | input | `0.0` | GRA(3) (ground line to WL, tail-down bump) |
| `airplane_load_factor` | `Optional[float]` | a load factor, in g | input | `None` |  |

### `LraMeshInput`

How finely the LRA beam model is meshed -- one count per member.

| Field | Type | Unit | Class | Default | Notes |
| --- | --- | --- | --- | --- | --- |
| `wing_grids` | `Optional[int]` | a node count, not a length | input | `None` |  |
| `fuselage_grids` | `Optional[int]` | a node count, not a length | input | `None` |  |
| `htail_grids` | `Optional[int]` | a node count, not a length | input | `None` |  |
| `vtail_grids` | `Optional[int]` | a node count, not a length | input | `None` |  |

## Enumerations

- **`AnalysisKind`** — `FLIGHT` = `'flight'`, `GROUND` = `'ground'`. Which analysis a weight/CG case is run for (decision G-3).
- **`CertificationBasis`** — `PART23` = `'part23'`, `PART25` = `'part25'`. The certification basis a project's loads are built on (design note 80 D-80.1).
- **`EngineLayout`** — `SINGLE_NOSE` = `'1N'`, `TWIN_WING` = `'2W'`, `QUAD_WING` = `'4W'`. Where the engines sit, constrained to the layouts the suite models.
- **`EngineType`** — `RECIPROCATING` = `'R'`, `TURBOPROP` = `'T'`.
- **`EngineWeightType`** — `RECIP_4CYCLE` = `'RF'`, `RECIP_2CYCLE` = `'RT'`, `TURBOCHARGED` = `'TC'`, `TURBOPROP` = `'TP'`, `LIQUID_COOLED` = `'LC'`. Engine family used by WTESTIMA's installed-weight correlation (WTESTIMA.BAS     lines 230-290): the two-letter codes of the original program.
- **`GearCarrier`** — `BODY` = `'body'`, `WING` = `'wing'`. Which structure carries a landing-gear leg's reaction (decision G-2).
- **`GearLeg`** — `MAIN` = `'main'`, `NOSE` = `'nose'`. Which landing-gear leg a weight-database row belongs to (#384).
- **`GroundCaseRole`** — `AFT_MAX_LANDING` = `'aft_max_landing'`, `FWD_MAX_LANDING` = `'fwd_max_landing'`, `FWD_LIGHT` = `'fwd_light'`. The role a ``GROUND`` case plays in LANDLOAD's three-loading contract (G-3a).
- **`MassComponent`** — `WING` = `'wing'`, `FUSELAGE` = `'fuselage'`, `HTAIL` = `'htail'`, `VTAIL` = `'vtail'`. Which structural component a mass item is carried by (plan 11 B-2, step B1).
- **`MassItemKind`** — `EMPTY` = `'empty'`, `MINIMUM` = `'minimum'`, `DISCRETIONARY` = `'discretionary'`. Where a mass item sits in the loading hierarchy of WTONECG/WTENV.
- **`RotorDirection`** — `CLOCKWISE` = `'CW'`, `COUNTERCLOCKWISE` = `'CC'`.
- **`RotorType`** — `COMPRESSOR` = `'C'`, `TURBINE` = `'T'`.
- **`TailType`** — `CONVENTIONAL` = `'conventional'`, `T_TAIL` = `'t_tail'`, `V_TAIL` = `'v_tail'`, `CRUCIFORM` = `'cruciform'`. Empennage arrangement -- a **structural** classification (note 44 OR-134).
- **`VdBasis`** — `SPEED_RATIO` = `'speed_ratio'`, `MACH_MARGIN` = `'mach_margin'`. Which regulatory route sets the design dive speed VD (F25-2).
- **`WingCarriage`** — `PANEL` = `'panel'`, `POINT` = `'point'`. How a member carries a mass row (design note 63 D-63.3, design note 86 D-86.6).

