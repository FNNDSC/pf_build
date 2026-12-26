"""The cached clone of the template, kept in the work directory.

Plans are made by a bootstrap dry run in this clone, and the ``local`` target
copies it. One lock serializes refreshing, reading and copying, so a build
never copies a clone that a plan is refreshing.

Key components:
    - TemplateCache: refresh the clone, dry-run bootstrap in it, check that uv
      can read its lockfile, copy it.

Typical usage:
    cache = TemplateCache(settings, runner)
    state = cache.template_refresh()
    if state.isUsable:
        dryRun = cache.dryRun_run(spec, "python3")

Dependencies:
    git, and network access to the template's URL for the first clone. A
    refresh that fails falls back on the clone already there.
"""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

from pf_build.host.command import CommandRunner
from pf_build.models import (
    CommandResult,
    DryRun,
    LineSink,
    LogLine,
    Settings,
    Spec,
    TemplateState,
)
from pf_build.template.bootstrap import BOOTSTRAP_SCRIPT, bootstrapArgv_build, dryRun_parse

FRESH_SECONDS: float = 60.0
LOCKFILE: str = "uv.lock"
ERROR_PREFIX: str = "error:"
# Reads the lockfile and nothing else: no network, no environment, well under a second.
LOCKFILE_CHECK: tuple[str, ...] = ("uv", "tree", "--frozen", "--offline")
GIT_DIRECTORY: str = ".git"


