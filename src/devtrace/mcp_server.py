"""Lightweight stdio Model Context Protocol (MCP) server for DevTrace."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from devtrace import __version__
from devtrace.core.collector import capture_environment
from devtrace.core.comparator import compare_snapshots, load_snapshot_file
from devtrace.core.diagnostics import load_error_file, run_diagnostics

MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "capture_environment",
        "description": (
            "Capture a structured, privacy-safe snapshot of the local OS, "
            "Python/Node runtimes, and declared vs installed dependencies."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {
                    "type": "string",
                    "description": "Path to the project directory (defaults to '.').",
                }
            },
        },
    },
    {
        "name": "diagnose_environment",
        "description": (
            "Run deterministic diagnostic rules on a project environment and "
            "an optional error log file to identify dependency drift or import errors."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {
                    "type": "string",
                    "description": "Path to project directory (defaults to '.').",
                },
                "error_file": {
                    "type": "string",
                    "description": "Optional path to crash log or stack trace file.",
                },
            },
        },
    },
    {
        "name": "compare_snapshots",
        "description": (
            "Compare two DevTrace snapshot JSON files and return structured "
            "runtime, system, and dependency differences."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "left_snapshot": {"type": "string", "description": "First JSON path."},
                "right_snapshot": {
                    "type": "string",
                    "description": "Second JSON path.",
                },
            },
            "required": ["left_snapshot", "right_snapshot"],
        },
    },
]


def execute_mcp_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a DevTrace MCP tool call and return structured JSON payload."""
    if name == "capture_environment":
        proj = Path(str(arguments.get("project_dir") or "."))
        snap = capture_environment(proj)
        return snap.to_dict()

    if name == "diagnose_environment":
        proj = Path(str(arguments.get("project_dir") or "."))
        snap_dict = capture_environment(proj).to_dict()
        err_arg = arguments.get("error_file")
        err_text = load_error_file(Path(str(err_arg))) if err_arg else None
        report = run_diagnostics(snap_dict, error_text=err_text)
        return report.to_dict()

    if name == "compare_snapshots":
        left = load_snapshot_file(Path(str(arguments["left_snapshot"])))
        right = load_snapshot_file(Path(str(arguments["right_snapshot"])))
        return compare_snapshots(left, right).to_dict()

    raise ValueError(f"Unknown MCP tool: {name}")


def handle_jsonrpc_message(message: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request and return a response dict (or None)."""
    msg_id = message.get("id")
    method = message.get("method", "")
    params = message.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "devtrace", "version": __version__},
            },
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {"tools": TOOLS_SPEC},
        }

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        tool_args = params.get("arguments") or {}
        try:
            output = execute_mcp_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if msg_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return None


def serve_stdio() -> int:
    """Run the blocking stdio JSON-RPC loop for MCP clients."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue

        if not isinstance(msg, dict):
            continue

        response = handle_jsonrpc_message(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0
