# Release Process — sloads

Authoritative guide for versioning, validating, and releasing the suite.

---

## 1. Version numbering

Semantic versioning: `MAJOR.MINOR.PATCH`.

| Component | When to increment |
|---|---|
| `MAJOR` | Breaking change to the `project.json` schema or the load-case CSV shape |
| `MINOR` | A new module ported (a new suite program runs), or a new GUI/CLI capability |
| `PATCH` | Bug fix that does not change the public interface |

The version lives in **`sloads/_version.py`** under `__version__`, and nowhere
else: `pyproject.toml` declares `dynamic = ["version"]` and reads that attribute,
and the report generator's provenance stamp reads it too (guard:
`tests/test_version_owner.py`). It moved there on 2026-08-30 because the stamp
used to ask `importlib.metadata`, which reads install-time `PKG-INFO` — so after
the 0.8.1 bump every report stamped 0.8.0 until somebody reinstalled. The
`project.json`
schema has its own `SCHEMA_VERSION` (in `sloads/models/project.py`) — bump it
when the input schema changes, and ensure `io.py` still loads older saves.

Pre-release tags: `0.2.0-beta.1` for candidates shared externally.

---

## 2. What constitutes a release

**Cadence rule (2026-08-05, process review R3): release small and often.** Cut a release
whenever the §3 gate passes and any of the following is true:

- **~2–3 weeks have passed since the last tag, or ~5 steps have closed** — whichever
  comes first. Accumulated small improvements are a valid release; do not wait for a
  phase milestone. Never let `[Unreleased]` grow past roughly a release-worth of work —
  unreleased work has no regression baseline.
- A critical numerical-fidelity bug is fixed and verified.
- A new module is production-ready and passes its Appendix A/B acceptance test.
- A breaking change to the `project.json` schema or CSV output has been made.

Do **not** cut a release for documentation-only changes or in-progress modules.

---

## 3. Pre-release checklist

Each item is a hard gate.

### 3.1 Backlog & documentation (bounded — no unbounded drift audit)

Documentation consistency is enforced **per-change** by the tiered closure requirement
in `CLAUDE.md`, not re-audited at release time.

