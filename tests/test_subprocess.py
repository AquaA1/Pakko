import subprocess
import sys

import pytest

from pakko.backends._subprocess import (
    CommandError,
    CommandNotFoundError,
    CommandTimeoutError,
    run_command,
    stream_command,
)


def test_run_command_success() -> None:
    result = run_command([sys.executable, "-c", "print('hello')"])
    assert result.returncode == 0
    assert result.stdout.strip() == "hello"


def test_run_command_nonzero_raises_command_error() -> None:
    with pytest.raises(CommandError) as exc_info:
        run_command(
            [sys.executable, "-c", "import sys; print('err', file=sys.stderr); sys.exit(2)"]
        )
    assert exc_info.value.returncode == 2
    assert "err" in exc_info.value.output


def test_run_command_missing_executable_raises() -> None:
    with pytest.raises(CommandNotFoundError):
        run_command(["nonexistent-pakko-binary-xyz"])


def test_run_command_timeout_raises(monkeypatch) -> None:
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=["flatpak"], timeout=1.0, output="partial")

    monkeypatch.setattr("pakko.backends._subprocess.subprocess.run", fake_run)
    with pytest.raises(CommandTimeoutError) as exc_info:
        run_command(["flatpak", "search", "firefox"], timeout=1.0)
    assert "partial" in exc_info.value.output


def test_stream_command_streams_lines_and_handles_failure() -> None:
    seen: list[str] = []
    result = stream_command(
        [sys.executable, "-c", "print('line1'); print('line2')"],
        on_output=seen.append,
    )
    assert result.returncode == 0
    assert seen == ["line1", "line2"]

    with pytest.raises(CommandError) as exc_info:
        stream_command([sys.executable, "-c", "import sys; print('boom'); sys.exit(3)"])
    assert exc_info.value.returncode == 3
    assert "boom" in exc_info.value.output


def test_stream_command_missing_executable_and_timeout() -> None:
    with pytest.raises(CommandNotFoundError):
        stream_command(["nonexistent-pakko-binary-xyz"])

    with pytest.raises(CommandTimeoutError):
        stream_command(
            [sys.executable, "-c", "import time; print('start', flush=True); time.sleep(2)"],
            timeout=0.05,
        )
