#!/usr/bin/env python3
"""Has this exact tree already had its full CI run on the milestone pull request?

**Why this exists (#434).** A release ran the full suite twice on one tree: on
the milestone pull request, and again on the push to `main` that its
rebase-merge makes. When `main` has not moved since the pull request was tested,
the rebase changes commit ids and nothing else, so the second run measured
nothing the first had not.

**The rule.** The push to `main` may skip the suite only when all of these hold:

1. the pushed commit is the merge commit of a merged pull request into the branch;
2. the pushed commit's **tree** is the tree of that pull request's head commit;
3. the CI workflow has a completed, green `pull_request` run of that head commit.

A tree id is a content hash of every file, so (2) says the two trees are the
same bytes. If `main` moved and the rebase changed content, the trees differ
and the suite runs. Anything this script cannot read counts as "no match": an
error here never skips a test run.

**Two callers, one verdict.** `ci.yml`'s `tree-match` job runs ``--github-output``
and the other jobs read its ``skip`` output.
`branch_protection_snapshot.py --check-main-run` calls :func:`find_match`
itself before it clears a tag, so the tag gate does not take the workflow's
word for it. The verdict is :func:`judge`, which takes plain data and is tested
without a credential (`tests/test_ci_conformance.py`).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import NamedTuple, Optional

#: The workflow whose pull-request run is the one that counts.
CI_WORKFLOW = "ci.yml"


class Match(NamedTuple):
    """The verdict: ``matched`` and the sentence that states the evidence."""

    matched: bool
    message: str
    pull_number: Optional[int] = None
    run_id: Optional[int] = None


def judge(tip: str, tip_tree: str, candidates: list) -> Match:
    """The tree-match verdict from plain data.

    ``candidates`` is one dict per merged pull request whose merge commit is
    ``tip``: ``number``, ``head_sha``, ``head_tree`` and ``runs`` (the CI
    workflow's runs of ``head_sha``, each with ``id``, ``event``, ``status``,
    ``conclusion`` and ``head_sha``).
    """
    if not tip_tree:
        return Match(False, f"the tree of {tip[:7]} could not be read; the suite runs.")
    if not candidates:
        return Match(False, f"{tip[:7]} is not the merge commit of a merged pull request; "
                            "the suite runs.")
    reasons = []
    for pull in candidates:
        number, head = pull.get("number"), str(pull.get("head_sha", ""))
        if not pull.get("head_tree") or pull["head_tree"] != tip_tree:
            reasons.append(f"pull request #{number} was tested at {head[:7]}, whose tree "
                           f"differs from {tip[:7]}'s")
            continue
        green = [r for r in pull.get("runs", [])
                 if r.get("event") == "pull_request" and r.get("head_sha") == head
                 and r.get("status") == "completed" and r.get("conclusion") == "success"]
        if not green:
            reasons.append(f"pull request #{number} has the same tree at {head[:7]} "
                           "but no completed, green pull-request CI run of it")
            continue
        run_id = green[0].get("id")
        return Match(True, f"tree {tip_tree[:7]} of {tip[:7]} is the tree of pull request "
                           f"#{number}'s head {head[:7]}, which CI run {run_id} tested green; "
                           "the suite does not run again (#434).", number, run_id)
    return Match(False, "; ".join(reasons) + "; the suite runs.")


def _gh(path: str):
    """``gh api`` as parsed JSON, or ``None`` on any failure (never an exit)."""
    try:
        out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=False)
    except OSError:
        return None
    if out.returncode != 0:
        return None
    try:
        return json.loads(out.stdout)
    except ValueError:
        return None


def _tree(sha: str) -> str:
    commit = _gh(f"repos/:owner/:repo/git/commits/{sha}")
    return str((commit or {}).get("tree", {}).get("sha", ""))


def find_match(tip: str, branch: str) -> Match:
    """Read what :func:`judge` needs for ``tip`` on ``branch`` and judge it."""
    tip_tree = _tree(tip)
    pulls = {}
    listed = _gh(f"repos/:owner/:repo/commits/{tip}/pulls") or []
    recent = _gh(f"repos/:owner/:repo/pulls?state=closed&base={branch}"
                 "&sort=updated&direction=desc&per_page=20") or []
    for pull in list(listed) + list(recent):
        if not isinstance(pull, dict) or not pull.get("merged_at"):
            continue
        if pull.get("base", {}).get("ref") != branch or pull.get("merge_commit_sha") != tip:
            continue
        pulls[pull["number"]] = pull
    candidates = []
    for number, pull in sorted(pulls.items()):
        head = str(pull.get("head", {}).get("sha", ""))
        runs = (_gh(f"repos/:owner/:repo/actions/workflows/{CI_WORKFLOW}/runs"
                    f"?head_sha={head}&event=pull_request&per_page=20") or {})
        candidates.append({"number": number, "head_sha": head, "head_tree": _tree(head),
                           "runs": runs.get("workflow_runs", [])})
    return judge(tip, tip_tree, candidates)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sha", help="the pushed commit")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--github-output", action="store_true",
                    help="append skip=true|false to $GITHUB_OUTPUT and the verdict to the "
                         "job summary")
    args = ap.parse_args(argv)

    match = find_match(args.sha, args.branch)
    print(match.message)
    if args.github_output:
        for var, line in (("GITHUB_OUTPUT", f"skip={'true' if match.matched else 'false'}"),
                          ("GITHUB_STEP_SUMMARY", match.message)):
            path = os.environ.get(var)
            if path:
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
