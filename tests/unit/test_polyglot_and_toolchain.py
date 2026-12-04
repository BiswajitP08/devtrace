"""Unit tests for polyglot runtimes and GPU/CUDA toolchain collectors."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from devtrace.collectors.polyglot_runtimes import (
    collect_go_runtime,
    collect_java_runtime,
    collect_rust_runtime,
)
from devtrace.collectors.toolchain import collect_toolchain_info
from devtrace.core.collector import capture_environment
from devtrace.core.diagnostics import run_diagnostics


def test_polyglot_runtimes_parsed_cleanly():
    with (
        patch("shutil.which", return_value="/usr/bin/fake"),
        patch(
            "devtrace.collectors.polyglot_runtimes._run_version_cmd",
            side_effect=[
                "go version go1.23.1 linux/amd64",
                "rustc 1.82.0 (f6e511eec 2024-10-15)",
                'openjdk version "21.0.4" 2024-07-16',
            ],
        ),
    ):
        go_rt, _ = collect_go_runtime()
        rust_rt, _ = collect_rust_runtime()
        java_rt, _ = collect_java_runtime()

    assert go_rt.available is True and go_rt.version == "1.23.1"
    assert rust_rt.available is True and rust_rt.version == "1.82.0"
    assert java_rt.available is True and java_rt.version == "21.0.4"


def test_toolchain_collector_detects_gpu_and_cuda():
    smi_banner = "| NVIDIA-SMI 550.54.15  Driver Version: 550.54.15  CUDA Version: 12.4 |"
    with (
        patch("shutil.which", return_value="/usr/bin/fake"),
        patch(
            "devtrace.collectors.toolchain._safe_cmd",
            side_effect=[
                smi_banner,
                "NVIDIA GeForce RTX 4060 Laptop GPU",
                "Cuda compilation tools, release 12.1, V12.1.105",
                "gcc (Ubuntu 13.2.0-23ubuntu4) 13.2.0",
                "cmake version 3.28.3",
            ],
        ),
    ):
        tc, _ = collect_toolchain_info()

    assert tc.gpu_available is True
    assert tc.gpu_name == "NVIDIA GeForce RTX 4060 Laptop GPU"
    assert tc.driver_cuda_version == "12.4"
    assert tc.nvcc_version == "12.1"
    assert tc.gcc_version == "13.2.0"
    assert tc.cmake_version == "3.28.3"


def test_capture_snapshot_includes_toolchain_and_polyglot_fields(tmp_path: Path):
    (tmp_path / "go.mod").write_text("module example.com/demo\n\ngo 1.22\n", encoding="utf-8")
    snap = capture_environment(tmp_path).to_dict()
    assert "go" in snap["runtimes"]
    assert "rust" in snap["runtimes"]
    assert "java" in snap["runtimes"]
    assert "toolchain" in snap
    assert "go" in snap["project"]["detected_languages"]


def test_polyglot_dependency_drift_and_cuda_mismatch_rules(tmp_path: Path):
    (tmp_path / "Cargo.toml").write_text(
        '[package]\nname = "demo"\nversion = "0.1.0"\n'
        '[dependencies]\nserde = "1.0"\ntokio = "1.40"\n',
        encoding="utf-8",
    )
    (tmp_path / "Cargo.lock").write_text(
        '[[package]]\nname = "serde"\nversion = "1.0.210"\n',
        encoding="utf-8",
    )
    snap = capture_environment(tmp_path).to_dict()
    snap["toolchain"]["driver_cuda_version"] = "11.8"
    snap["toolchain"]["nvcc_version"] = "12.4"

    report = run_diagnostics(snap)
    rule_ids = {f.rule_id for f in report.findings}
    assert "GPU-CUDA-001" in rule_ids
    assert "ENV-RUST-002" in rule_ids
