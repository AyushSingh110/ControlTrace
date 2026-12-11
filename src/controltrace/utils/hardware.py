from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from typing import Any

import psutil

from controltrace.utils.paths import project_root

_NVSMI_FIELDS = "name,memory.total,memory.used,driver_version,temperature.gpu,utilization.gpu"
# Newer drivers (e.g. 621.40) print "CUDA UMD Version:" instead of "CUDA Version:".
_CUDA_RE = re.compile(r"CUDA(?: UMD)? Version:\s*([0-9][0-9.]*)")


def parse_cuda_version(header: str) -> str | None:
    match = _CUDA_RE.search(header or "")
    return match.group(1) if match else None


def _run(cmd: list[str], timeout: int = 20) -> tuple[int | None, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return p.returncode, (p.stdout or p.stderr).strip()
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def nvidia_gpus() -> dict[str, Any]:
    if shutil.which("nvidia-smi") is None:
        return {"available": False, "reason": "nvidia-smi not found on PATH", "gpus": []}
    rc, out = _run(["nvidia-smi", f"--query-gpu={_NVSMI_FIELDS}", "--format=csv,noheader,nounits"])
    if rc != 0:
        return {"available": False, "reason": f"nvidia-smi failed (rc={rc}): {out}", "gpus": []}
    keys = _NVSMI_FIELDS.split(",")
    gpus = [dict(zip(keys, (v.strip() for v in line.split(",")), strict=False))
            for line in out.splitlines() if line.strip()]
    _, header = _run(["nvidia-smi"])
    return {"available": bool(gpus), "driver_reported_max_cuda": parse_cuda_version(header),
            "gpus": gpus}


def python_environment() -> dict[str, Any]:
    env_name = os.path.basename(sys.prefix.rstrip("\\/"))
    # Only the env name is recorded, never absolute paths (they leak usernames).
    return {
        "version": sys.version.split()[0],
        "prefix_basename": env_name,
        "conda_default_env": os.environ.get("CONDA_DEFAULT_ENV"),
        "in_controltrace_env": env_name == "controltrace",
        "user_site_disabled": os.environ.get("PYTHONNOUSERSITE") == "1",
    }


def collect() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(project_root()))
    return {
        "os": {"system": platform.system(), "release": platform.release(),
               "version": platform.version(), "machine": platform.machine()},
        "cpu": {"model": platform.processor(), "physical_cores": psutil.cpu_count(logical=False),
                "logical_cores": psutil.cpu_count(logical=True)},
        "memory": {"total_gb": round(vm.total / 2**30, 2),
                   "available_gb": round(vm.available / 2**30, 2), "percent_used": vm.percent},
        "disk_project_volume": {"total_gb": round(disk.total / 2**30, 1),
                                "free_gb": round(disk.free / 2**30, 1)},
        "nvidia": nvidia_gpus(),
        "python": python_environment(),
        "ollama_cli_on_path": shutil.which("ollama") is not None,
    }
