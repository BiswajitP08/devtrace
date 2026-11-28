"""Evidence-grounded AI explainer using OpenAI-compatible or local Ollama endpoints."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from devtrace.core.diagnostics import DiagnosticReport

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "llama3.2"


def build_grounded_prompt(
    snapshot: dict[str, Any],
    diagnostics: DiagnosticReport,
    error_text: str | None = None,
) -> str:
    """Construct a strictly evidence-bounded prompt for root-cause explanation."""
    evidence_bundle = {
        "system": snapshot.get("system"),
        "runtimes": snapshot.get("runtimes"),
        "project": snapshot.get("project"),
        "dependencies": snapshot.get("dependencies"),
        "deterministic_findings": diagnostics.to_dict().get("findings", []),
    }
    truncated_error = (error_text or "")[:3000]

    return (
        "You are DevTrace AI, a cautious developer diagnostics assistant.\n"
        "RULES:\n"
        "1. Rely ONLY on the structured JSON evidence and error excerpt below.\n"
        "2. Cite specific rule_ids or snapshot fields for every claim.\n"
        "3. Do NOT invent missing packages or assume causation without evidence.\n"
        "4. Provide: (a) Probable Root Cause, (b) Exact Verification/Fix Commands, "
        "and (c) Uncertainty / Caveats.\n\n"
        f"=== DETERMINISTIC SNAPSHOT & FINDINGS ===\n"
        f"{json.dumps(evidence_bundle, indent=2)}\n\n"
        f"=== ERROR LOG EXCERPT ===\n"
        f"{truncated_error or 'No error log provided.'}\n"
    )


def request_ai_explanation(
    prompt: str,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout_seconds: float = 30.0,
) -> str:
    """Send grounded diagnostic prompt to an OpenAI-compatible or local Ollama API."""
    resolved_url = (base_url or os.getenv("DEVTRACE_AI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    resolved_model = model or os.getenv("DEVTRACE_AI_MODEL") or DEFAULT_MODEL
    resolved_key = api_key or os.getenv("DEVTRACE_AI_API_KEY") or "ollama"

    endpoint = f"{resolved_url}/chat/completions"
    payload = {
        "model": resolved_model,
        "temperature": 0.1,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You explain environment diagnostics strictly from provided JSON evidence."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {resolved_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not reach AI endpoint at {endpoint}. "
            "Start local Ollama or set DEVTRACE_AI_BASE_URL and DEVTRACE_AI_API_KEY."
        ) from exc

    choices = body.get("choices", [])
    if not choices:
        raise RuntimeError("AI endpoint returned an empty response.")
    return str(choices[0].get("message", {}).get("content", "")).strip()
