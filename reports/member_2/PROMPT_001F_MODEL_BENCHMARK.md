# PROMPT 001F — Pre-Sprint Full 6-Model Local Ollama Benchmark

| Field | Value |
|---|---|
| Member | 2 |
| Execution window (UTC) | 2026-12-11 ~05:45 (pre-sprint) |
| Classification | Pre-sprint model-feasibility benchmarking (not Track 2 experimental data) |
| Final status | **BLOCKED**: the mandatory pre-flight safety check failed, so execution stopped as instructed |

## A. Executive summary
The prompt requires that the **live Ollama server process** resolve `OLLAMA_MODELS` to `D:\ollama_models` before any pull, and that otherwise
execution stop immediately. The live server uses `C:\Users\ASUS\.ollama\models`, so execution stopped. Nothing was pulled, nothing was
implemented, and no benchmark ran.

## B. Research context
A model pull to the wrong store would put up to ~18 GB on C:, and the benchmark would measure a different model store than the one recorded.
Both outcomes would corrupt provenance and disk safety.

## C. Initial state (observed)
- Ollama desktop app PID 30728 and server PID 25224 (started 2026-12-11 11:02 IST), listening on 127.0.0.1:11434 only, version 0.40.17.
- Server config line in `%LOCALAPPDATA%\Ollama\server.log`: `OLLAMA_MODELS:C:\\Users\\ASUS\\.ollama\\models`.
- App settings DB (read-only query): `settings.models = C:\Users\ASUS\.ollama\models`. This is unchanged since PROMPT 001E and overrides the user env var.
- `ollama list`: 0 models.
- Free space: **C: 34.578 GB, D: 790.882 GB** (the D: requirement of >= 30 GB is met).

## D–H. Plan, implementation, files, decisions, commands
Not executed beyond the pre-flight. Commands run, all read-only: `Get-Process`, `Get-NetTCPConnection`, reading the server log, `Get-PSDrive`, `ollama list`,
and the read-only SQLite settings query. No files were changed except this report and the history entry.

## I. Errors and troubleshooting
- **Pre-flight failure.** Root cause (established, as in PROMPT 001E §I.2): the desktop app's own model-location setting overrides `OLLAMA_MODELS`.
  I made no workaround attempt, because the prompt mandates stopping. (A temporary `ollama serve` pointed at D: worked in PROMPT 001E.)

## J–K. Validation, measurements
None. No tests were run, because no code changed.

## L. Issues to resolve in the prompt before a retry
1. **Conflict with CLAUDE.md §9:** the benchmark default is `--num-ctx 4096`, but §9 says Member 2 uses `num_ctx <= 2048`. One of them needs to change: either confirm 4096 for
   this benchmark only, or amend §9.
2. **`qwen3.5:4b`** has not been verified to exist in the Ollama library. If the pull fails, the prompt already says to log the error and continue.
3. **`llama3.2:3b`** is very likely the same model as the local `llama3.2:latest` (same 3.2B Q4_K_M). This should be confirmed by digest after tagging; it may need no download.
4. **Models to download:** qwen3:4b, qwen3.5:4b and phi4-mini:3.8b. qwen2.5:3b, qwen2.5:7b and (probably) llama3.2:3b are already on D:.

## M. Research integrity assessment
No data was produced. Stopping avoided measuring models from an unverified store.

## N. Safety assessment
Compliant. No downloads, no inference, no changes to Ollama settings or processes.

## O. Git compliance
No commit, push, staging, branch or remote operations. No git commands were run.

## P. Remaining blockers (user action)
1. **Ollama app → Settings → Model location → `D:\ollama_models`**, then restart the app. Alternatively, authorize me to run the benchmark against a temporary
   loopback `ollama serve` with `OLLAMA_MODELS=D:\ollama_models` (the method verified in PROMPT 001E).
2. Resolve the `num_ctx` conflict (§L.1).

## Q. Recommended next prompt
Retry PROMPT 001F as `PROMPT_001F_MODEL_BENCHMARK_RETRY_1.md` once P.1 and P.2 are resolved.

## R. Final status
**BLOCKED.**
