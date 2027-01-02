# sloads — Development Process

**How work moves is the sstandards process standard P1**, vendored unedited as
[`00_process_standard_P1.md`](00_process_standard_P1.md) and imported by
`CLAUDE.md`: the rules, the closure tiers, the git profiles, the close script,
issues and milestones, design notes, independent review, the release cut and
the documentation tree. This page restates none of it. It holds what P1 leaves
to sloads: how the one-collaborator arrangement is set up here (§0), the
multi-developer process that replaces it when a second collaborator is added
(§1–§9; design note 28, MD-1…MD-12, is the rationale), and the commands the
handoff git profile reserves to the developer (§9). Where this page and P1
differ, P1 governs unless a row of `CLAUDE.md`'s deviations register says
otherwise. `CONTRIBUTING.md` at the repo root is the short human on-ramp.

---

## 0. Working alone — the solo profile (one collaborator, P1 §6.3)

**Two uses of "solo".** P1 §4 names two *git profiles*, and sloads declares
**handoff** (§9): the developer runs every state-changing command. "Solo" on
this page, in `scripts/solo_start.sh` and in `tests/test_solo_scripts.py` means
something else — the repository has **one collaborator**, so P1 §6.3's
milestone branch applies and §1–§9's pull-request mechanics are off.

Note 28 buys its value from concurrency: a reviewer who is not the author,
counters that two branches can race on. With **one collaborator** (the GitHub
collaborator list is the test) those mechanisms cost a CI round-trip per item
and protect nothing. While solo:

