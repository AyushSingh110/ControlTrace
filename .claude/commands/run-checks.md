---
description: Run the ControlTrace test suite and linter inside the controltrace Conda env
allowed-tools: Bash(conda run -n controltrace python -m pytest:*), Bash(conda run -n controltrace ruff check:*), PowerShell(conda run -n controltrace python -m pytest:*), PowerShell(conda run -n controltrace ruff check:*)
---

Run these two commands from the project root and report the exact output counts:

1. `conda run -n controltrace python -m pytest -q`
2. `conda run -n controltrace ruff check src tests scripts`

Report passed/failed/skipped counts and every skip reason verbatim. Never describe skipped tests as passed.
On failure, show the failing test names and error lines. Do not edit code unless asked.
