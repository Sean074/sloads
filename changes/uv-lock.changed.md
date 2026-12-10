- **The developer environment is built from a committed `uv.lock` (#472, tier M, 2026-12-10).**
  `uv sync --locked --extra dev` builds `.venv` (sstandards P1 §11); CI still installs unpinned (#129)
  and gains one `uv lock --check` step so the lock cannot drift from `pyproject.toml`.
