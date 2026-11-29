"""Python declared vs installed dependency collector."""

from __future__ import annotations

import importlib.metadata
import re
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 fallback
    import tomli as tomllib  # type: ignore[no-redef]

from devtrace.core.models import LanguageDependencies

_REQ_PATTERN = re.compile(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$")


def normalize_pkg_name(name: str) -> str:
    """Normalize Python package names per PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower().strip()


def _parse_requirement_line(raw_line: str) -> tuple[str, str] | None:
    """Extract (normalized_name, specifier) from a PEP 508 requirement string."""
    line = raw_line.split("#", 1)[0].strip()
    if not line or line.startswith(("-", "git+", "http://", "https://", ".")):
        return None
    line = line.split(";", 1)[0].strip()
    match = _REQ_PATTERN.match(line)
    if not match:
        return None
    name = normalize_pkg_name(match.group(1))
    spec = match.group(2).strip() or "*"
    return name, spec


def _read_pyproject_declared(project_dir: Path) -> tuple[dict[str, str], list[str]]:
    """Read dependencies from pyproject.toml if present."""
    pyproject_path = project_dir / "pyproject.toml"
    if not pyproject_path.is_file():
        return {}, []

    declared: dict[str, str] = {}
    warnings: list[str] = []
    try:
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return {}, [f"Failed to parse pyproject.toml: {type(exc).__name__}"]

    project_table = data.get("project", {})
    if isinstance(project_table, dict):
        deps = project_table.get("dependencies", [])
        if isinstance(deps, list):
            for item in deps:
                if isinstance(item, str):
                    parsed = _parse_requirement_line(item)
                    if parsed:
                        declared[parsed[0]] = parsed[1]

        optional_deps = project_table.get("optional-dependencies", {})
        if isinstance(optional_deps, dict):
            for group_deps in optional_deps.values():
                if isinstance(group_deps, list):
                    for item in group_deps:
                        if isinstance(item, str):
                            parsed = _parse_requirement_line(item)
                            if parsed and parsed[0] not in declared:
                                declared[parsed[0]] = parsed[1]

    return declared, warnings


def _read_requirements_txt(project_dir: Path) -> tuple[dict[str, str], list[str]]:
    """Read dependencies from requirements.txt if present."""
    req_path = project_dir / "requirements.txt"
    if not req_path.is_file():
        return {}, []

    declared: dict[str, str] = {}
    try:
        lines = req_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return {}, [f"Failed to read requirements.txt: {type(exc).__name__}"]

    for raw in lines:
        parsed = _parse_requirement_line(raw)
        if parsed and parsed[0] not in declared:
            declared[parsed[0]] = parsed[1]

    return declared, []


def _get_installed_packages() -> dict[str, str]:
    """Collect installed distributions in the active Python environment."""
    installed: dict[str, str] = {}
    for dist in importlib.metadata.distributions():
        raw_name = dist.metadata.get("Name")
        if raw_name:
            norm = normalize_pkg_name(raw_name)
            installed[norm] = dist.version
    return dict(sorted(installed.items()))


def collect_python_dependencies(
    project_dir: Path,
    has_python_manifest: bool,
) -> tuple[LanguageDependencies, list[str]]:
    """Collect Python declared vs installed dependencies and detect drift."""
    if not has_python_manifest:
        return LanguageDependencies(), []

    declared_pyproject, warn_py = _read_pyproject_declared(project_dir)
    declared_req, warn_req = _read_requirements_txt(project_dir)

    declared = {**declared_req, **declared_pyproject}
    declared = dict(sorted(declared.items()))
    installed = _get_installed_packages()

    declared_keys = set(declared.keys())
    installed_keys = set(installed.keys())

    missing = sorted(declared_keys - installed_keys)
    # Ignore packaging tools like pip/setuptools/wheel when reporting undeclared drift
    ignored_base = {"pip", "setuptools", "wheel"}
    undeclared = sorted(installed_keys - declared_keys - ignored_base)

    return (
        LanguageDependencies(
            declared=declared,
            installed=installed,
            missing_from_env=missing,
            undeclared_in_manifest=undeclared,
        ),
        [*warn_py, *warn_req],
    )
