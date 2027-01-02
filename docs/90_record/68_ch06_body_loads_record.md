# Chapter 6 (fuselage body loads): the record moved from the chapter

*Record (P1 §3.3, §10.2). Moved from `docs/20_theory/ch06_body_loads.md` on 2027-01-01,
when the chapter took the six-section form (#541, design note 91 D-91.10). What the chapter
said of its own history, as it stood; the chapter states the present.*

## The retired carry-through distribution

Nothing is integrated through the carry-through, where the model has no beam: the linear
distribution over `[x_f, x_r]` that stood from 2026-08-03 to 2026-09-21 (M4-1) smoothed a
spike across a region that is integrated by nothing, and retired with the whole-body
closure correction. A project that cannot place the wing post is refused by name.

## Structure as one lump against structure as strips

The chapter's *Station masses* limitation carried this measurement of the change from one
lump to strips along the body outline (design note 86). Shear (lb) and bending (lb-in) at
each spar, structure as one lump → as strips:

| Example | Condition | Front Sz | Front Myy | Rear Sz | Rear Myy |
|---|---|---|---|---|---|
| `ga6_normal` | MAX DOWN LOAD ON WING | −4,356 → −4,717 | −176,889 → −187,017 | −2,904 → −3,318 | −125,444 → −148,177 |
| `ga6_normal` | GREATEST NZ | −4,516 → −5,010 | −195,755 → −209,510 | −1,240 → −1,807 | −151,533 → −182,722 |
| `baron_58` | MAX DOWN LOAD ON WING | −4,226 → −5,457 | −145,965 → −189,897 | −2,027 → −2,819 | −201,715 → −239,785 |
| `baron_58` | GREATEST NZ | −5,034 → −6,305 | −194,239 → −239,763 | −6,104 → −6,922 | −364,733 → −403,983 |
| `atr42_300` | MAX DOWN LOAD ON WING | −29,251 → −22,802 | −2,375,094 → −3,701,275 | −8,558 → −14,277 | −2,435,468 → −3,479,091 |
| `atr42_300` | GREATEST NZ | −26,733 → −18,271 | −1,631,834 → −3,370,696 | −7,682 → −15,186 | −1,762,162 → −3,130,416 |
| `concept_regional_jet` | MAX DOWN LOAD ON WING | −41,179 → −36,427 | −3,019,638 → −3,986,084 | −45,371 → −49,358 | −7,704,888 → −8,408,745 |
| `concept_regional_jet` | GREATEST NZ | −39,123 → −32,495 | −2,758,888 → −4,104,344 | −24,385 → −29,945 | −6,948,325 → −7,927,960 |

The largest change is `atr42_300` GREATEST NZ, whose front spar bending doubles. In AFT UP
BENDING its rear spar bending changes sign (−48,393 → 340,849). Shear can fall while
bending rises, because part of the lump's weight moves to the other side of the wing. The
unbalanced moment moves with the beam's aft-most station, which it is taken about; the
fitting loads do not change.

*The table's commit (2027-01-01, #542):* the table is the code of `df6c4c39` (#486), where
every row reproduces. Later fixes, each ruled by the owner, moved some rows:

- **#509** (`c46b6109`, 2026-12-31): the tail load acts on the trim station and enters the
  body at the tail's joint as a force and a couple, where it had sat at the 25 % tail MAC
  station. On `ga6_normal` its line of action moves 7.66 in forward and the rear-spar shear
  is unchanged; the rear-spar bending becomes −146,487 lb-in at MAX DOWN LOAD ON WING and
  −178,644 at GREATEST NZ (the moment changes by LT × 7.663 exactly).
- **#111** (`70f11328`, design note 86 step 5): fuel moved into its tanks and the Baron and
  ATR payload re-placed, moving both airplanes' MAX DOWN LOAD ON WING rows and the ATR's
  AFT UP BENDING rear-spar bending (340,849 → 324,479).
- **#519** (`08d90b93`, the approved correction *the body's load on the wing*): changes
  which case MAX DOWN LOAD ON WING picks on both.
- **#507** (`ca8860a1`): withholds `baron_58` GREATEST NZ, which has no loading of its own,
  and delivers its substitute.

`concept_regional_jet` and `atr42_300` GREATEST NZ still reproduce. The table stands as the
measurement of the lump-to-strips step, not as current values; the chapter's worked example
quotes the current `ga6_normal` values in a check block.

## The module docstring's history

*Moved verbatim from the module docstring of `sloads/modules/body_loads.py` on 2027-01-01
(#542, design note 91 D-91.10); the docstring states the present.*

```text
**The box is not a beam region** (note 64 ruling 1). A station at or between
the spars -- a mass item that sits there, the wing reaction itself -- is an
applied load the box reacts, published as a ``"box"`` row with no running
shear or moment; no integration runs through it, so the ``+/-M/d`` question
p103's two point reactions raise never arises and the linear smear M4-1 used
to answer it (2026-08-03 .. 2026-09-21) retires. The front/rear spar **fitting
loads** are still reported (:func:`fitting_load_rows`): the static equivalent
of ``(R, M_w)`` at the two spar stations, the same 2x2 as p103's, applied
nowhere.

The spar stations come from :func:`sloads.derived_geometry.carry_through` and
the wing station from the joint register (:func:`sloads.joints.wing_station`).
A project that cannot place the wing post -- no side of body, no
carry-through, or a wing station outside its spars -- is **refused by name**
(note 64 §8 ruling 1); the whole-body "closure artifact" correction that used
to close such a beam had no physical source and is gone.

Still open, split out of M4-1: the **pitching** half of p103's "linear and
pitching load factors" (**M4-21**; ``theta_ddot = 0`` on these balanced trim
cases, so it does not affect this closure) and the distributed body aero moment
(**M4-19**).
```

## Pointers the chapter carried

- `docs/25_notes/04_m4-1_body_moment_closure.md`: the retired linear carry-through
  distribution, "for the *why it changed* reader only".
