"""Safe collector for NVIDIA GPU, CUDA, and native C/C++ build toolchains."""

from __future__ import annotations

import re
import shutil
import subprocess

from devtrace.core.models import ToolchainInfo


def _safe_cmd(cmd: list[str], timeout: float = 3.0) -> str | None:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return f"{proc.stdout}\n{proc.stderr}".strip() or None


def collect_toolchain_info() -> tuple[ToolchainInfo, list[str]]:
    """Collect GPU, driver CUDA, nvcc, gcc, and cmake versions safely."""
    gpu_available = False
    gpu_name: str | None = None
    driver_cuda: str | None = None

    if shutil.which("nvidia-smi"):
        smi_out = _safe_cmd(["nvidia-smi"])
        if smi_out:
            gpu_available = True
            cuda_match = re.search(r"CUDA Version:\s*([0-9.]+)", smi_out)
            if cuda_match:
                driver_cuda = cuda_match.group(1)

        name_out = _safe_cmd(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"])
        if name_out:
            gpu_available = True
            gpu_name = name_out.splitlines()[0].strip()

    nvcc_version: str | None = None
    if shutil.which("nvcc"):
        nvcc_out = _safe_cmd(["nvcc", "--version"])
        if nvcc_out:
            m = re.search(r"release\s+([0-9.]+)", nvcc_out)
            nvcc_version = m.group(1) if m else nvcc_out.splitlines()[-1]

    gcc_version: str | None = None
    if shutil.which("gcc"):
        gcc_out = _safe_cmd(["gcc", "--version"])
        if gcc_out:
            m = re.search(r"(\d+\.\d+\.\d+)", gcc_out.splitlines()[0])
            gcc_version = m.group(1) if m else gcc_out.splitlines()[0]

    cmake_version: str | None = None
    if shutil.which("cmake"):
        cmake_out = _safe_cmd(["cmake", "--version"])
        if cmake_out:
            m = re.search(r"cmake version\s+([0-9.]+)", cmake_out)
            cmake_version = m.group(1) if m else cmake_out.splitlines()[0]

    return (
        ToolchainInfo(
            gpu_available=gpu_available,
            gpu_name=gpu_name,
            driver_cuda_version=driver_cuda,
            nvcc_version=nvcc_version,
            gcc_version=gcc_version,
            cmake_version=cmake_version,
        ),
        [],
    )
