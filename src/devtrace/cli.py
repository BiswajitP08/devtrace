"""Command-line interface entry point for DevTrace."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from devtrace import __version__
from devtrace.core.agent import run_devtrace_agent
from devtrace.core.ai_explainer import build_grounded_prompt, request_ai_explanation
from devtrace.core.collector import capture_environment
from devtrace.core.comparator import (
    EcosystemDiff,
    SnapshotComparison,
    compare_snapshots,
    load_snapshot_file,
)
from devtrace.core.diagnostics import DiagnosticReport, load_error_file, run_diagnostics
from devtrace.core.healer import build_heal_plan, execute_sandbox_heal
from devtrace.core.reporter import render_markdown_report
from devtrace.core.shell_hook import install_shell_hook, uninstall_shell_hook
from devtrace.mcp_server import serve_stdio
from devtrace.storage.history_store import (
    find_baseline_snapshot,
    list_history,
    save_to_history,
)
from devtrace.storage.json_store import resolve_output_path, write_snapshot_atomic
from devtrace.storage.memory import EpisodicMemoryStore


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

    # 1. capture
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
    capture_parser.add_argument(
        "--tag",
        type=str,
        default=None,
        help="Optional label for this snapshot (e.g., 'working', 'pre-upgrade').",
    )

    # 2. compare
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare two DevTrace environment snapshots and report differences.",
    )
    compare_parser.add_argument("left", type=str, help="Path to the first snapshot.")
    compare_parser.add_argument("right", type=str, help="Path to the second snapshot.")
    compare_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output comparison result as machine-readable JSON.",
    )

    # 3. diagnose
    diagnose_parser = subparsers.add_parser(
        "diagnose",
        help="Run deterministic diagnostic rules on a snapshot and optional error log.",
    )
    diagnose_parser.add_argument(
        "--snapshot",
        type=str,
        default=".devtrace/snapshot.json",
        help="Path to snapshot JSON (default: .devtrace/snapshot.json).",
    )
    diagnose_parser.add_argument(
        "--error-file",
        type=str,
        default=None,
        help="Optional path to a crash log or stack-trace text file.",
    )
    diagnose_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output diagnostic report as machine-readable JSON.",
    )

    # 4. report
    report_parser = subparsers.add_parser(
        "report",
        help="Generate a shareable Markdown bug/environment report.",
    )
    report_parser.add_argument(
        "--snapshot",
        type=str,
        default=".devtrace/snapshot.json",
        help="Path to primary snapshot JSON (default: .devtrace/snapshot.json).",
    )
    report_parser.add_argument(
        "--compare-with",
        type=str,
        default=None,
        help="Optional second snapshot JSON to include comparison diff.",
    )
    report_parser.add_argument(
        "--error-file",
        type=str,
        default=None,
        help="Optional crash log file to include diagnostic findings.",
    )
    report_parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Optional file path to save the Markdown report (prints to stdout if omitted).",
    )

    # 5. explain (AI layer grounded on deterministic facts)
    explain_parser = subparsers.add_parser(
        "explain",
        help="Explain environment diagnostics using a local or BYOK LLM.",
    )
    explain_parser.add_argument(
        "--snapshot",
        type=str,
        default=".devtrace/snapshot.json",
        help="Path to snapshot JSON (default: .devtrace/snapshot.json).",
    )
    explain_parser.add_argument(
        "--error-file",
        type=str,
        default=None,
        help="Optional crash log file path.",
    )
    explain_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="LLM model name (default: DEVTRACE_AI_MODEL or llama3.2).",
    )
    explain_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the evidence-grounded prompt without calling any LLM API.",
    )

    # 6. mcp (Agentic server mode for Cursor / Claude Code / Windsurf)
    subparsers.add_parser(
        "mcp",
        help="Start DevTrace as a stdio Model Context Protocol (MCP) server.",
    )
    # 7. history (Time-travel snapshot timeline)
    history_parser = subparsers.add_parser(
        "history",
        help="List recorded environment snapshots in chronological order.",
    )
    history_parser.add_argument(
        "--project",
        type=str,
        default=".",
        help="Path to the project directory (default: current directory).",
    )

    # 8. diff (Time-travel diff against latest or tagged baseline)
    diff_parser = subparsers.add_parser(
        "diff",
        help="Compare current live environment against a saved baseline snapshot.",
    )
    diff_parser.add_argument(
        "--project",
        type=str,
        default=".",
        help="Path to the project directory (default: current directory).",
    )
    diff_parser.add_argument(
        "--against-tag",
        type=str,
        default=None,
        help="Compare against the latest snapshot with this tag (e.g., 'working').",
    )
    diff_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output diff result as machine-readable JSON.",
    )

    # 9. ask (Multi-step agentic environment investigator)
    ask_parser = subparsers.add_parser(
        "ask",
        help="Ask DevTrace Agent a question about your environment or bug.",
    )
    ask_parser.add_argument("question", type=str, help="Natural language question to investigate.")
    ask_parser.add_argument(
        "--project",
        type=str,
        default=".",
        help="Path to the project directory (default: current directory).",
    )
    ask_parser.add_argument(
        "--error-file",
        type=str,
        default=None,
        help="Optional crash log file for the agent to analyze.",
    )
    ask_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="LLM model name (default: DEVTRACE_AI_MODEL or llama3.2).",
    )
    ask_parser.add_argument(
        "--offline",
        action="store_true",
        help="Run deterministic offline tool investigation without calling an LLM.",
    )

    # 10. heal (Isolated sandbox verification & self-healing)
    heal_parser = subparsers.add_parser(
        "heal",
        help="Verify missing dependency fixes inside an isolated temporary sandbox.",
    )
    heal_parser.add_argument(
        "--project",
        type=str,
        default=".",
        help="Path to the project directory (default: current directory).",
    )
    heal_parser.add_argument(
        "--error-file",
        type=str,
        default=None,
        help="Optional crash log file to infer missing packages from.",
    )
    heal_parser.add_argument(
        "--verify-cmd",
        type=str,
        default=None,
        help="Optional command to run inside the sandbox to verify the fix (e.g. 'pytest').",
    )
    heal_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the repair plan without creating a sandbox.",
    )
    heal_parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply the fix to the active host environment after sandbox verification passes.",
    )
    # 11. hook (Automatic shell error advisor)
    hook_parser = subparsers.add_parser(
        "hook",
        help="Install or remove automatic shell failure hook (bash/zsh).",
    )
    hook_parser.add_argument(
        "hook_action",
        choices=["install", "uninstall"],
        help="Whether to install or uninstall the shell hook.",
    )
    hook_parser.add_argument(
        "--rc-file",
        type=str,
        default=None,
        help="Optional path to shell rc file (defaults to ~/.bashrc).",
    )

    # 12. memory (Local episodic bug fix memory)
    memory_parser = subparsers.add_parser(
        "memory",
        help="View previously verified environment bug fixes in local memory.",
    )
    memory_parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Maximum number of solved bugs to display (default: 10).",
    )
    memory_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output stored memory records as JSON.",
    )

    return parser


def _run_capture(
    project_arg: str,
    output_arg: str | None,
    force: bool,
    tag: str | None = None,
) -> int:
    """Execute the `capture` subcommand and print a concise summary."""
    project_dir = Path(project_arg)
    try:
        snapshot = capture_environment(project_dir, tag=tag)
        output_path = resolve_output_path(project_dir, output_arg)
        saved_path = write_snapshot_atomic(snapshot, output_path, force=force)
        history_path = save_to_history(project_dir, snapshot)
    except (FileNotFoundError, NotADirectoryError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    langs = ", ".join(snapshot.project.detected_languages) or "none"
    node_ver = snapshot.runtimes.node.version or "not installed"

    py_deps = snapshot.dependencies.python
    node_deps = snapshot.dependencies.node
    drift_count = (
        len(py_deps.missing_from_env)
        + len(py_deps.undeclared_in_manifest)
        + len(node_deps.missing_from_env)
        + len(node_deps.undeclared_in_manifest)
    )

    print("DevTrace snapshot captured successfully.")
    print(f"  Snapshot ID : {snapshot.snapshot_id}")
    if snapshot.tag:
        print(f"  Tag         : {snapshot.tag}")
    print(f"  System      : {snapshot.system.os_release} ({snapshot.system.architecture})")
    print(f"  Python      : {snapshot.runtimes.python.version}")
    print(f"  Node.js     : {node_ver}")
    print(f"  Languages   : {langs}")
    if "python" in snapshot.project.detected_languages:
        print(
            f"  Python Deps : {len(py_deps.declared)} declared, {len(py_deps.installed)} installed"
        )
    if "node" in snapshot.project.detected_languages:
        print(
            f"  Node Deps   : {len(node_deps.declared)} declared, "
            f"{len(node_deps.installed)} installed"
        )
    if drift_count > 0:
        print(f"  Drift Alert : {drift_count} dependency mismatch(es) detected")
    print(f"  Saved to    : {saved_path}")
    print(f"  History     : {history_path}")
    return 0


def _print_ecosystem_diff(label: str, diff: EcosystemDiff) -> None:
    """Print human-readable dependency differences for one language."""
    if not diff.has_differences():
        return
    print(f"\n[{label} Dependencies]")
    for pkg, ver in diff.added_installed.items():
        print(f"  + {pkg}: {ver} (added in right)")
    for pkg, ver in diff.removed_installed.items():
        print(f"  - {pkg}: {ver} (removed in right)")
    for pkg, vers in diff.changed_installed.items():
        print(f"  ~ {pkg}: {vers['left']} -> {vers['right']}")
    for pkg, decl in diff.declared_changes.items():
        print(f"  * manifest {pkg}: {decl['left']} -> {decl['right']}")
    if diff.missing_from_env_left != diff.missing_from_env_right:
        print(
            f"  ! missing_from_env: {diff.missing_from_env_left} -> {diff.missing_from_env_right}"
        )


def _print_comparison(comp: SnapshotComparison) -> None:
    """Print a structured, evidence-focused comparison report."""
    print("DevTrace Snapshot Comparison")
    print(f"  Left  : {comp.left_snapshot_id}")
    print(f"  Right : {comp.right_snapshot_id}")

    if not comp.has_differences():
        print("\nNo meaningful environment differences detected.")
        return

    for title, changes in (
        ("System", comp.system_changes),
        ("Runtimes", comp.runtime_changes),
        ("Project", comp.project_changes),
    ):
        if changes:
            print(f"\n[{title}]")
            for ch in changes:
                print(f"  ~ {ch.field}: {ch.left!r} -> {ch.right!r}")

    _print_ecosystem_diff("Python", comp.python_dependencies)
    _print_ecosystem_diff("Node.js", comp.node_dependencies)
    print(
        "\nNote: Observed differences are environment evidence, "
        "not automatic proof of bug causation."
    )


def _run_compare(left_arg: str, right_arg: str, as_json: bool) -> int:
    """Execute the `compare` subcommand."""
    try:
        left_data = load_snapshot_file(Path(left_arg))
        right_data = load_snapshot_file(Path(right_arg))
        comparison = compare_snapshots(left_data, right_data)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if as_json:
        print(json.dumps(comparison.to_dict(), indent=2))
    else:
        _print_comparison(comparison)
    return 0


def _print_diagnostics(report: DiagnosticReport) -> None:
    """Print human-readable diagnostic findings."""
    print("DevTrace Diagnostic Analysis")
    print(f"  Snapshot ID : {report.snapshot_id}")
    print(f"  Error Log   : {'analyzed' if report.error_file_analyzed else 'not provided'}")

    if not report.findings:
        print("\nNo diagnostic findings triggered.")
        return

    for finding in report.findings:
        print(f"\n[{finding.severity.upper()}] {finding.rule_id} — {finding.title}")
        print(f"  Explanation : {finding.explanation}")
        for ev in finding.evidence:
            print(f"  Evidence    : {ev}")
        print(f"  Next Check  : {finding.next_check}")
        print(f"  Uncertainty : {finding.uncertainty}")


def _run_diagnose(snapshot_arg: str, error_arg: str | None, as_json: bool) -> int:
    """Execute the `diagnose` subcommand."""
    try:
        snap_data = load_snapshot_file(Path(snapshot_arg))
        err_text = load_error_file(Path(error_arg)) if error_arg else None
        report = run_diagnostics(snap_data, error_text=err_text)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        _print_diagnostics(report)
    return 0


def _run_report(
    snapshot_arg: str,
    compare_arg: str | None,
    error_arg: str | None,
    output_arg: str | None,
) -> int:
    """Execute the `report` subcommand."""
    try:
        snap_data = load_snapshot_file(Path(snapshot_arg))
        err_text = load_error_file(Path(error_arg)) if error_arg else None
        diag = run_diagnostics(snap_data, error_text=err_text)
        comp = None
        if compare_arg:
            other_data = load_snapshot_file(Path(compare_arg))
            comp = compare_snapshots(snap_data, other_data)
        markdown = render_markdown_report(snap_data, diag, comparison=comp)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if output_arg:
        out_path = Path(output_arg).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(markdown, encoding="utf-8")
        print(f"Markdown diagnostic report saved to: {out_path}")
    else:
        print(markdown, end="")
    return 0


def _run_history(project_arg: str) -> int:
    """List stored historical snapshots for a project."""
    entries = list_history(Path(project_arg))
    if not entries:
        print("No snapshot history recorded yet. Run `devtrace capture` first.")
        return 0

    print("DevTrace Environment History (oldest -> newest)")
    for idx, entry in enumerate(entries, start=1):
        tag_label = f" [tag: {entry.tag}]" if entry.tag else ""
        short_id = entry.snapshot_id.split("-")[0]
        print(
            f"  {idx}. {entry.captured_at} | {short_id}{tag_label} | "
            f"Py {entry.python_version or 'n/a'} | "
            f"Node {entry.node_version or 'n/a'} | drift={entry.drift_count}"
        )
    return 0


def _run_diff(project_arg: str, against_tag: str | None, as_json: bool) -> int:
    """Compare current live environment against a stored historical baseline."""
    project_dir = Path(project_arg)
    try:
        baseline_entry = find_baseline_snapshot(project_dir, tag=against_tag)
        baseline_data = load_snapshot_file(baseline_entry.file_path)
        current_snap = capture_environment(project_dir).to_dict()
        comparison = compare_snapshots(baseline_data, current_snap)
    except (FileNotFoundError, NotADirectoryError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if as_json:
        print(json.dumps(comparison.to_dict(), indent=2))
    else:
        label = f"tag '{against_tag}'" if against_tag else "latest snapshot"
        print(f"Time-Travel Diff (baseline: {label} @ {baseline_entry.captured_at})")
        _print_comparison(comparison)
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
            tag=args.tag,
        )

    if args.command == "compare":
        return _run_compare(
            left_arg=args.left,
            right_arg=args.right,
            as_json=args.as_json,
        )

    if args.command == "diagnose":
        return _run_diagnose(
            snapshot_arg=args.snapshot,
            error_arg=args.error_file,
            as_json=args.as_json,
        )

    if args.command == "report":
        return _run_report(
            snapshot_arg=args.snapshot,
            compare_arg=args.compare_with,
            error_arg=args.error_file,
            output_arg=args.output,
        )

    if args.command == "explain":
        try:
            snap_data = load_snapshot_file(Path(args.snapshot))
            err_text = load_error_file(Path(args.error_file)) if args.error_file else None
            diag = run_diagnostics(snap_data, error_text=err_text)
            prompt = build_grounded_prompt(snap_data, diag, error_text=err_text)
            if args.dry_run:
                print(prompt)
                return 0
            answer = request_ai_explanation(prompt, model=args.model)
            print(answer)
            return 0
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    if args.command == "mcp":
        return serve_stdio()

    if args.command == "history":
        return _run_history(project_arg=args.project)

    if args.command == "diff":
        return _run_diff(
            project_arg=args.project,
            against_tag=args.against_tag,
            as_json=args.as_json,
        )

    if args.command == "ask":
        try:
            err_path = Path(args.error_file) if args.error_file else None
            result = run_devtrace_agent(
                question=args.question,
                project_dir=Path(args.project),
                error_file=err_path,
                model=args.model,
                offline_only=args.offline,
            )
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if result.tool_trace:
            print("Agent Tool Execution Trace:")
            for idx, step in enumerate(result.tool_trace, start=1):
                print(f"  {idx}. {step.tool_name} -> {step.summary}")
            print()
        print(result.answer)
        return 0

    if args.command == "heal":
        try:
            err_text = load_error_file(Path(args.error_file)) if args.error_file else None
            plan = build_heal_plan(
                project_dir=Path(args.project),
                error_text=err_text,
                verify_command=args.verify_cmd,
            )
            result = execute_sandbox_heal(
                project_dir=Path(args.project),
                plan=plan,
                dry_run=args.dry_run,
                apply_to_host=args.apply,
            )
        except (FileNotFoundError, NotADirectoryError, ValueError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        print("DevTrace Sandbox Heal Report")
        print(f"  Proposed Packages : {', '.join(plan.proposed_pip_args) or 'none'}")
        print(f"  Sandbox Tested    : {result.sandbox_tested}")
        if result.install_succeeded is not None:
            print(f"  Install Status    : {'OK' if result.install_succeeded else 'FAILED'}")
        if result.verify_succeeded is not None:
            print(f"  Verify Status     : {'PASSED' if result.verify_succeeded else 'FAILED'}")
        print(f"  Applied to Host   : {result.applied_to_host}")
        for line in result.logs:
            print(f"  - {line}")
        return (
            0
            if (result.install_succeeded is not False and result.verify_succeeded is not False)
            else 1
        )

    if args.command == "hook":
        rc_path_arg = Path(args.rc_file) if args.rc_file else None
        if args.hook_action == "install":
            hook_path, rc_path = install_shell_hook(rc_file=rc_path_arg)
            print(f"Installed DevTrace shell hook at: {hook_path}")
            print(f"Updated shell config: {rc_path}")
            print(f"Run `source {rc_path}` or open a new terminal to activate.")
        else:
            removed = uninstall_shell_hook(rc_file=rc_path_arg)
            if removed:
                print("Uninstalled DevTrace shell hook successfully.")
            else:
                print("No DevTrace shell hook found to remove.")
        return 0

    if args.command == "memory":
        records = EpisodicMemoryStore().list_recent(limit=args.limit)
        if args.as_json:
            print(json.dumps(records, indent=2))
            return 0
        if not records:
            print("No solved environment fixes recorded in ~/.devtrace/memory.db yet.")
            return 0
        for rec in records:
            pkgs = ", ".join(rec["fixed_packages"])
            print(f"[{rec['signature']}] ({rec['hit_count']}x) {rec['error_summary']}")
            print(f"   Verified fix: {pkgs}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
