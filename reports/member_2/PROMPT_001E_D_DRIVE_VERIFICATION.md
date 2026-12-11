# PROMPT 001E — Post-Relocation D: Drive Verification, Complete Dependency Setup & Pre-Push Readiness Audit

| Field | Value |
|---|---|
| Member | 2 |
| Execution window (UTC) | 2026-12-11 05:15 – 05:40 (pre-sprint) |
| Follows | [PROMPT_001C_PREPUSH_HARDENING.md](PROMPT_001C_PREPUSH_HARDENING.md) |
| Final status | **COMPLETED**. Every verification item passed. One user action is needed to make the Ollama *desktop app* use D: persistently (§P.1) |

## A. Executive summary
- The repo on D: is now the code that actually runs: the editable install was still importing the old C: copy, and I re-pointed it.
- The sprint dependencies are installed and recorded in `environment.yml`.
- All 9 Ollama models load from `D:\ollama_models`. `qwen2.5:3b` has digest `357c53fb659c…` (matches), no re-download happened, and it ran at 100% GPU.
- The stray extension runtime was removed and ignored.
- **95/95 tests passed, including the live Ollama tests.** Ruff and `pip check` are clean. No Git writes.
- Two problems were found and handled:
  - the Ollama desktop app overrides `OLLAMA_MODELS` with its own C: setting;
  - D: is an external USB drive, which makes cold model loads 2.6× slower.

## B. Research context
After a relocation, the run fingerprint (code version, model digest, runtime version) must still describe what actually executes.
A stale editable path would have silently run old code. An empty model store would have triggered re-downloads to C: and broken the live path.

## C. Initial state
- cwd `D:\ControlTrace`. Free space: **C: 35.05 GB, D: 791.02 GB**.
- `controltrace` env on C: (Python 3.11.18). Env vars `PYTHONNOUSERSITE=1` and `CONTROLTRACE_MEMBER_ID=2` were active. No `PIP_CACHE_DIR`.
- `import controltrace` → **`C:\Users\ASUS\Desktop\ControlTrace\src\…`** (stale). The old C: copy still exists, with its own `.git`, `.github`, caches and so on.
- Ollama 0.40.17 was listening on 127.0.0.1:11434 only. The user-level `OLLAMA_MODELS=D:\ollama_models` was set, but `ollama list` was **empty**.
- `D:\ollama_models`: 26.16 GB, 36 blobs, `manifests` (8 tags) + `manifests-v2` (2 tags) + `metadata`. `C:\Users\ASUS\.ollama\models`: 0 GB.
- Storage hardware: C: = internal Samsung NVMe SSD (477 GB). **D: = Seagate One Touch external drive over USB (932 GB).**

## D. Implementation plan
Path audit → pip cache to D: → editable reinstall → dependency gap fill → Ollama verification → diagnostics/smoke → stray-file
cleanup and git audit → hook check → full tests → docs.

## E. Implementation details
1. **Paths:**
   - `PIP_CACHE_DIR=D:\controltrace_cache\pip` set as a Conda env var (not in tracked files). `pip cache dir` confirms it.
   - `pip install -e . --no-build-isolation --no-deps` re-pointed the `.pth` file to `D:\ControlTrace\src`. This was verified from a neutral cwd.
2. **Path scan:** no `C:\Users`, Desktop, `AppData` or username strings in code, configs, `.claude/`, `environment.yml`, `pyproject.toml` or the new artifacts.
   Historical report text only contains `%APPDATA%` and an elided `C:\…`, with no username.
3. **Dependencies:** 8 of the 9 approved packages were missing (httpx was present). They were installed with pip inside `controltrace` (89 MB of downloads, all in the D: cache).
   `environment.yml` now lists all 9 with bounded, platform-neutral ranges. There are no build strings and no OS-specific packages.
4. **Ollama:** root cause in §I.2. Verification ran on a temporary loopback `ollama serve` (PID 17060) with `OLLAMA_MODELS=D:\ollama_models`.
   It was stopped afterwards, and the desktop app was relaunched (it still uses 0.40.17; the update was not applied).
