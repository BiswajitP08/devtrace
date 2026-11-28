"""Atomic JSON snapshot storage utilities."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from devtrace.core.models import EnvironmentSnapshot
from devtrace.core.serializer import serialize_snapshot


def resolve_output_path(project_dir: Path, output_arg: str | None) -> Path:
    """Resolve the target output path for a snapshot file."""
    if output_arg is not None:
        return Path(output_arg).expanduser().resolve()
    return (project_dir.resolve() / ".devtrace" / "snapshot.json").resolve()


def write_snapshot_atomic(
    snapshot: EnvironmentSnapshot,
    output_path: Path,
    force: bool = False,
) -> Path:
    """Write snapshot JSON atomically, refusing to overwrite unless forced."""
    if output_path.exists() and not force:
        raise FileExistsError(
            f"Snapshot already exists at {output_path}. Use --force to overwrite."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = serialize_snapshot(snapshot)

    fd, tmp_name = tempfile.mkstemp(
        prefix=".devtrace-tmp-",
        suffix=".json",
        dir=str(output_path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(serialized)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, output_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    return output_path
