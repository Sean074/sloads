#!/usr/bin/env bash
# close.sh -- gate, commit, push, close, verify ONE item on the milestone
# branch (sstandards process P1 §5; DEVELOPMENT_PROCESS.md §0). The opening half
# is solo_start.sh. Under the handoff profile the developer runs it.
#
# Usage: scripts/close.sh --slug <slug> --tier S|M|L [options] <issue-number> "<Subject>"
#
#   --slug <slug>    REQUIRED. The changes/ fragment slug for this item. It is
#                    not derivable from the branch name: every item of a
#                    milestone is committed on the same `dev/vX.Y.Z` branch, so
#                    the branch identifies the milestone, not the item.
#   --tier S|M|L     REQUIRED. The closure tier. It must agree with the tier the
#                    fragment's lead names, so the tier is stated twice by two
#                    hands and a slip in either is refused.
#   <issue-number>   REQUIRED. Every item is a GitHub issue (P1 §6.1).
#   <Subject>        an outcome sentence WITHOUT the trailing parenthetical --
#                    the script appends "(#N, tier X)" (P1 §5.3).
# Options:
#   --full-gate      run the whole suite -- the slow lane included -- even
#                    for a docs-only change set
#   --skip-gate      do not re-run ruff/mypy/pytest (they were just run by hand)
#   --ci-red-ok "<reason>"  close although CI is red on the pushed tip (the
#                    preflight below); the reason goes into the commit body.
#                    For the change that fixes the red, or a red that is known.
#   --yes            no confirmation prompts
#   --dry-run        print the sequence; touch nothing
#
# This closes an item **in place on the milestone branch**: there is no
# checkout, no merge and no branch delete, because nothing lands on `main`
# except the milestone's single pull request at the end (§0). The item's issue
# closes and its priority-table row leaves in this commit, so the backlog stays
# a live view of what is still open mid-milestone.
#
# The gate still scales to the change set: a **docs-only** change set — every
# path either *.md or under docs/ or changes/ — runs ruff, mypy and the six
# guard test files §0 names, in a few seconds instead of the whole suite. Any
# other path (.py, fixtures, config) takes the full suite. --full-gate forces
# it. Between the two sits the **tests-only** change set (#481): every path
# that is not a docs path is a `tests/test_*.py` file, or a data file under
# tests/ that a test file names. No product code changed, so the gate is ruff,
# mypy, the guard files, the changed test files and every test file that
# names one of the changed paths. A conftest.py or a shared helper under
# tests/ takes the full suite. A tests-only push carries no `[skip ci]`: the
# advisory run still covers the rest of the suite. The push runs the fast gate on this branch, advisory; the gate of record
# is the full matrix on the milestone merge into main. A docs-only change set
# pushes with `[skip ci]` in the commit body (#416): the advisory run takes
# over an hour on a milestone branch and a Markdown edit cannot change it, so
# none starts; the next code push covers the tip, and --full-gate runs it.
#
# Preflight (nothing mutates until every check passes):
#   * on the milestone branch (dev/vX.Y.Z) — never on main
#   * ONE fragment exists, every tier: changes/<slug>.<added|changed|fixed|
#     removed|breaking>.md — one bullet of at most 60 words whose lead names
#     the tier. History fragments retired 2026-11-01 (#359): a .history*.md
#     is refused, not read.
#   * the commit subject, parenthetical included, is at most 100 characters
#   * `gh` authenticated; the issue is OPEN; and the item's row is dropped from
#     the priority table here, by `backlog_issues.py render --closing N` (the
#     table is a generated view)
#   * origin/<branch> has not moved past HEAD (else: pull --rebase first)
#   * CI on the pushed tip (#329): `gh run list` for origin/<branch>, judged by
#     scripts/ci_state.py — red (failure/timed_out/startup_failure) refuses
#     unless --ci-red-ok; still running, no run yet or cancelled warns.
#   * something to land: uncommitted changes, or commits not yet pushed
# Steps:
#   3  gate    ruff · mypy · pytest (the CLAUDE.md merge gate, once, scaled)
#   4  commit  git add -A, show the list, confirm, one commit
#   5  push    git push origin <branch>
#   6  close   gh issue close N with the branch SHA of record
#   7  verify  backlog_issues.py check + render --dry-run, issue state, last CI run
# The pre-commit/pre-push hooks are skipped for the commit and push made here
# because the identical gate ran in step 3 (SKIP=ruff,mypy / SKIP=pytest).
# Exit 0 on success; non-zero with the reason and the recovery on stderr.

