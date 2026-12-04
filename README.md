<div align="center">

# DevTrace

**Autonomous, Local-First Environment Diagnostics, Silent Drift Detection & Sandbox Self-Healing**


[![PyPI version](https://img.shields.io/pypi/v/devtrace-cli.svg)](https://pypi.org/project/devtrace-cli/)
[![CI](https://github.com/SUBHAM646/devtrace/actions/workflows/tests.yaml/badge.svg)](https://github.com/SUBHAM646/devtrace/actions/workflows/tests.yaml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MCP Ready](https://img.shields.io/badge/MCP-Compatible-purple.svg)](#ai-coding-agent-integration-mcp-server)
[![Zero Telemetry](https://img.shields.io/badge/Privacy-Local--First-black.svg)](#privacy--security-guarantees)

*Eliminate "works on my machine" debugging forever. Capture privacy-safe environment snapshots, catch silent dependency drift, verify repairs in isolated sandboxes, and give AI coding agents ground-truth environment intelligence.*

</div>

---

## Table of Contents

- [The Problem](#the-problem)
- [Why DevTrace?](#why-devtrace)
- [What's New in v1.1.0](#whats-new-in-v110)
- [Core Capabilities](#core-capabilities)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Complete Command Reference](#complete-command-reference)
- [AI Coding Agent Integration (MCP Server)](#ai-coding-agent-integration-mcp-server)
- [BYOK & Local LLM Configuration](#byok--local-llm-configuration)
- [GitHub Actions CI Guard](#github-actions-ci-guard)
- [System Architecture](#system-architecture)
- [Privacy & Security Guarantees](#privacy--security-guarantees)
- [Development & Contributing](#development--contributing)
- [License](#license)

---

## The Problem

Nearly **40–50% of modern debugging time** is not caused by broken application logic—it is caused by **environment drift**:

- Packages installed manually in `.venv` or `node_modules` that were never declared in `pyproject.toml`, `requirements.txt`, or `package.json`.
- Subtle Python, Node.js, OS, or CPU architecture mismatches (`x86_64` vs. `arm64`) between laptops, teammates, and CI runners.
- AI coding agents (Cursor, Claude Code, Windsurf) hallucinating fixes because they cannot see your live runtime and dependency state.

---

## Why DevTrace?

DevTrace is built on a strict **"Deterministic Evidence First, Agentic Reasoning Second"** engineering philosophy:

1. **Zero-Hallucination Evidence Engine:** DevTrace inspects your OS, runtimes, manifests, and installed packages deterministically before any LLM is invoked.
2. **Silent Drift Detection:** Instantly detects both `missing_from_env` (declared in manifest, missing locally) and `undeclared_in_manifest` (installed locally, missing from manifest).
3. **Time-Travel Environment History:** Tag known-good states (`--tag working`) and diff your live machine against past baselines in seconds.
4. **Isolated Sandbox Self-Healing (`devtrace heal`):** Tests missing dependency repairs inside a disposable `/tmp` virtual environment and runs your verification command before touching your host machine.
5. **Native MCP Server (`devtrace mcp`):** Built-in stdio JSON-RPC Model Context Protocol server with zero external SDK dependencies.
6. **Lightweight & Local-First:** Powered by the Python 3.10+ standard library (only `tomli` on Python 3.10). No cloud accounts, no telemetry, and no secret scraping.
7. **Lightweight & Local-First:** Powered by the Python 3.10+ standard library (only `tomli` on Python 3.10). No cloud accounts, no telemetry, and no secret scraping.

---

## Core Capabilities

| Command | Layer | Purpose |
| :--- | :--- | :--- |
| `devtrace capture [--tag <name>]` | Snapshot | Capture OS, architecture, Python/Node runtimes, and declared vs. installed dependencies, and record to `.devtrace/history/`. |
| `devtrace history` | Time-Travel | View chronologically recorded snapshots, custom tags, runtime versions, and drift counts. |
| `devtrace diff [--against-tag <name>]` | Time-Travel | Compare your live environment against the latest saved snapshot or a tagged baseline (e.g., `working`). |
| `devtrace compare <left> <right>` | Cross-Machine | Side-by-side environment and package diff across two machines or CI runners, filtering out volatile IDs and timestamps. |
| `devtrace diagnose [--error-file <log>]` | Diagnostics | Offline deterministic rule engine mapping stack traces (`ModuleNotFoundError`, `Cannot find module`) and drift to verified evidence. |
| `devtrace report [--output <file>]` | Reporting | Generate a clean, path-redacted Markdown diagnostic report ready for GitHub Issues or Pull Requests. |
| `devtrace ask "<question>"` | Agentic AI | Multi-step tool-calling agent that investigates drift, history, and diagnostics (supports `--offline` deterministic fallback). |
| `devtrace explain [--error-file <log>]` | AI Assistant | Evidence-grounded root-cause explanation powered by local Ollama or any OpenAI-compatible API. |
| `devtrace heal [--verify-cmd "<cmd>"]` | Self-Healing | Verify missing package installations inside an isolated temporary virtualenv before applying to your host environment. |
| `devtrace memory [--limit 10] [--json]` | Bug Memory | View previously verified environment bug fixes stored locally in `~/.devtrace/memory.db`. |
| `devtrace hook install \| uninstall` | Shell Advisor | Install or remove the automatic `bash`/`zsh` command-failure advisor hook. |
| `devtrace mcp` | Agent Protocol | Start DevTrace as a native stdio Model Context Protocol (MCP) server for AI IDEs and coding agents. |

---

## Installation

### From PyPI

```bash
pip install devtrace-cli
```

### From Source (Local Development)

```bash
git clone https://github.com/SUBHAM646/devtrace.git
cd devtrace
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

---

## Quick Start

### 1. Capture a Known-Good Baseline

Record a snapshot of your environment when everything is working properly:

```bash
devtrace capture --tag working
```

Example output:

```text
DevTrace snapshot captured successfully.
  Snapshot ID : 9ef09033-d908-4722-a681-61f166037776
  Tag         : working
  System      : Ubuntu 26.04.1 LTS (x86_64)
  Python      : 3.14.4
  Node.js     : 26.13.1
  Languages   : python
  Python Deps : 2 declared, 8 installed
  Saved to    : /project/.devtrace/snapshot.json
```

### 2. Diagnose Silent Drift or Crash Logs Offline

Run deterministic diagnostic rules against your snapshot and an optional crash log (zero API keys required):

```bash
devtrace diagnose --error-file crash.log
```

### 3. Time-Travel Diff When Something Breaks

Compare your live environment against your last `working` baseline:

```bash
devtrace diff --against-tag working
```

### 4. Verify & Heal Missing Dependencies in an Isolated Sandbox

Spin up a disposable virtual environment, install missing dependencies, and run your test command to prove the fix works before modifying your host environment:

```bash
# Preview the repair plan without creating a sandbox
devtrace heal --error-file crash.log --dry-run

# Verify the fix inside an isolated temporary virtualenv
devtrace heal --error-file crash.log --verify-cmd "pytest"

# Apply the fix to your active environment only after sandbox verification passes
devtrace heal --error-file crash.log --verify-cmd "pytest" --apply
```

### 5. Investigate with the Multi-Step Agent

Ask natural-language questions backed by live deterministic tool execution:

```bash
# Uses local Ollama or configured BYOK LLM
devtrace ask "What dependency drift exists and how do I fix it?"

# Runs purely deterministic tools with zero network calls
devtrace ask "Check my project drift and history" --offline
```

### 6.Enable Automatic Shell Failure Advisor & Inspect Bug Memory
``` bash
# Install lightweight bash/zsh hook to get instant alerts when commands fail
devtrace hook install
source ~/.bashrc

# View previously solved environment fixes stored locally
devtrace memory
```
---

## Complete Command Reference

```bash
# 1. Capture & Chronological History
devtrace capture [--project .] [--output .devtrace/snapshot.json] [--tag working] [--force]
devtrace history [--project .]
devtrace diff [--project .] [--against-tag working] [--json]

# 2. Cross-Machine Comparison, Diagnostics & Markdown Reports
devtrace compare machine-a.json machine-b.json [--json]
devtrace diagnose [--snapshot .devtrace/snapshot.json] [--error-file crash.log] [--json]
devtrace report [--snapshot .devtrace/snapshot.json] [--compare-with other.json] [--error-file crash.log] [--output report.md]

# 3. Agentic Investigation, Grounded AI Explainer & Sandbox Self-Healing
devtrace ask "<question>" [--project .] [--error-file crash.log] [--model llama3.2] [--offline]
devtrace explain [--snapshot .devtrace/snapshot.json] [--error-file crash.log] [--model llama3.2] [--dry-run]
devtrace heal [--project .] [--error-file crash.log] [--verify-cmd "pytest"] [--dry-run] [--apply]

# 4. Episodic Bug Memory & Automatic Shell Hook
devtrace memory [--limit 10] [--json]
devtrace hook install [--rc-file ~/.bashrc]
devtrace hook uninstall [--rc-file ~/.bashrc]

# 5. Model Context Protocol (MCP) Server
devtrace mcp
```

---

## AI Coding Agent Integration (MCP Server)

DevTrace ships with a zero-dependency stdio JSON-RPC **Model Context Protocol (MCP)** server. Add it to **Claude Code**, **Cursor**, or **Windsurf** so your AI assistant can inspect your environment before suggesting code or dependency changes:

```json
{
  "mcpServers": {
    "devtrace": {
      "command": "devtrace",
      "args": ["mcp"]
    }
  }
}
```

### Exposed MCP Tools

| Tool Name | Description |
| :--- | :--- |
| `capture_environment` | Captures a live, path-redacted snapshot of OS, runtimes, and dependency drift. |
| `diagnose_environment` | Evaluates deterministic rules against the live environment and optional crash log. |
| `compare_snapshots` | Computes a structured diff between two DevTrace snapshot JSON files. |

---

## BYOK & Local LLM Configuration

By default, `devtrace ask` and `devtrace explain` connect to a local **Ollama** instance (`http://localhost:11434/v1` using `llama3.2`). You can point DevTrace to any OpenAI-compatible provider (OpenAI, OpenRouter, Groq, vLLM, etc.) via environment variables:

```bash
export DEVTRACE_AI_BASE_URL="https://api.openai.com/v1"
export DEVTRACE_AI_API_KEY="sk-..."
export DEVTRACE_AI_MODEL="gpt-4o-mini"
```

Use `--dry-run` on `explain` or `--offline` on `ask` at any time to operate completely offline without an LLM endpoint.

---

## GitHub Actions CI Guard

Embed DevTrace directly into your repository's CI workflow to attach environment summaries to Pull Requests and fail builds when declared dependencies are missing:

```yaml
name: Environment & Drift Check

on: [pull_request]

jobs:
  devtrace-guard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Run DevTrace Drift Guard
        uses: SUBHAM646/devtrace@v1.1.0
        with:
          project-dir: "."
          fail-on-error-findings: "true"
```

---

## System Architecture

```text
+-------------------------------------------------------------------+
|                     User, CI & AI Agent Surfaces                  |
|   CLI (`devtrace ...`)  |  MCP Server (`devtrace mcp`)  |  CI     |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|             Agentic, Self-Healing & Shell Hook Layer              |
|   Multi-Step Tool Agent (`ask`)  |  Grounded Explainer (`explain`) |
|   Isolated Sandbox Healer (`heal`) | Shell Failure Hook (`hook`)  |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|              Deterministic Evidence & Memory Engine               |
|   Capture Orchestrator  |  Snapshot Comparator  |  Rule Engine    |
|   Time-Travel History   |  Episodic Memory DB   |  MD Reporter    |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                    Safe Local Collectors                          |
|   OS/Arch  |  Python/Node/Go/Rust/Java  |  GPU/CUDA  |  Dep Drift |
+-------------------------------------------------------------------+
```

For deeper architectural details and invariants, see [`docs/architecture.md`](docs/architecture.md).

---

## Privacy & Security Guarantees

- **100% Local-First:** Zero accounts, analytics, or background network telemetry.
- **No Secret Access:** Never reads `.env` files, API tokens, SSH keys, or source code contents.
- **Path Redaction:** Absolute local paths are redacted by default in snapshots and reports.
- **Non-Invasive Inspection:** Never executes project scripts or modifies packages during `capture`, `diagnose`, or `compare`.
- **Disposable Sandboxes:** `devtrace heal` tests repairs in a temporary `/tmp` virtual environment and only modifies your host environment when `--apply` is explicitly passed.

---

## Development & Contributing

Contributions, bug reports, and new diagnostic rules are welcome!

```bash
# Run linter and formatter checks
ruff check .
ruff format --check .

# Run full unit and integration test suite
pytest -v
```

---

## License

Released under the [MIT License](LICENSE).