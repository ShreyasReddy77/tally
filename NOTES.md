# Notes

Running log: what was tried, what worked, what did not.

## 21 Dec 2026 - Setup

- Folder made by hand per D63: `uv` package `tally` under `src/`, Python 3.12 (`>=3.12,<3.14`), dev tools ruff,
  mypy strict, pytest. CI runs lint, format, types and tests on every push. No runtime dependencies yet; tickets
  add them.
