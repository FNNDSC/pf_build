"""Everything a plan or a build works with, gathered once at its start.

Key components:
    - Workshop: settings, the command runner, the template cache, the tools
      found, the credential, the GitHub client and the identity.

Typical usage:
    workshop = service.workshop_open()
    plan = plan_make(spec, workshop)

Dependencies:
    The ``host``, ``github`` and ``template`` packages.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pf_build.github.client import GithubApi
from pf_build.host.command import CommandRunner
from pf_build.models import GITHUB_WEB, Credential, Identity, Settings, Spec, Tool
from pf_build.template.cache import TemplateCache


@dataclass(frozen=True)
class Workshop:
    """What one plan or one build works with.

    Attributes:
        settings: The service's settings.
        runner: Runs commands.
        cache: The cached template clone.
        tools: git, python3 and uv, as found when the workshop was opened.
        python: The interpreter that runs bootstrap.
        credential: The GitHub credential, possibly absent.
        github: A client for that credential; ``None`` without one.
        identity: Whose credential it is; ``None`` without a working one.
        identityProblem: Why GitHub did not accept the credential; empty otherwise.

    Example:
        >>> workshop.clonePath_derive(spec)  # doctest: +SKIP
        PosixPath('/home/u/pf_build/pl-x')
    """

    settings: Settings
    runner: CommandRunner
    cache: TemplateCache
    tools: list[Tool]
    python: str
    credential: Credential
    github: GithubApi | None
    identity: Identity | None
    identityProblem: str

    @property
    def toolsMissing(self) -> list[str]:
        """Names of the tools that were not found."""
        return [tool.name for tool in self.tools if not tool.found]

    @property
    def uvVersion(self) -> str:
        """Version of the uv that was found; empty if none was."""
        return next((tool.version for tool in self.tools if tool.name == "uv"), "")

    def clonePath_derive(self, spec: Spec) -> Path:
        """Work out where a spec's plugin lands on this machine.

        Args:
            spec: The spec; its name must already be known to be safe.

        Returns:
            ``<workDir>/<name>``.

        Example:
            >>> workshop.clonePath_derive(spec).name  # doctest: +SKIP
            'pl-x'
        """
        return self.settings.workDir / spec.name

    def destination_derive(self, spec: Spec) -> str:
        """Work out what a build of a spec makes: a repository URL or a path.

        Args:
            spec: The spec; its name must already be known to be safe.

        Returns:
            For the ``github`` target the repository's https URL, otherwise
            the local path.

        Example:
            >>> workshop.destination_derive(spec)  # doctest: +SKIP
            'https://github.com/FNNDSC/pl-x'
        """
        if spec.target == "github":
            return f"{GITHUB_WEB}/{spec.owner}/{spec.name}"
        return str(self.clonePath_derive(spec))
