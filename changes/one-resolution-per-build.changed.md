- **A report build, a page and a run of every module resolve the V-n matrix and the critical set once (#452, tier M, 2026-12-06).**
  `sloads/resolution.py` scopes one answer per build and refuses a project edited inside. An ATR report build falls from 11 s to 2 s and the gate from 19 to 11 minutes; no delivered number changes.
