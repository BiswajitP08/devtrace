"""JSON serialization utilities for DevTrace snapshots."""

from __future__ import annotations

import json

from devtrace.core.models import EnvironmentSnapshot


def serialize_snapshot(snapshot: EnvironmentSnapshot, indent: int = 2) -> str:
    """Serialize an EnvironmentSnapshot into a formatted, deterministic JSON string."""
    payload = snapshot.to_dict()
    return json.dumps(payload, indent=indent, ensure_ascii=False) + "\n"
