"""Unit tests for Python and Node.js dependency and drift collectors."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from devtrace.collectors.node_deps import collect_node_dependencies
from devtrace.collectors.python_deps import collect_python_dependencies


def test_python_dependencies_drift_detection(tmp_path: Path):
    pyproject = '[project]\nname = "demo"\ndependencies = ["requests>=2.31.0", "missing-pkg"]\n'
    (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")

    fake_installed = {"requests": "2.32.3", "extra-local-pkg": "0.1.0", "pip": "24.0"}
    with patch(
        "devtrace.collectors.python_deps._get_installed_packages",
        return_value=fake_installed,
    ):
        deps, warnings = collect_python_dependencies(tmp_path, has_python_manifest=True)

    assert warnings == []
    assert deps.declared == {"missing-pkg": "*", "requests": ">=2.31.0"}
    assert deps.missing_from_env == ["missing-pkg"]
    assert deps.undeclared_in_manifest == ["extra-local-pkg"]


def test_node_dependencies_drift_detection(tmp_path: Path):
    pkg_json = {
        "name": "demo-node",
        "dependencies": {"express": "^4.18.0", "axios": "^1.6.0"},
    }
    (tmp_path / "package.json").write_text(json.dumps(pkg_json), encoding="utf-8")

    express_dir = tmp_path / "node_modules" / "express"
    express_dir.mkdir(parents=True)
    (express_dir / "package.json").write_text('{"version": "4.19.2"}', encoding="utf-8")

    extra_dir = tmp_path / "node_modules" / "lodash"
    extra_dir.mkdir(parents=True)
    (extra_dir / "package.json").write_text('{"version": "4.17.21"}', encoding="utf-8")

    deps, warnings = collect_node_dependencies(tmp_path, has_node_manifest=True)
    assert warnings == []
    assert deps.installed == {"express": "4.19.2", "lodash": "4.17.21"}
    assert deps.missing_from_env == ["axios"]
    assert deps.undeclared_in_manifest == ["lodash"]


def test_python_dependencies_skip_non_matching_env_markers(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text(
        'never-installed-pkg>=1.0; python_version < "3.0"\n'
        'always-pkg>=1.0; python_version >= "3.0"\n',
        encoding="utf-8",
    )
    with patch(
        "devtrace.collectors.python_deps._get_installed_packages",
        return_value={"always-pkg": "1.2.0"},
    ):
        deps, _ = collect_python_dependencies(tmp_path, has_python_manifest=True)

    assert "never-installed-pkg" not in deps.declared
    assert "never-installed-pkg" not in deps.missing_from_env
    assert deps.declared["always-pkg"] == ">=1.0"
