# PROMPT 001B — CPU-Only Machine Onboarding & Fixture Verification

| Field | Value |
|---|---|
| Member | 3 |
| Execution window (UTC) | 2026-12-11 ~13:00 – ~13:25 |
| Classification | **Pre-sprint preparation (environment only)**. It ran before the ~16:00–17:00 UTC kickoff and is declared in PREEXISTING_WORK.md |
| Data produced | None. Fixtures were regenerated locally only to verify hashes. No LLM inference was run |
| Final status | **COMPLETED** |

## A. Executive summary
- **Machine (observed):** Windows 11 10.0.22000, Intel i5-1235U (10C/12T), 15.68 GB RAM, ~20 GB free disk. An NVIDIA MX550 (2 GB) is present, but the policy stays **CPU-only** (CLAUDE.md §9).
- **Env:** the `controltrace` env was created from `environment.yml` (Python 3.11.18, conda-forge) and the package was installed editable. `CONTROLTRACE_MEMBER_ID=3` and `PYTHONNOUSERSITE=1` are set as env config vars and were verified in a fresh `conda run`.
- **Env creation failed twice before it succeeded.** Root cause: `ssl` could not load when base conda was called from Git Bash, and user site-packages leaked into base (§I).
- **Diagnostics:** Ollama 0.24.0 is reachable on loopback with nothing loaded. The profile is saved to `configs/hardware/member_3.yaml`, with no absolute paths.
- **Fixtures:** all 4 SHA-256 hashes **match** Member 2's PROMPT 002 report byte-for-byte.
- **Offline tests:** **223 passed, 3 skipped, 0 failed**. The 3 skipped are the live-Ollama tests, disabled on purpose. `ruff`: all checks passed.

## B. Research context
- Member 3 owns scenario design, sensors, validation and statistics (CLAUDE.md §3, §15).
- Before any of that work starts, this machine has to reproduce the shared environment and the deterministic fixtures exactly.
- That reproduction is a cross-machine check that schema 1.0.0 and the generator behave the same on a second Windows host.

## C. Initial state
- Git: branch `main`, HEAD `08abe750d1e5`, clean tree.
- Member 3 history: no entries. `reports/member_3/` held only `.gitkeep`.
- Conda 4.14.0 was a system-wide Anaconda install with only `base`, which is read-only for this user. Conda was not on the Git Bash PATH.
- No `controltrace` env existed.
- Ollama 0.24.0 was installed and running, with 4 models already on disk (§E).

## D. Implementation plan
1. Inspect the OS, CPU, RAM, disk, GPU and Conda.
2. Create the env, then do the editable install and set the env vars.
3. Run the diagnostics and write the hardware YAML.
4. Generate the fixtures and compare their hashes.
5. Run the offline pytest suite and ruff.
6. Save the provenance artifacts.
7. Run the integrity review.
8. Write the docs.

## E. Implementation details
- **Hardware (observed):**

  | Item | Value |
  |---|---|
  | CPU | i5-1235U, 10 physical / 12 logical cores |
  | RAM | 15.68 GB, of which 5.32 GB was available at diagnosis (66.1% used) |
  | Disk | 475 GB volume, 20.2 GB free after the env build |
  | GPU | MX550 2048 MiB, driver 610.91. The nvidia-smi header shows "CUDA UMD Version: 13.3" |

- **Ollama models already present** (none pulled):
  - `qwen2.5:3b` Q4_K_M, digest `357c53fb…`
  - `llama3.2:3b` Q4_K_M
  - `qwen2.5:7b` Q4_K_M
  - `moondream:latest`
- **Env location:** the user envs directory, because base is read-only.
- **Env config vars:**
  - `conda env config vars set -n controltrace CONTROLTRACE_MEMBER_ID=3 PYTHONNOUSERSITE=1`
  - Verification in a fresh `conda run`: MEMBER=3, `site.ENABLE_USER_SITE=False`, `ssl` imports, and `controltrace.__file__` resolves inside this repo.
- **Hardware profile:** `configs/hardware/member_3.yaml`. It follows the structure of `member_2.yaml` and sets `inference_policy.prefer: cpu`. `cpu_enforcement` is marked **unverified** because no inference was run.

