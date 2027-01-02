# Chapter 7 (engine-mount loads): the record moved from the chapter

*Record (P1 §3.3, §10.2). Moved from `docs/20_theory/ch07_engine_loads.md` on 2027-01-01,
when the chapter took the six-section form (#541, design note 91 D-91.10). What the chapter
said of its own history, as it stood; the chapter states the present.*

## When the two torque corrections were approved

From the chapter's *Approved correction — 23.361(a)(1) and (a)(3)* section:

> - **(a)(1)** *(approved 2026-06-22)* — `factor × mean takeoff torque`. […]
> - **(a)(3)** *(approved 2026-06-23)* — the malfunction torque's base […]

> Sources: `reference/AC_23-19A_engine_torque.md`; **FAA User's Guide §17.2.1**, which
> prints the **post-1994 CFR text** of 23.361(c) […]. Register of record:
> `02_approved_corrections.md` (policy stated in CLAUDE.md).

## The worked example's input table, as it stood

The chapter's §3 listed the IO-520-BB inputs as "from `tests/test_engine.py::io520bb`":

> | Engine weight / CG | 505 lb @ (22.0, 0.0, −10.0) in |
> | Propeller weight / CG | 74 lb @ (−10.0, 0.0, 93.022) in |

and Step 1 gave `(Y = 0, Z = 3.166 in)`. The fixture (`tests/fixtures.py::io520bb`) and the
shipped `ga6_normal` enter the engine at (22.0, 0.0, 92.0) and the propeller at
(−10.0, 0.0, 100.0), whose combined waterline is the 93.022 in Appendix A p229 prints; the
chapter now states those. The X figures were unaffected.

## Issue and decision references in the prose

The chapter's prose carried `(#319)` on the gyro combinations' sign, `(note 66 D-66.4a)`
on the deck's combinations, `(engine.gyro_thrust, #408)` on the gyro thrust, `design note
80` on the Part 25 basis and `see Decision 3` on the `math.pi` shift. They are now in the
chapter's Sources.
