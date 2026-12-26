"""Work out what a build would do, without doing any of it.

A plan is a bootstrap dry run in the cached template clone, a check that the
installed uv can read the template's lockfile, and a check that the destination
is free. The first step of every build makes the same plan
again, so nothing is created when the names are unusable.

Key components:
    - plan_make: the plan for a spec.
    - consequences_list: what a build will do to the world, in plain sentences.

Typical usage:
    plan = plan_make(spec, workshop)
    if not plan.valid:
        print(plan.problems)

Dependencies:
    A ``Workshop``. Reads from GitHub (does the repository exist) and from the
    template's remote (refreshing the cached clone); writes nothing else.
"""

from __future__ import annotations

from pathlib import Path

from pf_build.build.workshop import Workshop
from pf_build.github.client import GithubError
from pf_build.models import DryRun, LineSink, LogLine, Plan, Spec, TemplateState
from pf_build.template.bootstrap import NAME_PROBLEM, name_checkIsSafe

NO_CREDENTIAL: str = (
    "no GitHub credential: set GH_TOKEN or GITHUB_TOKEN, or run 'gh auth login'; "
    "without one only the local target can be used"
)
HTTP_NOT_FOUND: int = 404


def consequences_list(spec: Spec, workshop: Workshop) -> list[str]:
    """Say what a build of a spec will do to the world.

    Args:
        spec: A spec whose names are known to be usable.
        workshop: Supplies the work directory and the identity.

    Returns:
        Plain sentences, in the order the build acts.

    Example:
        >>> consequences_list(spec, workshop)  # doctest: +SKIP
        ['Copies the template to /home/u/pf_build/pl-x and starts a new git repository there.',
         'Installs the plugin's development tools there with uv and makes one commit.',
         'Sends nothing to GitHub.']
    """
    clonePath: Path = workshop.clonePath_derive(spec)
    if spec.target == "local":
        return [
            f"Copies the template to {clonePath} and starts a new git repository there.",
            "Installs the plugin's development tools there with uv and makes one commit.",
            "Sends nothing to GitHub.",
        ]
    login: str = workshop.identity.login if workshop.identity is not None else "you"
    return [
        f"Creates the {spec.visibility} repository {spec.owner}/{spec.name} on GitHub as {login}.",
        f"Clones it to {clonePath}.",
        "Installs the plugin's development tools there with uv and makes one commit.",
        "Pushes one commit to its main branch.",
    ]


def _github_inspect(spec: Spec, workshop: Workshop, sink: LineSink | None) -> list[str]:
    """Find what stops a repository from being created on GitHub.

    Args:
        spec: A spec for the ``github`` target, with usable names.
        workshop: Supplies the credential, the identity and the client.
        sink: Receives a note of the question put to GitHub.

    Returns:
        One sentence per obstacle. Only a 404 counts as a free name: any other
        answer is an obstacle.
    """
    slug: str = f"{spec.owner}/{spec.name}"
    if workshop.github is None:
        return [NO_CREDENTIAL]
    if workshop.identity is None:
        return [f"GitHub did not accept the credential: {workshop.identityProblem}"]
    if sink is not None:
        sink(LogLine(kind="note", text=f"GET /repos/{slug} (expecting {HTTP_NOT_FOUND})"))
    try:
        isTaken: bool = workshop.github.repo_checkExists(spec.owner, spec.name)
    except GithubError as error:
        return [f"GitHub could not say whether {slug} is free: {error}"]
    return [f"repository {slug} already exists on GitHub"] if isTaken else []


def _destination_inspect(spec: Spec, workshop: Workshop, sink: LineSink | None) -> list[str]:
    """Find what stops a build from using its destination.

    Args:
        spec: A spec with usable names.
        workshop: Supplies the work directory and GitHub.
        sink: Receives notes of what was asked.

    Returns:
        One sentence per obstacle; empty when the destination is free.
    """
    problems: list[str] = []
    clonePath: Path = workshop.clonePath_derive(spec)
    if clonePath.exists() or clonePath.is_symlink():
        problems.append(f"{clonePath} already exists")
    if spec.target == "github":
        problems.extend(_github_inspect(spec, workshop, sink))
    return problems


def _plan_refuse(spec: Spec, problems: list[str], templateCommit: str = "") -> Plan:
    """Build the plan for a spec that cannot be built.

    Args:
        spec: The spec, whose own values stand in for the resolved names.
        problems: Why it cannot be built.
        templateCommit: The cached template's commit, if it is known.

    Returns:
        A plan with ``valid`` false and no actions or consequences.
    """
    return Plan(
        valid=False,
        problems=problems,
        name=spec.name,
        package=spec.package or "",
        title=spec.title or spec.name,
        destination="",
        actions=[],
        templateCommit=templateCommit,
        consequences=[],
    )


def plan_make(spec: Spec, workshop: Workshop, sink: LineSink | None = None) -> Plan:
    """Work out what a build of a spec would do.

    Args:
        spec: The facts of the plugin.
        workshop: What the plan works with.
        sink: Receives the commands run and notes of what was asked.

    Returns:
        The plan. ``valid`` is false, with the reasons in ``problems``, when a
        tool is missing, the template cannot be had, bootstrap refuses the
        names, uv cannot read the template's lockfile, or the destination is
        taken.

    Example:
        >>> plan_make(spec, workshop).valid  # doctest: +SKIP
        True
    """
    if workshop.toolsMissing:
        return _plan_refuse(
            spec, [f"{name} was not found on PATH" for name in workshop.toolsMissing]
        )
    state: TemplateState = workshop.cache.template_refresh(sink)
    if not state.isUsable:
        return _plan_refuse(spec, [state.problem])
    dryRun: DryRun = workshop.cache.dryRun_run(spec, workshop.python, sink)
    problems: list[str] = list(dryRun.problems)
    isSafe: bool = name_checkIsSafe(spec.name)
    if not isSafe and not problems:
        problems.append(NAME_PROBLEM.format(name=spec.name))
    lockProblem: str = workshop.cache.lockfile_check(workshop.uvVersion, sink)
    if lockProblem:
        problems.append(lockProblem)
    if problems:
        return _plan_refuse(spec, problems, state.commit)
    problems = _destination_inspect(spec, workshop, sink)
    return Plan(
        valid=not problems,
        problems=problems,
        name=dryRun.name,
        package=dryRun.package,
        title=dryRun.title,
        destination=workshop.destination_derive(spec),
        actions=dryRun.actions,
        templateCommit=state.commit,
        consequences=consequences_list(spec, workshop) if not problems else [],
    )