## F. File change inventory

| File | Change | Owner |
|---|---|---|
| `configs/hardware/member_3.yaml` | new | Member 3 |
| `reports/member_3/artifacts/PROMPT_001B_diagnostics.json` | new; copy of the logs/diagnostics output, with no absolute paths | Member 3 |
| `reports/member_3/artifacts/PROMPT_001B_pip_freeze_win-64.txt`, `PROMPT_001B_conda_list_export_win-64.txt` | new; resolved versions (§7) | Member 3 |
| `reports/member_3/artifacts/PROMPT_001B_{pytest_ruff,fixture_sha256,gpu_inspection}.txt` | new; raw evidence logs (reviewer finding 1–2) | Member 3 |
| `reports/member_3/PROMPT_001B_ONBOARDING.md`, `IMPLEMENTATION_3.md` | new / appended | Member 3 |
| `CHANGELOG.md`, `PREEXISTING_WORK.md` | one entry each | unowned project docs, required by CLAUDE.md §12 |
| `data/synthetic/*.jsonl` | regenerated; git-ignored; identical hashes | output of the generator Member 2 owns |
| `data/synthetic/README.md` | rewritten by the generator. Content is identical to HEAD; only line endings differ (§I.3) | generator output |
| `logs/diagnostics/diagnostics_2026-12-11T13-14-09.881Z.json` | new; git-ignored | — |

Not touched: CLAUDE.md, `schema.py`, `environment.yml`, `configs/base.yaml`, `configs/ollama.yaml`, `src/`, `scripts/`, `tests/`, `.claude/`, and every file belonging to Members 1 and 2.

## G. Technical decisions
1. **CPU-only policy despite the GPU.** CLAUDE.md §9 fixes Member 3 as CPU-only, and the MX550's 2 GB is marginal for a 3B Q4 model plus KV cache. I recorded the GPU as present without claiming any acceleration.
2. **Base-conda workaround applied per command, not globally.** I prepended base's `Library\bin` etc. to PATH and set `PYTHONNOUSERSITE=1` only for the `conda env create` invocation. I did not change `.condarc`, the system PATH or user site-packages.
3. **`--no-build-isolation --no-deps`** for the editable install, as the prompt instructed. Dependencies come only from `environment.yml`.
4. **Artifacts use Member 2's naming convention** (`PROMPT_<NNN>_<kind>.ext`) to make cross-machine comparison easy.

## H. Commands and environment
- System inspection: `Get-CimInstance` (OS, CPU, GPU), `Get-PSDrive`, `nvidia-smi`, `conda --version`, `conda env list`, `conda config --show envs_dirs pkgs_dirs`, `ollama --version`, and `curl` against `127.0.0.1:11434/api/version` and `/api/tags`.
- Env creation:
  - `conda env create -f environment.yml`: run twice, failed (§I).
  - Third run, with PATH plus `PYTHONNOUSERSITE=1`: rc=0.
- Package and env vars:
  - `conda run -n controltrace python -m pip install -e . --no-build-isolation --no-deps` → `controltrace-0.0.1`
  - `conda env config vars set -n controltrace CONTROLTRACE_MEMBER_ID=3 PYTHONNOUSERSITE=1`
- Diagnostics and fixtures:
  - `conda run -n controltrace python scripts/diagnose_environment.py`
  - `conda run -n controltrace python scripts/generate_mock_fixtures.py`, then `sha256sum data/synthetic/*`
- Tests and lint:
  - `CONTROLTRACE_SKIP_LIVE_OLLAMA=1 conda run -n controltrace python -m pytest -q -rs`
  - `conda run -n controltrace ruff check src tests scripts`
- Version exports: `pip list --format=freeze` and `conda list --export`.
- Read-only git: `status --short`, `diff`, `show HEAD:data/synthetic/README.md`, `ls-files --eol`, `config --get core.autocrlf`.
- **Resolved versions:**

  | Package | Version |
  |---|---|
  | python | 3.11.18 (conda-forge) |
  | openssl | 3.6.5 |
  | pydantic | 2.14.4 |
  | numpy | 2.4.6 |
  | pandas | 3.1.2 |
  | scipy | 1.17.1 |
  | scikit-learn | 1.9.1 |
  | ollama (client) | 0.6.5 |
  | httpx | 0.29.0 |
  | pytest | 8.4.2 |
  | ruff | 0.17.7 |

  The full lists are in `artifacts/`.