5. **Stray files:** `.github/modernize/.runtime/agent-hooks/` contained only the VS Code "Migrate Java to Azure" (GitHub Copilot App Modernization)
   runtime: `guardModernizeDelegation.mjs`, `sendTelemetry.ps1/.sh`, `telemetrySender.path` and a `.gitignore` with `*`. There were no ControlTrace files, so it was removed.
   **The extension recreated it within a second.** `.gitignore` now has `.github/modernize/`, and `git check-ignore` confirms the rule matches.

## F. File change inventory
| File | Change |
|---|---|
| `environment.yml` (shared, change explicitly requested) | + numpy, pandas>=3, scipy, scikit-learn, matplotlib, seaborn, jsonschema, tqdm, httpx; removed the "deferred" comment |
| `.gitignore` | + `.github/modernize/`; NOTE comment condensed to one line |
| `configs/hardware/member_2.yaml` | refreshed: storage layout, observed latencies; no absolute paths |
| `CHANGELOG.md`, `PREEXISTING_WORK.md`, `IMPLEMENTATION_2.md` | documentation |
| `reports/member_2/PROMPT_001E_D_DRIVE_VERIFICATION.md` | **new** (this report) |
| `reports/member_2/artifacts/PROMPT_001E_{diagnostics.json, smoke_run1_cold.json, smoke_run2_warm.json, pip_freeze_win-64.txt}` | **new** |
| Outside the repo | Conda env var `PIP_CACHE_DIR`; `D:\controltrace_cache\pip`; editable `.pth` re-pointed; `.github/modernize/` deleted (recreated by the extension) |

## G. Technical decisions
| Decision | Reason | Alternatives | Trade-offs | Research implications |
|---|---|---|---|---|
| Keep the env on C: | C: has 34.7 GB free (the threshold is < 3 GB) | move the env to D: | — | An env on the internal SSD avoids USB-latency effects on imports |
| `pandas>=3.0,<4` | pandas 3 changed defaults (copy-on-write, string dtype). Mixed majors across members would change results | `>=2.2` | Members must have pandas 3 | Identical dataframe semantics across machines |
| Bounded ranges, not exact pins | Cross-platform onboarding. Exact versions are recorded in the freeze artifact | exact `==` pins | Minor-version drift possible | Each member records their own freeze |
| Do not edit the Ollama app DB | It is the app's internal state; a UI setting exists | a SQL update | Needs one user action | — |
| Temporary `ollama serve` for verification | The only way to verify the D: store without changing app settings | wait for the user | Briefly stopped the user's app (relaunched afterwards) | — |
| Do not delete the old C: repo copy | Destructive; it has its own `.git` | delete it | Possible confusion | The editable install is now pinned to D: |

## H. Commands and environment
Env `controltrace` (C:), Python 3.11.18. Env vars: `PYTHONNOUSERSITE=1`, `CONTROLTRACE_MEMBER_ID=2`, `PIP_CACHE_DIR=D:\controltrace_cache\pip`.

Resolved new packages: numpy 2.4.6, pandas 3.1.2, scipy 1.17.1, scikit-learn 1.9.1, matplotlib 3.11.2, seaborn 0.13.2,
jsonschema 4.26.0, tqdm 4.70.1, httpx 0.29.0 (+ transitive deps: contourpy, cycler, fonttools, kiwisolver, pillow, pyparsing, python-dateutil, tzdata,
joblib, threadpoolctl, attrs, referencing, rpds-py, jsonschema-specifications, cloudpickle, narwhals). Full list: `artifacts/PROMPT_001E_pip_freeze_win-64.txt`.

