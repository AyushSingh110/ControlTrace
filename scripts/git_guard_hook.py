# Claude Code PreToolUse hook: exit 2 blocks any non-read-only git command (stdlib only).
from __future__ import annotations

import json
import re
import shlex
import sys

READ_ONLY = frozenset({
    "status", "diff", "log", "show", "rev-parse", "ls-files", "ls-tree", "blame", "describe",
    "shortlog", "grep", "cat-file", "rev-list", "version", "help", "--version", "--help",
    "check-ignore", "show-ref", "for-each-ref", "merge-base", "name-rev", "count-objects",
})
_LIST_FLAGS = {
    "branch": {"-a", "-r", "-v", "-vv", "--all", "--remotes", "--list", "-l", "--show-current",
               "--contains", "--merged", "--no-merged", "--verbose"},
    "remote": {"-v", "--verbose", "show", "get-url"},
    "tag": {"-l", "--list", "-n", "--contains"},
    "stash": {"list", "show"},
    "worktree": {"list"},
    "reflog": {"show"},
    "config": {"--get", "--get-all", "--get-regexp", "--list", "-l"},
}
# Global options that take a separate value, e.g. `git -C path status`.
_GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
_GIT_TOKEN = re.compile(r"(?:^|[\s;&|(`'\"/\\])git(?:\.exe)?(?=$|[\s'\"])", re.IGNORECASE)
_SEGMENT_END = re.compile(r"&&|\|\||[;|\n`)]")


def _subcommand_and_args(segment: str) -> tuple[str | None, list[str]]:
    try:
        tokens = shlex.split(segment, posix=True)
    except ValueError:
        tokens = segment.split()
    i = 0
    while i < len(tokens) and tokens[i].startswith("-") and tokens[i] not in READ_ONLY:
        i += 2 if tokens[i] in _GLOBAL_WITH_VALUE else 1
    return (tokens[i], tokens[i + 1:]) if i < len(tokens) else (None, [])


def _is_allowed(sub: str | None, args: list[str]) -> bool:
    if sub is None or sub in READ_ONLY:
        return True
    if sub in {"branch", "remote", "tag", "worktree", "reflog"} and not args:
        return True  # bare forms only list (bare `stash` pushes, so it is excluded)
    flags = _LIST_FLAGS.get(sub)
    return bool(flags) and bool(args) and args[0] in flags


def blocked_reason(command: str) -> str | None:
    for match in _GIT_TOKEN.finditer(command):
        rest = command[match.end():]
        segment = _SEGMENT_END.split(rest, maxsplit=1)[0]
        sub, args = _subcommand_and_args(segment)
        if not _is_allowed(sub, args):
            return f"git {sub} {' '.join(args)}".strip()
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("git_guard_hook: unreadable hook input; not blocking", file=sys.stderr)
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    reason = blocked_reason(command)
    if reason:
        print(f"Blocked by ControlTrace git guard (CLAUDE.md section 5): `{reason}`. "
              "Only read-only git commands are allowed; humans perform all VCS writes.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
