#!/usr/bin/env python3
"""Keep `.github/branch-protection.json` in step with the live protection on `main`.

**Why this exists.** A documented git/CI setting and the live one drifted apart
twice on 2026-08-25 and nothing compared them: `RELEASE_PROCESS.md` §4,
`DEVELOPMENT_PROCESS.md` §0/§2 and `WORKFLOW_COMMANDS.txt` all asserted "linear
history off, merge commits allowed" while `main` enforces linear history and
refused the 0.7.2 milestone PR ("This branch must not contain merge commits");
separately, §2 listed six required checks, three of which `ci.yml` never
produces on a pull request. Backlog row 6 / issue #46, review finding CR-D-4.

**The two hops.** CI cannot read GitHub — the test job has no `gh` auth — so the
comparison is split:

1. **snapshot -> docs**, on every test run, no network:
   `tests/test_ci_conformance.py` asserts the prose in the process docs against
   this file, and asserts every required check in it is one `ci.yml` actually
   reports on a pull request.
2. **live -> snapshot**, on demand, needs `gh`: this script. Run
   ``--check`` (it exits 1 on any difference) or ``--write`` to refresh.

Run ``--check`` when you change a protection setting, and at the release cut
(`RELEASE_PROCESS.md` §4). It is deliberately *not* wired into CI: a gate that
needs a credential CI does not have is a gate that silently skips, which is the
defect class this whole row is about.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(_ROOT, ".github", "branch-protection.json")

#: Keys this script owns. Anything else in the file (the ``_``-prefixed prose,
#: ``captured``) is preserved on a write: the snapshot is documentation as well
#: as data, and a refresh must not silently drop the explanation of itself.
LIVE_KEYS = (
    "required_status_checks",
    "required_linear_history",
    "required_pull_request",
    # The review settings the process prose makes specific claims about. Tracked
    # since 2026-08-26: `required_pull_request` alone was true the moment a review
    # block existed, so `DEVELOPMENT_PROCESS.md` §2 could promise "one approving
    # review from someone other than the author", "review from Code Owners" and
    # "stale approvals dismissed on push" against a block that required none of
    # them, and no hop-1 assertion could see it. CR-D-4's own class, one field
    # deeper.
    "required_approving_review_count",
    "required_code_owner_reviews",
    "dismiss_stale_reviews",
    "required_conversation_resolution",
)


def load() -> dict:
    with open(SNAPSHOT, encoding="utf-8") as fh:
        return json.load(fh)


def _gh_json(*args: str) -> dict:
    out = subprocess.run(
        ["gh", "api", *args], capture_output=True, text=True, check=False
    )
    if out.returncode != 0:
        sys.exit(
            f"gh api {' '.join(args)} failed (exit {out.returncode}):\n{out.stderr.strip()}\n"
            "Authenticate with `gh auth login`, or run without --check/--write."
        )
    return json.loads(out.stdout)


def live(branch: str) -> dict:
    """The live settings, reduced to the keys this snapshot tracks."""
    prot = _gh_json(f"repos/:owner/:repo/branches/{branch}/protection")
    reviews = prot.get("required_pull_request_reviews")
    checks = prot.get("required_status_checks", {}) or {}
    contexts = checks.get("contexts")
    if contexts is None:  # newer API shape
        contexts = [c.get("context", "") for c in checks.get("checks", [])]
    return {
        "required_status_checks": sorted(contexts),
        "required_linear_history": bool(
            (prot.get("required_linear_history") or {}).get("enabled", False)
        ),
        # A PR is required exactly when GitHub carries a review block for the
        # branch; enabling the setting is what creates it. A proxy, not the
        # toggle -- said plainly so the guard does not claim more than it reads.
        "required_pull_request": reviews is not None,
        "required_approving_review_count": int(reviews.get("required_approving_review_count", 0))
        if reviews else 0,
        "required_code_owner_reviews": bool(reviews.get("require_code_owner_reviews", False))
        if reviews else False,
        "dismiss_stale_reviews": bool(reviews.get("dismiss_stale_reviews", False))
        if reviews else False,
        "required_conversation_resolution": bool(
            (prot.get("required_conversation_resolution") or {}).get("enabled", False)
        ),
    }


def diff(snap: dict, now: dict) -> list:
    return [
        f"{k}: snapshot {snap.get(k)!r} != live {now[k]!r}"
        for k in LIVE_KEYS
        if snap.get(k) != now[k]
    ]


#: The workflow whose run is the gate of record. `sbeam-drift.yml` also runs on
#: `main`, on a schedule, and its green says nothing about the suite.
CI_WORKFLOW = "ci.yml"


#: The job whose result says the suite ran. `ci.yml` reports it under this name
#: on a pull request and on the push to `main` (tests/test_ci_conformance.py).
SUITE_JOB = "test (3.12)"


def judge_main_run(runs: list, tip: str, branch: str,
                   suite: str | None = None, match=None) -> tuple[int, str]:
    """The ``--check-main-run`` verdict, credential-free: ``(exit code, message)``.

    ``runs`` is the newest run of **the CI workflow** on ``branch`` (one
    element, or empty) and ``tip`` is the branch's current head sha. ``suite``
    is the conclusion of that run's :data:`SUITE_JOB` (``"success"``,
    ``"skipped"``, ...), and ``match`` is ``ci_tree_match.find_match``'s
    verdict for the tip, read only when the suite was skipped.

    Clear to tag only when that run exists, is **the tip's own**, has completed
    and concluded ``success``, and then one of two things holds (#434):

    * the run's suite job itself concluded ``success``; or
    * the suite job was skipped **and** the tip's tree is the tree of the merged
      pull request's head, which has its own green pull-request CI run.

    Why each clause (#370, found at the 0.8.9 tag): the check used to read the
    newest run of *any* workflow and answered "``sbeam drift`` completed green
    — clear to tag"; a red or still-running CI could pass the gate behind any
    later green run of another workflow. And a green CI run of an older commit
    is not the rebased tree's: the tip must match, or a tag could sit on a
    commit CI never ran. Since #434 a green run may have skipped the suite, so
    "green" alone no longer says the tree was tested: the second pair of
    clauses is what does.
    """
    if not runs:
        return 1, (f"no {CI_WORKFLOW} run found on `{branch}` — nothing to tag against; "
                   "wait for the merge push's CI run to appear (#184).")
    run = runs[0]
    status, conclusion = run.get("status"), run.get("conclusion")
    sha = str(run.get("head_sha", ""))
    label = (f"CI run {run.get('id')} (`{run.get('display_title', '')}`) on "
             f"`{branch}` at {sha[:7]}")
    if sha != tip:
        return 1, (f"{label} is not the tip's: `{branch}` is at {tip[:7]} and its CI run "
                   "has not been listed yet — wait for it before tagging (#184, #370).")
    if status != "completed":
        return 1, f"{label} is still {status} — wait for the full matrix before tagging (#184)."
    if conclusion != "success":
        return 1, f"{label} completed with {conclusion!r} — fix `{branch}` before tagging (#184)."
    if suite == "success":
        return 0, f"{label} completed green with the suite run — clear to tag."
    if suite != "skipped":
        return 1, (f"{label} completed green but its `{SUITE_JOB}` job reports {suite!r} — "
                   "the suite did not run and was not skipped by the tree match; "
                   "do not tag (#184, #434).")
    if match is None or not match.matched:
        why = match.message if match is not None else "no tree match was read"
        return 1, (f"{label} skipped the suite, and the tree match does not hold: {why} "
                   "Do not tag; re-run CI on the tip (#184, #434).")
    return 0, f"{label} skipped the suite on a tree match: {match.message} Clear to tag."


def check_main_run(branch: str) -> int:
    """Exit status for ``--check-main-run``: 0 iff the tip's tree has a green full run.

    The tag precondition of ``RELEASE_PROCESS.md`` §4 step 4 (#184). The
    milestone pull request is the full, coverage-instrumented run; the push to
    ``main`` that its merge makes runs the suite again only when its tree
    differs from the tree the pull request tested (#434). 0.8.0 was tagged
    while the merge push's run was red at install (#132); the classifier half
    was fixed then, this is the tag-on-red half. An **in-progress** run also
    refuses: tagging before the matrix finishes is the same hole with better
    luck. The verdict itself is :func:`judge_main_run`; this reads the facts it
    needs, and when the suite was skipped it repeats the tree comparison here
    (``ci_tree_match.find_match``) instead of trusting the workflow's own
    record of it.
    """
    runs = _gh_json(
        f"repos/:owner/:repo/actions/workflows/{CI_WORKFLOW}/runs?branch={branch}&per_page=1"
    ).get("workflow_runs", [])
    tip = str(_gh_json(f"repos/:owner/:repo/branches/{branch}").get("commit", {}).get("sha", ""))
    suite, match = None, None
    if runs and runs[0].get("head_sha") == tip and runs[0].get("conclusion") == "success":
        jobs = _gh_json(
            f"repos/:owner/:repo/actions/runs/{runs[0]['id']}/jobs?per_page=100"
        ).get("jobs", [])
        suite = suite_conclusion(jobs)
        if suite == "skipped":
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import ci_tree_match
            match = ci_tree_match.find_match(tip, branch)
    code, message = judge_main_run(runs, tip, branch, suite, match)
    print(message)
    return code


def suite_conclusion(jobs: list) -> str | None:
    """The conclusion of the suite job among a run's ``jobs``, or ``None``.

    A matrix job skipped by its job-level ``if`` reports under the bare job
    name (``test``), not the expanded one (``test (3.12)``): both spellings are
    the suite job.
    """
    bare = SUITE_JOB.split(" (")[0]
    for job in jobs:
        if job.get("name") in (SUITE_JOB, bare):
            return job.get("conclusion")
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="exit 1 if the snapshot has drifted from live")
    g.add_argument("--write", action="store_true", help="refresh the snapshot from live")
    g.add_argument("--check-main-run", action="store_true",
                   help="exit 1 unless the protected branch's tip has a completed, "
                        "green CI run (the §4 step-4 tag precondition, #184; CI's run "
                        "of the tip, not any workflow's newest, #370)")
    ap.add_argument("--date", help="value for `captured` on --write (default: today)")
    args = ap.parse_args(argv)

    if args.check_main_run:
        return check_main_run(load()["branch"])

    snap = load()
    now = live(snap["branch"])
    drift = diff(snap, now)

    if args.check:
        if drift:
            print("branch-protection snapshot has DRIFTED from the live setting:")
            for d in drift:
                print(f"  - {d}")
            print(
                "\nDecide which is right, then either change the setting on GitHub or run\n"
                "  python scripts/branch_protection_snapshot.py --write\n"
                "and correct the process docs the snapshot is asserted against\n"
                "(tests/test_ci_conformance.py names them)."
            )
            return 1
        print(f"branch-protection snapshot matches live `{snap['branch']}` on {len(LIVE_KEYS)} tracked keys.")
        return 0

    if not drift:
        print("no change — snapshot already matches live.")
        return 0
    snap.update(now)
    if args.date:
        snap["captured"] = args.date
    else:
        from datetime import date

        snap["captured"] = date.today().isoformat()
    snap["captured_by"] = "scripts/branch_protection_snapshot.py"
    with open(SNAPSHOT, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=2)
        fh.write("\n")
    print("snapshot refreshed:")
    for d in drift:
        print(f"  - {d}")
    print("\nNow re-run the suite: the process docs are asserted against this file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
