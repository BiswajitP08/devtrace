"""Unit and CLI tests for DevTrace history and time-travel diff."""

from __future__ import annotations

import json
from pathlib import Path

from devtrace.cli import main
from devtrace.storage.history_store import list_history


def test_capture_records_history_and_tags(tmp_path: Path, capsys):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    assert main(["capture", "--project", str(tmp_path), "--tag", "working"]) == 0
    assert main(["capture", "--project", str(tmp_path), "--force", "--tag", "broken"]) == 0
    capsys.readouterr()

    entries = list_history(tmp_path)
    assert len(entries) == 2
    assert entries[0].tag == "working"
    assert entries[1].tag == "broken"

    assert main(["history", "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "[tag: working]" in out
    assert "[tag: broken]" in out


def test_time_travel_diff_against_tagged_baseline(tmp_path: Path, capsys):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    assert main(["capture", "--project", str(tmp_path), "--tag", "working"]) == 0
    capsys.readouterr()

    # Simulate project change: add package.json later
    (tmp_path / "package.json").write_text('{"name": "demo"}', encoding="utf-8")

    exit_code = main(["diff", "--project", str(tmp_path), "--against-tag", "working", "--json"])
    assert exit_code == 0
    diff_data = json.loads(capsys.readouterr().out)
    assert len(diff_data["project_changes"]) > 0
