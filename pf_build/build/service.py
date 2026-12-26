"""What the HTTP routes call: the station, plans and builds.

Key components:
    - BuildService: survey the machine, plan a spec, start and read builds.
    - service_make: a service wired to the real machine and the real GitHub.
    - credential_seek: find the credential, unredacted, every time.
    - thread_launch: run a build in a background thread.

Typical usage:
    service = service_make(Settings())
    plan = service.plan_make(spec)
    if plan.valid:
        build = service.build_start(spec)

Dependencies:
    Everything else in the package. A test builds a ``BuildService`` with a
    fake GitHub client, a fixed credential and a launcher that runs the build
    before returning.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from pf_build import __version__
from pf_build.build.plan import NO_CREDENTIAL, plan_make
from pf_build.build.runner import build_run
from pf_build.build.steps import BuildContext, steps_select
from pf_build.build.store import JobStore
from pf_build.build.workshop import Workshop
from pf_build.github.client import GithubApi, GithubClient, GithubError
from pf_build.github.credential import credential_find
from pf_build.host.command import CommandRunner, HostRunner, Redactor
from pf_build.host.tools import python_find, tools_survey
from pf_build.models import (
    Build,
    Credential,
    Identity,
    IdentityLookup,
    LogLine,
    Plan,
    Settings,
    Spec,
    Station,
    Step,
    Target,
    Tool,
)
from pf_build.template.cache import TemplateCache

IDENTITY_FRESH_SECONDS: float = 300.0

Work = Callable[[], None]
Launcher = Callable[[Work], None]
CredentialFinder = Callable[[], Credential]
GithubMaker = Callable[[str], GithubApi]


def thread_launch(work: Work) -> None:
    """Run a piece of work in a background thread and return at once.

    Args:
        work: The work, such as one build.

    Example:
        >>> done = threading.Event()
        >>> thread_launch(done.set)
        >>> done.wait(5)
        True
    """
    threading.Thread(target=work, daemon=True).start()


def _line_discard(line: LogLine) -> None:
    """Drop a log line; the sink of a context no step has started in.

    Args:
        line: The line to drop.
    """
    del line


@dataclass(frozen=True)
class _IdentityCached:
    """An identity, remembered for a while so GitHub is not asked on every request.

    Attributes:
        token: The token it belongs to.
        identity: The identity GitHub gave.
        at: When it was given, on the monotonic clock.
    """

    token: str
    identity: Identity
    at: float


class BuildService:
    """Surveys the machine, plans specs, and starts and reads builds.

    Attributes:
        settings: The service's settings.
        store: The builds of this process.

    Example:
        >>> service = service_make(Settings())  # doctest: +SKIP
        >>> service.station_survey().template  # doctest: +SKIP
        'FNNDSC/python-chrisapp-template'
    """

    settings: Settings
    store: JobStore

    def __init__(
        self,
        settings: Settings,
        runner: CommandRunner,
        redactor: Redactor,
        credentialFind: CredentialFinder,
        githubMake: GithubMaker,
        launch: Launcher = thread_launch,
    ) -> None:
        """Wire the service to the machine and to GitHub.

        Args:
            settings: The service's settings.
            runner: Runs commands; must redact with ``redactor``.
            redactor: Is told the token as soon as it is found.
            credentialFind: Finds the GitHub credential, each time it is needed.
            githubMake: Makes a GitHub client from a token.
            launch: Starts a build's work; the default uses a background thread.
        """
        self.settings = settings
        self.store = JobStore(redactor)
        self._runner: CommandRunner = runner
        self._redactor: Redactor = redactor
        self._credentialFind: CredentialFinder = credentialFind
        self._githubMake: GithubMaker = githubMake
        self._launch: Launcher = launch
        self._cache: TemplateCache = TemplateCache(settings, runner)
        self._identityCached: _IdentityCached | None = None

    def workshop_open(self) -> Workshop:
        """Gather what one plan or one build works with, as the machine is now.

        Returns:
            The workshop: tools found, the credential, and whose it is.

        Example:
            >>> service.workshop_open().toolsMissing  # doctest: +SKIP
            []
        """
        credential: Credential = self._credentialFind()
        self._redactor.secret_add(credential.token)
        github: GithubApi | None = (
            self._githubMake(credential.token) if credential.isPresent else None
        )
        lookup: IdentityLookup = self._identity_lookup(credential, github)
        return Workshop(
            settings=self.settings,
            runner=self._runner,
            cache=self._cache,
            tools=tools_survey(self._runner),
            python=python_find(self._runner).command,
            credential=credential,
            github=github,
            identity=lookup.identity,
            identityProblem=lookup.problem,
        )

    def station_survey(self) -> Station:
        """Report what this machine can do right now.

        Returns:
            The station: tools, credential, identity, usable targets, and a
            note for everything that is unavailable. Once the template is
            cached, an installed uv that cannot read its lockfile removes
            every target.

        Example:
            >>> service.station_survey().targets  # doctest: +SKIP
            ['github', 'local']
        """
        workshop: Workshop = self.workshop_open()
        tools: list[Tool] = workshop.tools
        notes: list[str] = [f"{name} was not found on PATH." for name in workshop.toolsMissing]
        if not workshop.credential.isPresent:
            notes.append(NO_CREDENTIAL[0].upper() + NO_CREDENTIAL[1:] + ".")
        elif workshop.identity is None:
            notes.append(f"GitHub did not accept the credential: {workshop.identityProblem}.")
        lockProblem: str = ""
        if not workshop.toolsMissing and self._cache.hasLockfile:
            lockProblem = self._cache.lockfile_check(workshop.uvVersion)
        if lockProblem:
            notes.append(lockProblem[0].upper() + lockProblem[1:] + ".")
        targets: list[Target] = []
        if not workshop.toolsMissing and not lockProblem:
            if workshop.identity is not None:
                targets.append("github")
            targets.append("local")
        return Station(
            version=__version__,
            template=self.settings.templateName,
            workDir=str(self.settings.workDir),
            tools=tools,
            credential=workshop.credential.source,
            identity=workshop.identity,
            targets=targets,
            notes=notes,
        )

    def plan_make(self, spec: Spec) -> Plan:
        """Work out what a build of a spec would do.

        Args:
            spec: The facts of the plugin.

        Returns:
            The plan; ``valid`` is false, with reasons, if it cannot be built.

        Example:
            >>> service.plan_make(spec).valid  # doctest: +SKIP
            True
        """
        return plan_make(spec, self.workshop_open())

    def build_start(self, spec: Spec) -> Build:
        """Start a build of a spec in the background.

        Args:
            spec: The facts of the plugin.

        Returns:
            The build as it starts: running, every step pending.

        Raises:
            DestinationBusyError: If a build for the same destination is running.

        Example:
            >>> service.build_start(spec).state  # doctest: +SKIP
            'running'
        """
        workshop: Workshop = self.workshop_open()
        steps: list[Step] = [
            Step(key=step.key, title=step.title) for step in steps_select(spec.target)
        ]
        destination: str = str(workshop.clonePath_derive(spec))
        build: Build = self.store.build_create(spec, steps, destination)
        context: BuildContext = BuildContext(spec=spec, workshop=workshop, sink=_line_discard)
        self._launch(lambda: build_run(build.id, context, self.store))
        return build

    def _identity_lookup(self, credential: Credential, github: GithubApi | None) -> IdentityLookup:
        """Ask GitHub whose credential this is, at most once every few minutes.

        Args:
            credential: The credential; may be absent.
            github: A client for it; ``None`` when it is absent.

        Returns:
            The identity, or the reason GitHub gave none. A failure is not
            remembered, so the next request asks again.
        """
        if github is None:
            return IdentityLookup(identity=None, problem="")
        cached: _IdentityCached | None = self._identityCached
        isFresh: bool = (
            cached is not None
            and cached.token == credential.token
            and time.monotonic() - cached.at < IDENTITY_FRESH_SECONDS
        )
        if cached is not None and isFresh:
            return IdentityLookup(identity=cached.identity, problem="")
        try:
            identity: Identity = github.identity_get()
        except GithubError as error:
            return IdentityLookup(identity=None, problem=self._redactor.text_redact(str(error)))
        self._identityCached = _IdentityCached(credential.token, identity, time.monotonic())
        return IdentityLookup(identity=identity, problem="")


def credential_seek() -> Credential:
    """Find the developer's GitHub credential, with a runner that redacts nothing.

    The service's own runner blanks the token out of everything it reports,
    once it knows it. Asked for the token a second time, it would hand back
    the blank. So the credential is always looked up through a runner of its
    own, which has no sink and whose output goes nowhere but into the
    ``Credential``.

    Returns:
        The credential from the environment or from ``gh``, or none.

    Example:
        >>> credential_seek().source in ("environment", "gh", "none")
        True
    """
    return credential_find(os.environ, HostRunner(Redactor()))


def service_make(settings: Settings) -> BuildService:
    """Make a service wired to the real machine and the real GitHub.

    Args:
        settings: The service's settings.

    Returns:
        The service. Nothing is run or asked until it is used.

    Example:
        >>> service_make(Settings(port=8000)).settings.port
        8000
    """
    redactor: Redactor = Redactor()
    runner: HostRunner = HostRunner(redactor)
    return BuildService(
        settings=settings,
        runner=runner,
        redactor=redactor,
        credentialFind=credential_seek,
        githubMake=lambda token: GithubClient(token, settings.templateOwner, settings.templateRepo),
        launch=thread_launch,
    )
