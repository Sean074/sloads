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

*Note at the move (2027-01-01):* the "as strips" rear-spar bending of `ga6_normal` no
longer reproduces: the code gives −146,487 lb-in at MAX DOWN LOAD ON WING and −178,644 at
GREATEST NZ, where the table says −148,177 and −182,722. The front-spar figures and the
rear-spar shear still match. The cause was not traced at the move and is reported to the
owner; the chapter's worked example quotes the current values in a check block.

## Pointers the chapter carried

- `docs/25_notes/04_m4-1_body_moment_closure.md`: the retired linear carry-through
  distribution, "for the *why it changed* reader only".
