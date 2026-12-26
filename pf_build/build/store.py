"""The builds of this process, kept in memory.

A build runs in a background thread and writes its progress here; the HTTP
routes read snapshots, so a response never holds an object a build is still
changing. Everything stored passes through the process's ``Redactor``.

Key components:
    - JobStore: create, update, read and list builds.
    - DestinationBusyError: a build for the same destination is already running.
    - time_stamp: the current time as ISO 8601 UTC.

Typical usage:
    store = JobStore(redactor)
    build = store.build_create(spec, steps, destination="/home/u/pf_build/pl-x")
    store.step_begin(build.id, "check")

Dependencies:
    Standard library and the API models. Nothing is persisted: a restart
    forgets every build.
"""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime

from pf_build.host.command import Redactor
from pf_build.models import Build, LogLine, Result, Spec, Step

ID_LENGTH: int = 12


class DestinationBusyError(Exception):
    """A build for the same destination is already running.

    Example:
        >>> str(DestinationBusyError("/home/u/pf_build/pl-x"))
        'a build for /home/u/pf_build/pl-x is already running'
    """

    def __init__(self, destination: str) -> None:
        """Say which destination is busy.

        Args:
            destination: The destination both builds would write to.
        """
        super().__init__(f"a build for {destination} is already running")


