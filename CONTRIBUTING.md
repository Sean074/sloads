# Contributing to sloads

The short human on-ramp. Rules and pointers only — the standard lives in
`docs/10_standard/` (start at [`00_program_overview.md`](docs/10_standard/00_program_overview.md));
the process is the sstandards process standard P1, vendored as
[`00_process_standard_P1.md`](docs/10_standard/00_process_standard_P1.md), with what
sloads adds in [`DEVELOPMENT_PROCESS.md`](docs/10_standard/DEVELOPMENT_PROCESS.md);
the AI's operating contract is [`CLAUDE.md`](CLAUDE.md), which imports that standard.
When they disagree, the standard wins and the other is fixed.

## 1. What you are working on

A Python replication of the FAR 23 LOADS suite (McMaster) whose FAR23 core is
**oracle-locked** to the manual's printed worked examples (±0.1 %), extended
into a concept-loads tool whose deliverable is a balanced free-free airplane
model exported as bulk-data cards for a beam solver; the flow is one-way. Read the mission in
[`docs/30_future/00_backlog.md`](docs/30_future/00_backlog.md) §Mission first;
never derive a load equation from memory — cite the reference page in the test.

## 2. Setup

```bash
git clone https://github.com/Sean074/sloads.git && cd sloads
uv sync --locked --extra dev            # .venv from uv.lock, on 3.12: the suite refuses another (#327)
uv sync --locked --extra dev --extra solver   # optional: with the pinned sbeam solver, for the round-trip gate
.venv/bin/pre-commit install --hook-type pre-commit --hook-type pre-push   # optional: ruff+mypy on commit, suite on push
```