set -euo pipefail

usage() {
  sed -n '2,67p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

die() { printf 'close: %s\n' "$*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }
run() { printf '$ %s\n' "$*"; "$@"; }
confirm() {
  [[ $YES -eq 1 ]] && return 0
  local ans
  read -r -p "$1 [y/N] " ans
  [[ "$ans" == "y" || "$ans" == "Y" ]] || die "stopped at your request (nothing after this point ran)"
}

# The six sub-second guard files DEVELOPMENT_PROCESS.md §0 names as the ones
# worth running on every docs/closure edit — this list IS the docs-only gate.
GUARD_TESTS=(
  tests/test_doc_currency.py
  tests/test_doc_links.py
  tests/test_changelog_fragments.py
  tests/test_backlog_issues.py
  tests/test_schema_guards.py
  tests/test_workflow.py
)

SLUG=""; TIER_ARG=""; SKIP_GATE=0; FULL_GATE=0; YES=0; DRY_RUN=0; CI_RED_OK=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --slug) [[ $# -ge 2 ]] || die "--slug needs a value"; SLUG="$2"; shift 2 ;;
    --tier) [[ $# -ge 2 ]] || die "--tier needs a value (S, M or L)"; TIER_ARG="$2"; shift 2 ;;
    --full-gate) FULL_GATE=1; shift ;;
    --skip-gate) SKIP_GATE=1; shift ;;
    --ci-red-ok) [[ $# -ge 2 ]] || die "--ci-red-ok needs a reason (it goes into the commit body)"
                 CI_RED_OK="$2"; shift 2
                 [[ -n "$CI_RED_OK" ]] || die "--ci-red-ok needs a reason (it goes into the commit body)" ;;
    --yes) YES=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    --*) die "unknown option $1" ;;
    *) break ;;
  esac
