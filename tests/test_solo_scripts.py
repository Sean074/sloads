"""The solo loop's scripts, CI triggers and docs stay in step (DEVELOPMENT_PROCESS.md §0).

`scripts/solo_start.sh` / `scripts/close.sh` need `git` and `gh` against
the live repository, so the loop itself is not a test. What can be asserted
offline: both scripts parse (`bash -n`), answer `--help` with their usage, and
`--dry-run` prints the full step sequence without executing anything — the
sequence is what §0 promises, so the dry-run text is checked for each step's
signature command.

Since 2026-08-22 the loop is **milestone-branch shaped**: one `dev/vX.Y.Z`
branch per release, every item committed directly onto it, and `main` reached
only by that milestone's single pull request. Two things follow that this file
also guards, because they are the same rule written in three places (rule 3):
`ci.yml` must run the fast gate on `dev/**` and the full matrix *only* on the
push to `main`, and the prose in §0 and the crib sheet must not still describe
the retired per-item branch → PR → squash-merge path.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_START = os.path.join(_ROOT, "scripts", "solo_start.sh")
_CLOSE = os.path.join(_ROOT, "scripts", "close.sh")
_CI = os.path.join(_ROOT, ".github", "workflows", "ci.yml")
_PROCESS = os.path.join(_ROOT, "docs", "10_standard", "DEVELOPMENT_PROCESS.md")
_CRIB = os.path.join(_ROOT, "docs", "10_standard", "WORKFLOW_COMMANDS.txt")
_CI_STATE = os.path.join(_ROOT, "scripts", "ci_state.py")

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash not on PATH")


def _bash(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", *args], capture_output=True, text=True, timeout=30)


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


@pytest.mark.parametrize("script", [_START, _CLOSE])
def test_scripts_parse_and_answer_help(script):
    assert _bash("-n", script).returncode == 0
    res = _bash(script, "--help")
    assert res.returncode == 0
    assert "Usage:" in res.stdout and "DEVELOPMENT_PROCESS.md" in res.stdout


# --- step 1: the milestone branch -------------------------------------------


def test_start_dry_run_opens_the_milestone_branch_and_pushes_it():
    res = _bash(_START, "--dry-run", "dev/v0.7.0")
    assert res.returncode == 0, res.stderr
    for sig in (
        "git pull --ff-only",
        "git checkout -b dev/v0.7.0",
        "git push -u origin dev/v0.7.0",
        "scripts/close.sh --slug",
    ):
        assert sig in res.stdout, sig


def test_start_refuses_a_per_item_branch_and_says_what_replaced_it():
    """The old `<type>/<slug>` call is now a mistake, so the refusal has to
    teach the model rather than quote a regex — a per-item branch is exactly
    what the milestone branch exists to remove."""
    bad = _bash(_START, "--dry-run", "fix/38-select-keyed-pick")
    assert bad.returncode != 0
    assert "dev/vX.Y.Z" in bad.stderr
    assert "close.sh" in bad.stderr
    # and a bare slug, or a dev branch without a version, are equally refused
    assert _bash(_START, "--dry-run", "some-slug").returncode != 0
    assert _bash(_START, "--dry-run", "dev/next").returncode != 0


def test_start_never_calls_gh():
    """Milestone scoping opens the issues; branching does not read them."""
    res = _bash(_START, "--dry-run", "dev/v0.7.0")
    assert "gh " not in res.stdout, res.stdout


# --- steps 3-7: closing one item, in place on the milestone branch -----------


def test_close_dry_run_lists_steps_3_to_7_in_order():
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert res.returncode == 0, res.stderr
    signatures = [
        "backlog_issues.py render --closing 27",   # preflight: the row leaves before the gate (#359)
        "ruff check sloads/ cli.py oracle.py app_shell/ oracle_app/ scripts/",
        "mypy",
        "pytest -q -p no:cacheprovider",
        "git add -A",
        "git commit -m",
        "git push origin",
        "gh issue close 27 --reason completed",
        "backlog_issues.py check",
        "backlog_issues.py render --dry-run",
        "gh run list --branch <branch> --limit 1",
    ]
    positions = [res.stdout.find(s) for s in signatures]
    assert all(p >= 0 for p in positions), dict(zip(signatures, positions))
    assert positions == sorted(positions), "steps 3–7 are out of order in the dry-run"


def test_close_refuses_a_subject_over_100_chars():
    """The commit subject, parenthetical included, is capped at 100 characters
    (#359): the median subject had reached 180, a paragraph in the log."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "s", "--tier", "S", "27", "x" * 120)
    assert res.returncode == 1 and "100" in res.stderr, res.stderr
    assert _bash(_CLOSE, "--dry-run", "--slug", "s", "--tier", "S", "27", "x" * 50).returncode == 0


def test_close_refuses_a_history_fragment_and_reads_one_typed_fragment():
    """History fragments retired 2026-11-01 (#359): every tier closes with one
    typed fragment, and a leftover .history*.md is a refusal, not a tier."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert "history fragments retired" in res.stdout
    assert "the one fragment, every tier" in res.stdout
    src = _read(_CLOSE)
    assert "history fragments retired 2026-11-01" in src
    assert "WORDS" in src and "-le 60" in src, "the <= 60-word fragment cap left the script"


def test_close_no_longer_touches_main_or_deletes_a_branch():
    """The retired half of the old script. Nothing lands on `main` except the
    milestone pull request, so a close that checked out main, fast-forwarded it
    or deleted the branch would be closing the item twice."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert res.returncode == 0, res.stderr
    for retired in ("git checkout -q main", "git merge --ff-only", "git branch -d",
                    "git push origin main"):
        assert retired not in res.stdout, retired
    src = _read(_CLOSE)
    assert "git merge --ff-only" not in src
    assert "git branch -d" not in src


def test_close_requires_a_slug_because_the_branch_names_the_milestone():
    assert _bash(_CLOSE, "--dry-run", "--tier", "S", "27", "Subject").returncode == 1
    assert "--slug" in _bash(_CLOSE, "--dry-run", "--tier", "S", "27", "Subject").stderr
    res = _bash(_CLOSE, "--help")
    assert res.returncode == 0 and "REQUIRED" in res.stdout


def test_close_rejects_missing_or_empty_arguments():
    assert _bash(_CLOSE, "--dry-run").returncode == 2
    assert _bash(_CLOSE, "--dry-run", "--slug", "s", "--tier", "S", "x", "Subject").returncode == 1


# --- the issue and the tier are required (sstandards P1 §5.3, §6.1) ----------


def test_close_requires_an_issue_number():
    """Every item is an issue (P1 §6.1): the optional-issue path retired with
    the P1 adoption (#473), so a close with only a subject prints the usage."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "Subject")
    assert res.returncode == 2 and "Usage:" in res.stderr, res.stderr


def test_close_requires_a_tier_and_writes_the_p1_subject():
    """The subject is the outcome sentence plus ``(#N, tier X)`` (P1 §5.3); the
    tier is an argument, and the script refuses one that disagrees with the
    fragment's lead, so it is stated twice and a slip in either is caught."""
    missing = _bash(_CLOSE, "--dry-run", "--slug", "s", "28", "X")
    assert missing.returncode == 1 and "--tier" in missing.stderr
    assert _bash(_CLOSE, "--dry-run", "--slug", "s", "--tier", "X", "28", "X").returncode == 1
    res = _bash(_CLOSE, "--dry-run", "--slug", "s", "--tier", "M", "28", "X")
    assert res.returncode == 0 and 'git commit -m "X (#28, tier M)"' in res.stdout, res.stdout
    src = _read(_CLOSE)
    assert '[[ "$TIER" == "$TIER_ARG" ]] || die' in src, "the fragment-against---tier check left the script"
    for retired in ("--suffix", "--date"):
        assert retired not in src, f"{retired} is back: the parenthetical has one form (P1 §5.3)"


# --- the gate scales to the change set (§0) ---------------------------------


def test_the_dry_run_names_the_docs_only_guard_set():
    """The docs-only gate is §0's own five guard files, not a second list."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert res.returncode == 0, res.stderr
    for guard in (
        "tests/test_doc_currency.py",
        "tests/test_changelog_fragments.py",
        "tests/test_backlog_issues.py",
        "tests/test_schema_guards.py",
        "tests/test_workflow.py",
    ):
        assert guard in res.stdout, guard


def test_the_docs_only_predicate_admits_docs_and_rejects_everything_else():
    """The `case` arms in close.sh decide the gate size — and, since the
    milestone-branch change, ONLY the gate size: where an item is closed no
    longer depends on what it touches."""
    src = _read(_CLOSE)
    assert "*.md|docs/*|changes/*)" in src, "the docs-only allowlist moved — re-check this guard"
    assert "DOCS_ONLY=0; break" in src


def test_a_docs_only_closure_pushes_with_skip_ci_and_nothing_else_does():
    """#416. The advisory run on a milestone branch takes over an hour and a
    Markdown edit cannot change it, so a docs-only change set commits with
    GitHub's ``[skip ci]`` marker in the body. The marker hangs on the same
    ``DOCS_ONLY`` predicate that sizes the gate — ``--full-gate`` already puts
    the change set on the other arm, so a forced full gate also runs CI — and
    the dry-run says so."""
    src = _read(_CLOSE)
    assert 'SKIP_CI_NOTE=""\n  if [[ $DOCS_ONLY -eq 1 ]]; then\n    SKIP_CI_NOTE="[skip ci]' in src, (
        "the [skip ci] body line must sit inside the DOCS_ONLY arm, never unconditionally"
    )
    assert 'git commit -q -m "$MSG" -m "$SKIP_CI_NOTE"' in src
    assert src.count("[skip ci]") >= 3, "the header, the dry-run and the commit all name the marker"
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert res.returncode == 0, res.stderr
    assert "[skip ci]" in res.stdout and "--full-gate runs CI" in res.stdout


def _tests_only(changed: str) -> tuple[bool, list[str]]:
    """Run close.sh's own tests-only block on a change set; (admitted, test files to run)."""
    src = _read(_CLOSE)
    start = src.index('TESTS_ONLY=0\nTEST_RUN=""')
    end = src.index("\nfi\n", src.index('[[ $TESTS_ONLY -eq 1 ]] || TEST_RUN=""')) + 4
    script = (
        'set -euo pipefail\nDOCS_ONLY=0; FULL_GATE=0; CHANGED="$1"\n'
        + src[start:end]
        + '\necho "$TESTS_ONLY"; echo "$TEST_RUN"'
    )
    res = subprocess.run(["bash", "-c", script, "_", changed], capture_output=True, text=True, cwd=_ROOT, check=False)
    assert res.returncode == 0, res.stderr
    flag, *files = res.stdout.split()
    return flag == "1", files


def test_a_tests_only_change_set_runs_the_changed_tests_and_the_tests_that_name_them():
    """#481. No product code changed, so the suite has nothing new to say: the
    gate is the guard files, the changed test files and every test file that
    names a changed path. The vendored manifest is the worked case: a data file
    under tests/, admitted because the conformance test reads it."""
    admitted, files = _tests_only(
        "changes/some-slug.changed.md\ntests/process_p1_manifest.json\ntests/test_process_conformance.py"
    )
    assert admitted
    assert "tests/test_process_conformance.py" in files
    assert all(f.startswith("tests/test_") and f.endswith(".py") for f in files), files
    # A deleted test file is admitted and is not handed to pytest as a path. Its
    # name is built here: written out, this file would name it and join the run.
    assert _tests_only("tests/test_" + "no_such_file.py") == (True, [])


@pytest.mark.parametrize(
    "changed",
    [
        "tests/conftest.py",  # reaches every test
        "tests/helpers.py",  # a shared helper: its users are found by import, not by this lane
        "tests/zz_" + "unnamed_data.json",  # no test file names it: consumers unknown
        "sloads/engine.py\ntests/test_engine.py",  # product code
        "scripts/close.sh\ntests/test_solo_scripts.py",  # the gate itself
        "pyproject.toml\ntests/test_engine.py",  # config
    ],
)
def test_the_tests_only_lane_refuses_anything_that_can_reach_beyond_the_changed_tests(changed):
    assert _tests_only(changed) == (False, [])


def test_the_tests_only_lane_runs_the_guards_and_never_skips_ci():
    """The lane adds to the guard files, and its push runs the advisory gate:
    ``[skip ci]`` stays on the docs-only arm alone, and ``--full-gate`` wins."""
    src = _read(_CLOSE)
    assert '"${GUARD_TESTS[@]}" $TEST_RUN' in src
    assert "if [[ $DOCS_ONLY -eq 0 && $FULL_GATE -eq 0 && -n \"$CHANGED\" ]]; then\n  TESTS_ONLY=1" in src
    assert "$TESTS_ONLY -eq 1 ]]; then\n    SKIP_CI_NOTE" not in src
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert res.returncode == 0, res.stderr
    assert "tests-only change set (#481)" in res.stdout


# --- CI runs the advisory gate on dev/**, the full matrix only on main -------


def test_ci_runs_on_the_milestone_branch():
    ci = _read(_CI)
    assert '"dev/**"' in ci, "pushes to a milestone branch must trigger CI (§0)"


def test_coverage_never_runs_on_the_milestone_branch():
    """The coverage `include` names its events -- the pull request and the push
    to `main` (#434) -- so a `dev/**` push takes neither arm. Keyed on "is this
    a PR" with a bare `||` arm, a `dev/**` push would run the instrumented leg,
    which the 2026-08-22 change moved off the fast gate. The push-to-main
    condition appears twice: here and on the tree-match step
    (``tests/test_ci_conformance.py`` holds both)."""
    ci = _read(_CI)
    sentinel = "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    assert ci.count(sentinel) == 2, (
        f"expected the push-to-main condition twice (the coverage include and the "
        f"tree-match step), found {ci.count(sentinel)}")
    assert "github.event_name == 'pull_request' &&" not in ci, (
        "a matrix still keys on 'is this a PR', which sends dev/** pushes to the full matrix")


# --- the prose says the same thing (rule 3) ---------------------------------


def test_the_process_and_crib_sheet_describe_the_milestone_branch():
    process, crib = _read(_PROCESS), _read(_CRIB)
    for name, text in (("DEVELOPMENT_PROCESS.md §0", process), ("WORKFLOW_COMMANDS.txt", crib)):
        assert "dev/v" in text, f"{name} does not name the milestone branch"
    # the retired per-item path must not still be prescribed by the crib sheet
    assert "gh pr merge --squash" not in crib, (
        "WORKFLOW_COMMANDS.txt still prescribes the per-item squash-merge")


# --- #329: the close reads CI on the pushed tip before its gate -------------


def _ci_state():
    spec = importlib.util.spec_from_file_location("ci_state", _CI_STATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_TIP = "0123456789abcdef0123456789abcdef01234567"


def _run(sha=_TIP, status="completed", conclusion="success"):
    return {"headSha": sha, "status": status, "conclusion": conclusion,
            "url": f"https://example.invalid/runs/{sha[:7]}"}


@pytest.mark.parametrize("runs, code", [
    ([_run()], 0),
    ([_run(conclusion="failure")], 1),
    ([_run(conclusion="timed_out")], 1),
    ([_run(conclusion="startup_failure")], 1),
    ([_run(status="in_progress", conclusion="")], 2),
    ([_run(status="queued", conclusion="")], 2),
    ([_run(conclusion="cancelled")], 2),
    ([_run(conclusion="action_required")], 2),
    ([], 2),
    # the newest run is a superseded commit's red; the tip's own run is green
    ([_run(sha="f" * 40, conclusion="failure"), _run()], 0),
    # ...and the other way round: only the tip's run is judged
    ([_run(sha="f" * 40), _run(conclusion="failure")], 1),
    # nothing listed for the tip yet: a newer push's run has not started
    ([_run(sha="f" * 40)], 2),
], ids=["green", "failure", "timed_out", "startup_failure", "in_progress", "queued",
        "cancelled", "action_required", "no_runs", "tip_green_under_a_red",
        "tip_red_under_a_green", "tip_not_listed"])
def test_the_ci_verdict_judges_the_pushed_tip_by_ruling_1a(runs, code):
    """Red refuses, green passes, everything else warns (owner ruling 1a,
    2026-09-28) -- and only the run of the pushed tip is judged, because
    ``ci.yml`` cancels a superseded commit's run. Credential-free: the verdict
    is the helper's, fed the JSON ``gh run list`` returns."""
    got, message = _ci_state().verdict(runs, _TIP)
    assert got == code, message
    if code == 1:
        assert "red" in message and "https://" in message


@pytest.mark.parametrize("stdin", ["", "not json", '{"a": 1}'])
def test_unreadable_ci_warns_rather_than_refusing(stdin):
    """``gh`` failed, or answered something else: CI is unread, which warns
    (ruling 2a) -- a network blip must not block a close, nor pass as green."""
    res = subprocess.run([sys.executable, _CI_STATE, "--tip", _TIP], input=stdin,
                         capture_output=True, text=True, timeout=30, check=False)
    assert res.returncode == 2, res.stdout + res.stderr
    assert "unread" in res.stdout


def test_the_close_reads_ci_in_preflight_before_the_gate():
    """The read is preflight: before the gate, so a red refuses with nothing
    changed (ruling 2a)."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "some-slug", "--tier", "S", "27", "Subject")
    assert res.returncode == 0, res.stderr
    read = res.stdout.find("--workflow ci.yml")
    assert 0 <= read < res.stdout.find("ruff check"), res.stdout
    assert "scripts/ci_state.py" in res.stdout and "--ci-red-ok" in res.stdout


def test_a_red_close_needs_a_reason_and_the_reason_is_recorded():
    """``--ci-red-ok`` takes a reason and the script puts it in the commit
    body; an empty one is refused before anything runs."""
    res = _bash(_CLOSE, "--dry-run", "--slug", "s", "--tier", "S", "--ci-red-ok", "", "27", "X")
    assert res.returncode == 1 and "reason" in res.stderr
    src = _read(_CLOSE)
    assert 'git commit -q -m "$MSG" -m "$CI_NOTE"' in src
    assert "scripts/ci_state.py --tip" in src


if __name__ == "__main__":  # zero-dependency self-runner
    sys.exit(pytest.main([__file__, "-n", "0", "-q"]))
