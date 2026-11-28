# DevTrace

**Local-first, cross-language developer diagnostics and environment snapshot CLI.**

DevTrace captures a structured, versioned JSON snapshot of your development machine and project metadata so you can inspect and share environment context without manually running dozens of commands.

## Features (v0.1.0)

- **Zero Runtime Dependencies:** Built purely with the Python 3.10+ standard library.
- **Local-First & Private:** Runs completely offline. Never reads `.env` files, source code, or secrets, and redacts absolute project paths by default.
- **Safe Inspection:** Never executes project scripts or modifies installed packages.
- **Language-Neutral JSON Schema:** Produces clean, versioned JSON snapshots (`schema_version: "1.0"`).

## Installation

```bash
pip install devtrace

For Local development

git clone [https://github.com/SUBHAM646/devtrace.git](https://github.com/SUBHAM646/devtrace.git)
cd devtrace
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"