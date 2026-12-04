"""Safe collectors for Go, Rust, and Java language runtimes."""

from __future__ import annotations

import re
import shutil
import subprocess

from devtrace.core.models import RuntimeInfo


def _run_version_cmd(cmd: list[str], timeout: float = 3.0) -> str | None:
    """Run a version command safely without shell=True and return combined output."""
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
    output = f"{proc.stdout}\n{proc.stderr}".strip()
    return output or None


def collect_go_runtime() -> tuple[RuntimeInfo, list[str]]:
    """Detect Go compiler availability and version."""
    if not shutil.which("go"):
        return RuntimeInfo(available=False, version=None), []
    out = _run_version_cmd(["go", "version"])
    if not out:
        return RuntimeInfo(available=False, version=None), ["go binary found but version failed."]
    match = re.search(r"go(\d+\.\d+(?:\.\d+)?)", out)
    version = match.group(1) if match else out.splitlines()[0]
    return RuntimeInfo(available=True, version=version), []


def collect_rust_runtime() -> tuple[RuntimeInfo, list[str]]:
    """Detect Rust compiler (rustc) availability and version."""
    if not shutil.which("rustc"):
        return RuntimeInfo(available=False, version=None), []
    out = _run_version_cmd(["rustc", "--version"])
    if not out:
        return RuntimeInfo(available=False, version=None), [
            "rustc binary found but version failed."
        ]
    match = re.search(r"rustc\s+(\d+\.\d+\.\d+(?:-[\w.]+)?)", out)
    version = match.group(1) if match else out.splitlines()[0]
    return RuntimeInfo(available=True, version=version), []


def collect_java_runtime() -> tuple[RuntimeInfo, list[str]]:
    """Detect Java runtime availability and version."""
    if not shutil.which("java"):
        return RuntimeInfo(available=False, version=None), []
    out = _run_version_cmd(["java", "-version"])
    if not out:
        return RuntimeInfo(available=False, version=None), ["java binary found but version failed."]
    match = re.search(r'version\s+"([^"]+)"', out)
    version = match.group(1) if match else out.splitlines()[0]
    return RuntimeInfo(available=True, version=version), []
