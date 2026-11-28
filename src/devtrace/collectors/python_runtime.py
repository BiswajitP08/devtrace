"""Python runtime collector."""

from __future__ import annotations

import platform

from devtrace.core.models import RuntimeInfo


def collect_python_runtime() -> tuple[RuntimeInfo, list[str]]:
    """Detect the Python runtime executing DevTrace."""
    version = platform.python_version() or None
    if version is None:
        return (
            RuntimeInfo(available=True, version=None),
            ["Python runtime version could not be determined."],
        )
    return RuntimeInfo(available=True, version=version), []
