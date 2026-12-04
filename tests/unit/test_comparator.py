"""Unit and CLI tests for DevTrace snapshot comparison."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devtrace.cli import main
from devtrace.core.comparator import compare_snapshots


def _sample_snapshot(
    snap_id: str,
    py_ver: str = "3.12.0",
    requests_ver: str = "2.31.0",
) -> dict:
    return {
        "schema_version": "1.1",
        "devtrace_version": "0.3.0",
        "snapshot_id": snap_id,
        "captured_at": "2026-11-28T10:00:00Z",
        "system": {
            "os": "Linux",
            "os_release": "Ubuntu 24.04",
            "architecture": "x86_64",
        },
        "runtimes": {
            "python": {"available": True, "version": py_ver},
            "node": {"available": False, "version": None},
        },
        "project": {
            "path_policy": "redacted",
            "detected_languages": ["python"],
            "metadata_files": ["pyproject.toml"],
        },
        "dependencies": {
            "python": {
                "declared": {"requests": ">=2.30.0"},
                "installed": {"requests": requests_ver},
                "missing_from_env": [],
                "undeclared_in_manifest": [],
            },
            "node": {
                "declared": {},
                "installed": {},
                "missing_from_env": [],
                "undeclared_in_manifest": [],
            },
        },
        "collection_warnings": [],
    }


def test_compare_identical_snapshots_ignores_volatile_ids():
    left = _sample_snapshot("id-1")
    right = _sample_snapshot("id-2")
    right["captured_at"] = "2026-11-29T12:00:00Z"

    diff = compare_snapshots(left, right)
    assert diff.has_differences() is False


def test_compare_detects_runtime_and_package_version_diff():
    left = _sample_snapshot("id-1", py_ver="3.11.8", requests_ver="2.31.0")
    right = _sample_snapshot("id-2", py_ver="3.14.4", requests_ver="2.32.3")

    diff = compare_snapshots(left, right)
    assert diff.has_differences() is True
    assert diff.runtime_changes[0].field == "runtimes.python.version"
    assert diff.python_dependencies.changed_installed == {
        "requests": {"left": "2.31.0", "right": "2.32.3"}
    }


def test_compare_rejects_mismatched_schema():
    left = _sample_snapshot("id-1")
    right = _sample_snapshot("id-2")
    right["schema_version"] = "1.0"

    with pytest.raises(ValueError, match="Incompatible snapshot schema"):
        compare_snapshots(left, right)


def test_cli_compare_json_output(tmp_path: Path, capsys):
    left_file = tmp_path / "left.json"
    right_file = tmp_path / "right.json"
    left_file.write_text(json.dumps(_sample_snapshot("a", py_ver="3.11.0")))
    right_file.write_text(json.dumps(_sample_snapshot("b", py_ver="3.12.0")))

    exit_code = main(["compare", str(left_file), str(right_file), "--json"])
    assert exit_code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["runtime_changes"][0]["left"] == "3.11.0"
    assert out["runtime_changes"][0]["right"] == "3.12.0"


def test_compare_reports_runtime_availability_right_value():
    left = {"schema_version": "1.2", "runtimes": {"node": {"available": True, "version": "20.1.0"}}}
    right = {"schema_version": "1.2", "runtimes": {"node": {"available": False, "version": None}}}

    changes = {c.field: c for c in compare_snapshots(left, right).runtime_changes}

    assert changes["runtimes.node.available"].left is True
    assert changes["runtimes.node.available"].right is False
