"""Tests for DevTrace MCP server and evidence-grounded AI prompt builder."""

from __future__ import annotations

import json
from pathlib import Path

from devtrace.cli import main
from devtrace.mcp_server import handle_jsonrpc_message


def test_mcp_initialize_and_tools_list():
    init_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "devtrace"

    list_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    tool_names = [t["name"] for t in list_resp["result"]["tools"]]
    assert "capture_environment" in tool_names
    assert "diagnose_environment" in tool_names
    assert "compare_snapshots" in tool_names


def test_mcp_tool_call_capture(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "capture_environment",
                "arguments": {"project_dir": str(tmp_path)},
            },
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is False
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["project"]["detected_languages"] == ["python"]


def test_cli_explain_dry_run(tmp_path: Path, capsys):
    snap = tmp_path / "snap.json"
    assert main(["capture", "--project", str(tmp_path), "--output", str(snap)]) == 0
    capsys.readouterr()

    exit_code = main(["explain", "--snapshot", str(snap), "--dry-run"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "DETERMINISTIC SNAPSHOT & FINDINGS" in out