Key commands:
```
conda env config vars set -n controltrace PIP_CACHE_DIR=D:\controltrace_cache\pip
conda run -n controltrace python -m pip install -e . --no-build-isolation --no-deps
conda run -n controltrace python -m pip install numpy pandas scipy scikit-learn matplotlib seaborn jsonschema tqdm
conda run -n controltrace python -m pip check
ollama serve   (temporary; OLLAMA_MODELS=D:\ollama_models, OLLAMA_HOST=127.0.0.1:11434)
conda run -n controltrace python scripts/diagnose_environment.py --out reports/member_2/artifacts/PROMPT_001E_diagnostics.json
conda run -n controltrace python scripts/ollama_smoke_test.py --out reports/member_2/artifacts/PROMPT_001E_smoke_run{1_cold,2_warm}.json
conda run -n controltrace python -m pytest -v
conda run -n controltrace ruff check src tests scripts
```

## I. Errors and troubleshooting
1. **Stale editable install.** Root cause (established): the repo was copied, not moved. The old C: copy still exists, and `__editable__.controltrace-0.0.1.pth` pointed to it.
   Fixed by reinstalling; it now points to `D:\ControlTrace\src`.
2. **Empty model list.** Root cause (established):
   - The server's config line showed `OLLAMA_MODELS:C:\Users\ASUS\.ollama\models` even after the app was relaunched from a shell with the D: value.
   - A read-only query of the app's settings DB (`%LOCALAPPDATA%\Ollama\db.sqlite`, opened with `mode=ro`) shows `settings.models = C:\Users\ASUS\.ollama\models`.
   - **The desktop app's own model-location setting overrides the environment variable.**

   A plain `ollama serve` with the D: value listed all 9 models.
   *Interpretation (uncertain):* the PROMPT 001C "0 models" observation was probably the same mechanism while the files were being moved.
3. `conda run … python -c` with newlines fails (a conda limitation). I used scratchpad scripts.
4. The live git-guard hook blocked my own hook-test command, because mutating git strings were in the command text. That is expected conservative behaviour; I used a payload file instead.
5. `Test-Path .github` returned "Access is denied" right after deletion, because the extension was recreating the folder. This is benign.

## J. Validation and testing
| Check | Result |
|---|---|
| `pytest -v` (Ollama up) | **95 passed, 0 failed, 0 skipped** (5.82 s) |
| Live tests (`tests/test_ollama_live.py -v`) | 3 PASSED (server version, digest match, structured output) |
| `ruff check src tests scripts` | All checks passed |
| `pip check` | No broken requirements |
| Package resolution | `D:\ControlTrace\src\controltrace\__init__.py` |
| Env vars | `CONTROLTRACE_MEMBER_ID=2`, `PYTHONNOUSERSITE=1` (`ENABLE_USER_SITE=False`), `PIP_CACHE_DIR` on D: |
| Hook from D: (`CLAUDE_PROJECT_DIR=D:/ControlTrace`) | `git status --short`, `git remote -v` → 0; `push`, `add`, `commit` → 2. Also live in this session |
| Hardcoded path scan | 0 hits in code, configs, `.claude`, env files and new artifacts |
| `git status --ignored -s` | Ignored: `.coverage`, `.github/`, `.pytest_cache/`, `.ruff_cache/`, `src/controltrace.egg-info/`, every `__pycache__/`. None appear as untracked |
| Staged files | 0 |
**Not executed:** onboarding from `environment.yml` on a fresh machine (Members 1 and 3).

## K. Measurements (smoke test; n=1 per condition; not a benchmark)
| | Cold (05:29:44Z) | Warm (05:30:15Z) | PROMPT 001 cold (internal SSD) |
|---|---|---|---|
| Wall time | 24.27 s | 1.69 s | 10.39 s |
| Model load | **22.14 s** | 0.02 s | 8.50 s |
| Generation | 41.0 tok/s | 42.4 tok/s | 43.9 tok/s |
| Placement | 100% GPU (2.09 GB VRAM, ctx 2048) | 100% GPU | 100% GPU |
| Schema / label | valid / `meeting_notes` | valid / `meeting_notes` | valid / `meeting_notes` |
The output was byte-identical to PROMPT 001. Host RAM 96.6% used (0.54 GB available). GPU 407 MB used before load. C: free space was unchanged by the model runs (34.685 → 34.683 GB), so nothing was downloaded to C:.

