"""Unit tests for local episodic bug memory and shell hook installer."""

from __future__ import annotations

from pathlib import Path

from devtrace.core.shell_hook import install_shell_hook, uninstall_shell_hook
from devtrace.storage.memory import EpisodicMemoryStore


def test_episodic_memory_records_and_recalls_fix(tmp_path: Path):
    db_file = tmp_path / "memory.db"
    store = EpisodicMemoryStore(db_path=db_file)

    err = "File \"/app/main.py\", line 14, in <module>\nModuleNotFoundError: No module named 'cv2'"
    sig = store.record_fix(err, ["opencv-python"], verify_command="pytest")
    assert len(sig) == 16

    recalled = store.recall(
        "File \"/other/run.py\", line 99, in <module>\nModuleNotFoundError: No module named 'cv2'"
    )
    assert recalled is not None
    assert recalled["fixed_packages"] == ["opencv-python"]
    assert recalled["hit_count"] == 1


def test_shell_hook_install_and_uninstall_idempotent(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    rc_file = tmp_path / ".bashrc"
    rc_file.write_text("export PATH=$PATH:/usr/local/bin\n", encoding="utf-8")

    hook_path, updated_rc = install_shell_hook(rc_file=rc_file)
    install_shell_hook(rc_file=rc_file)

    content = updated_rc.read_text(encoding="utf-8")
    assert hook_path.exists()
    assert content.count("# >>> devtrace hook >>>") == 1

    assert uninstall_shell_hook(rc_file=rc_file) is True
    assert "# >>> devtrace hook >>>" not in updated_rc.read_text(encoding="utf-8")
    assert not hook_path.exists()