[uv](https://docs.astral.sh/uv/) builds the environment (sstandards P1 §11): `uv.lock`
is committed, and after a dependency edit in `pyproject.toml` run `uv lock` and commit
the result — CI refuses a stale lock. CI itself installs unpinned, on purpose (#129).
`pip install -e ".[dev]"` into a 3.12 venv still works where uv is not available.
On Windows: `.venv\Scripts\` for `.venv/bin/`.

The hooks run the venv's own `ruff`/`mypy` (pinned in `pyproject.toml`, the same
versions CI runs) so a green commit here is a green lint step there; skip once
with `git push --no-verify`. CI is the gate either way.

The gates, all local:

```bash
.venv/bin/ruff check sloads/ cli.py oracle.py app_shell/ oracle_app/ scripts/   # lint
.venv/bin/mypy                                       # types (sloads/ only)
.venv/bin/python -m pytest                           # suite (parallel; add -n 0 to debug)
.venv/bin/python -m pytest -m roundtrip              # solver round trip (skips without the solver extra)
```

## 3. How work moves (the one-page version of `DEVELOPMENT_PROCESS.md`)

*Working alone?* `DEVELOPMENT_PROCESS.md` §0 is the solo profile, and since
2026-08-22 it is **milestone-branch shaped**: one `dev/vX.Y.Z` branch per
release, every item committed directly onto it (one commit per closed item,
issue closed and backlog row out in that same commit), and `main` reached by
that milestone's single pull request, rebase-merged. So steps 3
and 6–8 below collapse into `scripts/solo_start.sh` once per release and
`scripts/close.sh` once per item — the copy-paste sequences are
[`WORKFLOW_COMMANDS.txt`](docs/10_standard/WORKFLOW_COMMANDS.txt). Steps 1–2
and 4–5 (issue, design note, tier closure, counters) apply unchanged.

1. **Pick or open an issue.** Open work is GitHub Issues (labels
   `tier:*`, `tag:*`, `band:*`, `kind:*`); the priority order is the table in
   `00_backlog.md`. Assign yourself.
2. **Tier L or any physics change: design note first.** Open `note/NN-slug`
   with a `PROPOSED` note in `docs/25_notes/` (the §5 template: status, scope,
   decisions table, gates table, questions; ≤ ~150 lines); the owner reviews;
   merge at `AGREED`. Then implement.
3. **Branch** `<type>/<slug>` off `main` (`step/`, `fix/`, `note/`, `docs/`, `chore/`).
4. **Do the work at its tier**, and put the closure **in the same PR**:

   | Tier | Closure in the PR |
   |---|---|
   | S — small fix, hygiene, docs, display-only | one `changes/<slug>.<type>.md` (one bullet, ≤ 60 words) + `Closes #N` |
   | M — behaviour change to an existing capability | S + affected `PROGRAM_SPEC.md`/standard-doc sections |
   | L — new module / load case / physics / schema or contract change | M + `theory_sources.md` citation + the design note, flipped to *shipped* |

   Fragments: [`changes/README.md`](changes/README.md). There is no history
   entry; never hand-edit `CHANGELOG.md` `[Unreleased]`.
5. **Rebase on `main` before you regenerate anything** — `SCHEMA_VERSION`, the
   Imperial digest (one wave per PR, reviewer confirms), case-ID bands. Guards
   fail on collisions; the rule is *when* you run them.
6. **Open the PR** with the template filled in (tier, `Closes #N`, digest/schema
   yes-no, `AI-assisted:`). CI must be green: `test ×3`, `typecheck`,
   `sbeam-roundtrip ×2`.
7. **Review**: one approval from someone other than you; the CODEOWNERS owner
   for SSOT paths; depth per
   [`CODE_REVIEW_PROCESS.md`](docs/10_standard/CODE_REVIEW_PROCESS.md) §0.
   `self-merge-ok` (tier S, docs/hygiene, nothing under `sloads/`) may merge on
   green CI.
8. **Squash-merge**, PR title = commit subject in the project style
   (`Step 14: … (tier M, 2026-08-20)`). Delete the branch.

## 4. Writing calc code — the contract in one breath

Pure calc, no I/O; `run(project) -> ModuleResult`, self-registered; read
upstream values from the `Project` slice, never recompute another module's
quantity; constants in `constants.py`; Imperial internal, convert at the
boundary; every case states its safety factor; one oracle test (±0.1 %,
page-cited) or a stated closure gate in CI; missing slice →
`MissingInputError`, present-but-invalid → `ValueError`, never `nan`. Full text:
`00_program_overview.md` §Coding standards / §Error handling / §Units;
conventions (axes, signs, units channels, ULT/SF): `CONVENTIONS.md`.

Type-check and lint rules of engagement (narrow, never silence; every `noqa`
carries a reason): `00_program_overview.md` §Static typing & lint.

## 5. Docs rules you will hit

- Standard docs **point at owners, never copy values** (no schema numbers, test
  counts, "currently N") — `tests/test_doc_currency.py` fails on them.
- `docs/00_INDEX.md` is generated from each file's title: `scripts/build_index.py --write` (same guard).
- The published user's book is staged by `scripts/build_book.py`, the one owner of
  which pages it holds and in what order; a new `20_theory/` or `60_guide/` file
  must be added there (`tests/test_book.py` fails until it is). To build it
  locally: `pip install -e ".[docs]"`, `python scripts/build_book.py`, then
  `zensical build --strict` in `build/book/`.
- `PROJECT_GUIDE.md` §4's tree, `PROGRAM_SPEC.md`'s sections, `workflow.py`'s
  nav, and `DATA_DICTIONARY.md` are generated or test-guarded — edit the owner.
- New domain terms go in `cspell.json`.

## 6. Working with Claude Code here

`CLAUDE.md` is loaded into every developer's session and is the same file for
everyone — treat it as code (it is in CODEOWNERS). Your local permission
allowlist is `.claude/settings.local.json` (git-ignored). The AI never runs
git for you: it makes the file changes and tells you the command; you push,
open, and merge, and you are the author of record. Say `AI-assisted: yes` in
the PR when the diff is substantially generated.

## 7. Who to ask

`.github/CODEOWNERS` lists the owner of each single-source file; the release
manager for the current milestone is named on the milestone.
