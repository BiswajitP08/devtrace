"""Deterministic, evidence-based diagnostic rule engine for DevTrace."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from devtrace.storage.memory import EpisodicMemoryStore


@dataclass(frozen=True)
class DiagnosticFinding:
    """Single evidence-backed diagnostic finding."""

    rule_id: str
    severity: str  # "error" | "warning" | "info"
    title: str
    explanation: str
    evidence: list[str]
    next_check: str
    uncertainty: str


@dataclass(frozen=True)
class DiagnosticReport:
    """Collection of deterministic findings for a snapshot and optional error log."""

    snapshot_id: str
    error_file_analyzed: bool
    findings: list[DiagnosticFinding] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert report into a JSON-serializable dictionary."""
        return asdict(self)


_PY_MISSING_MOD_RE = re.compile(
    r"(?:ModuleNotFoundError|ImportError):\s+No module named ['\"]([^'\"]+)['\"]"
)
_NODE_MISSING_MOD_RE = re.compile(r"Error:\s+Cannot find module ['\"]([^'\"./][^'\"]*)['\"]")


def _normalize_py(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower().strip()


def run_diagnostics(
    snapshot: dict[str, Any],
    error_text: str | None = None,
) -> DiagnosticReport:
    """Evaluate deterministic diagnostic rules against a snapshot and error text."""
    findings: list[DiagnosticFinding] = []
    deps = snapshot.get("dependencies", {}) or {}
    py_deps = deps.get("python", {}) or {}
    node_deps = deps.get("node", {}) or {}

    py_missing: list[str] = list(py_deps.get("missing_from_env", []) or [])
    py_undeclared: list[str] = list(py_deps.get("undeclared_in_manifest", []) or [])
    py_installed: dict[str, str] = dict(py_deps.get("installed", {}) or {})

    node_missing: list[str] = list(node_deps.get("missing_from_env", []) or [])
    node_undeclared: list[str] = list(node_deps.get("undeclared_in_manifest", []) or [])
    node_installed: dict[str, str] = dict(node_deps.get("installed", {}) or {})

    # Rule ENV-PY-001: Python dependencies declared in manifest but not installed
    if py_missing:
        findings.append(
            DiagnosticFinding(
                rule_id="ENV-PY-001",
                severity="error",
                title="Declared Python dependencies missing from active environment",
                explanation=(
                    "One or more packages declared in Python project manifests "
                    "were not found in the active Python environment."
                ),
                evidence=[f"Missing packages: {', '.join(py_missing)}"],
                next_check="Activate the intended virtualenv and install project dependencies.",
                uncertainty=(
                    "A missing package is a likely cause of import failures, "
                    "though optional extras may not be required for all workflows."
                ),
            )
        )

    # Rule ENV-PY-002: Silent Python drift (installed locally, missing in manifest)
    if py_undeclared:
        findings.append(
            DiagnosticFinding(
                rule_id="ENV-PY-002",
                severity="warning",
                title="Undeclared Python packages installed in active environment",
                explanation=(
                    "Packages exist in the active Python environment that are not "
                    "declared in pyproject.toml or requirements.txt."
                ),
                evidence=[f"Undeclared packages: {', '.join(py_undeclared)}"],
                next_check=(
                    "Verify whether these are transitive dependencies or missing "
                    "from your manifest before sharing with teammates."
                ),
                uncertainty=(
                    "Transitive dependencies installed by pip often appear here "
                    "and do not necessarily indicate a bug."
                ),
            )
        )

    # Rule ENV-NODE-001: Node dependencies declared in package.json but absent
    if node_missing:
        findings.append(
            DiagnosticFinding(
                rule_id="ENV-NODE-001",
                severity="error",
                title="Declared Node.js dependencies missing from node_modules",
                explanation=(
                    "Packages declared in package.json were not found in local node_modules."
                ),
                evidence=[f"Missing Node packages: {', '.join(node_missing)}"],
                next_check="Run your Node package manager install command (e.g., npm ci).",
                uncertainty=(
                    "If dependencies are hoisted in a monorepo root, local "
                    "node_modules may intentionally omit them."
                ),
            )
        )

    # Rule ENV-NODE-002: Silent Node drift
    if node_undeclared:
        findings.append(
            DiagnosticFinding(
                rule_id="ENV-NODE-002",
                severity="warning",
                title="Undeclared packages present in node_modules",
                explanation=(
                    "Top-level directories in node_modules do not match "
                    "dependencies in package.json."
                ),
                evidence=[f"Undeclared Node packages: {', '.join(node_undeclared)}"],
                next_check="Check package-lock.json consistency or prune unused modules.",
                uncertainty="Hoisted or local linked packages may be intentional.",
            )
        )

    # Error-log rules (if crash/stack-trace text is provided)
    if error_text:
        try:
            past_fix = EpisodicMemoryStore().recall(error_text)
        except Exception:
            past_fix = None
        if past_fix:
            pkgs = ", ".join(past_fix["fixed_packages"])
            findings.append(
                DiagnosticFinding(
                    rule_id="MEM-FIX-001",
                    severity="info",
                    title="Previously verified fix found in local DevTrace memory",
                    explanation=(
                        f"This error was resolved {past_fix['hit_count']} time(s) "
                        f"previously by installing: {pkgs}."
                    ),
                    evidence=[f"Signature: {past_fix['signature']}", f"Packages: {pkgs}"],
                    next_check=f"Run `devtrace heal --apply` to install ({pkgs}).",
                    uncertainty="Verify package compatibility with current project constraints.",
                )
            )
        for raw_mod in sorted(set(_PY_MISSING_MOD_RE.findall(error_text))):
            top_pkg = _normalize_py(raw_mod.split(".")[0])
            in_env = top_pkg in py_installed
            findings.append(
                DiagnosticFinding(
                    rule_id="ERR-PY-IMPORT",
                    severity="error",
                    title=f"Python import failure for module '{raw_mod}'",
                    explanation=(
                        f"Stack trace reports missing module '{raw_mod}'. "
                        f"Top-level package '{top_pkg}' installed in snapshot: {in_env}."
                    ),
                    evidence=[
                        f"Trace match: No module named '{raw_mod}'",
                        f"Snapshot python.installed['{top_pkg}']: "
                        f"{py_installed.get(top_pkg, 'not installed')}",
                    ],
                    next_check=(
                        f"Ensure '{top_pkg}' is installed in the same Python interpreter "
                        "used to run the failing command."
                    ),
                    uncertainty=(
                        "Import name and PyPI distribution name can differ "
                        "(e.g., 'cv2' vs 'opencv-python')."
                    ),
                )
            )

        for raw_node_mod in sorted(set(_NODE_MISSING_MOD_RE.findall(error_text))):
            pkg_name = (
                "/".join(raw_node_mod.split("/")[:2])
                if raw_node_mod.startswith("@")
                else raw_node_mod.split("/")[0]
            )
            in_node = pkg_name in node_installed
            findings.append(
                DiagnosticFinding(
                    rule_id="ERR-NODE-MODULE",
                    severity="error",
                    title=f"Node.js module resolution failure for '{raw_node_mod}'",
                    explanation=(
                        f"Error log reports missing module '{raw_node_mod}'. "
                        f"Package '{pkg_name}' in node_modules: {in_node}."
                    ),
                    evidence=[
                        f"Trace match: Cannot find module '{raw_node_mod}'",
                        f"Snapshot node.installed['{pkg_name}']: "
                        f"{node_installed.get(pkg_name, 'not installed')}",
                    ],
                    next_check=f"Install '{pkg_name}' or verify NODE_PATH resolution.",
                    uncertainty="Path aliases or workspace symlinks may affect resolution.",
                )
            )
    # Rule 6: GPU / CUDA Driver vs NVCC Toolkit Mismatch
    toolchain = snapshot.get("toolchain") or {}
    driver_cuda = toolchain.get("driver_cuda_version")
    nvcc_cuda = toolchain.get("nvcc_version")
    if driver_cuda and nvcc_cuda:
        try:
            drv_major = float(driver_cuda.split(".")[0])
            nvcc_major = float(nvcc_cuda.split(".")[0])
            if nvcc_major > drv_major:
                findings.append(
                    DiagnosticFinding(
                        rule_id="GPU-CUDA-001",
                        severity="error",
                        title="CUDA toolkit (nvcc) exceeds NVIDIA driver supported CUDA version",
                        explanation=(
                            "The installed nvcc compiler targets a newer CUDA version "
                            "than the host NVIDIA GPU driver supports."
                        ),
                        evidence=[
                            f"NVIDIA driver max CUDA: {driver_cuda}",
                            f"Installed nvcc CUDA toolkit: {nvcc_cuda}",
                        ],
                        next_check=(
                            "Upgrade the NVIDIA driver or install a CUDA toolkit "
                            "compatible with the current driver."
                        ),
                        uncertainty=(
                            "Driver-level check only; container runtime overrides may differ."
                        ),
                    )
                )
        except ValueError:
            pass

    # Rule 7: Polyglot runtime missing for detected Go / Rust / Java project
    poly_langs = (snapshot.get("project") or {}).get("detected_languages") or []
    poly_runtimes = snapshot.get("runtimes") or {}
    for lang_key, rule_code, label in [
        ("go", "ENV-GO-001", "Go"),
        ("rust", "ENV-RUST-001", "Rust (rustc)"),
        ("java", "ENV-JAVA-001", "Java"),
    ]:
        if lang_key in poly_langs and not (poly_runtimes.get(lang_key) or {}).get("available"):
            findings.append(
                DiagnosticFinding(
                    rule_id=rule_code,
                    severity="error",
                    title=f"{label} project detected, but {label} runtime is missing on PATH",
                    explanation=(
                        f"Project manifests indicate a {label} codebase, "
                        f"but the {label} executable was not found."
                    ),
                    evidence=[f"Detected language '{lang_key}' in project manifests"],
                    next_check=f"Install {label} or add its bin directory to PATH.",
                    uncertainty=("Runtime may be installed in a non-PATH SDK manager directory."),
                )
            )

    # Rule 8: Go / Rust manifest vs lockfile drift
    poly_deps = snapshot.get("dependencies") or {}
    for lang_key, rule_code, lock_name in [
        ("go", "ENV-GO-002", "go.sum"),
        ("rust", "ENV-RUST-002", "Cargo.lock"),
    ]:
        missing_poly = (poly_deps.get(lang_key) or {}).get("missing_from_env") or []
        if missing_poly:
            findings.append(
                DiagnosticFinding(
                    rule_id=rule_code,
                    severity="warning",
                    title=f"Declared {lang_key.upper()} dependencies missing from {lock_name}",
                    explanation=(
                        f"Dependencies declared in the {lang_key.upper()} manifest "
                        f"are absent from {lock_name}."
                    ),
                    evidence=[f"Missing in {lock_name}: {', '.join(missing_poly)}"],
                    next_check=(
                        "Run `go mod tidy`"
                        if lang_key == "go"
                        else "Run `cargo generate-lockfile` or `cargo check`"
                    ),
                    uncertainty=("Lockfile may not have been updated after editing manifest."),
                )
            )

    return DiagnosticReport(
        snapshot_id=str(snapshot.get("snapshot_id", "unknown")),
        error_file_analyzed=error_text is not None,
        findings=findings,
    )


def load_error_file(path: Path) -> str:
    """Safely read an error log or stack-trace text file."""
    if not path.exists():
        raise FileNotFoundError(f"Error log file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Error log path is not a file: {path}")
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ValueError(f"Could not read error log {path}: {exc}") from exc
