---
description: Read-only research-integrity, leakage, ownership and git-state audit
allowed-tools: Read, Grep, Glob, Bash(git status:*), Bash(git diff:*), PowerShell(git status:*), PowerShell(git diff:*)
---

Audit the working tree without modifying anything. First read CLAUDE.md, resolve the member ID from
`CONTROLTRACE_MEMBER_ID` (or $ARGUMENTS), and run `git status --short` (read-only).

Check and report findings with `file:line` references:

1. **Ground-truth leakage.** Privileged layer fields (intended condition, actor type, intervention scripts,
   injected content, outcome adjudication) must not be read by telemetry, feature or attribution code.
2. **Unverified claims.** Docs and reports must not state results, metrics, citations or test outcomes
   that lack a recorded artifact or command output. Look for missing epistemic labels.
3. **Ownership.** Compare the changed files against the ownership table in CLAUDE.md. Flag edits outside
   the current member's paths and edits to shared files that lack a documented rationale.
4. **Comment style.** Flag multi-line comment blocks, restating docstrings and narrative comments in code.
5. **Hygiene.** Flag absolute home paths, usernames, secrets or tokens in tracked files.

End with a PASS/FAIL line per category. Never run git add, commit, push or any other mutating command.
