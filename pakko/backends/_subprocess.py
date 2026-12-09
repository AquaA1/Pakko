from collections.abc import Callable, Sequence
from dataclasses import dataclass
import os
import signal
import subprocess
import threading

OutputCallback = Callable[[str], None]


class CommandError(RuntimeError):
    """Raised when an external command fails to execute or exits non-zero."""

    def __init__(
        self,
        message: str,
        *,
        cmd: Sequence[str],
        returncode: int | None = None,
        output: str = "",
    ) -> None:
        super().__init__(message)
        self.cmd = list(cmd)
        self.returncode = returncode
        self.output = output


class CommandNotFoundError(CommandError):
    """Raised when the requested executable cannot be found."""


class CommandTimeoutError(CommandError):
    """Raised when an external command exceeds its timeout."""


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Captured result from an executed subprocess."""

    returncode: int
    stdout: str
    stderr: str = ""


def _validate_args(args: Sequence[str]) -> list[str]:
    cmd = list(args)
    if not cmd or not str(cmd[0]).strip():
        raise ValueError("Command arguments must not be empty")
    return cmd


def _kill_process_group(proc: subprocess.Popen[str]) -> None:
    """Terminate the entire process group started for proc, ignoring exited processes."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            if proc.poll() is None:
                proc.kill()
        except ProcessLookupError:
            pass


def run_command(
    args: Sequence[str],
    *,
    timeout: float = 30.0,
) -> CommandResult:
    """Run a command without a shell, raising CommandError on failure."""
    cmd = _validate_args(args)
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise CommandNotFoundError(
            f"Executable not found: {cmd[0]}",
            cmd=cmd,
        ) from exc
    except subprocess.TimeoutExpired as exc:
        output = _combine_output(exc.stdout, exc.stderr)
        raise CommandTimeoutError(
            f"Command timed out after {timeout}s: {cmd[0]}",
            cmd=cmd,
            output=output,
        ) from exc

    if completed.returncode != 0:
        output = _combine_output(completed.stdout, completed.stderr)
        raise CommandError(
            f"Command {cmd[0]} failed with exit code {completed.returncode}",
            cmd=cmd,
            returncode=completed.returncode,
            output=output,
        )

    return CommandResult(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def stream_command(
    args: Sequence[str],
    *,
    timeout: float = 600.0,
    on_output: OutputCallback | None = None,
) -> CommandResult:
    """Run a command in its own session and stream combined output lines."""
    cmd = _validate_args(args)
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        raise CommandNotFoundError(
            f"Executable not found: {cmd[0]}",
            cmd=cmd,
        ) from exc

    lines: list[str] = []
    state_lock = threading.Lock()
    finished = False
    timed_out = False

    def _on_timeout() -> None:
        nonlocal timed_out
        with state_lock:
            if finished:
                return
            timed_out = True
        _kill_process_group(proc)

    timer = threading.Timer(timeout, _on_timeout)
    timer.daemon = True
    timer.start()

    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            lines.append(raw_line)
            if on_output is not None:
                on_output(raw_line.rstrip("\r\n"))
        returncode = proc.wait()
        with state_lock:
            finished = True
    except BaseException:
        with state_lock:
            finished = True
        _kill_process_group(proc)
        if proc.poll() is None:
            proc.wait()
        raise
    finally:
        timer.cancel()
        if proc.stdout is not None:
            proc.stdout.close()

    output = "".join(lines)
    if timed_out and returncode != 0:
        raise CommandTimeoutError(
            f"Command timed out after {timeout}s: {cmd[0]}",
            cmd=cmd,
            output=output.strip(),
        )

    if returncode != 0:
        raise CommandError(
            f"Command {cmd[0]} failed with exit code {returncode}",
            cmd=cmd,
            returncode=returncode,
            output=output.strip(),
        )

    return CommandResult(returncode=returncode, stdout=output)


def _combine_output(stdout: str | bytes | None, stderr: str | bytes | None) -> str:
    parts: list[str] = []
    for chunk in (stdout, stderr):
        if not chunk:
            continue
        if isinstance(chunk, bytes):
            parts.append(chunk.decode("utf-8", errors="replace").strip())
        else:
            parts.append(chunk.strip())
    return "\n".join(part for part in parts if part)
