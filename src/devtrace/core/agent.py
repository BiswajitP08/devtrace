"""Autonomous multi-step tool-calling agent for DevTrace (`devtrace ask`)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devtrace.core.collector import capture_environment
from devtrace.core.comparator import compare_snapshots, load_snapshot_file
from devtrace.core.diagnostics import load_error_file, run_diagnostics
from devtrace.storage.history_store import find_baseline_snapshot, list_history

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "llama3.2"

AGENT_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "inspect_live_environment",
            "description": (
                "Capture the current live OS, Python/Node runtimes, and declared vs "
                "installed dependency drift for the project."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_diagnostic_rules",
            "description": (
                "Run DevTrace deterministic diagnostic rules against the current "
                "environment and the user's optional crash log."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_snapshot_history",
            "description": (
                "List recorded chronological snapshots and tags (such as 'working') "
                "stored in .devtrace/history/."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "time_travel_diff",
            "description": (
                "Compare the current live environment against the latest saved "
                "snapshot or a specific tagged baseline (e.g. 'working')."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "against_tag": {
                        "type": "string",
                        "description": "Optional snapshot tag to compare against.",
                    }
                },
            },
        },
    },
]


@dataclass
class AgentTurnTrace:
    """Record of one tool invocation performed by the agent."""

    tool_name: str
    arguments: dict[str, Any]
    summary: str


@dataclass
class AgentResult:
    """Final answer and tool-execution audit trail from DevTrace Agent."""

    question: str
    answer: str
    tool_trace: list[AgentTurnTrace] = field(default_factory=list)
    mode: str = "llm"  # "llm" | "offline-fallback"


def execute_agent_tool(
    tool_name: str,
    arguments: dict[str, Any],
    project_dir: Path,
    error_text: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Run a deterministic DevTrace tool and return (json_payload, short_summary)."""
    if tool_name == "inspect_live_environment":
        snap = capture_environment(project_dir).to_dict()
        py_d = snap["dependencies"]["python"]
        summary = (
            f"Captured live env: Py {snap['runtimes']['python']['version']}, "
            f"missing={len(py_d['missing_from_env'])}, "
            f"undeclared={len(py_d['undeclared_in_manifest'])}"
        )
        return snap, summary

    if tool_name == "run_diagnostic_rules":
        snap = capture_environment(project_dir).to_dict()
        report = run_diagnostics(snap, error_text=error_text).to_dict()
        count = len(report["findings"])
        return report, f"Ran diagnostic rules: {count} finding(s) triggered"

    if tool_name == "get_snapshot_history":
        entries = list_history(project_dir)
        payload = {
            "count": len(entries),
            "snapshots": [
                {
                    "snapshot_id": e.snapshot_id,
                    "captured_at": e.captured_at,
                    "tag": e.tag,
                    "python": e.python_version,
                    "node": e.node_version,
                    "drift_count": e.drift_count,
                }
                for e in entries
            ],
        }
        return payload, f"Loaded {len(entries)} historical snapshot(s)"

    if tool_name == "time_travel_diff":
        tag = arguments.get("against_tag")
        baseline = find_baseline_snapshot(project_dir, tag=tag)
        base_data = load_snapshot_file(baseline.file_path)
        live_data = capture_environment(project_dir).to_dict()
        comp = compare_snapshots(base_data, live_data).to_dict()
        return comp, f"Compared live env against baseline ({tag or 'latest'})"

    raise ValueError(f"Unknown agent tool: {tool_name}")


def _call_chat_completions(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    model: str,
    base_url: str,
    api_key: str,
    timeout_seconds: float = 30.0,
) -> dict[str, Any]:
    """Call an OpenAI-compatible /chat/completions endpoint with tool definitions."""
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_offline_deterministic_agent(
    question: str,
    project_dir: Path,
    error_text: str | None = None,
) -> AgentResult:
    """Fallback deterministic investigation when no LLM endpoint is reachable."""
    traces: list[AgentTurnTrace] = []

    diag_data, diag_sum = execute_agent_tool(
        "run_diagnostic_rules", {}, project_dir, error_text=error_text
    )
    traces.append(AgentTurnTrace("run_diagnostic_rules", {}, diag_sum))

    hist_data, hist_sum = execute_agent_tool("get_snapshot_history", {}, project_dir)
    traces.append(AgentTurnTrace("get_snapshot_history", {}, hist_sum))

    lines = [
        f"Question: {question}",
        "Mode: Deterministic Offline Investigation (no LLM endpoint required)",
        "",
        f"- Diagnostic findings triggered: {len(diag_data['findings'])}",
    ]
    for f in diag_data["findings"]:
        lines.append(f"  * [{f['severity'].upper()}] {f['rule_id']}: {f['title']}")
        lines.append(f"    Next Check: {f['next_check']}")

    lines.append(f"- Recorded history snapshots: {hist_data['count']}")
    return AgentResult(
        question=question,
        answer="\n".join(lines),
        tool_trace=traces,
        mode="offline-fallback",
    )


def run_devtrace_agent(
    question: str,
    project_dir: Path,
    error_file: Path | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    offline_only: bool = False,
    max_steps: int = 5,
) -> AgentResult:
    """Execute a multi-step tool-calling investigation to answer a developer query."""
    err_text = load_error_file(error_file) if error_file else None
    if offline_only:
        return run_offline_deterministic_agent(question, project_dir, error_text=err_text)

    resolved_url = base_url or os.getenv("DEVTRACE_AI_BASE_URL") or DEFAULT_BASE_URL
    resolved_model = model or os.getenv("DEVTRACE_AI_MODEL") or DEFAULT_MODEL
    resolved_key = api_key or os.getenv("DEVTRACE_AI_API_KEY") or "ollama"

    system_prompt = (
        "You are DevTrace Agent, an autonomous environment diagnostics engineer.\n"
        "Use the provided deterministic tools to inspect the developer's environment, "
        "history, and diagnostic rules before answering.\n"
        "Cite exact tool facts, versions, and rule IDs. Never invent data."
    )
    user_content = question
    if err_text:
        user_content += f"\n\nAttached error log excerpt:\n{err_text[:2500]}"

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
    traces: list[AgentTurnTrace] = []

    try:
        for _ in range(max_steps):
            raw = _call_chat_completions(
                messages=messages,
                tools=AGENT_TOOLS_SCHEMA,
                model=resolved_model,
                base_url=resolved_url,
                api_key=resolved_key,
            )
            choice = (raw.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            tool_calls = msg.get("tool_calls") or []

            if not tool_calls:
                final_text = str(msg.get("content") or "").strip()
                return AgentResult(
                    question=question,
                    answer=final_text or "No response generated.",
                    tool_trace=traces,
                    mode="llm",
                )

            messages.append(msg)
            for tc in tool_calls:
                tc_id = tc.get("id", "call_0")
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name", ""))
                raw_args = fn.get("arguments") or "{}"
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)

                try:
                    tool_out, summary = execute_agent_tool(
                        fn_name, parsed_args, project_dir, error_text=err_text
                    )
                except Exception as exc:
                    tool_out = {"error": str(exc)}
                    summary = f"Tool error: {exc}"

                traces.append(AgentTurnTrace(fn_name, parsed_args, summary))
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": json.dumps(tool_out),
                    }
                )
    except urllib.error.URLError:
        return run_offline_deterministic_agent(question, project_dir, error_text=err_text)

    return run_offline_deterministic_agent(question, project_dir, error_text=err_text)
