"""Python declared vs installed dependency collector."""

from __future__ import annotations

import ast
import importlib.metadata
import operator
import os
import platform
import re
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 fallback
    import tomli as tomllib  # type: ignore[no-redef]

from devtrace.core.models import LanguageDependencies

_REQ_PATTERN = re.compile(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$")
_CMP_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


def normalize_pkg_name(name: str) -> str:
    """Normalize Python package names per PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower().strip()


def _parse_requirement_line(raw_line: str) -> tuple[str, str] | None:
    """Extract (normalized_name, specifier) from a PEP 508 requirement string."""
    line = raw_line.split("#", 1)[0].strip()
    if not line or line.startswith(("-", "git+", "http://", "https://", ".")):
        return None
    line, _, marker = line.partition(";")
    line, marker = line.strip(), marker.strip()
    if marker and not _evaluate_env_marker(marker):
        return None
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


def _ver_tuple(ver_str: str) -> tuple[int, ...]:
    nums: list[int] = []
    for part in ver_str.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            nums.append(int(digits))
        else:
            break
    return tuple(nums)


def _evaluate_env_marker(marker_expr: str) -> bool:
    """Evaluate PEP 508 environment markers safely with zero external dependencies."""
    try:
        from packaging.markers import InvalidMarker, Marker, UndefinedEnvironmentName

        try:
            return bool(Marker(marker_expr).evaluate())
        except (InvalidMarker, UndefinedEnvironmentName):
            return True
    except ModuleNotFoundError:
        pass

    env_vars: dict[str, str] = {
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}",
        "python_full_version": platform.python_version(),
        "os_name": os.name,
        "sys_platform": sys.platform,
        "platform_system": platform.system(),
        "platform_machine": platform.machine(),
        "platform_release": platform.release(),
        "implementation_name": sys.implementation.name,
    }
    version_keys = {"python_version", "python_full_version"}

    def _eval_node(node: ast.AST) -> object:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(bool(_eval_node(v)) for v in node.values)
            if isinstance(node.op, ast.Or):
                return any(bool(_eval_node(v)) for v in node.values)
            raise ValueError("Unsupported boolean operator")
        if isinstance(node, ast.Compare):
            left_val = _eval_node(node.left)
            left_is_ver = isinstance(node.left, ast.Name) and node.left.id in version_keys
            for op, comp in zip(node.ops, node.comparators):
                right_val = _eval_node(comp)
                right_is_ver = isinstance(comp, ast.Name) and comp.id in version_keys
                op_fn = _CMP_OPS.get(type(op))
                if op_fn is None:
                    raise ValueError("Unsupported comparison operator")
                if (
                    (left_is_ver or right_is_ver)
                    and isinstance(left_val, str)
                    and isinstance(right_val, str)
                ):
                    ok = op_fn(_ver_tuple(left_val), _ver_tuple(right_val))
                else:
                    ok = op_fn(left_val, right_val)
                if not ok:
                    return False
                left_val = right_val
                left_is_ver = right_is_ver
            return True
        if isinstance(node, ast.Name):
            if node.id not in env_vars:
                raise ValueError(f"Unknown marker variable: {node.id}")
            return env_vars[node.id]
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, (ast.Tuple, ast.List)):
            return [_eval_node(elt) for elt in node.elts]
        raise ValueError("Unsupported AST node in marker")

    try:
        tree = ast.parse(marker_expr, mode="eval")
        return bool(_eval_node(tree))
    except Exception:
        return True
