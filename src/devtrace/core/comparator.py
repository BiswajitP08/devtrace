"""Deterministic snapshot comparison engine for DevTrace."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FieldChange:
    """Represents a single value change between two snapshots."""

    field: str
    left: Any
    right: Any


@dataclass(frozen=True)
class EcosystemDiff:
    """Dependency differences for a single language ecosystem."""

    added_installed: dict[str, str] = field(default_factory=dict)
    removed_installed: dict[str, str] = field(default_factory=dict)
    changed_installed: dict[str, dict[str, str]] = field(default_factory=dict)
    declared_changes: dict[str, dict[str, str | None]] = field(default_factory=dict)
    missing_from_env_left: list[str] = field(default_factory=list)
    missing_from_env_right: list[str] = field(default_factory=list)

    def has_differences(self) -> bool:
        """Return True if any dependency difference exists."""
        return bool(
            self.added_installed
            or self.removed_installed
            or self.changed_installed
            or self.declared_changes
            or self.missing_from_env_left != self.missing_from_env_right
        )


@dataclass(frozen=True)
class SnapshotComparison:
    """Structured diff between two DevTrace environment snapshots."""

    left_snapshot_id: str
    right_snapshot_id: str
    schema_version: str
    system_changes: list[FieldChange] = field(default_factory=list)
    runtime_changes: list[FieldChange] = field(default_factory=list)
    project_changes: list[FieldChange] = field(default_factory=list)
    python_dependencies: EcosystemDiff = field(default_factory=EcosystemDiff)
    node_dependencies: EcosystemDiff = field(default_factory=EcosystemDiff)

    def has_differences(self) -> bool:
        """Return True if any meaningful difference was found."""
        return bool(
            self.system_changes
            or self.runtime_changes
            or self.project_changes
            or self.python_dependencies.has_differences()
            or self.node_dependencies.has_differences()
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert comparison result into a plain JSON-serializable dict."""
        return asdict(self)


def load_snapshot_file(path: Path) -> dict[str, Any]:
    """Load and validate basic structure of a DevTrace snapshot JSON file."""
    if not path.exists():
        raise FileNotFoundError(f"Snapshot file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Snapshot path is not a file: {path}")

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in snapshot {path}: {exc}") from exc

    if not isinstance(data, dict) or "schema_version" not in data:
        raise ValueError(f"File is not a valid DevTrace snapshot: {path}")
    return data


def _diff_ecosystem(left_eco: dict[str, Any], right_eco: dict[str, Any]) -> EcosystemDiff:
    """Compute dependency differences for one language ecosystem."""
    left_inst: dict[str, str] = left_eco.get("installed", {}) or {}
    right_inst: dict[str, str] = right_eco.get("installed", {}) or {}

    left_keys = set(left_inst.keys())
    right_keys = set(right_inst.keys())

    added = {k: right_inst[k] for k in sorted(right_keys - left_keys)}
    removed = {k: left_inst[k] for k in sorted(left_keys - right_keys)}
    changed = {
        k: {"left": left_inst[k], "right": right_inst[k]}
        for k in sorted(left_keys & right_keys)
        if left_inst[k] != right_inst[k]
    }

    left_decl: dict[str, str] = left_eco.get("declared", {}) or {}
    right_decl: dict[str, str] = right_eco.get("declared", {}) or {}
    all_decl_keys = sorted(set(left_decl.keys()) | set(right_decl.keys()))
    decl_changes = {
        k: {"left": left_decl.get(k), "right": right_decl.get(k)}
        for k in all_decl_keys
        if left_decl.get(k) != right_decl.get(k)
    }

    return EcosystemDiff(
        added_installed=added,
        removed_installed=removed,
        changed_installed=changed,
        declared_changes=decl_changes,
        missing_from_env_left=list(left_eco.get("missing_from_env", []) or []),
        missing_from_env_right=list(right_eco.get("missing_from_env", []) or []),
    )


def compare_snapshots(
    left: dict[str, Any],
    right: dict[str, Any],
) -> SnapshotComparison:
    """Compare two loaded DevTrace snapshot dictionaries."""
    left_schema = str(left.get("schema_version", ""))
    right_schema = str(right.get("schema_version", ""))
    if left_schema != right_schema:
        raise ValueError(f"Incompatible snapshot schema versions: {left_schema} vs {right_schema}")

    system_changes: list[FieldChange] = []
    left_sys = left.get("system", {}) or {}
    right_sys = right.get("system", {}) or {}
    for key in ("os", "os_release", "architecture"):
        if left_sys.get(key) != right_sys.get(key):
            system_changes.append(
                FieldChange(
                    field=f"system.{key}",
                    left=left_sys.get(key),
                    right=right_sys.get(key),
                )
            )

    runtime_changes: list[FieldChange] = []
    left_rt = left.get("runtimes", {}) or {}
    right_rt = right.get("runtimes", {}) or {}
    for lang in ("python", "node"):
        l_info = left_rt.get(lang, {}) or {}
        r_info = right_rt.get(lang, {}) or {}
        if l_info.get("available") != r_info.get("available"):
            runtime_changes.append(
                FieldChange(
                    field=f"runtimes.{lang}.available",
                    left=l_info.get("available"),
                    right=r_info.get(lang, {}).get("available"),
                )
            )
        if l_info.get("version") != r_info.get("version"):
            runtime_changes.append(
                FieldChange(
                    field=f"runtimes.{lang}.version",
                    left=l_info.get("version"),
                    right=r_info.get("version"),
                )
            )

    project_changes: list[FieldChange] = []
    left_proj = left.get("project", {}) or {}
    right_proj = right.get("project", {}) or {}
    for key in ("detected_languages", "metadata_files"):
        if left_proj.get(key) != right_proj.get(key):
            project_changes.append(
                FieldChange(
                    field=f"project.{key}",
                    left=left_proj.get(key),
                    right=right_proj.get(key),
                )
            )

    left_deps = left.get("dependencies", {}) or {}
    right_deps = right.get("dependencies", {}) or {}

    return SnapshotComparison(
        left_snapshot_id=str(left.get("snapshot_id", "unknown")),
        right_snapshot_id=str(right.get("snapshot_id", "unknown")),
        schema_version=left_schema,
        system_changes=system_changes,
        runtime_changes=runtime_changes,
        project_changes=project_changes,
        python_dependencies=_diff_ecosystem(
            left_deps.get("python", {}) or {},
            right_deps.get("python", {}) or {},
        ),
        node_dependencies=_diff_ecosystem(
            left_deps.get("node", {}) or {},
            right_deps.get("node", {}) or {},
        ),
    )