done
[[ $# -eq 2 ]] || { usage >&2; exit 2; }
[[ -n "$SLUG" ]] || die "--slug <slug> is required (the milestone branch names the release, not the item)"
[[ "$TIER_ARG" =~ ^[SML]$ ]] || die "--tier S|M|L is required, got '${TIER_ARG}' (it must agree with the fragment's lead)"

ISSUE="$1"; SUBJECT="$2"
[[ "$ISSUE" =~ ^[0-9]+$ ]] || die "issue must be a number, got '$ISSUE' (every item is an issue -- P1 §6.1; open one first)"
[[ -n "$SUBJECT" ]] || die "subject must not be empty"
MSG="$SUBJECT (#$ISSUE, tier $TIER_ARG)"
[[ ${#MSG} -le 100 ]] || die "commit subject is ${#MSG} chars (max 100 including the parenthetical): \"$MSG\""

if [[ $DRY_RUN -eq 1 ]]; then
  echo "close --dry-run  (issue #$ISSUE, slug $SLUG, tier $TIER_ARG) — nothing executed"
  echo "  preflight: git rev-parse --abbrev-ref HEAD              == dev/vX.Y.Z (never main)"
  echo "             gh auth status; gh issue view $ISSUE --json state == OPEN"
  echo "             ls changes/$SLUG.{added,changed,fixed,removed,breaking}.md   (the one fragment, every tier; <= 60 words)"
  echo "             its lead names 'tier $TIER_ARG'                       (--tier and the fragment agree)"
  echo "             ! ls changes/$SLUG.history*.md                       (history fragments retired, #359)"
  echo "             .venv/bin/python scripts/backlog_issues.py render --closing $ISSUE   (the row leaves here)"
  echo "             git fetch origin <branch>; git merge-base --is-ancestor origin/<branch> HEAD"
  echo "             gh run list --branch <branch> --workflow ci.yml --json status,conclusion,headSha,url"
  echo "               | scripts/ci_state.py --tip origin/<branch>   (red refuses; --ci-red-ok \"<reason>\")"
  echo "  step 3:    .venv/bin/ruff check sloads/ cli.py oracle.py app_shell/ oracle_app/ scripts/"
  echo "             .venv/bin/mypy"
  echo "             .venv/bin/python -m pytest -q -p no:cacheprovider -m \"not slow\"   (--full-gate: no -m)"
  echo "             a docs-only change set runs only: ${GUARD_TESTS[*]}"
  echo "             a tests-only change set (#481) runs those, the changed tests/test_*.py and the test files that name a changed path"
  echo "  step 4:    git add -A && git status --short"
  echo "             SKIP=ruff,mypy git commit -m \"$MSG\""
  echo "               -m \"[skip ci] docs-only change set (#416) …\"   (docs-only only; --full-gate runs CI)"
  echo "  step 5:    SKIP=pytest git push origin <branch>"
  echo "  step 6:    gh issue close $ISSUE --reason completed --comment \"Closed by <sha> on <branch> (tier $TIER_ARG: changes/$SLUG.<type>.md; row N removed from the priority table).\""
  echo "  step 7:    .venv/bin/python scripts/backlog_issues.py check"
  echo "             .venv/bin/python scripts/backlog_issues.py render --dry-run   (must already match)"
  echo "             gh issue view $ISSUE --json state,number"
  echo "             gh run list --branch <branch> --limit 1"
  exit 0
fi

# ---- preflight ------------------------------------------------------------
ROOT_DIR="$(git rev-parse --show-toplevel 2>/dev/null)" || die "not inside a git repository"
cd "$ROOT_DIR"
PY="$ROOT_DIR/.venv/bin/python"
[[ -x "$PY" ]] || die "no .venv/bin/python — the gate needs the project venv"

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
if [[ "$BRANCH" == "main" ]]; then
  die "on main — nothing is closed on main any more. Items are committed on the
milestone branch (scripts/solo_start.sh dev/vX.Y.Z), and main only ever receives
the milestone's single pull request (DEVELOPMENT_PROCESS.md §0)."
fi
[[ "$BRANCH" =~ ^dev/v[0-9]+\.[0-9]+\.[0-9]+$ ]] \
  || die "branch '$BRANCH' is not a milestone branch 'dev/vX.Y.Z' — run: git checkout dev/v<X.Y.Z>"

# Has this branch been pushed yet? The first item of a milestone may close
# before origin has the branch.
HAS_REMOTE=0
if git ls-remote --exit-code --heads origin "$BRANCH" >/dev/null 2>&1; then
  HAS_REMOTE=1
  git fetch origin "$BRANCH" --quiet
fi

# The change set: what this close will land — uncommitted work plus anything
# committed on this branch but not yet pushed. (Not `origin/main...HEAD`: on a
# milestone branch that is every item closed so far.)
BASE=""
[[ $HAS_REMOTE -eq 1 ]] && BASE="origin/$BRANCH"
CHANGED="$(
  {
    [[ -n "$BASE" ]] && { git diff --name-only "$BASE"...HEAD 2>/dev/null || true; }
    git diff --name-only HEAD 2>/dev/null || true
    git ls-files --others --exclude-standard 2>/dev/null || true
  } | sed '/^$/d' | sort -u
)"

# Docs-only: every path is Markdown, or under docs/ or changes/. Anything else
# — .py, fixtures, config, this script — takes the full suite. This decides the
# gate SIZE only; it no longer decides where the item is closed.
DOCS_ONLY=1
if [[ -z "$CHANGED" ]]; then
  DOCS_ONLY=0
else
  while IFS= read -r f; do
    case "$f" in
      *.md|docs/*|changes/*) ;;
      *) DOCS_ONLY=0; break ;;
    esac
  done <<<"$CHANGED"
fi
[[ $FULL_GATE -eq 1 ]] && DOCS_ONLY=0

# Tests-only (#481): every path that is not a docs path is a tests/test_*.py
# file, or a data file under tests/ that at least one test file names. Product
# code is untouched, so the gate is the guard files plus TEST_RUN: the changed
# test files and every tests/test_*.py that names a changed path (its importers
# and the tests that read it). conftest.py and the shared helpers reach every
# test, so they take the suite; so does a data file no test file names, because
# its consumers are then unknown. TEST_RUN is a newline list, not an array:
# bash 3.2 under `set -u` refuses an empty array expansion.
TESTS_ONLY=0
TEST_RUN=""
if [[ $DOCS_ONLY -eq 0 && $FULL_GATE -eq 0 && -n "$CHANGED" ]]; then
  TESTS_ONLY=1
  while IFS= read -r f; do
    case "$f" in
      *.md|docs/*|changes/*) continue ;;
      tests/test_*.py) name="$(basename "$f" .py)" ;;
      tests/*.py) TESTS_ONLY=0; break ;;
      tests/*) name="$(basename "$f")" ;;
      *) TESTS_ONLY=0; break ;;
    esac
    users="$(grep -lF -- "$name" tests/test_*.py 2>/dev/null || true)"
    case "$f" in
      *.py) [[ -f "$f" ]] && users="$f"$'\n'"$users" ;;
      *) [[ -n "$users" ]] || { TESTS_ONLY=0; break; } ;;
    esac
    TEST_RUN="$TEST_RUN"$'\n'"$users"
  done <<<"$CHANGED"
  TEST_RUN="$(printf '%s\n' "$TEST_RUN" | sed '/^$/d' | sort -u)"
  [[ $TESTS_ONLY -eq 1 ]] || TEST_RUN=""
fi

# Design-note budget (#359, DEVELOPMENT_PROCESS.md §5): a new note over ~150
# lines is a warning, not a refusal -- the decisions and gates tables are the
# note; the narration around them is what the budget is for.
while IFS= read -r f; do
  case "$f" in
    docs/25_notes/*_note.md)
      if [[ -f "$f" ]] && ! git cat-file -e "${BASE:-HEAD}:$f" 2>/dev/null; then
        n="$(wc -l < "$f" | tr -d ' ')"
        [[ "$n" -le 150 ]] || echo "close: warning -- $f is $n lines (budget ~150; DEVELOPMENT_PROCESS.md §5)" >&2
      fi ;;
  esac
done <<<"$CHANGED"

gh auth status >/dev/null 2>&1 || die "gh is not authenticated — run: gh auth login"
GH_ERR="$(mktemp)"
STATE="$(gh issue view "$ISSUE" --json state -q .state 2>"$GH_ERR")" \
  || { cat "$GH_ERR" >&2; rm -f "$GH_ERR"; die "gh could not read issue #$ISSUE (see above — wrong number, or GitHub unavailable; retry)"; }
rm -f "$GH_ERR"
[[ "$STATE" == "OPEN" ]] || die "issue #$ISSUE is already $STATE — wrong number, or already closed"

# closure artefacts: ONE typed fragment per closure, every tier (#359,
# 2026-11-01). History fragments are retired -- CHANGELOG.md, the design notes
# and git log are the record -- so a .history*.md is a refusal, not a tier.
for h in changes/"$SLUG".history*.md; do
  [[ -e "$h" ]] && die "$h: history fragments retired 2026-11-01 (#359) — the one fragment is changes/$SLUG.<added|changed|fixed|removed|breaking>.md"
done

FRAG=""
for t in added changed fixed removed breaking; do
  if [[ -f "changes/$SLUG.$t.md" ]]; then FRAG="changes/$SLUG.$t.md"; break; fi
done
[[ -n "$FRAG" ]] || die "no changes/$SLUG.<added|changed|fixed|removed|breaking>.md — write the fragment (changes/README.md), or check --slug"
LEAD="$FRAG"
FRAGS="$FRAG"

TIER="$(grep -o -m1 'tier [SML]' "$LEAD" | head -1 | cut -d' ' -f2 || true)"
[[ -n "$TIER" ]] || die "$LEAD lead does not name the tier ('tier S|M|L' — see changes/README.md)"
[[ "$TIER" == "$TIER_ARG" ]] || die "--tier $TIER_ARG, but $LEAD names tier $TIER — one of them is wrong; make them agree"
PRI="$(grep -o -m1 'Pri [0-9][0-9]*' "$LEAD" | head -1 | cut -d' ' -f2 || true)"

WORDS="$(wc -w < "$FRAG" | tr -d ' ')"
[[ "$WORDS" -le 60 ]] || die "$FRAG is $WORDS words (max 60): one bullet, the change in a sentence — the issue and the design note hold the rest"

# the branch untouched under us
if [[ $HAS_REMOTE -eq 1 ]] && ! git merge-base --is-ancestor "origin/$BRANCH" HEAD; then
  die "origin/$BRANCH has moved past this checkout — run: git pull --rebase --autostash, then re-run"
fi

# CI on the pushed tip (#329). Read before the gate, so a refusal leaves nothing
# changed; judged by scripts/ci_state.py (owner rulings 1a/2a, 2026-09-28).
CI_LINE="unread (branch not pushed yet)"
CI_NOTE=""
if [[ $HAS_REMOTE -eq 1 ]]; then
  TIP="$(git rev-parse "origin/$BRANCH")"
  RUNS="$(gh run list --branch "$BRANCH" --workflow ci.yml --limit 20 \
            --json status,conclusion,headSha,url 2>/dev/null || true)"
  set +e
  CI_LINE="$("$PY" scripts/ci_state.py --tip "$TIP" <<<"$RUNS")"
  CI_RC=$?
  set -e
  if [[ $CI_RC -eq 1 ]]; then
    [[ -n "$CI_RED_OK" ]] || die "$CI_LINE
Fix the red first (it is on the branch already, under every item after it), or,
when this change is the fix or the red is known, re-run with
  --ci-red-ok \"<reason>\"   (the reason goes into the commit body)."
    CI_NOTE="$CI_LINE -- closed anyway: $CI_RED_OK"
  elif [[ $CI_RC -ne 0 ]]; then
    echo "close: warning -- $CI_LINE" >&2
  fi
fi

# The row leaves here (#359): the table is a generated view of the issues, and
# the issue this close is about counts as closed before gh closes it, so the
# row is gone in the closing commit. Last preflight check, so a refusal above
# leaves the table untouched; idempotent on a re-run ("already matches").
run "$PY" scripts/backlog_issues.py render --closing "$ISSUE" \
  || die "backlog_issues.py render failed — gh unavailable, or the table is not in its generated shape"

DIRTY=0
[[ -n "$(git status --porcelain)" ]] && DIRTY=1
AHEAD=0
[[ $HAS_REMOTE -eq 1 ]] && AHEAD="$(git rev-list --count "origin/$BRANCH..HEAD")"
if [[ $DIRTY -eq 0 && "$AHEAD" -eq 0 ]]; then
  die "nothing to land: working tree clean and $BRANCH is not ahead of origin/$BRANCH"
fi

echo "close: issue #$ISSUE · milestone $BRANCH · slug $SLUG · tier $TIER${PRI:+ · Pri $PRI}"
echo "            fragment $FRAGS"
if [[ $DOCS_ONLY -eq 1 ]]; then
  echo "            gate     docs-only change set — ruff · mypy · the guard files; the push carries [skip ci] (#416)"
elif [[ $TESTS_ONLY -eq 1 ]]; then
  echo "            gate     tests-only change set (#481) — ruff · mypy · the guard files · $(printf '%s\n' "$TEST_RUN" | sed '/^$/d' | wc -l | tr -d ' ') test file(s) changed or naming a changed path"
else
  echo "            gate     ruff · mypy · the whole suite"
fi
echo "            ci       $CI_LINE"
echo "            commit   \"$MSG\""

# ---- step 3: gate -----------------------------------------------------------
if [[ $SKIP_GATE -eq 0 ]]; then
  say "step 3 — gate (ruff · mypy · pytest)"
  run "$ROOT_DIR/.venv/bin/ruff" check sloads/ cli.py oracle.py app_shell/ oracle_app/ scripts/ \
    || die "ruff failed — fix and re-run"
  run "$ROOT_DIR/.venv/bin/mypy" || die "mypy failed — fix and re-run"
  set +e
  if [[ $DOCS_ONLY -eq 1 ]]; then
    "$PY" -m pytest -q -p no:cacheprovider "${GUARD_TESTS[@]}" 2>&1 | tail -15
  elif [[ $TESTS_ONLY -eq 1 ]]; then
    # Unquoted on purpose: one path per line, and no path under tests/ has a space.
    # shellcheck disable=SC2086
    "$PY" -m pytest -q -p no:cacheprovider "${GUARD_TESTS[@]}" $TEST_RUN 2>&1 | tail -15
  elif [[ $FULL_GATE -eq 1 ]]; then
    "$PY" -m pytest -q -p no:cacheprovider 2>&1 | tail -15
  else
    # The fast lane (#308): the tests marked `slow` -- PDF compiles, GUI
    # journeys, whole-analysis sweeps -- run under --full-gate, in CI and at the
    # milestone merge, not per item.
    "$PY" -m pytest -q -p no:cacheprovider -m "not slow" 2>&1 | tail -15
  fi
  RC=${PIPESTATUS[0]}
  set -e
  if [[ $RC -ne 0 ]]; then
    cat >&2 <<EOF
close: pytest failed. Known closure-time causes:
  test_backlog_issues                    — a table row without '(#N)', or prose below the table
  test_changelog_fragments               — fragment name/body not in changes/README.md form
  test_schema_guards / digests           — SCHEMA_VERSION or digest not re-pinned
  test_doc_currency                      — a number copied into a standard doc
Fix, then re-run (add --skip-gate only if you re-ran the full gate by hand).
EOF
    exit 1
  fi
else
  say "step 3 — gate skipped (--skip-gate)"
fi

# ---- step 4: commit ---------------------------------------------------------
if [[ $DIRTY -eq 1 ]]; then
  say "step 4 — commit"
  run git add -A
  git status --short
  confirm "Commit the files above as: \"$MSG\"?"
  # A docs-only change set tells GitHub not to run (#416): the body line is the
  # marker Actions honours for push and pull_request workflows. The predicate
  # above already put --full-gate on the other arm, so a forced full gate also
  # runs CI. A plain string, not an array: bash 3.2 under `set -u` refuses an
  # empty array expansion.
  SKIP_CI_NOTE=""
  if [[ $DOCS_ONLY -eq 1 ]]; then
    SKIP_CI_NOTE="[skip ci] docs-only change set (#416): every path is Markdown or under docs/ or changes/, so the advisory run could not change; the next code push covers this tip."
  fi
  if [[ -n "$CI_NOTE" && -n "$SKIP_CI_NOTE" ]]; then
    SKIP=ruff,mypy run git commit -q -m "$MSG" -m "$CI_NOTE" -m "$SKIP_CI_NOTE"
  elif [[ -n "$CI_NOTE" ]]; then
    SKIP=ruff,mypy run git commit -q -m "$MSG" -m "$CI_NOTE"
  elif [[ -n "$SKIP_CI_NOTE" ]]; then
    SKIP=ruff,mypy run git commit -q -m "$MSG" -m "$SKIP_CI_NOTE"
  else
    SKIP=ruff,mypy run git commit -q -m "$MSG"
  fi
  run git log --oneline -1
else
  say "step 4 — nothing uncommitted; pushing the $AHEAD commit(s) already on $BRANCH"
  git log --oneline "origin/$BRANCH..HEAD"
  confirm "Push these?"
fi

# ---- step 5: push -----------------------------------------------------------
say "step 5 — push $BRANCH"
confirm "Push $BRANCH to origin?"
if [[ $HAS_REMOTE -eq 1 ]]; then
  SKIP=pytest run git push origin "$BRANCH"
else
  SKIP=pytest run git push -u origin "$BRANCH"
fi
SHA="$(git rev-parse --short HEAD)"
run git log --oneline -1

# ---- step 6: close ----------------------------------------------------------
say "step 6 — close issue #$ISSUE"
COMMENT="Closed by $SHA on $BRANCH (tier $TIER: $FRAGS"
[[ -n "$PRI" ]] && COMMENT="$COMMENT; row $PRI removed from the priority table"
COMMENT="$COMMENT). Reaches main with the $BRANCH milestone pull request."
run gh issue close "$ISSUE" --reason completed --comment "$COMMENT"

# ---- step 7: verify ---------------------------------------------------------
say "step 7 — verify"
run "$PY" scripts/backlog_issues.py check
run "$PY" scripts/backlog_issues.py render --dry-run
run gh issue view "$ISSUE" --json state,number -q '"#\(.number) \(.state)"'
run gh run list --branch "$BRANCH" --limit 1

if [[ $DOCS_ONLY -eq 1 ]]; then
  CI_TAIL="No CI run for this tip: docs-only change set, pushed with [skip ci] (#416);
the next code push covers it."
else
  CI_TAIL="The fast gate is running there
(advisory): gh run watch."
fi
cat <<EOF

Done: #$ISSUE closed by $SHA on $BRANCH. $CI_TAIL Next item: work it on this same branch.
EOF
