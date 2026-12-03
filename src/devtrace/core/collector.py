"""Capture orchestrator for system, runtime, project, and dependency collectors."""

from __future__ import annotations

from pathlib import Path

from devtrace.collectors.node_deps import collect_node_dependencies
from devtrace.collectors.node_runtime import collect_node_runtime
from devtrace.collectors.python_deps import collect_python_dependencies
from devtrace.collectors.python_runtime import collect_python_runtime
from devtrace.collectors.system import collect_system_info
from devtrace.core.models import (
    DependenciesInfo,
    EnvironmentSnapshot,
    RuntimesInfo,
)
from devtrace.project.detector import detect_project_info


def capture_environment(
    project_dir: Path,
    tag: str | None = None,
) -> EnvironmentSnapshot:
    """Capture a complete, structured snapshot of the development environment."""
    resolved_project = project_dir.resolve()
    project_info, project_warnings = detect_project_info(resolved_project)

    system_info, system_warnings = collect_system_info()
    python_info, python_warnings = collect_python_runtime()
    node_info, node_warnings = collect_node_runtime()

    has_python = "python" in project_info.detected_languages
    has_node = "node" in project_info.detected_languages

    py_deps, py_dep_warnings = collect_python_dependencies(resolved_project, has_python)
    node_deps, node_dep_warnings = collect_node_dependencies(resolved_project, has_node)

    all_warnings = [
        *project_warnings,
        *system_warnings,
        *python_warnings,
        *node_warnings,
        *py_dep_warnings,
        *node_dep_warnings,
    ]

    cleaned_tag = tag.strip() if tag and tag.strip() else None

    return EnvironmentSnapshot(
        system=system_info,
        runtimes=RuntimesInfo(
            python=python_info,
            node=node_info,
        ),
        project=project_info,
        dependencies=DependenciesInfo(
            python=py_deps,
            node=node_deps,
        ),
        tag=cleaned_tag,
        collection_warnings=all_warnings,
    )