def time_stamp() -> str:
    """Give the current time as ISO 8601 in UTC, to the millisecond.

    Returns:
        A string such as ``2026-12-26T14:03:07.123Z``.

    Example:
        >>> len(time_stamp()), time_stamp()[-1]
        (24, 'Z')
    """
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class JobStore:
    """The builds of this process.

    Example:
        >>> store = JobStore(Redactor())
        >>> spec = Spec(name="pl-x", description="Does x", owner="FNNDSC",
        ...     email="dev@example.org", target="local")
        >>> build = store.build_create(spec, [Step(key="check", title="Check")], "/w/pl-x")
        >>> store.step_begin(build.id, "check")
        >>> store.step_end(build.id, "check", isDone=True, message="Free.")
        >>> store.build_end(build.id, isDone=True, message="Built.", stands=[], result=None)
        >>> found = store.build_get(build.id)
        >>> found.state, found.steps[0].state, found.steps[0].message
        ('done', 'done', 'Free.')
    """

    def __init__(self, redactor: Redactor) -> None:
        """Start with no builds.

        Args:
            redactor: Blanks secrets out of everything stored.
        """
        self._redactor: Redactor = redactor
        self._lock: threading.Lock = threading.Lock()
        self._builds: dict[str, Build] = {}
        self._destinations: dict[str, str] = {}

    def build_create(self, spec: Spec, steps: list[Step], destination: str) -> Build:
        """Register a new running build.

        Args:
            spec: The spec the build was started with.
            steps: Its steps, all pending.
            destination: What it writes to; no two running builds share one.

        Returns:
            A snapshot of the new build.

        Raises:
            DestinationBusyError: If a running build has the same destination.

        Example:
            >>> store = JobStore(Redactor())
            >>> spec = Spec(name="pl-x", description="Does x", owner="FNNDSC",
            ...     email="dev@example.org", target="local")
            >>> store.build_create(spec, [], "/w/pl-x").state
            'running'
            >>> store.build_create(spec, [], "/w/pl-x")
            Traceback (most recent call last):
            pf_build.build.store.DestinationBusyError: a build for /w/pl-x is already running
        """
        with self._lock:
            holder: Build | None = self._builds.get(self._destinations.get(destination, ""))
            if holder is not None and holder.state == "running":
                raise DestinationBusyError(destination)
            build: Build = Build(
                id=uuid.uuid4().hex[:ID_LENGTH],
                spec=spec,
                state="running",
                steps=[step.model_copy(deep=True) for step in steps],
                startedAt=time_stamp(),
                message="Building.",
            )
            self._builds[build.id] = build
            self._destinations[destination] = build.id
            return build.model_copy(deep=True)

    def build_get(self, buildId: str) -> Build | None:
        """Read one build.

        Args:
            buildId: The build's identifier.

        Returns:
            A snapshot of the build, or ``None`` if there is no such build.

        Example:
            >>> JobStore(Redactor()).build_get("nope") is None
            True
        """
        with self._lock:
            build: Build | None = self._builds.get(buildId)
            return build.model_copy(deep=True) if build is not None else None

    def builds_list(self) -> list[Build]:
        """Read every build of this process.

        Returns:
            Snapshots, newest first.

        Example:
            >>> JobStore(Redactor()).builds_list()
            []
        """
        with self._lock:
            return [build.model_copy(deep=True) for build in reversed(self._builds.values())]

    def step_begin(self, buildId: str, key: str) -> None:
        """Mark a step as running.

        Args:
            buildId: The build's identifier.
            key: The step's key.

        Example:
            >>> JobStore(Redactor()).step_begin("nope", "check")
        """
        with self._lock:
            step: Step | None = self._step_find(buildId, key)
            if step is not None:
                step.state = "running"
                step.startedAt = time_stamp()

    def step_end(self, buildId: str, key: str, isDone: bool, message: str) -> None:
        """Mark a step as done or failed.

        Args:
            buildId: The build's identifier.
            key: The step's key.
            isDone: True for ``done``, False for ``failed``.
            message: How it ended, in one sentence.

        Example:
            >>> JobStore(Redactor()).step_end("nope", "check", isDone=True, message="")
        """
        with self._lock:
            step: Step | None = self._step_find(buildId, key)
            if step is not None:
                step.state = "done" if isDone else "failed"
                step.endedAt = time_stamp()
                step.message = self._redactor.text_redact(message)

    def line_append(self, buildId: str, key: str, line: LogLine) -> None:
        """Add a line to a step's log.

        Args:
            buildId: The build's identifier.
            key: The step's key.
            line: The line; it is redacted again before it is stored.

        Example:
            >>> JobStore(Redactor()).line_append("nope", "check", LogLine(kind="note", text="x"))
        """
        with self._lock:
            step: Step | None = self._step_find(buildId, key)
            if step is not None:
                text: str = self._redactor.text_redact(line.text)
                step.log.append(LogLine(kind=line.kind, text=text))

    def stands_set(self, buildId: str, stands: list[str]) -> None:
        """Record what now exists because of a build.

        Args:
            buildId: The build's identifier.
            stands: Plain sentences, replacing the ones recorded before.

        Example:
            >>> JobStore(Redactor()).stands_set("nope", ["A clone is at /w/pl-x."])
        """
        with self._lock:
            build: Build | None = self._builds.get(buildId)
            if build is not None:
                build.stands = [self._redactor.text_redact(stand) for stand in stands]

    def build_end(
        self, buildId: str, isDone: bool, message: str, stands: list[str], result: Result | None
    ) -> None:
        """Mark a build as done or failed.

        Args:
            buildId: The build's identifier.
            isDone: True for ``done``, False for ``failed``.
            message: How it ended, in one sentence.
            stands: What now exists because of it.
            result: What it made, for a build that is done.

        Example:
            >>> JobStore(Redactor()).build_end("nope", True, "Built.", [], None)
        """
        with self._lock:
            build: Build | None = self._builds.get(buildId)
            if build is not None:
                build.state = "done" if isDone else "failed"
                build.endedAt = time_stamp()
                build.message = self._redactor.text_redact(message)
                build.stands = [self._redactor.text_redact(stand) for stand in stands]
                build.result = result

    def _step_find(self, buildId: str, key: str) -> Step | None:
        """Find a step of a build. The caller holds the lock.

        Args:
            buildId: The build's identifier.
            key: The step's key.

        Returns:
            The stored step itself, or ``None`` if the build or step is unknown.
        """
        build: Build | None = self._builds.get(buildId)
        if build is None:
            return None
        return next((step for step in build.steps if step.key == key), None)
