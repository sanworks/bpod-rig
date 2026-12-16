import subprocess
import sys
from pathlib import Path

import pytest
import typer

from bpod_rig.cli import test as test_cli


def test_run_test_uses_current_interpreter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 3)

    monkeypatch.setattr(test_cli.subprocess, "run", fake_run)
    path = tmp_path / "dir with spaces"
    assert test_cli.run_test(path) == 3
    assert calls == [[sys.executable, "-m", "pytest", str(path), "-v"]]


def test_report_test_result_failure_exits_nonzero() -> None:
    with pytest.raises(typer.Exit) as exc_info:
        test_cli.report_test_result(1)
    assert exc_info.value.exit_code == 1


def test_report_test_result_success() -> None:
    test_cli.report_test_result(0)
