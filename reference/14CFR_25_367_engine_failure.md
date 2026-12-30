# 14 CFR 25.367: unsymmetrical loads due to engine failure

Captured 2026-12-30 for design note 90 (#497, Q4): the Part 25 paragraph of the
engine-failure load types, and the one Part 25 paragraph that decides a safety
factor other than 1.5.

Source: the eCFR versioner API, title 14, part 25, section 25.367, the snapshot
dated 2025-01-01 (`ecfr.gov/api/versioner/v1/full/2025-01-01/title-14.xml`); the
same text is at `law.cornell.edu/cfr/text/14/25.367`. Neither page shows an
amendment line or a currency date, so the amendment level is **not recorded
here**. The spelling "anaylsis" is the source's.

> **§ 25.367 Unsymmetrical loads due to engine failure.**
>
> (a) The airplane must be designed for the unsymmetrical loads resulting from
> the failure of the critical engine. Turbopropeller airplanes must be designed
> for the following conditions in combination with a single malfunction of the
> propeller drag limiting system, considering the probable pilot corrective
> action on the flight controls:
>
> (1) At speeds between VMC and VD, the loads resulting from power failure
> because of fuel flow interruption are considered to be limit loads.
>
> (2) At speeds between VMC and VC, the loads resulting from the disconnection
> of the engine compressor from the turbine or from loss of the turbine blades
> are considered to be ultimate loads.
>
> (3) The time history of the thrust decay and drag build-up occurring as a
> result of the prescribed engine failures must be substantiated by test or
> other data applicable to the particular engine-propeller combination.
>
> (4) The timing and magnitude of the probable pilot corrective action must be
> conservatively estimated, considering the characteristics of the particular
> engine-propeller-airplane combination.
>
> (b) Pilot corrective action may be assumed to be initiated at the time maximum
> yawing velocity is reached, but not earlier than two seconds after the engine
> failure. The magnitude of the corrective action may be based on the control
> forces specified in § 25.397(b) except that lower forces may be assumed where
> it is shown by anaylsis or test that these forces can control the yaw and roll
> resulting from the prescribed engine failure conditions.

## What sloads reads from it

| Paragraph | Load type | Class | Safety factor |
|---|---|---|---|
| 25.367(a)(1) | ENGINE FAILURE VD | limit | 1.5 |
| 25.367(a)(2) | ENGINE FAILURE VC | ultimate as prescribed | 1.0 |
| 25.367 | ENGINE FAILURE LOW SPEED, ENGINE FAILURE ENTERED SPEED | limit | 1.5 |

The classes are the same as 14 CFR 23.367(a)(1) and (a)(2), so the two parts give
each load type one factor.
