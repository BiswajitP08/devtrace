"""Isolated sandbox repair & verification engine for DevTrace (`devtrace heal`)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import venv
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from devtrace.core.collector import capture_environment
from devtrace.core.diagnostics import _PY_MISSING_MOD_RE, _normalize_py, run_diagnostics
from devtrace.storage.memory import EpisodicMemoryStore

# Common import-name -> PyPI distribution mappings
IMPORT_TO_PYPI: dict[str, str] = {
    "cv2": "opencv-python",
    "pil": "pillow",
    "sklearn": "scikit-learn",
    "yaml": "pyyaml",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
}


@dataclass(frozen=True)
class HealPlan:
    """Deterministic repair plan derived from environment snapshot and error log."""

    missing_packages: list[str] = field(default_factory=list)
    proposed_pip_args: list[str] = field(default_factory=list)
    verify_command: str | None = None
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HealResult:
    """Outcome of sandbox verification and optional host application."""

    plan: HealPlan
    sandbox_tested: bool
    install_succeeded: bool | None = None
    verify_succeeded: bool | None = None
    applied_to_host: bool = False
    logs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert HealResult into a JSON-serializable dict."""
        return asdict(self)


def build_heal_plan(
    project_dir: Path,
    error_text: str | None = None,
    verify_command: str | None = None,
) -> HealPlan:
    """Build a safe, deterministic repair plan from snapshot and optional error log."""
    snap = capture_environment(project_dir).to_dict()
    diag = run_diagnostics(snap, error_text=error_text)

    py_deps = (snap.get("dependencies") or {}).get("python") or {}
    declared: dict[str, str] = py_deps.get("declared") or {}
    missing: list[str] = list(py_deps.get("missing_from_env") or [])

    candidates: set[str] = set(missing)
    notes: list[str] = []

    if error_text:
        for raw_mod in _PY_MISSING_MOD_RE.findall(error_text):
            top = raw_mod.split(".")[0].lower()
            mapped = IMPORT_TO_PYPI.get(top, _normalize_py(top))
            if mapped not in candidates:
                candidates.add(mapped)
                notes.append(f"Inferred package '{mapped}' from import '{raw_mod}'.")

    for f in diag.findings:
        if f.rule_id == "ENV-PY-001":
            notes.append(f"Triggered {f.rule_id}: {f.title}")

    pip_specs: list[str] = []
    for pkg in sorted(candidates):
        spec = declared.get(pkg, "*")
        if spec and spec != "*":
            pip_specs.append(f"{pkg}{spec}")
        else:
            pip_specs.append(pkg)

    return HealPlan(
        missing_packages=sorted(candidates),
        proposed_pip_args=pip_specs,
        verify_command=verify_command,
        notes=notes,
    )


def _venv_python(venv_dir: Path) -> Path:
    """Return path to Python executable inside a virtual environment."""
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def execute_sandbox_heal(
    project_dir: Path,
    plan: HealPlan,
    dry_run: bool = False,
    apply_to_host: bool = False,
    timeout_seconds: float = 120.0,
) -> HealResult:
    """Verify proposed package fixes inside an isolated temporary virtualenv."""
    resolved_project = project_dir.resolve()
    logs: list[str] = []

    if not plan.proposed_pip_args and not plan.verify_command:
        logs.append("Environment has no missing packages to heal.")
        return HealResult(
            plan=plan,
            sandbox_tested=False,
            install_succeeded=True,
            verify_succeeded=True,
            logs=logs,
        )

    if dry_run:
        logs.append("Dry-run mode: skipped sandbox creation and package installation.")
        return HealResult(plan=plan, sandbox_tested=False, logs=logs)

    tmp_root = Path(tempfile.mkdtemp(prefix="devtrace-sandbox-"))
    sandbox_venv = tmp_root / "venv"
    install_ok = True
    verify_ok: bool | None = None
    applied = False

    try:
        logs.append(f"Creating isolated sandbox virtualenv at {sandbox_venv}")
        venv.create(sandbox_venv, with_pip=True, system_site_packages=True)
        sb_python = _venv_python(sandbox_venv)

        if plan.proposed_pip_args:
            cmd = [str(sb_python), "-m", "pip", "install", *plan.proposed_pip_args]
            logs.append(f"Sandbox install: {' '.join(cmd)}")
            proc = subprocess.run(
                cmd,
                cwd=str(resolved_project),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            install_ok = proc.returncode == 0
            if not install_ok:
                logs.append(f"Sandbox pip install failed (exit {proc.returncode}).")
                if proc.stderr.strip():
                    logs.append(proc.stderr.strip().splitlines()[-1])
                return HealResult(
                    plan=plan,
                    sandbox_tested=True,
                    install_succeeded=False,
                    verify_succeeded=False,
                    logs=logs,
                )
            logs.append("Sandbox package installation succeeded.")

        if plan.verify_command:
            # Run verification command with sandbox venv bin prepended to PATH
            import os

            env = os.environ.copy()
            env["VIRTUAL_ENV"] = str(sandbox_venv)
            env["PATH"] = f"{sb_python.parent}{os.pathsep}{env.get('PATH', '')}"
            logs.append(f"Running sandbox verification command: {plan.verify_command}")
            v_proc = subprocess.run(
                plan.verify_command,
                shell=True,
                cwd=str(resolved_project),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            verify_ok = v_proc.returncode == 0
            logs.append(
                f"Verification command exited with code {v_proc.returncode} "
                f"({'PASSED' if verify_ok else 'FAILED'})."
            )

        if apply_to_host and install_ok and (verify_ok is not False) and plan.proposed_pip_args:
            host_cmd = [sys.executable, "-m", "pip", "install", *plan.proposed_pip_args]
            logs.append(f"Applying verified fix to active environment: {' '.join(host_cmd)}")
            h_proc = subprocess.run(
                host_cmd,
                cwd=str(resolved_project),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            applied = h_proc.returncode == 0
            logs.append(
                "Applied fix to host environment."
                if applied
                else f"Host apply failed with code {h_proc.returncode}."
            )
            if applied:
                try:
                    summary = plan.notes[0] if plan.notes else ", ".join(plan.missing_packages)
                    EpisodicMemoryStore().record_fix(
                        error_text=summary,
                        fixed_packages=plan.proposed_pip_args,
                        verify_command=plan.verify_command,
                    )
                except Exception:
                    pass

        return HealResult(
            plan=plan,
            sandbox_tested=True,
            install_succeeded=install_ok,
            verify_succeeded=verify_ok,
            applied_to_host=applied,
            logs=logs,
        )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
        logs.append("Cleaned up temporary sandbox.")
