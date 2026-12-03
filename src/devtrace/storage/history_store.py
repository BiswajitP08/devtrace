"""Chronological snapshot history management in .devtrace/history/."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devtrace.core.models import EnvironmentSnapshot
from devtrace.storage.json_store import write_snapshot_atomic


@dataclass(frozen=True)
class HistoryEntry:
    """Metadata summary for a stored historical snapshot."""

    file_path: Path
    snapshot_id: str
    captured_at: str
    tag: str | None
    python_version: str | None
    node_version: str | None
    drift_count: int


def get_history_dir(project_dir: Path) -> Path:
    """Return the .devtrace/history directory path for a project."""
    return (project_dir.resolve() / ".devtrace" / "history").resolve()


def _safe_filename_part(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-") or "snap"


def save_to_history(project_dir: Path, snapshot: EnvironmentSnapshot) -> Path:
    """Persist an immutable copy of a snapshot into .devtrace/history/."""
    history_dir = get_history_dir(project_dir)
    ts_part = snapshot.captured_at.replace(":", "").replace("-", "")
    short_id = snapshot.snapshot_id.split("-")[0]
    tag_suffix = f"-{_safe_filename_part(snapshot.tag)}" if snapshot.tag else ""
    filename = f"{ts_part}-{short_id}{tag_suffix}.json"
    target_path = history_dir / filename
    return write_snapshot_atomic(snapshot, target_path, force=True)


def list_history(project_dir: Path) -> list[HistoryEntry]:
    """Return all valid snapshots in .devtrace/history/ sorted oldest to newest."""
    history_dir = get_history_dir(project_dir)
    if not history_dir.is_dir():
        return []

    indexed_entries: list[tuple[int, HistoryEntry]] = []
    for item in history_dir.glob("*.json"):
        try:
            mtime_ns = item.stat().st_mtime_ns
            data: dict[str, Any] = json.loads(item.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or "snapshot_id" not in data:
            continue

        rt = data.get("runtimes", {}) or {}
        py_ver = (rt.get("python") or {}).get("version")
        node_ver = (rt.get("node") or {}).get("version")

        deps = data.get("dependencies", {}) or {}
        py_d = deps.get("python") or {}
        node_d = deps.get("node") or {}
        drift = (
            len(py_d.get("missing_from_env") or [])
            + len(py_d.get("undeclared_in_manifest") or [])
            + len(node_d.get("missing_from_env") or [])
            + len(node_d.get("undeclared_in_manifest") or [])
        )

        entry = HistoryEntry(
            file_path=item,
            snapshot_id=str(data.get("snapshot_id", "unknown")),
            captured_at=str(data.get("captured_at", "unknown")),
            tag=data.get("tag"),
            python_version=py_ver,
            node_version=node_ver,
            drift_count=drift,
        )
        indexed_entries.append((mtime_ns, entry))

    indexed_entries.sort(key=lambda pair: (pair[1].captured_at, pair[0]))
    return [pair[1] for pair in indexed_entries]


def find_baseline_snapshot(
    project_dir: Path,
    tag: str | None = None,
) -> HistoryEntry:
    """Find the most recent historical snapshot, optionally filtered by tag."""
    entries = list_history(project_dir)
    if not entries:
        raise FileNotFoundError("No historical snapshots found. Run `devtrace capture` first.")

    if tag is not None:
        matched = [e for e in entries if e.tag == tag]
        if not matched:
            raise FileNotFoundError(f"No historical snapshot found with tag '{tag}'.")
        return matched[-1]

    return entries[-1]