- [ ] [`../30_future/00_backlog.md`](../30_future/00_backlog.md) — every item in this release is removed (**spot-check**, not an audit; closed items don't live in the backlog).
- [ ] `changes/` — every closed item has its fragment; `.venv/bin/python scripts/build_changelog.py --dry-run` runs clean and reads as the release note (`changes/README.md`). There is no history entry at any tier (#359).
- [ ] **One fragment names the release's results-affecting changes** (#414
      D-11): every change that moves a delivered load, mass or case identity,
      with its size, or the statement that none does. A reader comparing two
      releases' output starts there.
- [ ] **The band being cut is retired from the priority table** and the band that
      follows becomes the milestone in flight, its header first in the table. A band
      left in the table naming a released version is caught by
      `tests/test_backlog_issues.py::test_no_open_row_sits_in_a_band_whose_release_is_already_cut`
      — it was missed at the 0.7.2 cut, which is why the assertion exists.
- [ ] `.venv/bin/python scripts/branch_protection_snapshot.py --check` — the live
      protection on `main` still matches `.github/branch-protection.json`, which the
      process docs are asserted against. **This is the one comparison CI cannot make**
      (the test job has no `gh` auth), and the cut is when it matters: the 0.7.2
      milestone PR was refused at exactly this point by a linear-history rule three
      documents denied (issue #46, CR-D-4).

### 3.2 Code quality
- [ ] No open `[CRITICAL]`/`[MAJOR]` findings from the latest review (see [`CODE_REVIEW_PROCESS.md`](CODE_REVIEW_PROCESS.md)).
- [ ] `ruff check sloads/ cli.py oracle.py app_shell/ oracle_app/ scripts/` and `mypy` are clean.

### 3.3 Test suite
- [ ] `pytest` passes — zero failures, zero errors.
- [ ] No `skip`/`xfail` without a reason logged in the backlog.

### 3.4 Numerical acceptance (the oracle)
- [ ] Every ported module's `tests/test_<module>.py` passes against its Appendix A and/or B figures within **±0.1%** (`rel_tol=1e-3`); integer/dimensionless quantities exact.
- [ ] For releases that touch a shared upstream module (weights, geometry, aero), re-run the **full** suite — downstream modules read those slices.

### 3.5 GUI / CLI smoke test
- [ ] `scripts/smoke_test.sh` exits 0 — it starts the GUI entry point headless and checks its root page renders (HTTP 200, no traceback in the server log): `oracle_app/Oracle.py`, through the `sloads-oracle` console script (the launcher is run, not path-checked). It then runs `sloads engine examples/ga6_normal.project.json -o out.csv` and checks the CSV.
- [ ] Two front-ends, two boots: the entry points named here and the ones the script boots are compared by `tests/test_ci_conformance.py` — a GUI this gate never starts is a GUI no release gate starts (#127, 2026-08-28).
- [ ] **The boot gate proves boot, not use.** `tests/test_gui_journey.py` is the second line and runs in the ordinary (fast) CI gate, so it is green before the cut rather than checked at it: every bundled example loaded, every `workflow.py` step visited in order, one no-op interaction with every editable block, every module run — and the project asserted unchanged across the whole walk, because nothing was entered. The defects that motivated it were two and three pages downstream of an interaction, where no boot check reaches (#145, 2026-08-29). Its `KNOWN_OPEN` list is the standing set of accepted no-op-Apply writes; each entry has a backlog row, and the file fails if one stops reproducing.
- [ ] **Walk it by hand once.** Load one bundled example in `oracle_app/Oracle.py`, move through the sidebar top to bottom, and open the Report page at the end. The automated journey drives widgets, not a browser; this is the line that sees a page render wrong rather than raise.

---

## 4. Cutting the release

**Who and where (design note 28 MD-11):** the **release manager** named on the
milestone cuts the release on a `release/x.y.z` branch — steps 1–3 below are one PR,
reviewed like any other; the tag (step 4) is made on `main` after it merges. The
role rotates.

**Working alone (`DEVELOPMENT_PROCESS.md` §0, 2026-08-22): there is no
`release/x.y.z` branch.** The milestone branch `dev/vX.Y.Z` *is* the release
branch — it has carried every item of the release, so cutting on a second
branch would only move the same commits again. Steps 1–3 below are commits on
`dev/vX.Y.Z` (they are docs, `pyproject.toml` and generated history, so the
gate scales accordingly); then open **one** pull request into `main` and
**rebase-merge** it (`gh pr merge <N> --rebase`), so every per-item commit
survives on `main` and `git log` stays the step-per-commit record. **Never
squash:** that collapses the whole milestone into one commit, which is the
record this model exists to keep. Rebase — not a merge commit — because `main`
enforces **linear history**: a merge commit is refused outright ("This branch
must not contain merge commits", found at the 0.7.2 cut, 2026-08-25, where this
paragraph had said *merge commit* since 2026-08-22 and the setting had said
otherwise all along). Rebase satisfies both: linear history for the protection
rule, one commit per item for the record. It rewrites the branch's SHAs onto
`main`'s tip, so delete `dev/vX.Y.Z` after the merge rather than reusing it, and
it drops any merge commit the branch itself picked up. The pull request's own CI run is the full,
coverage-instrumented run — the gate of record for the whole milestone. The push to `main`
runs the suite again only if the rebased tree differs from the tree that run tested (#434). Step 4
tags `main` after the merge, unchanged. The issues of this milestone are
already closed, each in its own commit, so the PR body carries **no**
`Closes #N`.

1. **Bump the version** in `sloads/_version.py` (`__version__`). `pyproject.toml` reads it and needs no edit. Commit: `Bump version to X.Y.Z`.
2. **Build the changelog** — `.venv/bin/python scripts/build_changelog.py X.Y.Z --date YYYY-MM-DD` assembles the `changes/` fragments into `## [X.Y.Z] — YYYY-MM-DD` (Breaking / Added / Changed / Fixed / Removed), opens a fresh empty `[Unreleased]`, and deletes the consumed fragments. Run `scripts/backlog_issues.py check` (every row names an open issue on its band's milestone, and vice versa) and `scripts/backlog_issues.py render --dry-run` (the table already matches the issues). **Record the schema the release ships** (#310): add `"X.Y.Z": <SCHEMA_VERSION>` to `RELEASED_SCHEMAS` in `sloads/migrations.py` and copy `examples/ga6_normal.project.json` to `tests/fixtures_schema/release_X.Y.Z.json`, which is then never edited — the new changelog header turns `tests/test_migrations.py` red until both exist. **Measure the validation matrix** (#413): `.venv/bin/python scripts/build_validation.py` runs every gate test `tests/module_gates.py` names and rewrites [`../20_theory/VALIDATION.md`](../20_theory/VALIDATION.md) — printed against computed, with the tolerance and its reason, per figure; it refuses to write while a gate fails. The new changelog header turns `tests/test_validation_matrix.py` red until the matrix states X.Y.Z. Then `.venv/bin/python scripts/scorecard.py --write`: the scorecard reads the matrix, and `tests/test_doc_currency.py::test_the_scorecard_is_the_generator_output` is red until it is rewritten (#540). Never hand-edit `[Unreleased]`; fix a fragment and re-run instead. Commit: `Changelog for X.Y.Z`.
3. **Roll the changelog when it is long (mechanical — note 61 CV-5):** no note moves (note 61 CV-3), and nothing is written to `docs/90_record/00_completed_development.md` — it is frozen (#359). If [`../90_record/CHANGELOG.md`](../90_record/CHANGELOG.md) exceeds `build_changelog.LIVE_LINE_THRESHOLD`, re-run step 2 with `--roll`: release blocks older than the previous one are frozen verbatim into `docs/90_record/CHANGELOG_to_<version>.md`. Then `.venv/bin/python scripts/build_index.py --write` for the new archive's row. Line counts are the only input.
4. **Tag — only on a green `main`.** The merge's push to `main` starts a CI
   run. Its `tree-match` job compares `main`'s tree with the tree the pull
   request tested: when they are the same, the run skips the suite and finishes
   in about a minute; when they differ (`main` moved and the rebase changed
   content), it runs everything with coverage (#434). Either way the tag waits
   for that run: run
   `.venv/bin/python scripts/branch_protection_snapshot.py --check-main-run`
   and proceed only on exit 0. It refuses a red **or still-running** CI run on
   `main`'s tip and a CI run of any older commit; the `sbeam drift` workflow's
   runs on `main` do not count (#370). When the run skipped the suite, it
   repeats the tree comparison itself and names the pull-request run that
   tested the tree; a skipped suite with no match is refused. 0.8.0 was tagged while that run was red
   at install (#132); this precondition is the tag-on-red half of that finding
   (#184). Then
   `git tag -a vX.Y.Z -m "Release vX.Y.Z"` and `git push origin vX.Y.Z`.
   **The tag push runs `.github/workflows/release.yml`** (#396): it refuses a
   tag that does not name `sloads/_version.py`'s version, builds the wheel and
   the sdist with `python -m build`, installs the wheel into a fresh venv and
   exercises both entry points from it, and attaches both files to the GitHub
   Release — creating the release with that version's changelog section
   (`scripts/release_notes.py X.Y.Z`) when none exists, uploading to it when
   one was made by hand. Check the run before announcing the release:
   `gh run list --workflow release.yml --limit 1`, then
   `gh release view vX.Y.Z` lists the two assets. A tag that is already out
   gets its files the same way: `gh workflow run release.yml -f tag=vX.Y.Z`.
   Distribution is the release page; sloads is not on PyPI. The project-file
   schema is published by the tagged tree itself, at
   `schema/project.schema.json`; nothing is uploaded, and
   `tests/test_project_schema.py` holds the file equal to a fresh render.
5. **Verification baseline — nothing to write.** The matrix step 2 measured is in the tagged tree, so `git show vX.Y.Z:docs/20_theory/VALIDATION.md` is the release's permanent regression baseline, and `git diff vA.B.C vX.Y.Z -- docs/20_theory/VALIDATION.md` is what moved between two releases. The hand-written `docs/90_record/NN_verification_baseline_<version>.md` files end at 0.7.0.

---

## 5. Post-release
- [ ] `scripts/backlog_issues.py render` — the table drops anything closed by this release; file any new defects found in final testing as issues.
- [ ] The `## [X.Y.Z] — date` heading in `CHANGELOG.md` is the release record; nothing else is written.
- [ ] Identify the next phase/module from the backlog.

---

## 6. Hotfix process

A hotfix is a `PATCH` release correcting a critical defect in a released version.

1. Branch from the release tag: `git checkout -b hotfix/vX.Y.Z+1 vX.Y.Z`.
2. Apply the minimal fix — **no new modules, no refactoring**.
3. Run the pre-release checklist (§3), focused on the affected module + any downstream readers.
4. Bump to `X.Y.Z+1`, date the changelog, tag, release.
5. Merge back to `main`; the fix's `changes/` fragment is its record.

**With a milestone branch open (`DEVELOPMENT_PROCESS.md` §0):** this is the only
path that puts a commit on `main` mid-milestone, so it is also the only time
`dev/vX.Y.Z` has to take `main` back — do it immediately after step 5
(`git checkout dev/vX.Y.Z && git rebase main`), before the next item, and
re-check the three shared counters of §6 (`SCHEMA_VERSION`, the Imperial
digest, case-ID bands) since that replay is exactly where they can collide.
**Rebase, not `git merge main`** (corrected 2026-08-25): a merge commit on the
milestone branch is what makes the milestone PR unmergeable at the cut under
`main`'s linear-history rule, and nothing surfaces it until then.
A defect found mid-milestone in *unreleased* work is **not** a hotfix — it is
the next item on the milestone branch.
