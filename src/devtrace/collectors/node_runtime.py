"""Node.js runtime collector."""

from __future__ import annotations

import shutil
import subprocess

from devtrace.core.models import RuntimeInfo


def collect_node_runtime(timeout_seconds: float = 3.0) -> tuple[RuntimeInfo, list[str]]:
    """Safely detect Node.js availability and version without failing if absent."""
    node_path = shutil.which("node")
    if node_path is None:
        return RuntimeInfo(available=False, version=None), []

    try:
        completed = subprocess.run(
            [node_path, "--version"],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        warning = f"Node.js binary found but version check failed: {type(exc).__name__}"
        return RuntimeInfo(available=True, version=None), [warning]

    if completed.returncode != 0:
        return (
            RuntimeInfo(available=True, version=None),
            [f"Node.js version check exited with code {completed.returncode}."],
        )

    raw_version = completed.stdout.strip().lstrip("v")
    version = raw_version if raw_version else None
    return RuntimeInfo(available=True, version=version), []
