"""Safe, static dependency parsers for Go, Rust, and Java manifests."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from devtrace.core.models import LanguageDependencies

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]


def collect_go_dependencies(
    project_dir: Path,
    enabled: bool,
) -> tuple[LanguageDependencies, list[str]]:
    """Parse declared modules from go.mod and compare against go.sum."""
    if not enabled:
        return LanguageDependencies(), []

    go_mod = project_dir / "go.mod"
    if not go_mod.is_file():
        return LanguageDependencies(), []

    declared: dict[str, str] = {}
    in_require_block = False
    for raw_line in go_mod.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if not line:
            continue
        if line.startswith("require ("):
            in_require_block = True
            continue
        if in_require_block and line == ")":
            in_require_block = False
            continue
        if line.startswith("require "):
            parts = line[len("require ") :].split()
            if len(parts) >= 2:
                declared[parts[0]] = parts[1]
        elif in_require_block:
            parts = line.split()
            if len(parts) >= 2:
                declared[parts[0]] = parts[1]

    installed: dict[str, str] = {}
    go_sum = project_dir / "go.sum"
    if go_sum.is_file():
        for raw_line in go_sum.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = raw_line.split()
            if len(parts) >= 2:
                mod = parts[0]
                ver = parts[1].removesuffix("/go.mod")
                installed[mod] = ver

    missing = sorted(mod for mod in declared if go_sum.is_file() and mod not in installed)
    return (
        LanguageDependencies(
            declared=declared,
            installed=installed,
            missing_from_env=missing,
            undeclared_in_manifest=[],
        ),
        [],
    )


def collect_rust_dependencies(
    project_dir: Path,
    enabled: bool,
) -> tuple[LanguageDependencies, list[str]]:
    """Parse declared crates from Cargo.toml and locked versions from Cargo.lock."""
    if not enabled:
        return LanguageDependencies(), []

    cargo_toml = project_dir / "Cargo.toml"
    if not cargo_toml.is_file():
        return LanguageDependencies(), []

    warnings: list[str] = []
    declared: dict[str, str] = {}
    try:
        parsed = tomllib.loads(cargo_toml.read_text(encoding="utf-8"))
        deps_section = parsed.get("dependencies") or {}
        if isinstance(deps_section, dict):
            for name, spec in deps_section.items():
                if isinstance(spec, str):
                    declared[name] = spec
                elif isinstance(spec, dict):
                    declared[name] = str(spec.get("version", "*"))
    except Exception as exc:
        warnings.append(f"Failed to parse Cargo.toml: {exc}")

    installed: dict[str, str] = {}
    cargo_lock = project_dir / "Cargo.lock"
    if cargo_lock.is_file():
        try:
            lock_data = tomllib.loads(cargo_lock.read_text(encoding="utf-8"))
            for pkg in lock_data.get("package") or []:
                if isinstance(pkg, dict) and "name" in pkg and "version" in pkg:
                    installed[str(pkg["name"])] = str(pkg["version"])
        except Exception as exc:
            warnings.append(f"Failed to parse Cargo.lock: {exc}")

    missing = sorted(crate for crate in declared if cargo_lock.is_file() and crate not in installed)
    return (
        LanguageDependencies(
            declared=declared,
            installed=installed,
            missing_from_env=missing,
            undeclared_in_manifest=[],
        ),
        warnings,
    )


def collect_java_dependencies(
    project_dir: Path,
    enabled: bool,
) -> tuple[LanguageDependencies, list[str]]:
    """Parse declared Maven dependencies from pom.xml safely."""
    if not enabled:
        return LanguageDependencies(), []

    pom_xml = project_dir / "pom.xml"
    if not pom_xml.is_file():
        return LanguageDependencies(), []

    warnings: list[str] = []
    declared: dict[str, str] = {}
    try:
        raw = re.sub(r'\sxmlns="[^"]+"', "", pom_xml.read_text(encoding="utf-8"), count=1)
        root = ET.fromstring(raw)
        for dep in root.findall(".//dependency"):
            gid = (dep.findtext("groupId") or "").strip()
            aid = (dep.findtext("artifactId") or "").strip()
            ver = (dep.findtext("version") or "*").strip()
            if gid and aid:
                declared[f"{gid}:{aid}"] = ver
    except ET.ParseError as exc:
        warnings.append(f"Failed to parse pom.xml: {exc}")

    return (
        LanguageDependencies(
            declared=declared,
            installed={},
            missing_from_env=[],
            undeclared_in_manifest=[],
        ),
        warnings,
    )