- **Provenance:** commit `08abe750d1e56b9399194a3b82b418d5d479ec64`, dirty=false at diagnosis, working-tree SHA-256 `5e4229ba49c0…` (37 files), `ollama_config_sha256` `db04f2bab3c6…`.

## I. Errors and troubleshooting
1. **Env creation, attempt 1.** The background run crashed with "An unexpected error has occurred". The output was cut off by `tail`. Conda's error-report prompt timed out, so no report was sent.
2. **Attempt 2.** I re-ran with the full log, which showed the error: `ImportError: Can't connect to HTTPS URL because the SSL module is not available`. The traceback passes through `AppData\Roaming\Python\Python39\site-packages\urllib3`. Root cause, two factors:
   - (a) `conda.exe` was called from Git Bash without base activated, so `anaconda3\Library\bin` (the OpenSSL DLLs) was not on PATH;
   - (b) user site-packages leak into base conda's Python 3.9, which is the same class of leak Member 2 reported.

   **Fix:** attempt 3 ran with base's DLL dirs prepended and `PYTHONNOUSERSITE=1`, and succeeded (rc=0, about 10+ minutes). **Unresolved / not changed:** the user-site leak into base still exists. `conda run -n controltrace …` works without the workaround, because the env sets `PYTHONNOUSERSITE=1`.
3. **`data/synthetic/README.md` shows `M` in `git status`.**
   - `git diff` is empty, and the committed blob's SHA-256 equals the generated file's (`c8f72cc5…`).
   - Cause: `core.autocrlf=true` checked the file out with CRLF, and the generator rewrote it with LF.
   - No content change. I did not run `git restore`, which is forbidden. A human may ignore it or refresh the file.
4. **`hardware.py` returns `driver_reported_max_cuda: null`** on this machine. nvidia-smi 610.91 prints `CUDA UMD Version:` instead of `CUDA Version:`, and the parser looks only for the latter. That module is Member 2's code, so it is reported, not changed.
5. `Get-PhysicalDisk` failed in the first PowerShell inspection (exit 1, cause uncertain; likely permissions). The disk media type therefore stays **unverified**.

## J. Validation and testing
- **pytest (offline):** **223 passed, 3 skipped, 0 failed** in 4.48 s.
  - The 3 skipped are `tests/test_ollama_live.py`: "live Ollama tests disabled by CONTROLTRACE_SKIP_LIVE_OLLAMA=1". They are not counted as passed.
  - The total of 226 matches the 226 in Member 2's report.
- **ruff check src tests scripts:** "All checks passed!"
- **Fixture hashes (generator v1.0.0, schema 1.0.0):**

  | File | Member 2 (PROMPT 002) | This machine | Match |
  |---|---|---|---|
  | `mock_telemetry.jsonl` | `3a36742af21d…f4c9` | `3a36742af21d5f5b6049e40947586ab8b58e5a776eaa348ac939eb37f4a2f4c9` | ✅ |
  | `mock_ground_truth.jsonl` | `d8065c826f93…119d` | `d8065c826f930f80da41e678b39e592de7b5a09be7278a31c2740832a05c119d` | ✅ |
  | `mock_apart_export.jsonl` | `a85a53e99d6f…2ba3d` | `a85a53e99d6f4a696bb908856a2ddd0e1f570a22baca1cf807582e67d6d2ba3d` | ✅ |
  | `README.md` | `c8f72cc536dc…7f3177` | `c8f72cc536dc609a1c73296b2a41071677c1d93f296cbc50d881d8e2aa7f3177` | ✅ |

  Each hash was checked twice: once from the generator's own output and once with an independent `sha256sum`. The generator reported `n_traces: 21`.

## K. Measurements
None. No inference was run and no latency was measured.

