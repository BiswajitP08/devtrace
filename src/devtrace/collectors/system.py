"""System and OS environment collector."""

from __future__ import annotations

import platform

from devtrace.core.models import SystemInfo


def _read_linux_pretty_name() -> str | None:
    """Read PRETTY_NAME from /etc/os-release if available on Linux."""
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("PRETTY_NAME="):
                    value = line.split("=", 1)[1].strip()
                    return value.strip('"').strip("'")
    except OSError:
        return None
    return None


def collect_system_info() -> tuple[SystemInfo, list[str]]:
    """Collect host operating system, release, and CPU architecture."""
    warnings: list[str] = []

    os_name = platform.system() or "unknown"
    architecture = platform.machine() or "unknown"

    os_release = platform.release() or "unknown"
    if os_name == "Linux":
        pretty_name = _read_linux_pretty_name()
        if pretty_name:
            os_release = pretty_name
        else:
            warnings.append("Could not read /etc/os-release; using kernel release.")

    return (
        SystemInfo(
            os=os_name,
            os_release=os_release,
            architecture=architecture,
        ),
        warnings,
    )
