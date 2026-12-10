- **The close script is `scripts/close.sh` and meets sstandards P1 §5 (#473, tier M, 2026-12-10).**
  Renamed from `solo_close.sh`; `--tier` is required and must agree with the fragment, the issue number is
  required, and the commit subject ends `(#N, tier X)`. `--suffix` and `--date` are gone.