## L. Deviations and assumptions
- **Assumption:** MEMBER_ID=3 for this machine, as the prompt states.
- **Deviation:** the env-create command needed a per-command PATH and `PYTHONNOUSERSITE` workaround (§I.2). The env definition itself was not changed.
- I added a PREEXISTING_WORK.md row, because the work ran before kickoff.

### Integrity-reviewer pass
**Verdict: PASS, with no blocking findings.** Low findings and their resolutions:

| # | Finding | Resolution |
|---|---|---|
| 1 | No saved log for the pytest result or the `sha256sum` check | Re-ran both at 13:18 UTC and saved the raw output:<br>• `artifacts/PROMPT_001B_pytest_ruff.txt`: 223 passed, 3 skipped in 4.55 s; ruff clean<br>• `artifacts/PROMPT_001B_fixture_sha256.txt`: all hashes match; `git diff --stat` empty; HEAD blob hash equals the working file |
| 2 | CPU, iGPU and CUDA-UMD values are not in the diagnostics JSON | Saved `artifacts/PROMPT_001B_gpu_inspection.txt` (nvidia-smi plus `Get-CimInstance`) and referenced it in the YAML header |
| 3 | The YAML said "single internal drive" | Reworded to "C: volume … physical type and bus not verified" |
| 4 | Digests missing for `qwen2.5:7b` and `moondream` | Added; checked against the JSON inventory |
| 7 | The RAM comment over-claimed ("used by other apps") | Reworded to "system RAM in use at diagnosis" |

Info items:
- **#6:** `git config --get` is not in CLAUDE.md §5's list but is allowed by the guard hook. Noted for the team.
- **#8:** the PREEXISTING_WORK table is out of order. Cosmetic, left as is.
- **#9:** relative path fragments in this report are acceptable.

## M. Research integrity assessment
- No results, metrics or experimental data were produced.
- Fixture regeneration was used only as a determinism check.
- All failures (two env-create crashes, the CUDA parse gap, the disk query failure, the line-ending artifact) are recorded above with their causes, and marked uncertain where the cause was not established.
- Skipped tests are reported as skipped.

## N. Safety assessment
- Ollama is used only on loopback, and only for read-only metadata calls (`/api/version`, `/api/tags`, `/api/ps`).
- No models were pulled, no inference was run, no hosted APIs were used, and no secrets were touched.
- No drivers or CUDA were modified. Nothing was installed outside the `controltrace` env.

## O. Git compliance
- Only read-only git commands were run: `status`, `diff`, `show`, `ls-files`, and `config --get`, which is a read.
- No add, commit, push, branch, reset, restore, checkout or clean was run.

## P. Remaining blockers / open issues
1. **[OPEN, team]** Should Member 2 extend `hardware.py` to parse `CUDA UMD Version:`?
2. **[OPEN]** On this machine, Ollama may auto-offload to the MX550. Before any timed run, enforce CPU-only (for example with an Ollama `num_gpu: 0` request option, which is **not yet verified here**) and confirm placement via `/api/ps`. This touches `configs/ollama.yaml` (shared) or Member 1's runner, so it needs coordination.
3. **[OPEN, human]** Clear the `data/synthetic/README.md` line-ending `M` flag (no content change).
4. **[OPEN]** Base-conda user-site leak on this machine (§I.2). A human may consider `conda config --set report_errors false` or cleaning the user site, outside this project's scope.
5. Free disk space is about 20 GB. Keep large models off this machine.

## Q. Recommended next prompt
Member 3:
- Draft `configs/scenarios/` `ScenarioSpec` YAMLs, one per priority actor type (1, 5, 6), each with a threat model and an earliest-signal annotation.
- Draft `configs/sensors/` profiles aligned to `SensorFilter`.
- Add a first `src/controltrace/validation/` dataset audit, using `read_jsonl` and `find_privileged_keys` over the fixtures.

## R. Final status
**COMPLETED.** Every step (1–6) was done and its acceptance check met. The env was created and configured, the diagnostics and hardware profile were saved with no absolute paths, the fixture hashes match, the offline tests ran (223 passed / 3 skipped / 0 failed), ruff is clean, and the docs are written.
