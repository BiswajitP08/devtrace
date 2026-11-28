"""Unit and CLI tests for deterministic diagnostics and Markdown reporting."""

from __future__ import annotations

import json
from pathlib import Path

from devtrace.cli import main
from devtrace.core.diagnostics import run_diagnostics


def _mock_snapshot() -> dict:
    return {
        "schema_version": "1.1",
        "devtrace_version": "0.4.0",
        "snapshot_id": "snap-diag-01",
        "captured_at": "2026-11-28T16:00:00Z",
        "system": {
            "os": "Linux",
            "os_release": "Ubuntu 26.04.1 LTS",
            "architecture": "x86_64",
        },
        "runtimes": {
            "python": {"available": True, "version": "3.14.4"},
            "node": {"available": False, "version": None},
        },
        "project": {
            "path_policy": "redacted",
            "detected_languages": ["python"],
            "metadata_files": ["pyproject.toml"],
        },
        "dependencies": {
            "python": {
                "declared": {"fastapi": ">=0.110.0"},
                "installed": {"pytest": "9.2.0"},
                "missing_from_env": ["fastapi"],
                "undeclared_in_manifest": ["pytest"],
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


def test_diagnostics_detects_missing_dep_and_import_error():
    trace = "Traceback (most recent call last):\nModuleNotFoundError: No module named 'fastapi'\n"
    report = run_diagnostics(_mock_snapshot(), error_text=trace)

    rule_ids = [f.rule_id for f in report.findings]
    assert "ENV-PY-001" in rule_ids
    assert "ENV-PY-002" in rule_ids
    assert "ERR-PY-IMPORT" in rule_ids


def test_cli_report_generates_markdown(tmp_path: Path, capsys):
    snap_file = tmp_path / "snap.json"
    snap_file.write_text(json.dumps(_mock_snapshot()))

    exit_code = main(["report", "--snapshot", str(snap_file)])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "# DevTrace Diagnostic Report" in out
    assert "ENV-PY-001" in out
