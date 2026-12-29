- **The validation status script runs on pytest 9.2 (#492, tier S, 2026-12-28).**
  `scripts/build_validation.py` imported a private pytest module that 9.2 moved; it now takes the
  comparison class from `pytest.approx` itself. A test installs, exercises and removes its
  recording wrappers.
