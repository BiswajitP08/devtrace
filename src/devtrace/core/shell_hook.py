"""Automatic bash/zsh shell error hook installer for DevTrace."""

from __future__ import annotations

from pathlib import Path

HOOK_START = "# >>> devtrace hook >>>"
HOOK_END = "# <<< devtrace hook <<<"

HOOK_SCRIPT = """# DevTrace automatic failure advisor (non-intrusive)
_devtrace_err_trap() {
    local exit_code=$?
    if [ $exit_code -ne 0 ] && command -v devtrace >/dev/null 2>&1; then
        for f in pyproject.toml requirements.txt package.json go.mod Cargo.toml pom.xml; do
            if [ -f "$f" ]; then
                echo "[devtrace] Command failed (exit $exit_code). Run 'devtrace diagnose'." >&2
                break
            fi
        done
    fi
}
if [ -n "$BASH_VERSION" ]; then
    trap '_devtrace_err_trap' ERR
elif [ -n "$ZSH_VERSION" ]; then
    TRAPZERR() { _devtrace_err_trap; }
fi
"""


def get_hook_script_path() -> Path:
    """Return path where devtrace-hook.sh is stored."""
    return Path.home() / ".devtrace" / "devtrace-hook.sh"


def install_shell_hook(rc_file: Path | None = None) -> tuple[Path, Path]:
    """Write ~/.devtrace/devtrace-hook.sh and source it idempotently in shell rc."""
    hook_path = get_hook_script_path()
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    hook_path.write_text(HOOK_SCRIPT, encoding="utf-8")

    target_rc = rc_file or (Path.home() / ".bashrc")
    existing = target_rc.read_text(encoding="utf-8") if target_rc.exists() else ""

    block = f'{HOOK_START}\n[ -f "{hook_path}" ] && source "{hook_path}"\n{HOOK_END}\n'
    if HOOK_START not in existing:
        sep = "\n" if existing and not existing.endswith("\n") else ""
        target_rc.write_text(f"{existing}{sep}{block}", encoding="utf-8")

    return hook_path, target_rc


def uninstall_shell_hook(rc_file: Path | None = None) -> bool:
    """Remove DevTrace hook block from shell rc and delete hook script."""
    target_rc = rc_file or (Path.home() / ".bashrc")
    removed = False
    if target_rc.exists():
        lines = target_rc.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines: list[str] = []
        skip = False
        for line in lines:
            if HOOK_START in line:
                skip = True
                removed = True
                continue
            if HOOK_END in line:
                skip = False
                continue
            if not skip:
                new_lines.append(line)
        target_rc.write_text("".join(new_lines), encoding="utf-8")

    hook_path = get_hook_script_path()
    if hook_path.exists():
        hook_path.unlink()
        removed = True
    return removed
