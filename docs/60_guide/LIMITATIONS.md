# Known Limitations and Open Items

> **Generated file — do not edit by hand.** Produced by [`scripts/limitations.py`](../../scripts/limitations.py) from `docs/30_future/limitations.yaml`.

What sloads does not yet calculate, has not yet shown, or delivers in a form that is known to be incomplete. Each entry is an open issue of the repository `Sean074/sloads`, or an item its owner has parked, and leaves this page when it is closed. Read it before you rely on a load for a case that may not be here.

What sloads is built for, and the limits that are choices and not open items, are in [Scope and Applicability](../20_theory/04_scope_and_applicability.md). The assumptions of each method are in its chapter of the theory manual. Every report carries a coverage table that classifies each regulation for that run.

## Regulation coverage

### A Part 25 project runs the Part 23 gust and manoeuvre envelope

[#410](https://github.com/Sean074/sloads/issues/410). VB is not computed and the 66 ft/s gust line at VB is absent. The manoeuvring load factor n1 is an entered value and is not checked against 14 CFR 25.337. VC is not checked against VMO (25.1505). Every flight load of a Part 25 airplane comes from the Part 23 envelope.

*Closed when:* The transport envelope is built from its design note and each case states its basis.

### The landing cases are Part 23's on every basis

[#411](https://github.com/Sean074/sloads/issues/411). 14 CFR 25.473 asks for lift equal to weight, a 10 ft/s sink at the design landing weight and 6 ft/s at the maximum take-off weight. There is no 6 ft/s case at take-off weight and no pairing of the two weights.

*Closed when:* The 25.473 case set is delivered beside the Part 23 one, selected by the basis.

### Four further Part 25 gaps for an ATR-class airplane

[#412](https://github.com/Sean074/sloads/issues/412). A twin-wheel main gear is one leg, so per-wheel and axle loads are not delivered. The reserve-fuel case of 25.343(b) is missing. The flutter Mach check is the general-aviation formula. The yaw overswing of 25.351 is missing, which leaves the fin manoeuvre load low by a factor of about 1.3 to 1.5 in that phase.

*Closed when:* Each gap is ranked against the method's error bar, then built or parked with its number.

*Stated in:* [04_scope_and_applicability.md](../20_theory/04_scope_and_applicability.md).

### The rolling manoeuvre at zero load factor is not a case

[#437](https://github.com/Sean074/sloads/issues/437). 14 CFR 25.349(a) asks for the roll at zero and at two-thirds of n1. Only the two-thirds roll is balanced, selected and delivered. Measured on ga6_normal at VD, the nose-down root torsion about the loads reference axis is four times larger in the zero-g roll (-36,750 against -9,250 lb-in).

*Closed when:* The zero-g roll has its own wing slot and is a delivered case (design note 77).

### The steady roll is delivered for the down-going aileron side only

[#438](https://github.com/Sean074/sloads/issues/438). The up-going aileron side sets the nose-up torsion extreme about the loads reference axis and no slot delivers it. On a prototype run of the ATR 42 it exceeds the symmetric nose-up torsion by 11 % to 148 %, by station.

*Closed when:* The up-aileron roll has its own wing slot and is a delivered case (design note 78).

### The unsymmetrical gust of 25.349(b) is not a case

[#439](https://github.com/Sean074/sloads/issues/439). No case carries 100 % of the wing air load on one side of the airplane and 80 % on the other.

*Closed when:* The 100/80 gust is a delivered wing case and a balanced airplane case, both hands (design note 79).

### The accelerated roll is not carried as two different wing loads

[#440](https://github.com/Sean074/sloads/issues/440). The wing analysis delivers the 100 % side only and reacts the roll with the wing's own inertia. The airplane case loads both wings alike and adds one lumped couple at the wing centre, reacted by the whole airplane's inertia. The two disagree for one physical case.

*Closed when:* The airplane case carries the 100 % and the 75 % wing, reacted by the whole airplane's roll inertia.

### The flaps-down slipstream and head-on gust of 25.345(b) are on the flap panel only

[#494](https://github.com/Sean074/sloads/issues/494). Both effects are in the flap's own panel load. No airplane case carries them, so the wing, tail and fuselage loads of the deck omit them.

*Closed when:* The 25.345(b) conditions are balanced airplane cases.

### No pressure load is calculated and the cabin differential is not stated

[#456](https://github.com/Sean074/sloads/issues/456). sloads computes no pressurisation load by decision. The pressure cases are the stress team's, and today no delivered file tells them which differential goes with which case.

*Closed when:* The deck and the report state the cabin differential for each case and apply it to none.

### An acrobatic project is refused

Parked, with no issue: *Acrobatic rolling conditions (23.349(a)(1))* in the parked list of the repository. The acrobatic rolling conditions of 14 CFR 23.349(a)(1), 60 % on the other side and condition F, are not built. A project of category A stops with a message naming the rule and delivers no loads.

*Closed when:* Not scheduled. Reopened with an acrobatic design and a sourced acrobatic fixture.

### The gust is quasi-static; the tuned discrete and continuous gusts of 25.341 are not calculated

Parked, with no issue: *Dynamic gust response (25.341(a)* in the parked list of the repository. The gust load factor is Pratt's formula. On atr42_300 at VC the rigid airplane under the tuned gust is 7 to 17 % below it, so the rigid part is conservative. The flexible response is not calculated; on large transports it is conservative for the fuselage and not for the engine mounts and wingtips (owner statement), so those loads may be delivered low. The dynamic gust is out of scope for sloads and is sbeam's analysis.

*Closed when:* Not in sloads. A Part 25 gust-critical component is analysed in sbeam.

### The ground cases have no fuselage station distribution

[#31](https://github.com/Sean074/sloads/issues/31). The fuselage shear, bending and torsion tables are flight cases only. The ground cases are in the deck, and no per-station fuselage view of them is delivered.

*Closed when:* The ground family has its own per-station fuselage envelope, each station naming its case.

### The ground gust of 23.415 and 25.415 is not calculated

Parked, with no issue: *F25-5* in the parked list of the repository. No control surface or control system load comes from a ground gust.

*Closed when:* The ground gust module is built. For powered controls it is part of issue 458.

### The dive speed margin checks the Mach term only

Parked, with no issue: *Upset-criterion speed increase* in the parked list of the repository. 14 CFR 25.335(b) asks for the greater of the Mach margin and the upset manoeuvre. Only the Mach term is evaluated, so the margin check does not show that the dive speed is sufficient, and every output of that route says so.

*Closed when:* The upset criterion is evaluated beside the Mach margin.

### The aileron's own lift increment is not distributed along the wing

[#14](https://github.com/Sean074/sloads/issues/14). The accelerated-roll airplane case applies the unbalanced rolling moment as one couple at the wing's aerodynamic centre. The air load of the deflected aileron is not on the wing strips.

*Closed when:* The aileron's lift increment is on the wing strips of the rolling cases.

### The aileron has no hinge moment

[#375](https://github.com/Sean074/sloads/issues/375). The elevator and rudder state a hinge moment with their spanwise loads. The aileron delivers its surface load only, and no wing case states the hinge moment of its aileron.

*Closed when:* The aileron hinge moment is integrated for every wing case and both aileron pressure cases.

### Control surfaces and control systems are analysed as reversible only

[#457](https://github.com/Sean074/sloads/issues/457), with [#458](https://github.com/Sean074/sloads/issues/458), [#459](https://github.com/Sean074/sloads/issues/459), [#460](https://github.com/Sean074/sloads/issues/460), [#463](https://github.com/Sean074/sloads/issues/463), [#464](https://github.com/Sean074/sloads/issues/464), [#465](https://github.com/Sean074/sloads/issues/465). A powered, irreversible control system has no actuator loads, no blowdown, no control system loads under 25.395, no failure states with their 25.302 factors, and no spoiler. Every control surface load delivered is the manual-control one of Part 23.

*Closed when:* Design note 83's steps are built for the aileron, then the elevator, rudder and spoiler.

### The wing has no case for an aileron failure state

[#462](https://github.com/Sean074/sloads/issues/462). No wing case holds one aileron hard over, its recovery, or a floating aileron, and no 1 g level flight case exists to start them from.

*Closed when:* The cases of design note 85 are delivered, each at its 25.302 factor.

### The control surface jam of 25.671(c)(3) is not addressed

[#466](https://github.com/Sean074/sloads/issues/466). No jam case is delivered and no statement says a jam cannot occur or can be overpowered.

*Closed when:* The owner's choice is recorded, and any case it adds has an id, a factor and a gate.

## Method

### A balanced point capped by Mach is published with extrapolated coefficients and no mark

[#32](https://github.com/Sean074/sloads/issues/32). Such a point sits above its Mach-adjusted stall lift coefficient, so its coefficients are taken past the fitted curve. Nothing in the tables marks it. Parked with the number zero.

*Closed when:* Every table that shows such a point marks it.

### The Mach correction of the lift slope differs between the wing and the tail

[#415](https://github.com/Sean074/sloads/issues/415). The wing gust slope is scaled by the two-dimensional factor, which at aspect ratio 12 and Mach 0.5 gives a gust increment about 3 % to 5 % high. The tail slope and the downwash slope carry no Mach correction. The downwash constant is 36 where the exact value is 36.48.

*Closed when:* One owner applies the finite-wing correction to the wing and the tail.

### Control effectiveness outside the chart has not been ranked

[#454](https://github.com/Sean074/sloads/issues/454). The small-deflection cubic sits above the digitised figure at small area ratios, and the elevator factor can exceed 1. The effect on a tail load has not been measured.

*Closed when:* Each difference is measured on a delivered tail load, then fixed or parked with its number.

### Fuel is spread by chord squared at one waterline

[#488](https://github.com/Sean074/sloads/issues/488). A part load scales the whole tank. A real tank fills from its lowest point, so on a wing with dihedral the fuel centre of gravity moves outboard and up as it fills. The effect on wing bending relief has not been ranked.

*Closed when:* The effect is ranked from a design note, then built or parked with its number.

### Fuel is spread over the tanks in proportion, not burned in sequence

[#425](https://github.com/Sean074/sloads/issues/425). A burn sequence changes wing bending relief. Every shipped example has one tank a side, so no delivered load moves today.

*Closed when:* A burn order is an input that the payload corners and the fuel vector read.

### The peak windmilling drag of a turboprop is an upper bound unless entered

[#421](https://github.com/Sean074/sloads/issues/421). With no entered windmill drag coefficient the one-engine-out cases use the fixed-pitch disc bound of 0.502. On the ATR 42 at VD that is 20,319 lb of drag, 13.2 times the live engine's thrust.

*Closed when:* A sourced drag at the fine-pitch limit replaces the bound.

### The body's moment in sideslip is left out of the rudder and one-engine-out conditions

[#390](https://github.com/Sean074/sloads/issues/390). The wing-body sideslip derivatives are off by default and enter only the balanced lateral cases. The relative error of leaving the body's moment out of the fin conditions is not stated.

*Closed when:* The page states the fin's and the body's shares and the sensitivity of the engine-out case.

### The fuselage's own aerodynamic pitching moment is not on the fuselage beam

Parked, with no issue: *M4-19* in the parked list of the repository. It is one slope in the trim solution, by the ideal-flow form, which overstates the slope of a real wing and body by 10 % to 40 %. No fuselage station carries it as a load.

*Closed when:* A strip method distributes it along the body.

### The propeller wake does not load the wing

Parked, with no issue: *Power effects on the wing* in the parked list of the repository. An entered thrust acts at each hub. The slipstream's effect on the wing span load is not calculated in any case.

*Closed when:* The wake's effect on the span load is built from its design note.

### The flaps-down span load is not faired at the flap edge

Parked, with no issue: *Faired flap edge* in the parked list of the repository. Fairing would move root bending by 2 %. The strip beside the flap edge is loaded about a fifth high on the Appendix A airplane, and more on the ATR wing.

*Closed when:* Reopened only for local structure at the flap edge.

### The engine-out yaw-damping angle divides a true lateral speed by an equivalent airspeed

Parked, with no issue: *Engine-out yaw-damping angle on true airspeed* in the parked list of the repository. Registered although it is the method's own assumption, because it is unconservative on the 23.367 fin loads. On the ATR 42 at VD, true airspeed raises the peak fin load by 1.0 %, and by 2.3 % with a 0.005 s time step in place of the entered 0.05 s. Kept, faithful to the source listing.

*Closed when:* Reopened with a printed one-engine-out oracle, or a fin sized within that margin.

### The atmosphere is the source's curve fit, with the tropopause at 35,332 ft

Parked, with no issue: *P-5* in the parked list of the repository. The 1976 standard puts the tropopause at 36,089 ft. Below 35,000 ft the two agree within 0.13 %; above it they part.

*Closed when:* Reopened when an example flies above the tropopause.

## Validation

### The swept-wing and one-engine-out methods have no printed oracle

[#20](https://github.com/Sean074/sloads/issues/20). Their printed results are in Appendix B of the source, which is not in the copy held. Both rest on physics closures and listing checks alone.

*Closed when:* A legible Appendix B, or the original input and output files, is supplied.

### Eight printed results of Appendix A are neither in the report nor registered as left out

[#246](https://github.com/Sean074/sloads/issues/246). For each, the report neither prints the value nor says why it does not.

*Closed when:* The owner rules on each, to add it or to register the exclusion.

## Tool and documentation

### The printed report is built on a reduced copy of the project

[#489](https://github.com/Sean074/sloads/issues/489). The report computes from the inputs the FAR 23 programs read. It cannot show Part 25 or power-on loads, and some of its loads differ from the deck's for the same case. The deck and the package's data files are built on the project as entered.

*Closed when:* The printed report is built on the project as entered and matches the deck.

### The load case index carries loads for engine-mount cases only

[#209](https://github.com/Sean074/sloads/issues/209). Its six load columns are the engine mount's. Measured 2026-09-07, 344 of 347 rows on ga6_normal carry a blank load. The loads of the other cases are in their own files.

*Closed when:* The index states a load for every case, or drops the columns.

### The report states the aileron deflection schedule in words, without its numbers

[#305](https://github.com/Sean074/sloads/issues/305). The source prints the deflections at VA, VC and VD. The module computes them and publishes only the governing loads.

*Closed when:* The module publishes each deflection and the report prints them.

### A load distribution from another model cannot be read in

[#279](https://github.com/Sean074/sloads/issues/279). sloads writes its distributions and cannot read one back, so a distribution from another model cannot be checked against this analysis inside the tool.

*Closed when:* An import is built from its design note.

### An assessment case is a symmetric flight case

[#536](https://github.com/Sean074/sloads/issues/536). sloads assess runs a stated flight condition: a condition of the V-n table, or a steady load factor at a stated speed. A rolling condition is refused, and no ground case is built. The mass state is one of the project's weight and CG cases; a fuel state or payload of its own is not stated.

*Closed when:* The tool takes ground cases, rolling conditions and a stated loading.
