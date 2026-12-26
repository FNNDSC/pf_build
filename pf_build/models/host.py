"""Plain data that stays inside the program.

Key components:
    - CommandResult: how a command ended and what it printed.
    - Credential: a GitHub token and where it came from.
    - PythonChoice: the interpreter that runs the template's bootstrap.
    - DryRun: a bootstrap dry run, parsed.
    - TemplateState: the cached template clone, after a refresh.
    - RepoCreated: the repository GitHub made from the template.
    - IdentityLookup: the answer to "whose credential is this".
    - GitAuth: git arguments and environment that hand git a token.
    - LineSink: where log lines go as they are produced.

Typical usage:
    result = CommandResult(exitCode=0, stdout="ok", stderr="")
    if result.isOk:
        ...

Dependencies:
    Standard library dataclasses; Pydantic for ``RepoCreated``, which is parsed
    from GitHub's JSON, and for the API models that some of these hold.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

from pf_build.models.api import CredentialSource, Identity, LogLine, PlanAction

LineSink = Callable[[LogLine], None]

EXIT_OK: int = 0
EXIT_NOT_FOUND: int = 127
EXIT_TIMEOUT: int = 124


@dataclass(frozen=True)
class CommandResult:
    """How a command ended and what it printed.

    Attributes:
        exitCode: The exit status; 127 if the command could not be started,
            124 if it was killed for running too long.
        stdout: Everything it wrote to standard output, credentials redacted.
        stderr: Everything it wrote to standard error, credentials redacted.

    Example:
        >>> CommandResult(exitCode=0, stdout="ok", stderr="").isOk
        True
    """

    exitCode: int
    stdout: str
    stderr: str

    @property
    def isOk(self) -> bool:
        """True when the command exited 0."""
        return self.exitCode == EXIT_OK


@dataclass(frozen=True)
class Credential:
    """A GitHub token and where it came from.

    The token is left out of the representation, so that it cannot reach a log
    by way of a formatted object.

    Attributes:
        source: ``environment``, ``gh`` or ``none``.
        token: The token; empty when ``source`` is ``none``.

    Example:
        >>> Credential(source="gh", token="secret")
        Credential(source='gh')
    """

    source: CredentialSource
    token: str = field(default="", repr=False)

    @property
    def isPresent(self) -> bool:
        """True when there is a token."""
        return bool(self.token)


@dataclass(frozen=True)
class PythonChoice:
    """The interpreter that runs the template's bootstrap.

    Attributes:
        command: What to run: ``python3``, or the path of pf_build's own interpreter.
        version: Its version, such as ``3.12.3``.

    Example:
        >>> PythonChoice(command="python3", version="3.12.3").command
        'python3'
    """

    command: str
    version: str


@dataclass(frozen=True)
class DryRun:
    """A bootstrap dry run, parsed.

    Attributes:
        problems: What bootstrap refused, without its ``bootstrap: `` prefix;
            empty when the names can be used.
        name: The plugin name bootstrap resolved; empty when it refused.
        package: The package name it resolved; empty when it refused.
        title: The title it resolved; empty when it refused.
        actions: The file changes it would make, in order.

    Example:
        >>> DryRun(problems=[], name="pl-x", package="x", title="X", actions=[]).isValid
        True
    """

    problems: list[str]
    name: str
    package: str
    title: str
    actions: list[PlanAction]

    @property
    def isValid(self) -> bool:
        """True when bootstrap accepted the names."""
        return not self.problems


@dataclass(frozen=True)
class TemplateState:
    """The cached template clone, after an attempt to refresh it.

    Attributes:
        path: Directory of the cached clone.
        commit: Sha of its HEAD; empty if there is no usable clone.
        problem: Why there is no usable clone; empty when there is one.

    Example:
        >>> TemplateState(path=Path("/w/.template"), commit="5d6e7f8", problem="").isUsable
        True
    """

    path: Path
    commit: str
    problem: str

    @property
    def isUsable(self) -> bool:
        """True when the cached clone exists and can be read."""
        return bool(self.commit)


class RepoCreated(BaseModel):
    """The repository GitHub made from the template, as GitHub describes it.

    Attributes:
        htmlUrl: Its page, GitHub's ``html_url``.
        cloneUrl: Its https git URL, GitHub's ``clone_url``.
        defaultBranch: Its default branch, GitHub's ``default_branch``.

    Example:
        >>> RepoCreated.model_validate({"html_url": "https://github.com/a/b",
        ...     "clone_url": "https://github.com/a/b.git", "default_branch": "main"}).defaultBranch
        'main'
    """

    model_config = {"populate_by_name": True}

    htmlUrl: str = Field(validation_alias="html_url")
    cloneUrl: str = Field(validation_alias="clone_url")
    defaultBranch: str = Field(default="main", validation_alias="default_branch")


@dataclass(frozen=True)
class IdentityLookup:
    """The answer to "whose credential is this".

    Attributes:
        identity: The user and their organizations; ``None`` without a
            credential, or when GitHub did not accept it.
        problem: Why there is no identity although there is a credential;
            empty otherwise.

    Example:
        >>> IdentityLookup(identity=None, problem="").identity is None
        True
    """

    identity: Identity | None
    problem: str


@dataclass(frozen=True)
class GitAuth:
    """Git arguments and environment that hand git a token without showing it.

    Attributes:
        arguments: Options to put between ``git`` and its subcommand.
        environment: Variables for the child process; the token is here and
            nowhere else.

    Example:
        >>> GitAuth(arguments=["-c", "credential.helper="], environment={})
        GitAuth(arguments=['-c', 'credential.helper='])
    """

    arguments: list[str]
    environment: dict[str, str] = field(repr=False)
