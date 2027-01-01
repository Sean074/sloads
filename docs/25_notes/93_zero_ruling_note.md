# What a zero means in each input field: one column of the field registry (design note 93; #537)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: SHIPPED 2027-01-01** (#537). AGREED 2027-01-01 by the owner, in chat: the approach (one column on the field
registry, one check that reads it), the field table of §4, and the recommendations on Q1 to Q3
(§7), each ruled as recommended.

**Scope.** Every numeric input field states what a zero in it means, in one place. A zero that is
never a value is refused by field before a load is delivered from it. The ruling of a field is one
word on its registry row, and a field added later cannot land unruled.

Out of scope: a field a project file lacks (#515, `io.absent_inputs`); an empty table and an
absent optional section (#538); ranges other than zero (a negative area, a Mach number above one);
any change to a delivered number of a shipped example.

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md), the row "A field a project file
lacks", which this note extends to a zero that is present. No equation is added.

## 1. The problem, measured

P1 rule 9: never return a guess. #515 named every field a file lacks and left "a zero that is
present" to a ruling. The sweep of #477 set each non-zero number of three shipped examples to zero
in turn and compared the module files and the LRA deck.

| Example | Zeroed | Unchanged | Refused or warned | Changed in silence |
|---|---|---|---|---|
| `ga6_normal` | 111 | 19 | 47 | 44 |
| `atr42_300` | 123 | 23 | 50 | 48 |
| `baron_58` | 118 | 22 | 43 | 51 |

66 distinct fields changed a delivery in silence (the list is #537's body).

## 2. Assumptions of the existing code, and which stop holding

| Assumption today | After this note |
|---|---|
| A model default of `0.0` means "not entered", and each module refuses what it needs | Holds. A use-site refusal stays where it carries context the registry does not |
| A zero that is present is a value, whatever the field | Stops holding for a `NEVER` field |
| `field_registry.FieldEntry` classifies a field's origin and owner only | Gains `zero`; the completeness guard covers it |

## 3. Decisions

| ID | Decision |
|---|---|
| D-93.1 | `FieldEntry` gains `zero: Zero`, an enum: `VALUE` (zero is a real value), `BLANK` (zero is not entered, and the field derives or is optional), `NEVER` (zero is never a value), `NEVER_IF_ENTERED` (never zero once the record that holds it exists: a rotor's diameter, a tab's chord). Text and flag fields carry none |
| D-93.2 | One owner reads the column: `field_registry.zero_refusals(project) -> List[str]`, one sentence per `NEVER` field that holds a zero, each starting with the field's dotted path. A list member is named with `[]` once |
| D-93.3 | It refuses at the delivery: the issue package, the LRA deck, the printed report and `sloads assess` (Q1). On a page the module still runs |
| D-93.4 | The same sentences are consistency warnings (`zero_never_a_value`) on the page that edits the field, so a project with such a zero still opens and the page says what to fix |
| D-93.5 | A conditional case the column cannot state (`landing.strut_stroke_in` matters only with no entered load factor) is marked `VALUE` and refused at its use site, with the reason in a comment there |
| D-93.6 | The generated input reference (`DATA_DICTIONARY.md`) gains the column |
| D-93.7 | The existing use-site refusals stay (zero rpm on an engine with a propeller; those of #477) |
| D-93.8 | A field not in §4 is ruled at the build by measurement: its zero already refused by name → `NEVER`; its zero changes no delivery on any shipped example → `VALUE`; anything else is brought to the owner before it is marked |

## 4. The ruled fields (the 66 of #537)

**`NEVER`.** `geometry.empennage.htail`: `htail_area_sqft`, `aspect_ratio_htail`, `xt25`, `xt50`.
`geometry.empennage.vtail`: `vtail_area_sqft`, `vtail_mac_in`, `aspect_ratio_vtail`, `xv25`,
`xv50`, `rudder_deflection_deg`, `rudder_large_deflection_factor`. `geometry.landing_gear`:
`main_gear.rolling_radius_in`, `nose_gear.rolling_radius_in`, `tread_in`. `landing`: `tire_od_in`,
`hub_diameter_in`. `aero_coeffs`: `clmax_clean`, `cruise.stall_cl`. `aero.surfaces[]`:
`target_cl`. `aileron_loads`: `down_deflection_deg`, `up_deflection_deg`. `flap_loads`:
`flap_deflection_deg`, `flap_chord_ratio`. `weight.envelope`: `aft_gross_pct_mac`,
`fwd_gross_pct_mac`, `fwd_regardless_pct_mac`, `fwd_regardless_weight`.

**`NEVER_IF_ENTERED`.** `engines[]`: `prop_blades` (an engine with a propeller),
`rotors[].diameter_in`, `rotors[].max_rpm`, `rotors[].weight_lb`. `tab_loads.tabs[]`:
`deflection_deg`, `mac_in`.

**`BLANK`.** `speeds`: `chosen_vc`, `chosen_vd` (the regulatory minimum; a replaced entry is
stated, #477), `vh_kt` (no cap on VC). `geometry.empennage.htail`: `aspect_ratio_wing`,
`wing_lift_slope_per_rad` (the wing planform), `elevator_area_sqft`. `geometry.empennage.vtail`:
`rudder_area_sqft`. `flap_loads`: `flap_area_one_side_sqft`, `gust_load_factor`.
`geometry.fuselage.airplane_length_in`. `geometry.surfaces[].front_spar_x_in`.
`select_input.wing_weight_lb`.

**`VALUE`.** `geometry.fuselage`: `beam_waterline_z`, `sections[].x`.
`geometry.parametric.dihedral_deg`. `wing_mass`: `inboard_rib_y`, `tip_root_density_ratio` (a
mass that tapers to nothing at the tip). `speeds.shoulder_altitude_ft` (sea level).
`flight_loads.mn` (aero data referred to zero Mach). `aero.surfaces[].tau` (a typed zero is a
correction of zero; blank is `null`). `weight.items[]`: `ixx`, `iyy`, `izz`. `weight.estimation`:
`seats`, `crew`, `baggage_lb`, `cruise_hours`. `engines[].hub_weight_lb`. `flap_loads`:
`engine_butt_line_in`, `nacelle_frontal_area_sqft`. `landing`: `tail_down_angle_deg`,
`lift_factor` (a free number by design note 37 LF-4), `strut_stroke_in` (D-93.5).

## 5. Steps

One item, #537, raised to tier L: the column and its guard; the owner function and the refusal
(D-93.3); the warning; the generated reference; the gate.

## 6. Gates

| ID | Gate | Expected |
|---|---|---|
| G-93.1 | Every numeric field of the registry carries a `zero` value | No unruled field; a planted row with none fails |
| G-93.2 | Each non-zero number of `ga6_normal`, `atr42_300` and `baron_58` set to zero in turn | A refusal or a warning that names the field, or no change in any module file or the deck, or the field is `VALUE` or `BLANK`. Silent and unruled: 0 (today 44, 48, 51) |
| G-93.3 | Each `NEVER` field of §4 zeroed on an example that holds it | The refusal's sentence starts with the field's dotted path |
| G-93.4 | A `NEVER_IF_ENTERED` field at zero with its record absent (a jet's `prop_blades`) | Not refused |
| G-93.5 | The five shipped examples and the eight released fixtures | `zero_refusals` is empty; the frozen Imperial baseline is unchanged |
| G-93.6 | A project with a `NEVER` zero opened in the GUI reader | It loads, and the page of the field carries the warning |

## 7. Questions

| # | Question | Ruling (owner, 2027-01-01) |
|---|---|---|
| Q1 | Where does a `NEVER` zero refuse? A new project starts with zeros on every page, so refusing every module until every page is filled would break page-by-page entry. | **Ruled:** refuse at the delivery: the issue package, the LRA deck, the printed report and `sloads assess`. On a page, the module still runs and the page carries the warning (D-93.4) |
| Q2 | `weight.envelope` percentages are `NEVER`: a CG limit at exactly 0 % MAC is refused. Acceptable? | **Ruled:** yes; a limit on the leading edge of the MAC is not a real limit |
| Q3 | `xt25`, `xt50`, `xv25`, `xv50` are `NEVER`: a tail station of zero is refused, which assumes the datum is never at the tail. Acceptable? | **Ruled:** yes |
