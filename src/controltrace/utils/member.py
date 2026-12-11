from __future__ import annotations

import os
import re
from pathlib import Path

from controltrace.utils.paths import project_root, reports_dir

VALID_MEMBER_IDS = (1, 2, 3)
ENV_VAR = "CONTROLTRACE_MEMBER_ID"


class MemberIdError(ValueError):
    pass


def resolve_member_id(explicit: int | str | None = None) -> int:
    # No silent default: writing into another member's history must fail loudly.
    raw = explicit if explicit is not None else os.environ.get(ENV_VAR)
    if raw is None or str(raw).strip() == "":
        raise MemberIdError(
            f"MEMBER_ID not set. Pass it explicitly or set {ENV_VAR} "
            f"(conda env config vars set -n controltrace {ENV_VAR}=<1|2|3>)."
        )
    try:
        member_id = int(str(raw).strip())
    except ValueError as exc:
        raise MemberIdError(f"MEMBER_ID must be an integer, got {raw!r}") from exc
    if member_id not in VALID_MEMBER_IDS:
        raise MemberIdError(f"MEMBER_ID must be one of {VALID_MEMBER_IDS}, got {member_id}")
    return member_id


def implementation_history_path(member_id: int) -> Path:
    return project_root() / f"IMPLEMENTATION_{resolve_member_id(member_id)}.md"


def member_reports_dir(member_id: int) -> Path:
    return reports_dir() / f"member_{resolve_member_id(member_id)}"


def report_path(member_id: int, prompt_number: int, title: str) -> Path:
    if prompt_number < 1:
        raise ValueError("prompt_number must be >= 1")
    slug = re.sub(r"[^A-Z0-9]+", "_", title.upper()).strip("_")
    if not slug:
        raise ValueError("title must contain alphanumeric characters")
    base = member_reports_dir(member_id) / f"PROMPT_{prompt_number:03d}_{slug}"
    candidate = base.with_suffix(".md")
    n = 1
    while candidate.exists():  # never overwrite: fall through to _RETRY_<n>
        candidate = base.parent / f"{base.name}_RETRY_{n}.md"
        n += 1
    return candidate
