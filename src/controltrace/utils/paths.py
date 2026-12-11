from __future__ import annotations

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "CLAUDE.md").is_file():
            return parent
    raise RuntimeError(f"Could not locate ControlTrace project root above {here}")


def config_dir() -> Path:
    return project_root() / "configs"


def reports_dir() -> Path:
    return project_root() / "reports"