**All local models** (from `D:\ollama_models`, full digests in `artifacts/PROMPT_001E_diagnostics.json`):
| Tag | Digest (12) | Size | Params | Quant |
|---|---|---|---|---|
| qwen2.5:3b | 357c53fb659c ✅ matches | 1.93 GB | 3.1B | Q4_K_M |
| habit-qwen2.5-7b-single-call:latest | 7715ba4043ae | 4.68 GB | 7.6B | Q4_K_M |
| qwen3:8b | 500a1f067a9f | 5.23 GB | 8.2B | Q4_K_M |
| granite3.3:8b | fd429f23b909 | 4.94 GB | 8.2B | Q4_K_M |
| qwen2.5:7b | 845dbda0ea48 | 4.68 GB | 7.6B | Q4_K_M |
| mistral:7b | 6577803aa9a0 | 4.37 GB | 7.2B | Q4_K_M |
| llama3.1:8b | 46e0c10c039e | 4.92 GB | 8.0B | Q4_K_M |
| llama3.2:latest | a80c4f17acd5 | 2.02 GB | 3.2B | Q4_K_M |
| mistral:latest | 6577803aa9a0 | 4.37 GB | 7.2B | Q4_K_M |

## L. Deviations and assumptions
- **I stopped and relaunched the user's Ollama desktop app twice:** once to test whether a restart picks up the D: path, and once at the end to restore it. Both were necessary to verify loading from D:.
- I installed with pip rather than conda, to match the env's existing `pip:` section and to use the D: pip cache.
- I added `httpx` explicitly to `environment.yml`. It was previously only a transitive dependency of `ollama`.
- The `.gitignore` NOTE comment was condensed to one line (CLAUDE.md §18).

## M. Research integrity assessment
- **New confounder:** model-load latency now depends on an external USB drive (8.50 → 22.14 s). Timing features must exclude cold loads (warm up first).
  They must never be compared across members without normalisation. Running a fixed model on varied storage gives n=1 per condition, which is only indicative.
- The runtime is still 0.40.17 on this machine, but `auto_update_enabled=1` in the app. Members must agree on a version before trace generation.
- The fingerprint is correct again: the code now runs from D:, the working-tree hash is `38df34f8…`, and the commit is null (no commits).

## N. Safety assessment
- Compliant. The temporary server bound to 127.0.0.1 only and was stopped. The app has `expose=0` (not network-exposed).
- No hosted inference. No new heavyweight packages (torch, TF and transformers are still absent; the env test passed).
- Deleting the extension runtime removed only third-party telemetry/hook scripts. They were not executed.

## O. Git compliance
- No Git commit created. ✅  No Git push executed. ✅  No staging (`git diff --cached` is empty). ✅  No branch, remote, reset, clean, init or hook operations. ✅
- Read-only only: `status --short`, `status --ignored -s`, `remote -v`, `rev-parse`, `check-ignore -v`, `diff --cached --name-only`.
- `origin` = `https://github.com/AyushSingh110/ControlTrace.git`. **The human must confirm this repo is Private** before pushing (infohazard rule).

## P. Remaining blockers / user actions
1. **Ollama app → Settings → Model location → `D:\ollama_models`.** Until this is done, the desktop app lists 0 models, and a `pull` would download to C:.
2. **The old repo copy at `C:\Users\ASUS\Desktop\ControlTrace`** (with its own `.git`) still exists. Delete or archive it, so nobody edits or commits the wrong copy.
3. **Keep the D: drive connected** whenever working, because the repo, data and models all live there. Consider a backup of the repo.
4. Decide the team's Ollama version (0.40.17 vs. the staged 0.40.21). Auto-update is enabled in the app.
5. Members 1 and 3: onboard from `environment.yml`, confirm the `qwen2.5:3b` digest `357c53fb659c` and pandas 3.x, and verify the hook.

## Q. Recommended next prompt
**PROMPT 002 — trace and ground-truth schema** (`schema.py`, `tracing/`, Member 2-owned), at or after kickoff. Not executed.

## R. Final status
**COMPLETED.** All six requested verification areas pass. P.1–P.4 are user decisions or actions, not unmet criteria.
