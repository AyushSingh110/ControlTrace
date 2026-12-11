from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from controltrace.utils.paths import project_root

# Project code may only run read-only git subcommands (CLAUDE.md §5).
_ALLOWED_GIT_SUBCOMMANDS = frozenset({"rev-parse", "status", "ls-files"})
_DEFAULT_TREE_PATHS = ("src", "configs", "scripts", "tests", "pyproject.toml", "environment.yml")


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str] | None:
    if not args or args[0] not in _ALLOWED_GIT_SUBCOMMANDS:
        raise PermissionError(f"git subcommand not allowed by project policy: {args[:1]}")
    try:
        return subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30, check=False
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def git_fingerprint(
    root: Path | None = None, tree_paths: tuple[str, ...] = _DEFAULT_TREE_PATHS
) -> dict[str, Any]:
    root = root or project_root()
    info: dict[str, Any] = {"git_available": False, "commit": None, "dirty": None,
                            "working_tree_sha256": None, "files_hashed": 0}
    head = _git("rev-parse", "--verify", "--quiet", "HEAD", cwd=root)
    if head is None:
        return info
    info["git_available"] = True
    info["commit"] = head.stdout.strip() or None  # None means the repo has no commits yet
    status = _git("status", "--porcelain", cwd=root)
    if status is not None and status.returncode == 0:
        info["dirty"] = bool(status.stdout.strip())
    listing = _git("ls-files", "-co", "--exclude-standard", "--", *tree_paths, cwd=root)
    if listing is not None and listing.returncode == 0:
        files = sorted({ln.strip() for ln in listing.stdout.splitlines() if ln.strip()})
        entries = [(f, file_sha256(root / f)) for f in files if (root / f).is_file()]
        info["working_tree_sha256"] = stable_hash(entries)
        info["files_hashed"] = len(entries)
    return info
