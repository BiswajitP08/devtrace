"""Core data models for DevTrace environment snapshots."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from devtrace import SCHEMA_VERSION, __version__


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class SystemInfo:
    """Host operating system and hardware architecture details."""

    os: str
    os_release: str
    architecture: str


@dataclass(frozen=True)
class RuntimeInfo:
    """Availability and version metadata for a language runtime."""

    available: bool
    version: str | None = None


@dataclass(frozen=True)
class RuntimesInfo:
    """Collection of detected language runtimes."""

    python: RuntimeInfo
    node: RuntimeInfo
    go: RuntimeInfo = field(default_factory=lambda: RuntimeInfo(available=False))
    rust: RuntimeInfo = field(default_factory=lambda: RuntimeInfo(available=False))
    java: RuntimeInfo = field(default_factory=lambda: RuntimeInfo(available=False))


@dataclass(frozen=True)
class ToolchainInfo:
    """Detected GPU, CUDA, and native build toolchain metadata."""

    gpu_available: bool = False
    gpu_name: str | None = None
    driver_cuda_version: str | None = None
    nvcc_version: str | None = None
    gcc_version: str | None = None
    cmake_version: str | None = None


@dataclass(frozen=True)
class ProjectInfo:
    """Safe, non-invasive project metadata summary."""

    path_policy: str = "redacted"
    detected_languages: list[str] = field(default_factory=list)
    metadata_files: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LanguageDependencies:
    """Declared vs installed packages and drift summary for one ecosystem."""

    declared: dict[str, str] = field(default_factory=dict)
    installed: dict[str, str] = field(default_factory=dict)
    missing_from_env: list[str] = field(default_factory=list)
    undeclared_in_manifest: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DependenciesInfo:
    """Dependency breakdown across supported project ecosystems."""

    python: LanguageDependencies = field(default_factory=LanguageDependencies)
    node: LanguageDependencies = field(default_factory=LanguageDependencies)
    go: LanguageDependencies = field(default_factory=LanguageDependencies)
    rust: LanguageDependencies = field(default_factory=LanguageDependencies)
    java: LanguageDependencies = field(default_factory=LanguageDependencies)


@dataclass(frozen=True)
class EnvironmentSnapshot:
    """Versioned, language-neutral snapshot of a development environment."""

    system: SystemInfo
    runtimes: RuntimesInfo
    project: ProjectInfo
    dependencies: DependenciesInfo = field(default_factory=DependenciesInfo)
    toolchain: ToolchainInfo = field(default_factory=ToolchainInfo)
    tag: str | None = None
    collection_warnings: list[str] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION
    devtrace_version: str = __version__
    snapshot_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    captured_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict:
        """Convert snapshot dataclass tree into a plain JSON-serializable dict."""
        return asdict(self)
