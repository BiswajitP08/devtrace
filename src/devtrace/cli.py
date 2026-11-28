"""Command-line interface entry point for DevTrace."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from devtrace import __version__
from devtrace.core.collector import capture_environment
from devtrace.storage.json_store import resolve_output_path, write_snapshot_atomic


def build_parser() -> argparse.ArgumentParser:
    """Build and configure the argument parser for DevTrace CLI."""
    parser = argparse.ArgumentParser(
        prog="devtrace",
        description="Local-first, cross-language developer diagnostics CLI.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    capture_parser = subparsers.add_parser(
        "capture",
        help="Capture a structured snapshot of the current development environment.",
    )
    capture_parser.add_argument(
        "--project",
        type=str,
        default=".",
        help="Path to the project directory (default: current directory).",
    )
    capture_parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output JSON file path (default: <project>/.devtrace/snapshot.json).",
    )
    capture_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite the output snapshot file if it already exists.",
    )

    return parser


def _run_capture(project_arg: str, output_arg: str | None, force: bool) -> int:
    """Execute the `capture` subcommand and print a concise summary."""
    project_dir = Path(project_arg)
    try:
        snapshot = capture_environment(project_dir)
        output_path = resolve_output_path(project_dir, output_arg)
        saved_path = write_snapshot_atomic(snapshot, output_path, force=force)
    except (FileNotFoundError, NotADirectoryError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    langs = ", ".join(snapshot.project.detected_languages) or "none"
    node_ver = snapshot.runtimes.node.version or "not installed"

    print("DevTrace snapshot captured successfully.")
    print(f"  Snapshot ID : {snapshot.snapshot_id}")
    print(
        f"  System      : {snapshot.system.os_release} ({snapshot.system.architecture})"
    )
    print(f"  Python      : {snapshot.runtimes.python.version}")
    print(f"  Node.js     : {node_ver}")
    print(f"  Languages   : {langs}")
    print(f"  Saved to    : {saved_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Main CLI execution entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "capture":
        return _run_capture(
            project_arg=args.project,
            output_arg=args.output,
            force=args.force,
        )

    return 1


if __name__ == "__main__":
    sys.exit(main())
