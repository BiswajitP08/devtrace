"""Safe, non-invasive project metadata detector."""

from __future__ import annotations

from pathlib import Path

from devtrace.core.models import ProjectInfo

SUPPORTED_METADATA_FILES: dict[str, str] = {
    "pyproject.toml": "python",
    "requirements.txt": "python",
    "setup.py": "python",
    "Pipfile": "python",
    "package.json": "node",
    "package-lock.json": "node",
    "yarn.lock": "node",
    "pnpm-lock.yaml": "node",
    "go.mod": "go",
    "Cargo.toml": "rust",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "java",
}


def detect_project_info(project_dir: Path) -> tuple[ProjectInfo, list[str]]:
    """Inspect top-level project directory for known metadata files safely."""
    if not project_dir.exists():
        raise FileNotFoundError(f"Project directory does not exist: {project_dir}")
    if not project_dir.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project_dir}")

    detected_files: list[str] = []
    detected_languages: set[str] = set()

    for filename, language in SUPPORTED_METADATA_FILES.items():
        candidate = project_dir / filename
        if candidate.is_file():
            detected_files.append(filename)
            detected_languages.add(language)

    return (
        ProjectInfo(
            path_policy="redacted",
            detected_languages=sorted(detected_languages),
            metadata_files=sorted(detected_files),
        ),
        [],
    )
