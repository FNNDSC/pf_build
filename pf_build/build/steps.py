"""The steps of a build, declared as data: one list per target.

Each step is a key, a title and an action. An action takes the build's
context, does its work through the context's command runner, records what now
exists in the context's stands, and returns one sentence saying how it went;
it raises ``StepError`` to fail the step and stop the build. Nothing an action
made is ever deleted on failure.

Key components:
    - StepSpec: one step, as data.
    - GITHUB_STEPS, LOCAL_STEPS: the steps of each target, in order.
    - steps_select: the list for a target.
    - BuildContext: what the actions of one build share.
    - StepError: a step failed, with the reason.

Typical usage:
    for step in steps_select(spec.target):
        message = step.action(context)

Dependencies:
    A ``Workshop``; git, python3 and uv on the machine. Only the ``create``
    and ``push`` steps of the ``github`` target write to GitHub.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from pf_build.build.plan import plan_make
from pf_build.build.workshop import Workshop
from pf_build.github.auth import gitArgv_describe, gitAuth_build
from pf_build.github.client import GithubApi, GithubError
from pf_build.models import (
    CommandResult,
    GitAuth,
    LineSink,
    LogLine,
    Plan,
    RepoCreated,
    Spec,
    Target,
)
from pf_build.template.bootstrap import BOOTSTRAP_SCRIPT, bootstrapArgv_build

ARRIVAL_ATTEMPTS: int = 30
ARRIVAL_PAUSE_SECONDS: float = 2.0
LOCAL_BRANCH: str = "main"
FALLBACK_AUTHOR: str = "pf_build"
SHORT_SHA_LENGTH: int = 7
VENV_BIN: str = ".venv/bin"
UV_SYNC: tuple[str, ...] = ("uv", "sync", "--locked", "--extra", "dev")
RUFF_FIX: tuple[str, ...] = ("ruff", "check", "--fix", ".")
RUFF_FORMAT: tuple[str, ...] = ("ruff", "format", ".")


class StepError(Exception):
    """A step failed; the message says why, in a sentence for the developer.

    Example:
        >>> str(StepError("git exited 128: repository not found"))
        'git exited 128: repository not found'
    """


@dataclass
class BuildContext:
    """What the actions of one build share, and what they have made so far.

    Attributes:
        spec: The spec being built.
        workshop: Settings, runner, template cache, credential and GitHub.
        sink: Receives the log lines of the step that is running.
        plan: The plan the ``check`` step made; ``None`` before it.
        repo: The repository the ``create`` step made; ``None`` before it and
            for the local target.
        commit: Sha of the commit the ``commit`` step made; empty before it.
        repositoryStand: What exists on GitHub because of this build, as a
            sentence; empty if nothing does.
        cloneStand: What exists on this machine because of this build, as a
            sentence; empty if nothing does.

    Example:
        >>> context = BuildContext(spec=spec, workshop=workshop, sink=print)  # doctest: +SKIP
        >>> context.stands  # doctest: +SKIP
        []
    """

    spec: Spec
    workshop: Workshop
    sink: LineSink
    plan: Plan | None = None
    repo: RepoCreated | None = None
    commit: str = ""
    repositoryStand: str = ""
    cloneStand: str = ""

    @property
    def clonePath(self) -> Path:
        """Directory of the plugin on this machine."""
        return self.workshop.clonePath_derive(self.spec)

    @property
    def slug(self) -> str:
        """The repository as ``owner/name``."""
        return f"{self.spec.owner}/{self.spec.name}"

    @property
    def stands(self) -> list[str]:
        """What now exists because of this build, one sentence each."""
        return [stand for stand in (self.repositoryStand, self.cloneStand) if stand]

    def note_add(self, text: str) -> None:
        """Add a remark of pf_build's own to the running step's log.

        Args:
            text: The remark, one line.

        Example:
            >>> context.note_add("POST /repos/OWNER/TEMPLATE/generate")  # doctest: +SKIP
        """
        self.sink(LogLine(kind="note", text=text))

    def command_require(
        self,
        argv: list[str],
        cwd: Path | None = None,
        extraEnv: Mapping[str, str] | None = None,
        label: str | None = None,
    ) -> CommandResult:
        """Run a command, logging it, and fail the step unless it exits 0.

        Args:
            argv: The command and its arguments.
            cwd: Directory to run in; the clone if omitted.
            extraEnv: Variables added to the child's environment.
            label: What the log shows instead of the argv.

        Returns:
            The finished command.

        Raises:
            StepError: If the command exits non-zero or cannot be started.

        Example:
            >>> context.command_require(["git", "status", "--short"]).stdout  # doctest: +SKIP
            ''
        """
        result: CommandResult = self.workshop.runner.command_run(
            argv, cwd=cwd or self.clonePath, extraEnv=extraEnv, sink=self.sink, label=label
        )
        if not result.isOk:
            lines: list[str] = result.stderr.strip().splitlines()
            reason: str = f": {lines[-1]}" if lines else ""
            raise StepError(f"{argv[0]} exited {result.exitCode}{reason}")
        return result


StepAction = Callable[[BuildContext], str]


@dataclass(frozen=True)
class StepSpec:
    """One step of a build, as data.

    Attributes:
        key: Stable name of the step, part of the HTTP contract.
        title: A few words for a person, in sentence case.
        action: Does the step; returns how it went, raises ``StepError`` to fail.

    Example:
        >>> [step.key for step in LOCAL_STEPS]
        ['check', 'clone', 'bootstrap', 'lint', 'commit']
    """

    key: str
    title: str
    action: StepAction


def _github_require(context: BuildContext) -> GithubApi:
    """Give the GitHub client, or fail the step if there is no credential.

    Args:
        context: The build's context.

    Returns:
        The client.

    Raises:
        StepError: If there is no GitHub credential.
    """
    if context.workshop.github is None:
        raise StepError("there is no GitHub credential")
    return context.workshop.github


def _gitAuth_require(context: BuildContext) -> GitAuth:
    """Give the git options that carry the token, or fail the step without one.

    Args:
        context: The build's context.

    Returns:
        Options and environment for one authenticated git command.

    Raises:
        StepError: If there is no GitHub credential.
    """
    if not context.workshop.credential.isPresent:
        raise StepError("there is no GitHub credential")
    return gitAuth_build(context.workshop.credential.token)


def _names_check(context: BuildContext) -> str:
    """Make the plan again: a bootstrap dry run, and the destination is free.

    Args:
        context: The build's context; receives the plan.

    Returns:
        A sentence naming the destination and the template's commit.

    Raises:
        StepError: If the plan is not valid; the message lists its problems.
    """
    plan: Plan = plan_make(context.spec, context.workshop, context.sink)
    if not plan.valid:
        raise StepError("; ".join(plan.problems))
    context.plan = plan
    return (
        f"{plan.destination} is free; the template is at {plan.templateCommit[:SHORT_SHA_LENGTH]}."
    )


def _templateArrival_await(context: BuildContext, github: GithubApi) -> None:
    """Wait until the new repository's default branch holds the template's files.

    GitHub answers the generate call at once and copies the files afterwards.

    Args:
        context: The build's context.
        github: The client to ask.

    Raises:
        StepError: If GitHub answers with an error, or the files have not
            arrived after ``ARRIVAL_ATTEMPTS`` tries.
    """
    spec: Spec = context.spec
    context.note_add(f"GET /repos/{context.slug}/contents/{BOOTSTRAP_SCRIPT} until it is there")
    for attempt in range(ARRIVAL_ATTEMPTS):
        if attempt:
            time.sleep(ARRIVAL_PAUSE_SECONDS)
        try:
            if github.file_checkExists(spec.owner, spec.name, BOOTSTRAP_SCRIPT):
                return
        except GithubError as error:
            raise StepError(
                f"GitHub could not say whether the template has arrived: {error}"
            ) from error
    waited: float = ARRIVAL_ATTEMPTS * ARRIVAL_PAUSE_SECONDS
    raise StepError(f"the template's files had not arrived in {context.slug} after {waited:.0f} s")


def _repository_create(context: BuildContext) -> str:
    """Create the repository on GitHub from the template, and wait for its files.

    Args:
        context: The build's context; receives the repository.

    Returns:
        A sentence giving the repository's URL.

    Raises:
        StepError: If GitHub refuses, or the template's files do not arrive.
    """
    github: GithubApi = _github_require(context)
    spec: Spec = context.spec
    context.note_add(
        f"POST /repos/{context.workshop.settings.templateName}/generate "
        f"(owner {spec.owner}, name {spec.name}, {spec.visibility})"
    )
    try:
        repo: RepoCreated = github.repo_generate(
            spec.owner, spec.name, spec.description, spec.visibility == "private"
        )
    except GithubError as error:
        raise StepError(f"GitHub did not create {context.slug}: {error}") from error
    context.repo = repo
    context.repositoryStand = (
        f"Repository {context.slug} exists on GitHub; "
        "the template's files may not have arrived in it."
    )
    _templateArrival_await(context, github)
    context.repositoryStand = (
        f"Repository {context.slug} exists on GitHub and holds the unmodified template."
    )
    return f"Created {repo.htmlUrl}."


def _repository_clone(context: BuildContext) -> str:
    """Clone the new repository into the work directory.

    Args:
        context: The build's context.

    Returns:
        A sentence giving the clone's path.

    Raises:
        StepError: If there is no repository to clone, or git fails.
    """
    if context.repo is None:
        raise StepError("there is no repository to clone")
    auth: GitAuth = _gitAuth_require(context)
    workDir: Path = context.workshop.settings.workDir
    workDir.mkdir(parents=True, exist_ok=True)
    argv: list[str] = [
        "git",
        *auth.arguments,
        "clone",
        context.repo.cloneUrl,
        str(context.clonePath),
    ]
    context.command_require(
        argv, cwd=workDir, extraEnv=auth.environment, label=gitArgv_describe(argv)
    )
    context.cloneStand = f"A clone is at {context.clonePath}, holding the unmodified template."
    return f"Cloned to {context.clonePath}."


def _template_copy(context: BuildContext) -> str:
    """Copy the cached template to a new directory and start a git repository there.

    Args:
        context: The build's context.

    Returns:
        A sentence giving the directory's path.

    Raises:
        StepError: If the directory cannot be made, or git fails.
    """
    clonePath: Path = context.clonePath
    context.note_add(f"Copy {context.workshop.cache.path} to {clonePath}, without its .git")
    context.cloneStand = f"A directory is at {clonePath}; it may hold part of the template."
    try:
        context.workshop.cache.template_copy(clonePath)
    except OSError as error:
        if not clonePath.exists():
            context.cloneStand = ""
        raise StepError(f"the template could not be copied to {clonePath}: {error}") from error
    context.cloneStand = f"A directory is at {clonePath}, holding the unmodified template."
    context.command_require(["git", "init", "-b", LOCAL_BRANCH])
    context.cloneStand = (
        f"A new git repository is at {clonePath}, holding the unmodified template, uncommitted."
    )
    return f"Copied to {clonePath}."


def _plugin_bootstrap(context: BuildContext) -> str:
    """Run the template's bootstrap in the clone.

    Args:
        context: The build's context.

    Returns:
        A sentence naming the plugin and its package.

    Raises:
        StepError: If bootstrap refuses or fails.
    """
    argv: list[str] = bootstrapArgv_build(context.workshop.python, context.spec, isDryRun=False)
    context.command_require(argv)
    context.cloneStand = (
        f"A clone is at {context.clonePath}, bootstrapped as {context.spec.name} but not committed."
    )
    package: str = context.plan.package if context.plan is not None else ""
    return f"The template is now {context.spec.name}, package {package}."


def _plugin_lint(context: BuildContext) -> str:
    """Install the plugin's tools with uv, then re-sort and re-wrap with ruff.

    The new names change import order and line lengths; without this the
    generated repository's own lint job fails.

    Args:
        context: The build's context.

    Returns:
        A sentence saying the checks are clean.

    Raises:
        StepError: If uv or ruff fails.
    """
    context.command_require(list(UV_SYNC))
    venvBin: str = str(context.clonePath / VENV_BIN)
    lintEnv: dict[str, str] = {"PATH": venvBin + os.pathsep + os.environ.get("PATH", "")}
    context.command_require(list(RUFF_FIX), extraEnv=lintEnv)
    context.command_require(list(RUFF_FORMAT), extraEnv=lintEnv)
    return "Tools installed in .venv; ruff is clean."


def _authorArguments_build(context: BuildContext) -> list[str]:
    """Decide who the commit is by.

    Args:
        context: The build's context.

    Returns:
        Nothing when the machine's git config names an author; otherwise
        ``-c`` options naming the GitHub login (or ``pf_build``) and the
        spec's email. The machine's git config is never changed.
    """
    runner = context.workshop.runner
    configured: list[CommandResult] = [
        runner.command_run(["git", "config", key], cwd=context.clonePath)
        for key in ("user.name", "user.email")
    ]
    if all(result.isOk and result.stdout.strip() for result in configured):
        return []
    identity = context.workshop.identity
    name: str = identity.login if identity is not None else FALLBACK_AUTHOR
    context.note_add(f"git has no author configured; committing as {name} <{context.spec.email}>")
    return ["-c", f"user.name={name}", "-c", f"user.email={context.spec.email}"]


def _plugin_commit(context: BuildContext) -> str:
    """Commit everything in the clone as the plugin's first commit of its own.

    Args:
        context: The build's context; receives the commit's sha.

    Returns:
        A sentence giving the short sha.

    Raises:
        StepError: If git fails.
    """
    message: str = f"Bootstrap from {context.workshop.settings.templateRepo}"
    context.command_require(["git", "add", "-A"])
    context.command_require(["git", *_authorArguments_build(context), "commit", "-m", message])
    context.commit = context.command_require(["git", "rev-parse", "HEAD"]).stdout.strip()
    context.cloneStand = f"A clone is at {context.clonePath}, with the plugin committed."
    return f"Committed {context.commit[:SHORT_SHA_LENGTH]}."


def _plugin_push(context: BuildContext) -> str:
    """Push the commit to the new repository's default branch.

    Args:
        context: The build's context.

    Returns:
        A sentence naming the branch.

    Raises:
        StepError: If there is no repository to push to, or git fails.
    """
    if context.repo is None:
        raise StepError("there is no repository to push to")
    auth: GitAuth = _gitAuth_require(context)
    branch: str = context.repo.defaultBranch
    argv: list[str] = ["git", *auth.arguments, "push", "origin", f"HEAD:refs/heads/{branch}"]
    context.command_require(argv, extraEnv=auth.environment, label=gitArgv_describe(argv))
    context.repositoryStand = (
        f"Repository {context.slug} exists on GitHub and holds the bootstrapped plugin."
    )
    return f"Pushed to {branch}."


GITHUB_STEPS: tuple[StepSpec, ...] = (
    StepSpec(key="check", title="Check the names", action=_names_check),
    StepSpec(key="create", title="Create the repository", action=_repository_create),
    StepSpec(key="clone", title="Clone the repository", action=_repository_clone),
    StepSpec(key="bootstrap", title="Run bootstrap", action=_plugin_bootstrap),
    StepSpec(key="lint", title="Install and lint", action=_plugin_lint),
    StepSpec(key="commit", title="Commit", action=_plugin_commit),
    StepSpec(key="push", title="Push", action=_plugin_push),
)
LOCAL_STEPS: tuple[StepSpec, ...] = (
    StepSpec(key="check", title="Check the names", action=_names_check),
    StepSpec(key="clone", title="Copy the template", action=_template_copy),
    StepSpec(key="bootstrap", title="Run bootstrap", action=_plugin_bootstrap),
    StepSpec(key="lint", title="Install and lint", action=_plugin_lint),
    StepSpec(key="commit", title="Commit", action=_plugin_commit),
)


def steps_select(target: Target) -> tuple[StepSpec, ...]:
    """Give the steps of a target, in order.

    Args:
        target: ``github`` or ``local``.

    Returns:
        ``GITHUB_STEPS`` or ``LOCAL_STEPS``.

    Example:
        >>> [step.key for step in steps_select("github")]
        ['check', 'create', 'clone', 'bootstrap', 'lint', 'commit', 'push']
    """
    return GITHUB_STEPS if target == "github" else LOCAL_STEPS
