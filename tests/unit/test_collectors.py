"""Unit tests for system, runtime, and project collectors."""

from pathlib import Path
from unittest.mock import patch

import pytest

from devtrace.collectors.node_runtime import collect_node_runtime
from devtrace.collectors.python_runtime import collect_python_runtime
from devtrace.collectors.system import collect_system_info
from devtrace.project.detector import detect_project_info


def test_collect_system_info():
    info, warnings = collect_system_info()
    assert info.os != ""
    assert info.architecture != ""
    assert isinstance(warnings, list)


def test_collect_python_runtime():
    info, warnings = collect_python_runtime()
    assert info.available is True
    assert info.version is not None
    assert warnings == []


def test_collect_node_runtime_when_missing():
    with patch("shutil.which", return_value=None):
        info, warnings = collect_node_runtime()
    assert info.available is False
    assert info.version is None
    assert warnings == []


def test_detect_project_info_python_and_node(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tmp_path / "package.json").write_text('{"name": "demo"}', encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET_KEY=topsecret\n", encoding="utf-8")

    info, warnings = detect_project_info(tmp_path)
    assert info.path_policy == "redacted"
    assert info.detected_languages == ["node", "python"]
    assert info.metadata_files == ["package.json", "pyproject.toml"]
    assert ".env" not in info.metadata_files
    assert warnings == []


def test_detect_project_info_invalid_path(tmp_path: Path):
    missing = tmp_path / "does-not-exist"
    with pytest.raises(FileNotFoundError):
        detect_project_info(missing)
