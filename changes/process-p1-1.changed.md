- **The vendored conformance test and manifest are sstandards P1.1, and `close.sh` has a tests-only gate (#481, tier M, 2026-12-12).**
  A change set of test files only runs lint, types, the guard files, the changed tests and
  the tests that name them, not the suite. Its push still runs CI.
