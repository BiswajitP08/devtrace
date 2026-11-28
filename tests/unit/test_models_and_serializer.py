"""Unit tests for snapshot data models and JSON serialization."""

import json

from devtrace import SCHEMA_VERSION, __version__
from devtrace.core.models import (
    EnvironmentSnapshot,
    ProjectInfo,
    RuntimeInfo,
    RuntimesInfo,
    SystemInfo,
)
from devtrace.core.serializer import serialize_snapshot


def test_snapshot_serialization_structure():
    snapshot = EnvironmentSnapshot(
        system=SystemInfo(
            os="Linux",
            os_release="Ubuntu 24.04",
            architecture="x86_64",
        ),
        runtimes=RuntimesInfo(
            python=RuntimeInfo(available=True, version="3.12.3"),
            node=RuntimeInfo(available=False, version=None),
        ),
        project=ProjectInfo(
            path_policy="redacted",
            detected_languages=["python"],
            metadata_files=["pyproject.toml"],
        ),
    )

    raw_json = serialize_snapshot(snapshot)
    parsed = json.loads(raw_json)

    assert parsed["schema_version"] == SCHEMA_VERSION
    assert parsed["devtrace_version"] == __version__
    assert parsed["system"]["os"] == "Linux"
    assert parsed["runtimes"]["python"]["available"] is True
    assert parsed["runtimes"]["node"]["available"] is False
    assert parsed["runtimes"]["node"]["version"] is None
    assert parsed["project"]["path_policy"] == "redacted"
    assert parsed["collection_warnings"] == []
    assert parsed["captured_at"].endswith("Z")
