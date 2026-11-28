"""Capture orchestrator combining system, runtime, and project collectors."""

from __future__ import annotations

from pathlib import Path

from devtrace.collectors.node_runtime import collect_node_runtime
from devtrace.collectors.python_runtime import collect_python_runtime
from devtrace.collectors.system import collect_system_info
from devtrace.core.models import EnvironmentSnapshot, RuntimesInfo
from devtrace.project.detector import detect_project_info


def capture_environment(project_dir: Path) -> EnvironmentSnapshot:
    """Capture a complete, structured snapshot of the development environment."""
    resolved_project = project_dir.resolve()
    project_info, project_warnings = detect_project_info(resolved_project)

    system_info, system_warnings = collect_system_info()
    python_info, python_warnings = collect_python_runtime()
    node_info, node_warnings = collect_node_runtime()

    all_warnings = [
        *project_warnings,
        *system_warnings,
        *python_warnings,
        *node_warnings,
    ]

    return EnvironmentSnapshot(
        system=system_info,
        runtimes=RuntimesInfo(
            python=python_info,
            node=node_info,
        ),
        project=project_info,
        collection_warnings=all_warnings,
    )