| Mechanism | Solo profile |
|---|---|
| Branch / PR per item (§1, §2) | **One milestone branch replaces both** (P1 §6.3). `scripts/solo_start.sh dev/vX.Y.Z` opens one branch per release off `main`; every item is committed directly on it, one commit per closed item, and its issue closes and its priority-table row leaves in that commit. Each push runs the fast gate on `dev/**` (the CI row): **advisory** — the branch is unprotected and nothing waits on it. When the milestone is empty the release is cut **on this branch** (`RELEASE_PROCESS.md` §4 — there is no separate `release/x.y.z`), and it reaches `main` as **one pull request, rebase-merged** (`gh pr merge <N> --rebase`): every per-item commit lands on `main` individually, never squashed (P1 §4.3). Rebase, not a merge commit, because `main` enforces linear history; the rebase rewrites the branch's SHAs, so the milestone branch is deleted after the merge, not reused. There is exactly one closing path: a hand-made PR beside `close.sh`, or a commit to a branch whose PR has merged, is the defect class this arrangement removes. |
| Non-author review, CODEOWNERS (§2, §7) | **Not applicable** — unsatisfiable with one person. Review depth (`CODE_REVIEW_PROCESS.md` §0) is still owed; it is the AI's review in the session, and its findings are filed with bodies (rule 5). A tier L item also gets the independent review of `CODE_REVIEW_PROCESS.md` §8 before it closes. |
| Issues as system of record (§4) | **Unchanged** (P1 §6.1). The priority table is regenerated from the issues by `backlog_issues.py render`, which `close.sh` runs in preflight with `--closing N`, so the row leaves in the closing commit and nobody edits the table by hand. The milestone PR carries no `Closes #N` (P1 §5.4). The issue number is a required argument of `close.sh`: an item with no issue gets one first. |
| Rebase before regenerating (§6) | **Unchanged.** The priority table is a generated view, not a counter: a close drops its own row and touches nothing else; rows never cite another row's ordinal (dependencies name the band or the `#N`). |
| Closure tiers, fragments, design-note-before-physics, the rules, independent review, release gate | **Unchanged, and owned by P1** (§2 rules 1–10, §3, §7, §8, §9). None of them needs a second person. A tier-L design note is agreed in chat and committed before the implementation (P1 §7.2), and the item is reviewed by a fresh agent before it closes (P1 §8.2); §9's "agreed in chat is retired" resumes with the second collaborator. |
| Branch protection on `main` | **Stays fully on** — the only thing that lands on `main` is the milestone PR, so no bypass is needed. Owner-applied settings: PR required; required checks are the **fast gate** — `test (3.12)`, `typecheck`, `sbeam-roundtrip (3.12)`; **"Require linear history" on**, which is why the milestone PR is rebase-merged. The live settings are snapshotted in `.github/branch-protection.json` and this row is asserted against the snapshot (`tests/test_ci_conformance.py`). `dev/**` is deliberately **unprotected**: its CI is advisory. |
| CI shape (`ci.yml`) | **One interpreter everywhere; one full, instrumented run per release (#434).** Every PR, every push to a `dev/**` branch and the push to `main` run the interpreter `ci.yml` names, which the developer's `.venv` must also be (`tests/test_ci_conformance.py`). The **coverage-instrumented leg** runs on the milestone pull request, where the floor is enforced, and on the push to `main`; `dev/**` stays uninstrumented. It measures line coverage under `COVERAGE_CORE=sysmon` (branch measurement under `sys.monitoring` needs Python 3.14; branch figures on demand locally with `--cov-branch`). The coverage conditional names both events, the pull request and push-to-`main`, never a bare "is this a PR" (guard: `tests/test_solo_scripts.py`). **The push to `main` runs the suite again only when its tree differs from the tree the pull request tested:** the `tree-match` job compares the two tree ids and looks for the pull request head's green run (`scripts/ci_tree_match.py`); on a match every other job is skipped and the job summary states the evidence, and on anything else, an unreadable answer included, the suite runs. A re-push cancels the run in flight (`concurrency`), so a burst of item commits leaves only the last one verified. A **docs-only closure** (the predicate of the next row) pushes with `[skip ci]` in its commit body; `--full-gate` runs it, the next code push covers the skipped tip, and `scripts/ci_state.py` reads "no run for the tip" as a warning, not a red (#416). The `dev/**` run is the local pre-push gate — the suite less its `slow` lane; a PR and the push to `main` run everything, and `tests/test_ci_conformance.py` refuses a `slow` deselection anywhere else (#417). |
| Local gate before merge/push | `ruff` · `mypy` and the suite **once**, on the whole tree, immediately before the push — not after every edit. CI on `dev/**` is advisory, so this is the gate that counts. **It scales to the change set** (deviation P-SL1): a docs-only change set — every path either `*.md` or under `docs/` or `changes/` — runs `ruff` · `mypy` and the six guard files — `test_doc_currency`, `test_doc_links`, `test_changelog_fragments`, `test_schema_guards`, `test_backlog_issues`, `test_workflow` — instead of the suite; `close.sh` decides from the paths and `--full-gate` overrides. A **tests-only** change set (#481) — every path that is not a docs path is a `tests/test_*.py` file, or a data file under `tests/` that a test file names — runs `ruff` · `mypy`, the same guard files, the changed test files and every test file that names a changed path; `conftest.py` and the shared helpers under `tests/` take the suite, and its push carries no `[skip ci]`, so the advisory run covers the rest. Any other change set takes the suite **less its `slow` lane** (#308: the PDF compiles, the GUI journeys and the whole-analysis planform sweeps, marked `pytest.mark.slow`), which `--full-gate`, a pull request and the milestone merge still run. That predicate sizes the gate and nothing else. While iterating run **the module's own test file**, and `test_deliverable_units.py` once before closing — it is where a physics change shows first (the Imperial digest). |

**The loop is scripted:**

*Once per release* — `scripts/solo_start.sh dev/vX.Y.Z` opens the milestone
branch off `main` and pushes it (preflight: on `main`, clean tree, the branch
does not exist). It never calls `gh`: the issue set is opened when the
milestone is *scoped*, not when the branch is cut.

*Once per item, on that branch* — `scripts/close.sh --slug <slug>
--tier S|M|L <issue> "<Subject>"` runs the closing half in order: gate (`ruff` · `mypy` ·
`pytest`, scaled to the change set), one commit whose subject ends `(#N, tier X)`
(sstandards P1 §5.3), push, `gh issue close` with the branch SHA, then
`backlog_issues.py check` / issue state / that branch's last CI run. It refuses
to start until the one fragment exists (≤ 60 words, its lead naming the same tier
as `--tier`), or when the commit subject exceeds 100 characters; it drops
that item's row itself (`backlog_issues.py render --closing N`) and warns when
a new design note in the change set exceeds ~150 lines. **It reads CI before
its gate** (#329): the `ci.yml` run of the branch's pushed tip, judged by
`scripts/ci_state.py` — red (`failure`, `timed_out`, `startup_failure`) refuses
unless `--ci-red-ok "<reason>"`, whose reason goes into the commit body (the
close that fixes the red); still running, no run yet or `cancelled` warns and
carries on. A red that every local gate passes (#324's Linux-vs-macOS byte) is
found at the next close, not at the milestone's pull request. It stops at the first
failure with the recovery printed (`--dry-run` shows the sequence; `--help` the
options). `--slug` is **required**: the branch names the milestone, not the
item, so there is no branch name to take it from. Two things it no longer does,
deliberately — it never checks out, fast-forwards or pushes `main`, and it
never deletes a branch. **What stays conditional:** the gate shrinks to the
guard files for a docs-only change set, and to those plus the touched test
files for a tests-only one (deviation P-SL1 in `CLAUDE.md`).

*Once per milestone, at the end* — cut the release on the branch
(`RELEASE_PROCESS.md` §4), open one PR into `main`, rebase-merge it
(`gh pr merge <N> --rebase` — `main` enforces linear history), tag from `main`.

The step between start and close — the work and the closure artefacts — is the
developer's; the scripts encode nothing that this section does not already say
(rule 3: the sequence is structural, not a chat transcript), and
`tests/test_solo_scripts.py` holds the scripts, `ci.yml`'s triggers and this
prose in step.

**Switch-over is mechanical:** the day a second collaborator is added, any open
milestone branch is finished and merged first (it is the one mechanism here
that cannot simply be abandoned mid-flight), branch protection goes back to §2
— linear history on, squash-merge only — and this section stops applying.
Nothing done under the solo profile has to be redone.

---

## 1. The flow

```
issue (#N, labelled tier/tag/band)            <- the system of record for open work
   |
   |  tier L / physics: note/NN-slug PR  ->  design note merged at AGREED  (MD-6)
   v
branch  <type>/<slug>  off main               <- one item per branch, short-lived   (MD-1)
   |
   |  work; closure artefacts land IN the PR   (MD-3)
   |  rebase on main before you regenerate anything (schema, digest, bands)  (MD-7)
   v
PR -> CI (test x3, typecheck, sbeam-roundtrip) -> review at tier depth (>=1, != author; owner per CODEOWNERS)
   |
   |  squash-merge; PR title = commit subject; branch deleted   (MD-2)
   v
main (always releasable)  ->  release manager cuts release/x.y.z per RELEASE_PROCESS.md §4  (MD-11)
```

## 2. Branches and merging (MD-1, MD-2)

- **Trunk-based.** `main` is always releasable. Branch from `main`; rebase on
  `main` before merge; delete on merge. No long-lived integration branches. The
  only other branch kind is the hotfix branch of `RELEASE_PROCESS.md` §6 and the
  release manager's `release/x.y.z` (§8 below). **§0's `dev/vX.Y.Z` milestone
  branch is the one exception, and it belongs to the solo profile only** — it is
  safe there precisely because nothing races it; it retires, with the rest of
  §0, the day a second collaborator is added.
- **Names:** `<type>/<slug>` — `step/14-pbar-passthrough`, `fix/gear-csv-ult-marker`,
  `note/28-multi-dev`, `docs/…`, `chore/…`. The slug is the fragment slug.
- **`main` is protected** (settings, owner-applied): PRs only, the owner
  included; required checks are the **fast gate** — `test (3.12)`, `typecheck`,
  `sbeam-roundtrip (3.12)`; conversations resolved; **linear history —
  squash-merge only**. **The review requirements split by profile** — see the
  next-but-one bullet.
  - **Review requirements are the multi-dev profile's, and are OFF under §0
    (2026-08-26).** The multi-dev target is **one approving review from someone
    other than the author**, review from Code Owners (`.github/CODEOWNERS`) and
    **stale approvals dismissed on push**. Live `main` requires none of the
    three, and that is deliberate rather than neglect: GitHub does not let an
    author approve their own pull request, and `CODEOWNERS` names one person on
    every line, so under the solo profile either setting would block **every**
    merge — the milestone PR included — until a second collaborator exists.
    Turning all three on is part of the switch-over, beside restoring
    squash-merge. The snapshot tracks `required_approving_review_count`,
    `required_code_owner_reviews`, `dismiss_stale_reviews` and
    `required_conversation_resolution` individually, and
    `tests/test_ci_conformance.py` asserts this prose against them — CR-D-4's own
    class, one field deeper. A snapshot that tracked only `required_pull_request`
    could not see any of these three, because that field is true the moment a
    review block exists at all.
  - **Why these three, and why they are the same three under §0:** they are
    every check `ci.yml` reports on a pull request, and a required check that
    never reports blocks the PR forever (2026-08-20 review, CR-D-4, when §2
    listed six, three of them legs that ran only on `main`). The push to
    `main` runs the same three, and only when its tree is not the one the pull
    request tested (#434, §0's CI row).
  - **What §0 does change** is the merge *method* — squash here, **rebase** under
    the solo profile, so the milestone PR keeps one commit per item and still
    satisfies linear history. The protection settings and the required-check set
    are the same in both profiles. Restoring squash-merge is part of the
    switch-over. The live settings are snapshotted in
    [`../../.github/branch-protection.json`](../../.github/branch-protection.json)
    and this prose is asserted against that snapshot by
    `tests/test_ci_conformance.py`, so the two cannot drift apart in silence
    again.
- **Squash-merge, PR title = commit subject** in the project's existing style
  (`Step 14: PBAR/MAT1 pass-through (tier M, 2026-08-20)`), so `git log` stays
  the step-per-commit record it is today.
- **`self-merge-ok`:** a PR labelled so — tier S, docs/hygiene only, **no change
  under `sloads/`** — may be merged by its author once CI is green. Anything
  else waits for its reviewer.

## 3. Closure travels in the PR (MD-3, MD-4)

The tiers, what each requires, the fragment and the one question every closure
asks are P1 §3. With more than one developer "one commit" there means **one
pull request**:

- The PR carries its tier's artefacts and `Closes #N` in the body; merging it
  closes the issue, and the row leaves the priority table at the next
  `backlog_issues.py render` (§4). (Under §0 the close script closes the issue
  explicitly and runs `render` itself, and `Closes #N` is never written —
  P1 §5.4.)
- Tier M names `PROGRAM_SPEC.md` or the standard-document sections it changed;
  tier L cites its source in `20_theory` (keys: `00_sources.md`).
- "Closure in a follow-up" is a `[MAJOR]` review finding.
- The PR template is the tier table as a checklist; the reviewer's approval
  gate is `CODE_REVIEW_PROCESS.md` §Approval gate.

## 4. Issues are the record; `00_backlog.md` is the plan (MD-5)

- **Every open item is a GitHub issue** with labels `tier:S|M|L`, `tag:E|V`,
  `band:A|B|…`, `kind:defect|step|decision|hygiene` (the live label set is the
  authority — `gh label list`; there is no `kind:note`), plus `physics`,
  `needs-design-note`, `parked`, `self-merge-ok` as apply; a **milestone per
  release** (`0.6.0`); an assignee when someone is on it. The GitHub Project
  board is the view.
- **`docs/30_future/00_backlog.md` keeps the plan**: mission, the ordering
  rules, and the **priority table** with bands — each row
  `| Pri | **title** (#N) | what ships | tag | tier / effort | depends |`, and
  nothing below the table (guard: `tests/test_backlog_issues.py`). The body
  lives in the issue; the file carries no narrative. A re-cut's reasoning goes
  in the GitHub milestone description and the closing fragment, not here.
  `02_parked.md` holds the items parked with their rule-6 number.
- **The table is a generated view of the issues (#359).** Nobody edits a row
  by hand: `scripts/backlog_issues.py render` drops every row whose issue is
  closed and touches nothing else (`--closing N` counts an issue as closed
  before `gh` closes it; `--dry-run` previews). `close.sh` runs it in
  preflight, so the row leaves in the closing commit; a re-cut adds or reorders
  rows in its own tier-S commit. Rows never cite another row's ordinal
  (dependencies name the band or `#N`).
- **Guard (both ways):** every priority-table row names an open issue, every
  open issue labelled `band:*` appears in the table, and every row's issue sits
  on the milestone its band header names (`scripts/backlog_issues.py check`;
  it needs `gh`, so it is a script, not a pytest; `close.sh` runs it at
  every close with an issue).

## 5. Design notes and the shape of `30_future/` (MD-6)

The content of a design note, its budget, where it lives and what may change
after AGREED are P1 §7 (`close.sh` warns when a new note passes the budget).
What sloads adds:

- **With more than one developer, a design note is its own PR before code.**
  Open `note/NN-slug` with the note at `PROPOSED`; the owner of what it touches
  reviews; merge at `AGREED — no code`. The implementing PR references it and
  flips its status line to `SHIPPED <date>`.
- **Numbers are claimed by opening the note.** Gaps and out-of-order numbers
  are fine; `docs/00_INDEX.md` is generated from each note's title
  (`scripts/build_index.py`, guarded by `tests/test_doc_currency.py`).
- Every note carries `**Owner:** @handle` and `**Reviewers:** …` under its title,
  and its tables use the IDs `D-NN.k` (decisions) and `G-NN.k` (gates).
- `30_future/` holds only `00_backlog.md`, `02_parked.md`, the limitations
  register `limitations.yaml` and the plan-of-record documents
  (`01_concept_loads_plan.md`, `03_gui_rework_plan.md`,
  `04_far25_gap_analysis.md`) — nothing else.
- **The limitations register (design note 91).** `limitations.yaml` holds each
  case, effect or check sloads does not deliver that a user of the loads must
  know, as an open issue or a named item of `02_parked.md`; a method's
  assumption stays in its chapter. `scripts/limitations.py --write` writes
  `60_guide/LIMITATIONS.md` from it. `backlog_issues.py render` drops the entry
  of a closed issue and rewrites the page, so it leaves in the closing commit;
  `backlog_issues.py check` fails on an entry whose issue is not open and on an
  open `band:B15` or `band:B16` issue with no entry
  (`limitations.NOT_LIMITATIONS` names the exceptions). A new issue for a
  missing case gets its entry in the session that files it.
- **The method map (design note 91).** `scripts/methods.py --write` writes
  `20_theory/METHODS.md` from each method's own description, the tests that name
  it and the manual's `Code:` lines. A method is a registered module's `run` or
  a function `sloads/methods.py` names. Run it after changing a method's
  description, a test that names one, or a `Code:` line; the guard in
  `tests/test_doc_currency.py` fails while either generated page is stale.
- **The chapter form (design note 91, D-91.10, G-91.7).** A method chapter of
  `20_theory` (`ch03_` onward; `theory_form.EXEMPT` names the rest, with the reason)
  has six `## ` sections in order: Scope, Method, Assumptions and limitations, Worked
  example, Validation, Sources. Under Method, each section that explains a method
  opens with `Code:` and the method's name as the map spells it; a name that is not a
  method fails `tests/test_doc_currency.py`. `scripts/theory_form.py --report` lists
  the chapters off the form; `tests/test_theory_form.py` reports them and every method
  no `Code:` line names, as an xfail, until its `BLOCKING` is set (#541). History and
  gate records leave a chapter for `90_record/68_chNN_<topic>_record.md` (P1 §3.3).
- **Quoted numbers are run (P1 rule 7).** A number a theory chapter quotes from the
  code stands in a `check` block, `expression  ->  value` a line, which
  `tests/test_worked_examples.py` runs on the shipped examples; the value holds at the
  digits it is written to. A worked appendix of the guide links its
  `_generated/worked_<example>.md` figures table (`scripts/generate_data_dict.py`)
  instead. `tests/test_when_sloads_stops.py` holds each message the guide's *When
  sloads stops* page lists to the code that gives it.
- **The scorecard (design note 91, D-91.8).** `scripts/scorecard.py --write` writes
  `60_guide/SCORECARD.md`: each example run from its project file to its LRA deck,
  its delivered cases and worst gated residual, and each check named as an
  independent source, a physics closure or consistency only. It reads the sbeam
  solve from `tests/test_sbeam_roundtrip.py` and the oracle counts from
  `20_theory/VALIDATION.md` rather than repeating them, so it is rewritten after a
  change to an example, a delivered case or a residual, and after the matrix is
  measured at the cut; `tests/test_doc_currency.py` fails while it is stale.
- **Citing an approved correction (design note 91, D-91.9).** Where the code
  departs from the source, a comment or docstring names the register and the
  entry's key: ``02_approved_corrections.md`` `§<key>`. The key is the second field
  of `report/methods.APPROVED_CORRECTIONS`, added with the entry when it lands.
  `tests/test_approved_corrections.py` fails on an entry cited nowhere, a key no
  entry has, a citation of a `ships with` entry, and a mention of the register that
  names no entry (an entry *withdrawn* or *declined* is cited by its section).

## 6. The three shared counters — rebase before you regenerate (MD-7)

| Counter | Rule | Collision guard |
|---|---|---|
| `SCHEMA_VERSION` (`sloads/models/project.py`) | bump on the branch; **re-bump at rebase** if `main` moved past you, keeping the migration chain linear | `tests/test_migrations.py` contiguity check |
| Imperial digest (`tests/fixtures_imperial/digests.json`) | a PR carries **at most one** digest wave; regenerate *after* rebasing on `main`; the fragment names the wave; the reviewer confirms it (`PROJECT_GUIDE.md` §"Imperial output is frozen") | `test_imperial_output_matches_the_frozen_baseline` |
| Case-ID bands (`sloads/case_ids.py`) | claim a new band on the branch | `tests/test_case_ids.py` uniqueness |

Two PRs with digest waves serialize: the second rebases and regenerates. The
priority table is **not** a counter: it is a generated view (§4), so two closes
cannot collide on it.

## 7. Ownership and review (MD-8)

- `.github/CODEOWNERS` lists the single-source owners (`CLAUDE.md` rule 3 with a
  human attached): the calc SSOT files, the oracle register and digest fixtures,
  and the standard every developer's AI reads. **An oracle deviation is approved
  by the owner of `02_approved_corrections.md`, in the PR** — the "user approval"
  of `CLAUDE.md` now has a place where it is recorded.
- Review depth follows `CODE_REVIEW_PROCESS.md` §0 (tier S checklist, M scoped
  steps, L full process + design-note check). The reviewer is never the author.

## 8. Releases (MD-11)

- A **release manager** is named on the milestone and rotates. They cut per
  `RELEASE_PROCESS.md` §4 on a `release/x.y.z` branch — version bump, changelog
  build, baseline — as one PR reviewed like any other, then tag from `main`.

## 9. The AI, and the handoff git profile (MD-9; P1 §4.2)

sloads runs the **handoff** profile at every team size: the developer is the
author of record, and the AI never pushes, opens or merges a PR.

- **Read-only, the AI's to run:** git `status`, `log`, `diff`, `show`, `blame`,
  `branch --list`, `rev-parse`, `ls-files`; gh `issue view|list`,
  `pr view|list|diff`, `run view|list`, `api` (GET only).
- **State-changing, the developer's to run** unless they ask for that specific
  action: git `add`, `commit`, `push`, `pull`, `fetch`, `merge`, `rebase`,
  `reset`, `checkout`/`switch`, `stash`, `tag`, `cherry-pick`, `revert`,
  `clean`, branch create/delete/rename, any `config` write; gh
  `issue create|close|edit|comment`, `pr create|merge|review`, `release`,
  `label`, `api` writes; and `scripts/solo_start.sh`, `scripts/close.sh` or any
  script that runs git or gh internally. A command chained with `&&`, `;` or
  `|` is state-changing if any part is.
- **One at a time.** The AI gives one such command on one line, stops the turn,
  and waits for the pasted output before offering the next.
- **One `CLAUDE.md`** in the repo is every developer's AI contract; it is in
  CODEOWNERS and is reviewed like code. Per-developer settings live in
  `.claude/settings.local.json` (git-ignored); the shared allowlist is
  `.claude/settings.json`.
- With more than one developer, a PR whose diff is substantially AI-generated
  says so in the template's `AI-assisted:` line, and "agreed in chat" is
  retired: the AI's design-note check is "the note is merged at AGREED".

## 10. What does not change with team size (MD-12)

Everything P1 owns: the rules, the closure tiers and fragments, independent
review and severities, the release cut, the documentation rules and the
handoff git profile.

## 11. Where to look, and where not to (note 61 CV-4)

P1 §10.2 is the rule: current truth is `10_standard/`, `20_theory/` and
`25_notes/`; `docs/90_record/` answers only *when* or *why did this change*,
never *how does this work*. In sloads the record is the frozen
completed-development archives, the changelog and its archives, and the
per-release verification baselines. It is larger than the live corpus, so
searching it makes every search worse. Nothing is appended to it but the
changelog: the design notes and `git log` carry the why.
