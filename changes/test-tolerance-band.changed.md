- **No test tolerance is looser than ±0.1 % without a reason on its line (#304, tier M, 2026-12-05).**
  75 loose tolerances are back at the band and three moved to print-resolution
  `abs_tol`; each remaining one states an approved correction, a numerical
  criterion or its open issue (#447). A guard refuses a new one with no
  reason.