class TemplateCache:
    """The cached clone of the template.

    Attributes:
        path: Directory of the clone, ``<workDir>/.template``.
        source: Git URL it is cloned from.

    Example:
        >>> from pf_build.host.command import HostRunner, Redactor
        >>> cache = TemplateCache(Settings(workDir=Path("/tmp/w")), HostRunner(Redactor()))
        >>> cache.path.as_posix()
        '/tmp/w/.template'
    """

    path: Path
    source: str

    def __init__(
        self, settings: Settings, runner: CommandRunner, freshSeconds: float = FRESH_SECONDS
    ) -> None:
        """Bind the cache to its directory and the template's URL.

        Args:
            settings: Supplies the work directory and the template's URL.
            runner: Runs git and the bootstrap dry run.
            freshSeconds: How long a refresh is trusted before the template's
                remote is asked again.
        """
        self.path = settings.templateCache
        self.source = settings.templateSource
        self._runner: CommandRunner = runner
        self._freshSeconds: float = freshSeconds
        self._refreshedAt: float | None = None
        self._lock: threading.RLock = threading.RLock()

    def template_refresh(self, sink: LineSink | None = None) -> TemplateState:
        """Bring the cached clone up to date with the template, cloning it if absent.

        A clone refreshed within the last minute is not fetched again. If the
        fetch fails and an older clone is there, that clone is used.

        Args:
            sink: Receives the git commands and their output.

        Returns:
            The clone's directory and HEAD; or, when there is no usable clone,
            the reason.

        Example:
            >>> cache.template_refresh().isUsable  # doctest: +SKIP
            True
        """
        with self._lock:
            if not self._clone_checkIsFresh():
                problem: str = self._clone_update(sink)
                if problem and not (self.path / GIT_DIRECTORY).is_dir():
                    return TemplateState(path=self.path, commit="", problem=problem)
            head: CommandResult = self._git_run(["rev-parse", "HEAD"], None)
            if not head.isOk:
                problem = f"the cached template at {self.path} is not a usable git clone"
                return TemplateState(path=self.path, commit="", problem=problem)
            return TemplateState(path=self.path, commit=head.stdout.strip(), problem="")

    def dryRun_run(self, spec: Spec, python: str, sink: LineSink | None = None) -> DryRun:
        """Run ``bootstrap.py --dry-run`` for a spec in the cached clone.

        Args:
            spec: The facts of the plugin.
            python: The interpreter to run bootstrap with.
            sink: Receives the command and its output.

        Returns:
            The parsed dry run: resolved names and file changes, or problems.

        Example:
            >>> cache.dryRun_run(spec, "python3").isValid  # doctest: +SKIP
            True
        """
        with self._lock:
            argv: list[str] = bootstrapArgv_build(python, spec, isDryRun=True)
            return dryRun_parse(self._runner.command_run(argv, cwd=self.path, sink=sink))

    @property
    def hasLockfile(self) -> bool:
        """True when the cached clone exists and holds a ``uv.lock``."""
        return (self.path / LOCKFILE).is_file()

    def lockfile_check(self, uvVersion: str, sink: LineSink | None = None) -> str:
        """Find out whether the installed uv can read the template's lockfile.

        An old uv cannot parse a lockfile written by a newer one, and would
        fail the build only after a repository had been created. This asks uv
        to read the lockfile now, in the cached clone, offline.

        Args:
            uvVersion: The installed uv's version, for the sentence.
            sink: Receives the command and its output.

        Returns:
            Empty when uv reads the lockfile; otherwise one plain sentence
            saying that it cannot, with uv's own ``error:`` line.

        Example:
            >>> cache.lockfile_check("0.5.9")  # doctest: +SKIP
            "uv 0.5.9 cannot read the template's lockfile (error: Failed to parse `uv.lock`); \
a newer uv is needed"
        """
        with self._lock:
            result: CommandResult = self._runner.command_run(
                list(LOCKFILE_CHECK), cwd=self.path, sink=sink
            )
        if result.isOk:
            return ""
        lines: list[str] = [line.strip() for line in result.stderr.splitlines() if line.strip()]
        errors: list[str] = [line for line in lines if line.startswith(ERROR_PREFIX)]
        fallback: str = lines[-1] if lines else f"uv exited {result.exitCode}"
        reason: str = errors[0] if errors else fallback
        return (
            f"uv {uvVersion} cannot read the template's lockfile ({reason}); a newer uv is needed"
        )

    def template_copy(self, destination: Path) -> None:
        """Copy the cached clone's files, without its history, to a new directory.

        Args:
            destination: Directory to create. Must not exist.

        Raises:
            OSError: If the destination exists or cannot be written.

        Example:
            >>> cache.template_copy(Path("/home/u/pf_build/pl-x"))  # doctest: +SKIP
        """
        with self._lock:
            shutil.copytree(
                self.path,
                destination,
                symlinks=True,
                ignore=shutil.ignore_patterns(GIT_DIRECTORY, "__pycache__"),
            )

    def _clone_checkIsFresh(self) -> bool:
        """Say whether the clone was refreshed recently enough to be trusted.

        Returns:
            True when it exists, still holds bootstrap, and was refreshed less
            than ``freshSeconds`` ago by this process.
        """
        if self._refreshedAt is None or not (self.path / BOOTSTRAP_SCRIPT).is_file():
            return False
        return time.monotonic() - self._refreshedAt < self._freshSeconds

    def _clone_update(self, sink: LineSink | None) -> str:
        """Clone the template, or fetch and reset an existing clone to its head.

        Args:
            sink: Receives the git commands and their output.

        Returns:
            Empty on success; otherwise why the template could not be fetched.
        """
        if (self.path / GIT_DIRECTORY).is_dir():
            steps: list[list[str]] = [
                ["fetch", "--quiet", "origin", "HEAD"],
                ["reset", "--quiet", "--hard", "FETCH_HEAD"],
                ["clean", "--quiet", "-fdx"],
            ]
            for step in steps:
                result: CommandResult = self._git_run(step, sink)
                if not result.isOk:
                    return self._failure_report(sink, result)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            argv: list[str] = ["git", "clone", "--quiet", self.source, str(self.path)]
            result = self._runner.command_run(argv, sink=sink)
            if not result.isOk:
                return self._failure_report(sink, result)
        self._refreshedAt = time.monotonic()
        return ""

    def _failure_report(self, sink: LineSink | None, result: CommandResult) -> str:
        """Phrase a failed fetch of the template, and note the fallback in the log.

        Args:
            sink: Receives a note when an older clone will be used instead.
            result: The git command that failed.

        Returns:
            One sentence saying the template could not be fetched, and why.
        """
        lines: list[str] = result.stderr.strip().splitlines()
        reason: str = lines[-1] if lines else f"git exited {result.exitCode}"
        if sink is not None and (self.path / GIT_DIRECTORY).is_dir():
            sink(LogLine(kind="note", text="Using the template clone already cached."))
        return f"the template could not be fetched from {self.source}: {reason}"

    def _git_run(self, arguments: list[str], sink: LineSink | None) -> CommandResult:
        """Run a git command in the cached clone.

        Args:
            arguments: The subcommand and its arguments.
            sink: Receives the command and its output.

        Returns:
            How the command ended.
        """
        return self._runner.command_run(["git", "-C", str(self.path), *arguments], sink=sink)
