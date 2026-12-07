- **An absolute test tolerance wider than print resolution needs a reason (#449, tier S, 2026-12-07).**
  The tolerance guard reads `abs_tol` and helper allowances as it reads `rel_tol`: half the
  last written digit or ±0.1 %, else `# band:`. 27 sites tightened; case 202's deflection,
  tail angle and centre of pressure state their causes.
