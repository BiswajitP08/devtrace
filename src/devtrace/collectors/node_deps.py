"""Node.js declared vs installed dependency collector."""

from __future__ import annotations

import json
from pathlib import Path

from devtrace.core.models import LanguageDependencies


def _read_package_json_declared(project_dir: Path) -> tuple[dict[str, str], list[str]]:
    """Read dependencies and devDependencies from package.json."""
    pkg_json = project_dir / "package.json"
    if not pkg_json.is_file():
        return {}, []

    try:
        data = json.loads(pkg_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [f"Failed to parse package.json: {type(exc).__name__}"]

    if not isinstance(data, dict):
        return {}, ["package.json root is not a JSON object."]

    declared: dict[str, str] = {}
    for section in ("dependencies", "devDependencies"):
        block = data.get(section, {})
        if isinstance(block, dict):
            for pkg, ver in block.items():
                if isinstance(pkg, str) and isinstance(ver, str):
                    declared[pkg] = ver

    return dict(sorted(declared.items())), []


def _read_node_modules_installed(project_dir: Path) -> dict[str, str]:
    """Read installed versions for direct packages in node_modules."""
    node_modules = project_dir / "node_modules"
    if not node_modules.is_dir():
        return {}

    installed: dict[str, str] = {}
    try:
        entries = list(node_modules.iterdir())
    except OSError:
        return {}

    for entry in entries:
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        if entry.name.startswith("@"):
            # Scoped packages like @types/node
            try:
                scoped_entries = list(entry.iterdir())
            except OSError:
                continue
            for sub in scoped_entries:
                pkg_file = sub / "package.json"
                if pkg_file.is_file():
                    ver = _extract_pkg_version(pkg_file)
                    if ver:
                        installed[f"{entry.name}/{sub.name}"] = ver
        else:
            pkg_file = entry / "package.json"
            if pkg_file.is_file():
                ver = _extract_pkg_version(pkg_file)
                if ver:
                    installed[entry.name] = ver

    return dict(sorted(installed.items()))


def _extract_pkg_version(pkg_json_path: Path) -> str | None:
    """Safely extract version string from an installed package's package.json."""
    try:
        data = json.loads(pkg_json_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("version"), str):
            return data["version"]
    except (OSError, json.JSONDecodeError):
        return None
    return None


def collect_node_dependencies(
    project_dir: Path,
    has_node_manifest: bool,
) -> tuple[LanguageDependencies, list[str]]:
    """Collect Node.js declared vs installed dependencies and detect drift."""
    if not has_node_manifest:
        return LanguageDependencies(), []

    declared, warnings = _read_package_json_declared(project_dir)
    installed = _read_node_modules_installed(project_dir)

    declared_keys = set(declared.keys())
    installed_keys = set(installed.keys())

    missing = sorted(declared_keys - installed_keys)
    # Flag undeclared packages only when node_modules exists
    undeclared = sorted(installed_keys - declared_keys) if installed else []

    return (
        LanguageDependencies(
            declared=declared,
            installed=installed,
            missing_from_env=missing,
            undeclared_in_manifest=undeclared,
        ),
        warnings,
    )
