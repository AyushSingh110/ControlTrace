import json
import subprocess
import sys

import pytest

from controltrace.utils.paths import project_root

HOOK = project_root() / "scripts" / "git_guard_hook.py"

MUTATING = [
    "git add .", "git add -A", "git commit -m 'x'", "git commit --amend", "git push",
    "git push origin main", "git reset --hard HEAD", "git clean -fd", "git rebase main",
    "git merge dev", "git init", "git remote add up https://example.invalid/r.git",
    "git remote set-url origin x", "git remote remove origin", "git branch -d old",
    "git branch -D old", "git branch newbranch", "git checkout -b feat", "git switch main",
    "git stash", "git tag v1", "git config user.name x", "git -C sub commit -m x",
    "git --no-pager commit -m x", "ls && git push", "echo ok; git add x", "git status | git add x",
    "& git add .", "\"C:/Program Files/Git/cmd/git.exe\" commit -m x", "GIT add .",
]
READ_ONLY = [
    "git status", "git status --ignored -s", "git diff", "git diff --cached", "git log -5",
    "git rev-parse --abbrev-ref HEAD", "git remote -v", "git remote", "git branch",
    "git branch --show-current", "git ls-files", "git show HEAD", "git --no-pager log",
    "git -C sub status", "git --version", "git config --get user.name", "git stash list",
    "echo hello", "python scripts/git_guard_hook.py", "cat .github/workflows/ci.yml",
    "git log 2>&1 | Select-Object -First 1",
]


def _run(command: str) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    return subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True,
                          text=True, timeout=30, check=False)


@pytest.mark.parametrize("command", MUTATING)
def test_mutating_git_commands_are_blocked(command):
    result = _run(command)
    assert result.returncode == 2, (command, result.stderr)
    assert "Blocked by ControlTrace git guard" in result.stderr


@pytest.mark.parametrize("command", READ_ONLY)
def test_read_only_commands_are_allowed(command):
    result = _run(command)
    assert result.returncode == 0, (command, result.stderr)


def test_powershell_tool_payload_is_checked():
    payload = json.dumps({"tool_name": "PowerShell", "tool_input": {"command": "git push"}})
    result = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True,
                            text=True, timeout=30, check=False)
    assert result.returncode == 2


def test_malformed_input_does_not_block():
    result = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True,
                            text=True, timeout=30, check=False)
    assert result.returncode == 0
