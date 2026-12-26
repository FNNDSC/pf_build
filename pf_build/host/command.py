"""Run commands as argv lists, never through a shell, and stream what they print.

A command's standard output and standard error are read line by line while it
runs and handed to a sink, so a long ``uv sync`` shows progress. Every line and
every captured stream passes through a ``Redactor`` first, so a credential
that a tool echoes cannot reach a log or a response.

Key components:
    - Redactor: knows the secrets and blanks them out of text.
    - CommandRunner: the interface a build runs commands through.
    - HostRunner: the implementation that starts real processes.
    - environment_build: the environment a child process is given.
    - argv_render: an argv as one readable line.

Typical usage:
    runner = HostRunner(Redactor())
    result = runner.command_run(["git", "--version"])
    if result.isOk:
        print(result.stdout)

Dependencies:
    Standard library only. POSIX: a command that runs too long is killed with
    its whole process group.
"""

from __future__ import annotations

import contextlib
import os
import shlex
import signal
import subprocess
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import IO, Protocol

from pf_build.models import (
    EXIT_NOT_FOUND,
    EXIT_TIMEOUT,
    CommandResult,
    LineSink,
    LogKind,
    LogLine,
)

COMMAND_TIMEOUT_SECONDS: float = 900.0
READER_JOIN_SECONDS: float = 5.0
REDACTED: str = "***"
TOKEN_VARIABLE: str = "PF_BUILD_TOKEN"
# A child gets a credential only when the caller hands it one, by name.
WITHHELD_VARIABLES: frozenset[str] = frozenset(
    {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", TOKEN_VARIABLE}
)
# pf_build's own virtual environment must not be mistaken for the plugin's.
DROPPED_VARIABLES: frozenset[str] = frozenset({"VIRTUAL_ENV"})
FIXED_VARIABLES: Mapping[str, str] = {"GIT_TERMINAL_PROMPT": "0", "NO_COLOR": "1"}


class Redactor:
    """Knows the secrets of this process and blanks them out of text.

    Example:
        >>> redactor = Redactor()
        >>> redactor.secret_add("s3cret")
        >>> redactor.text_redact("password=s3cret")
        'password=***'
    """

    def __init__(self) -> None:
        """Start with no secrets."""
        self._secrets: set[str] = set()

    def secret_add(self, secret: str) -> None:
        """Remember a secret, so that it is blanked out from now on.

        Args:
            secret: The secret. An empty string is ignored.

        Example:
            >>> redactor = Redactor()
            >>> redactor.secret_add("")
            >>> redactor.text_redact("nothing to hide")
            'nothing to hide'
        """
        if secret:
            self._secrets.add(secret)

    def text_redact(self, text: str) -> str:
        """Blank every known secret out of a text.

        Args:
            text: Any text that may be stored or shown.

        Returns:
            The text with each secret replaced by ``***``.

        Example:
            >>> redactor = Redactor()
            >>> redactor.secret_add("abc")
            >>> redactor.text_redact("abc and abc")
            '*** and ***'
        """
        for secret in tuple(self._secrets):
            text = text.replace(secret, REDACTED)
        return text


class CommandRunner(Protocol):
    """The interface a build runs commands through.

    Example:
        >>> runner: CommandRunner = HostRunner(Redactor())
        >>> runner.command_run(["true"]).exitCode
        0
    """

    def command_run(
        self,
        argv: list[str],
        cwd: Path | None = None,
        extraEnv: Mapping[str, str] | None = None,
        sink: LineSink | None = None,
        label: str | None = None,
    ) -> CommandResult:
        """Run one command to its end.

        Args:
            argv: The command and its arguments. Never a shell line.
            cwd: Directory to run in; the service's own if omitted.
            extraEnv: Variables added to, or replacing, the child's environment.
            sink: Receives a ``command`` line, then each line the command
                prints, as it prints it.
            label: What the ``command`` line says instead of the argv, for an
                argv that is long or unreadable.

        Returns:
            How it ended and everything it printed. A command that cannot be
            started gives exit code 127; it does not raise.

        Example:
            >>> HostRunner(Redactor()).command_run(["true"]).isOk
            True
        """
        ...


def argv_render(argv: list[str]) -> str:
    """Render an argv as one readable line, quoted as a shell would need.

    Args:
        argv: The command and its arguments.

    Returns:
        The line. It is for reading; nothing here runs it.

    Example:
        >>> argv_render(["git", "commit", "-m", "First commit"])
        "git commit -m 'First commit'"
    """
    return shlex.join(argv)


def environment_build(
    base: Mapping[str, str], extraEnv: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Build the environment a child process is given.

    GitHub credentials and pf_build's own virtual environment are taken out of
    the inherited environment; a child sees a token only when ``extraEnv``
    carries one.

    Args:
        base: The environment to inherit from, usually ``os.environ``.
        extraEnv: Variables to add or replace, applied last.

    Returns:
        The child's environment.

    Example:
        >>> env = environment_build({"HOME": "/home/u", "GH_TOKEN": "t", "VIRTUAL_ENV": "/v"})
        >>> sorted(env)
        ['GIT_TERMINAL_PROMPT', 'HOME', 'NO_COLOR']
    """
    environment: dict[str, str] = {
        name: value
        for name, value in base.items()
        if name not in WITHHELD_VARIABLES and name not in DROPPED_VARIABLES
    }
    environment.update(FIXED_VARIABLES)
    environment.update(extraEnv or {})
    return environment


class HostRunner:
    r"""Runs real processes, streams their output, and redacts it.

    Attributes:
        timeoutSeconds: Longest a command may run before it is killed.

    Example:
        >>> runner = HostRunner(Redactor())
        >>> runner.command_run(["python3", "-c", "print('hello')"]).stdout
        'hello\n'
    """

    timeoutSeconds: float

    def __init__(self, redactor: Redactor, timeoutSeconds: float = COMMAND_TIMEOUT_SECONDS) -> None:
        """Bind the runner to the process's redactor.

        Args:
            redactor: Blanks secrets out of everything this runner reports.
            timeoutSeconds: Longest a command may run before it is killed.
        """
        self._redactor: Redactor = redactor
        self.timeoutSeconds = timeoutSeconds

    def command_run(
        self,
        argv: list[str],
        cwd: Path | None = None,
        extraEnv: Mapping[str, str] | None = None,
        sink: LineSink | None = None,
        label: str | None = None,
    ) -> CommandResult:
        r"""Run one command to its end, streaming its output to the sink.

        Args:
            argv: The command and its arguments. Never a shell line.
            cwd: Directory to run in; the service's own if omitted.
            extraEnv: Variables added to, or replacing, the child's environment.
            sink: Receives a ``command`` line, then each line the command
                prints, as it prints it.
            label: What the ``command`` line says instead of the argv.

        Returns:
            How it ended and everything it printed, redacted. Exit code 127
            if it could not be started, 124 if it ran too long and was killed.

        Example:
            >>> lines = []
            >>> runner = HostRunner(Redactor())
            >>> runner.command_run(["python3", "-c", "print(6 * 7)"], sink=lines.append).exitCode
            0
            >>> [(line.kind, line.text) for line in lines]
            [('command', "python3 -c 'print(6 * 7)'"), ('out', '42')]
        """
        self._line_emit(sink, "command", label or argv_render(argv))
        try:
            process: subprocess.Popen[str] = subprocess.Popen(
                argv,
                cwd=cwd,
                env=environment_build(os.environ, extraEnv),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                start_new_session=True,
            )
        except OSError as error:
            reason: str = f"{argv[0]}: {error.strerror or error}"
            self._line_emit(sink, "err", reason)
            return CommandResult(exitCode=EXIT_NOT_FOUND, stdout="", stderr=reason)
        outLines: list[str] = []
        errLines: list[str] = []
        readers: list[threading.Thread] = [
            self._reader_start(process.stdout, "out", outLines, sink),
            self._reader_start(process.stderr, "err", errLines, sink),
        ]
        exitCode: int = self._process_await(process, errLines, sink)
        for reader in readers:
            reader.join(READER_JOIN_SECONDS)
        return CommandResult(exitCode=exitCode, stdout="".join(outLines), stderr="".join(errLines))

    def _process_await(
        self, process: subprocess.Popen[str], errLines: list[str], sink: LineSink | None
    ) -> int:
        """Wait for a process, killing its whole group if it runs too long.

        Args:
            process: The running process, leader of its own session.
            errLines: Receives a line saying so, if it is killed.
            sink: Receives the same line.

        Returns:
            The exit code, or 124 if the process was killed.
        """
        try:
            return process.wait(self.timeoutSeconds)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            reason: str = f"killed after {self.timeoutSeconds:.0f} seconds"
            errLines.append(reason + "\n")
            self._line_emit(sink, "err", reason)
            return EXIT_TIMEOUT

    def _reader_start(
        self, stream: IO[str] | None, kind: LogKind, lines: list[str], sink: LineSink | None
    ) -> threading.Thread:
        """Start a thread that reads one of a process's pipes line by line.

        Args:
            stream: The pipe; ``None`` only if the process was started without it.
            kind: ``out`` or ``err``, the kind its lines are reported as.
            lines: Receives each line, redacted, with its newline.
            sink: Receives each line as it arrives.

        Returns:
            The started thread; it ends when the pipe closes.
        """

        def stream_drain() -> None:
            """Read the pipe until the process closes it."""
            if stream is None:
                return
            with stream:
                for raw in stream:
                    line: str = self._redactor.text_redact(raw)
                    lines.append(line)
                    self._line_emit(sink, kind, line.rstrip("\r\n"))

        reader: threading.Thread = threading.Thread(target=stream_drain, daemon=True)
        reader.start()
        return reader

    def _line_emit(self, sink: LineSink | None, kind: LogKind, text: str) -> None:
        """Hand one redacted line to the sink, if there is one.

        Args:
            sink: Where log lines go, or ``None``.
            kind: The kind of line.
            text: The line, without its newline.
        """
        if sink is not None:
            sink(LogLine(kind=kind, text=self._redactor.text_redact(text)))
