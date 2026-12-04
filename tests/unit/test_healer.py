"""Unit and CLI tests for DevTrace isolated sandbox healer."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from devtrace.cli import main
from devtrace.core.healer import build_heal_plan, execute_sandbox_heal


def test_build_heal_plan_infers_missing_and_import_packages(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["nonexistent-demo-pkg>=1.0.0"]\n',
        encoding="utf-8",
    )
    trace = "ModuleNotFoundError: No module named 'cv2'\n"
    plan = build_heal_plan(tmp_path, error_text=trace, verify_command="pytest")

    assert "opencv-python" in plan.missing_packages
    assert "nonexistent-demo-pkg" in plan.missing_packages
    assert "nonexistent-demo-pkg>=1.0.0" in plan.proposed_pip_args
    assert "opencv-python" in plan.proposed_pip_args


def test_cli_heal_dry_run(tmp_path: Path, capsys):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["some-missing-lib"]\n',
        encoding="utf-8",
    )
    exit_code = main(["heal", "--project", str(tmp_path), "--dry-run"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "some-missing-lib" in out
    assert "Sandbox Tested    : False" in out


def test_sandbox_heal_runs_verification_in_isolated_venv(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    plan = build_heal_plan(tmp_path, verify_command="python -c 'import sys; print(sys.prefix)'")

    with patch("venv.create") as mock_venv:
        mock_venv.side_effect = lambda path, **kw: (path / "bin").mkdir(parents=True, exist_ok=True)
        result = execute_sandbox_heal(tmp_path, plan, dry_run=False)

    assert result.sandbox_tested is True
    assert result.verify_succeeded is True
