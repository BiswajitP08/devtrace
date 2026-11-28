"""Shareable Markdown diagnostic report generator."""

from __future__ import annotations

from typing import Any

from devtrace.core.comparator import SnapshotComparison
from devtrace.core.diagnostics import DiagnosticReport


def render_markdown_report(
    snapshot: dict[str, Any],
    diagnostics: DiagnosticReport,
    comparison: SnapshotComparison | None = None,
) -> str:
    """Render a clean, privacy-safe Markdown report for GitHub issues or team sharing."""
    sys_info = snapshot.get("system", {}) or {}
    rt_info = snapshot.get("runtimes", {}) or {}
    proj_info = snapshot.get("project", {}) or {}
    py_rt = rt_info.get("python", {}) or {}
    node_rt = rt_info.get("node", {}) or {}
    schema_ver = snapshot.get("schema_version")
    cli_ver = snapshot.get("devtrace_version")
    os_rel = sys_info.get("os_release", "unknown")
    arch = sys_info.get("architecture", "unknown")

    lines: list[str] = [
        "# DevTrace Diagnostic Report",
        "",
        f"- **Snapshot ID:** `{snapshot.get('snapshot_id', 'unknown')}`",
        f"- **Captured At (UTC):** `{snapshot.get('captured_at', 'unknown')}`",
        f"- **Schema / CLI Version:** `{snapshot.get('schema_version')}` / `{snapshot.get('devtrace_version')}`",
        "",
        "## Environment Summary",
        "",
        f"- **OS:** {sys_info.get('os_release', 'unknown')} (`{sys_info.get('architecture', 'unknown')}`)",
        f"- **Python:** `{py_rt.get('version') or 'not available'}`",
        f"- **Node.js:** `{node_rt.get('version') or 'not available'}`",
        f"- **Detected Languages:** {', '.join(proj_info.get('detected_languages', [])) or 'none'}",
        f"- **Metadata Files:** {', '.join(proj_info.get('metadata_files', [])) or 'none'}",
        f"- **Schema / CLI Version:** `{schema_ver}` / `{cli_ver}`",
        "",
        "## Environment Summary",
        "",
        f"- **OS:** {os_rel} (`{arch}`)",
        "",
        "## Diagnostic Findings",
        "",
    ]

    if not diagnostics.findings:
        lines.append("No deterministic issues or dependency drift findings detected.")
    else:
        for finding in diagnostics.findings:
            lines.extend(
                [
                    f"### [{finding.severity.upper()}] {finding.rule_id}: {finding.title}",
                    f"- **Explanation:** {finding.explanation}",
                    f"- **Evidence:** {'; '.join(finding.evidence)}",
                    f"- **Suggested Next Check:** {finding.next_check}",
                    f"- **Limitation / Uncertainty:** {finding.uncertainty}",
                    "",
                ]
            )

    if comparison is not None:
        lines.extend(["", "## Snapshot Comparison Diff", ""])
        if not comparison.has_differences():
            lines.append("No meaningful environment differences between snapshots.")
        else:
            for ch in [
                *comparison.system_changes,
                *comparison.runtime_changes,
                *comparison.project_changes,
            ]:
                lines.append(f"- `{ch.field}`: `{ch.left}` -> `{ch.right}`")
            for pkg, vers in comparison.python_dependencies.changed_installed.items():
                lines.append(f"- Python `{pkg}`: `{vers['left']}` -> `{vers['right']}`")
            for pkg, vers in comparison.node_dependencies.changed_installed.items():
                lines.append(f"- Node `{pkg}`: `{vers['left']}` -> `{vers['right']}`")

    lines.extend(
        [
            "",
            "---",
            "*Generated locally by DevTrace. Absolute project paths are redacted by default.*",
        ]
    )
    return "\n".join(lines) + "\n"
