"""Tests for DevTrace multi-step tool-calling agent."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from devtrace.cli import main
from devtrace.core.agent import run_devtrace_agent


def test_agent_offline_mode_runs_tools_and_answers(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["nonexistent-xyz"]\n',
        encoding="utf-8",
    )
    result = run_devtrace_agent(
        question="Why is my project failing?",
        project_dir=tmp_path,
        offline_only=True,
    )
    assert result.mode == "offline-fallback"
    assert len(result.tool_trace) == 2
    assert "ENV-PY-001" in result.answer


def test_agent_multi_step_llm_tool_loop(tmp_path: Path, capsys):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    fake_responses = [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "inspect_live_environment",
                                    "arguments": "{}",
                                },
                            }
                        ],
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Verified: Python environment is healthy.",
                    }
                }
            ]
        },
    ]

    with patch(
        "devtrace.core.agent._call_chat_completions",
        side_effect=fake_responses,
    ):
        exit_code = main(["ask", "Check my Python setup", "--project", str(tmp_path)])

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "inspect_live_environment" in out
    assert "Verified: Python environment is healthy." in out
