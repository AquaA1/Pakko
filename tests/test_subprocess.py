import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from pakko.backends._subprocess import (
    CommandError,
    CommandNotFoundError,
    CommandTimeoutError,
    run_command,
    stream_command,
)


def test_empty_command_arguments_raise_value_error() -> None:
    for bad_cmd in ([], [""], ["   "]):
        with pytest.raises(ValueError, match="must not be empty"):
            run_command(bad_cmd)
        with pytest.raises(ValueError, match="must not be empty"):
            stream_command(bad_cmd)


def test_run_command_success() -> None:
    result = run_command([sys.executable, "-c", "print('hello')"])
    assert result.returncode == 0
    assert result.stdout.strip() == "hello"


def test_run_command_nonzero_captures_combined_stdout_and_stderr() -> None:
    with pytest.raises(CommandError) as exc_info:
        run_command(
            [
                sys.executable,
                "-c",
                "import sys; print('out-msg'); print('err-msg', file=sys.stderr); sys.exit(2)",
            ]
        )
    assert exc_info.value.returncode == 2
    assert "out-msg" in exc_info.value.output
    assert "err-msg" in exc_info.value.output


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


def test_stream_command_missing_executable_raises() -> None:
    with pytest.raises(CommandNotFoundError):
        stream_command(["nonexistent-pakko-binary-xyz"])


def test_stream_command_timeout_kills_process_group_and_preserves_partial_output() -> None:
    script = (
        "import subprocess, sys, time; "
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
        "print(f'child:{child.pid}', flush=True); "
        "time.sleep(30)"
    )
    with pytest.raises(CommandTimeoutError) as exc_info:
        stream_command([sys.executable, "-c", script], timeout=0.1)

    output = exc_info.value.output
    assert "child:" in output
    child_pid = int(output.split("child:")[1].splitlines()[0])
    assert _is_process_terminated(child_pid)


@pytest.mark.parametrize("exc_type", [RuntimeError, KeyboardInterrupt])
def test_stream_command_callback_exception_cleans_up_process_group(
    exc_type: type[BaseException],
) -> None:
    script = (
        "import subprocess, sys, time; "
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
        "print(f'child:{child.pid}', flush=True); "
        "time.sleep(30)"
    )
    seen: list[str] = []

    def failing_callback(line: str) -> None:
        seen.append(line)
        raise exc_type("stop streaming")

    with pytest.raises(exc_type, match="stop streaming"):
        stream_command(
            [sys.executable, "-c", script],
            timeout=5.0,
            on_output=failing_callback,
        )

    assert len(seen) == 1 and seen[0].startswith("child:")
    child_pid = int(seen[0].split("child:")[1])
    assert _is_process_terminated(child_pid)


def _is_process_terminated(pid: int, timeout: float = 1.0) -> bool:
    """Return True once pid no longer exists or is a zombie awaiting init reap."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        stat_path = Path(f"/proc/{pid}/stat")
        if stat_path.exists():
            # State is the single character after the closing ')' of comm.
            stat_text = stat_path.read_text(encoding="utf-8", errors="replace")
            rparen = stat_text.rfind(")")
            if rparen != -1 and stat_text[rparen + 2 : rparen + 3] == "Z":
                return True
        time.sleep(0.01)
    return False


def test_stream_command_normal_completion_near_timeout_not_false_timeout(
    monkeypatch,
) -> None:
    """If the timer fires right as the process exits 0, do not raise timeout."""

    class ImmediatePostExitTimer:
        def __init__(self, interval, function) -> None:
            self._fn = function
            self.daemon = False

        def start(self) -> None:
            # Fire only when cancel() is called, simulating timer firing right as
            # the main thread finishes proc.wait() with exit code 0.
            pass

        def cancel(self) -> None:
            self._fn()

    monkeypatch.setattr("pakko.backends._subprocess.threading.Timer", ImmediatePostExitTimer)

    result = stream_command([sys.executable, "-c", "print('done')"], timeout=0.01)
    assert result.returncode == 0
    assert result.stdout.strip() == "done"
