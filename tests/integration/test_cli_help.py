"""Smoke test: every CLI command prints help text without error."""
from __future__ import annotations

import subprocess
import pytest

COMMANDS = [
    ["tinymem", "--help"],
    ["tinymem", "init", "--help"],
    ["tinymem", "record", "--help"],
    ["tinymem", "search", "--help"],
    ["tinymem", "show", "--help"],
    ["tinymem", "consolidate", "--help"],
    ["tinymem", "stats", "--help"],
    ["tinymem", "export", "--help"],
    ["tinymem", "import-", "--help"],
]


@pytest.mark.parametrize("cmd", COMMANDS)
def test_command_help(cmd: list[str]) -> None:
    """Each CLI command should render help without error."""
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd="/home/yaqi/Dropbox/30-Develop/tiny-memory",
    )
    assert result.returncode == 0, (
        f"{' '.join(cmd)} failed with exit code {result.returncode}:\n"
        f"STDOUT: {result.stdout}\n"
        f"STDERR: {result.stderr}"
    )
    # Check that help output contains usage information
    output = result.stdout + result.stderr
    assert "Usage" in output or "Commands:" in output, (
        f"Help text not found in output for {' '.join(cmd)}"
    )