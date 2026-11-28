# DevTrace

**Local-first, evidence-driven developer diagnostics and environment reproducibility CLI + MCP Server.**

DevTrace captures structured, privacy-safe snapshots of your development machine, detects silent dependency drift, compares environments across machines, runs deterministic crash diagnostics, and exposes environment intelligence directly to AI coding agents (Cursor, Claude Code, Windsurf) via MCP.

## Why DevTrace?

- **"Works on My Machine" Solved:** Compare snapshots across laptops or CI (`devtrace compare`) to pinpoint OS, runtime, and package version mismatches in seconds.
- **Silent Drift Detection:** Catch packages installed in `.venv` or `node_modules` that are missing from `pyproject.toml`, `requirements.txt`, or `package.json` before they break CI.
- **Deterministic First, AI Second:** Offline rule engine maps crash logs (`ModuleNotFoundError`, `Cannot find module`) to verified snapshot evidence—no hallucinations, no cloud lock-in.
- **Native MCP Server (`devtrace mcp`):** Let Claude Code, Cursor, or Windsurf inspect your live environment and diagnose failures automatically.
- **Zero Runtime Dependencies:** Built purely with the Python 3.10+ standard library. Never reads `.env` secrets or executes project scripts.

## Installation

```bash
pip install devtrace

For Local development

git clone [https://github.com/SUBHAM646/devtrace.git](https://github.com/SUBHAM646/devtrace.git)
cd devtrace
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Capture a privacy-safe environment & dependency snapshot
devtrace capture

# 2. Run offline deterministic diagnostics (with optional crash log)
devtrace diagnose --error-file crash.log

# 3. Compare two machine snapshots
devtrace compare machine-a.json machine-b.json

# 4. Generate a shareable Markdown bug report for GitHub issues
devtrace report --error-file crash.log --output bug-report.md

# 5. Get an evidence-grounded AI explanation (Local Ollama or BYOK OpenAI-compatible API)
devtrace explain --error-file crash.log