"""Integration tests for the DevTrace CLI."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from devtrace import SCHEMA_VERSION
from devtrace.cli import main


def test_cli_capture_creates_valid_snapshot(tmp_path: Path, capsys):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    with patch("shutil.which", return_value=None):
        exit_code = main(["capture", "--project", str(tmp_path)])

    assert exit_code == 0
    captured = capsys.readouterr()
    assert "DevTrace snapshot captured successfully." in captured.out

    snapshot_file = tmp_path / ".devtrace" / "snapshot.json"
    assert snapshot_file.is_file()

    data = json.loads(snapshot_file.read_text(encoding="utf-8"))
    assert data["schema_version"] == SCHEMA_VERSION
    assert data["runtimes"]["python"]["available"] is True
    assert data["runtimes"]["node"]["available"] is False
    assert data["project"]["detected_languages"] == ["python"]


def test_cli_capture_refuses_overwrite_without_force(tmp_path: Path, capsys):
    assert main(["capture", "--project", str(tmp_path)]) == 0
    capsys.readouterr()

    exit_code = main(["capture", "--project", str(tmp_path)])
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "--force" in captured.err

    assert main(["capture", "--project", str(tmp_path), "--force"]) == 0


def test_cli_capture_invalid_project_path(tmp_path: Path, capsys):
    missing = tmp_path / "nonexistent"
    exit_code = main(["capture", "--project", str(missing)])
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "Error:" in captured.err
