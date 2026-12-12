"""Acceptance criterion #1 — runnable tool, source code, install & run instructions.

The criterion reads "交付可运行的工具、源码、安装和运行说明".  This is a *judgement*
criterion in the ticket, so it is turned into a machine check: the README must exist,
contain the documented commands, and every documented command must actually run.

Verification node: ``tests/test_criteria_01.py::test_criteria_01_tool_sources_and_instructions``
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
README = PROJECT / "solution" / "README.md"
SOLUTION = PROJECT / "solution"


def test_criteria_01_tool_sources_and_instructions(tmp_path: Path) -> None:
    """The README ships, documents every promised module, and its command runs."""
    assert README.is_file(), "交付必须带 README（安装与运行说明）"
    text = README.read_text(encoding="utf-8")
    assert len(text) > 2000, f"README 过短（{len(text)} 字符）"

    # every module the bid promised exists on disk
    package = SOLUTION / "pcb_requirement_merge"
    for module in (
        "loader", "items", "units", "merge", "export", "render", "models", "cli", "score",
    ):
        assert (package / f"{module}.py").is_file(), f"缺少模块 {module}.py"
    assert (package / "tools" / "make_orders.py").is_file(), "缺少生成器 tools/make_orders.py"

    # the README names the entry point and the input/output contract
    assert "pcb_requirement_merge" in text
    assert "--in" in text and "--out" in text
    assert "requirements.json" in text
    assert "compare.html" in text

    # the documented merge command really runs, on a real fixture
    out_dir = tmp_path / "out"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pcb_requirement_merge",
            "merge",
            "--in",
            str(PROJECT / "fixtures" / "orders" / "ord01.json"),
            "--out",
            str(out_dir),
        ],
        cwd=str(SOLUTION),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={"PYTHONPATH": str(SOLUTION), "PYTHONIOENCODING": "utf-8", "PATH": ""},
    )
    assert proc.returncode == 0, proc.stderr
    for name in ("requirements.json", "requirements.xlsx", "requirements.csv", "compare.html"):
        assert (out_dir / name).is_file(), f"运行说明里的命令没有产出 {name}"
