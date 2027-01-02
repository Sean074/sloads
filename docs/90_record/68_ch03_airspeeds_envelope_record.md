# Chapter 3 (design airspeeds and the V-n envelope): the record moved from the chapter

*Record (P1 §3.3, §10.2). Moved from `docs/20_theory/ch03_airspeeds_envelope.md` on
2027-01-01, when the chapter took the six-section form (#541, design note 91 D-91.10). What
the chapter said of its own history, as it stood; the chapter states the present.*

## The flutter-clearance removal (#79)

From the chapter's §11, *Mach-limit lines*:

> **Flutter clearance is deliberately not here.** MACHLIM.BAS also computes
> `MFC = 1.2·MD` and its per-altitude `V(FC)`, and this tool reproduced both until
> 2026-08-26. Flutter substantiation is 14 CFR **23.629**, not a design load, and
> the symbol collides with §25.253's VFC/MFC — a different quantity under a
> different definition, which a Part 25 reader will read it as. Removed by owner
> directive (#79); the withdrawal is registered in
> `02_approved_corrections.md` as a scope reduction,
> not as a correction: Appendix A's printed 0.4836 is the right answer to the
> original program's equation, and the tool simply no longer answers it. **VF is
> unrelated** — every `VF` in this document and in the code is the 23.345 design
> flap speed (§8), audited at the same time and found free of any flutter
> conflation.

From the chapter's §14 worked-example table:

> | ~~MFC 0.4836~~ (p160) | withdrawn from scope 2026-08-26, #79 — see §11 | — |

## MC and MD stopped being MACHLIM inputs (F25-2)

From the chapter's §2, *Data flow*:

> `design_speed_values` is the **single producer** of every quantity above. In
> particular MC/MD are *not* MACHLIM inputs (F25-2, schema v40): `mach_limit.run`
> calls `design_speed_values` and passes its MC/MD in, so the CLI and GUI can never
> disagree about the same project's Mach lines.

## The ratio floor and the margin, as the chapter told their history

From §6:

> `VC/MC ≤ 0.8·VD/MD` **is** `VD ≥ 1.25·VC` — the ratio floor the suite has
> always applied is Part 25's first route, not a Part 23 peculiarity.

From §6.2:

> **Route restriction (decision D-1, F25-2):** the margin route is available in
> concept category `C` only, so the Appendix-A-oracle-locked FAR 23 path is
> provably untouched. 23.335(b)(4) would also permit it for N/U/A; extending it
> there is a backlog item.

From §10:

> **U_ref is not implemented anywhere in the suite** — it arrives with F25-1's
> transport gust pack, which will also own computing VB. Until then `speeds.vb_kt`
> is accepted as an input and checked for **ordering only** […]; the
> `+ 1.32·U_ref` term is explicitly deferred.

From §12, the placard ladder's margin:

> where `margin` comes from `resolve_mach_margin` (§6.2) — the ladder and the
> dive-speed resolution can never disagree about the same project's margin (it
> replaced a hardcoded 0.05).
