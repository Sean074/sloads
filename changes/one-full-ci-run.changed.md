- **A release runs the full suite once, on the milestone pull request (#434, tier S, 2026-12-07).**
  Coverage and its 80 % floor move onto the pull request. The push to `main` skips the suite when its tree is the one that run tested, and `--check-main-run` verifies the match before a tag.
