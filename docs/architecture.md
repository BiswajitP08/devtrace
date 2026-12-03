# DevTrace Architecture

DevTrace follows a strict **"Deterministic Evidence First, Agentic Reasoning Second"** design:

```text
+-------------------------------------------------------------------+
|                        User / AI Agent Surfaces                   |
|   CLI (`devtrace ...`)  |  MCP Server (`devtrace mcp`)  |  CI     |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                    Agentic & Reasoning Layer                      |
|   Multi-Step Tool Agent (`ask`)  |  Grounded Explainer (`explain`) |
|   Isolated Sandbox Healer (`heal --sandbox`)                      |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                  Deterministic Evidence Engine                    |
|   Capture Orchestrator  |  Snapshot Comparator  |  Rule Engine    |
|   Time-Travel History   |  Markdown Bug Reporter                  |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                    Safe Local Collectors                          |
|   OS/Arch  |  Python/Node Runtimes  |  Declared vs Installed Deps |
+-------------------------------------------------------------------+