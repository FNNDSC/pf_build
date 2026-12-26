"""Run the steps of one build, in order, and record how each went.

A failed step stops the build: later steps stay pending, and nothing that was
made is deleted. The build's ``stands`` say what now exists.

Key components:
    - build_run: run one build to its end.
    - result_build: what a finished build made, and what to run next.

Typical usage:
    build = store.build_create(spec, steps, destination)
    build_run(build.id, context, store)

Dependencies:
    A ``JobStore`` and a ``BuildContext``. Meant to run in a background thread.
"""

from __future__ import annotations

import shlex

from pf_build.build.steps import LOCAL_BRANCH, BuildContext, StepError, StepSpec, steps_select
from pf_build.build.store import JobStore
from pf_build.models import GITHUB_WEB, Result, Spec


def result_build(context: BuildContext) -> Result:
    """Describe what a finished build made, and what a developer runs next.

    Args:
        context: The context of a build whose every step is done.

    Returns:
        The result. For the local target ``next`` also says how to add a
        remote and push.

    Example:
        >>> result_build(context).next[0]  # doctest: +SKIP
        'cd /home/u/pf_build/pl-x'
    """
    spec: Spec = context.spec
    nextLines: list[str] = [
        f"cd {shlex.quote(str(context.clonePath))}",
        "uv sync --extra dev",
        "uv run pytest",
    ]
    if spec.target == "local":
        remote: str = f"{GITHUB_WEB}/{spec.owner}/{spec.name}.git"
        nextLines.append(f"git remote add origin {shlex.quote(remote)}")
        nextLines.append(f"git push -u origin {LOCAL_BRANCH}")
    return Result(
        repoUrl=context.repo.htmlUrl if context.repo is not None else None,
        clonePath=str(context.clonePath),
        package=context.plan.package if context.plan is not None else "",
        commit=context.commit,
        templateCommit=context.plan.templateCommit if context.plan is not None else "",
        next=nextLines,
    )


def _step_run(buildId: str, step: StepSpec, context: BuildContext, store: JobStore) -> str:
    """Run one step and record how it went.

    Args:
        buildId: The build's identifier in the store.
        step: The step to run.
        context: The build's context; its sink is pointed at this step's log.
        store: Receives the step's state, log and the build's stands.

    Returns:
        Empty if the step is done; otherwise why it failed.
    """
    context.sink = lambda line: store.line_append(buildId, step.key, line)
    store.step_begin(buildId, step.key)
    failure: str = ""
    message: str = ""
    try:
        message = step.action(context)
    except StepError as error:
        failure = str(error) or "the step failed"
    except Exception as error:
        # A build must never be left "running" by a bug in a step.
        failure = f"unexpected {type(error).__name__}: {error}"
    store.step_end(buildId, step.key, isDone=not failure, message=failure or message)
    store.stands_set(buildId, context.stands)
    return failure


def build_run(buildId: str, context: BuildContext, store: JobStore) -> None:
    """Run one build to its end.

    Args:
        buildId: The build's identifier in the store.
        context: The build's context, fresh.
        store: Receives every change of state.

    Example:
        >>> build_run(build.id, context, store)  # doctest: +SKIP
    """
    for step in steps_select(context.spec.target):
        failure: str = _step_run(buildId, step, context, store)
        if failure:
            store.build_end(
                buildId,
                isDone=False,
                message=f'Stopped at "{step.title}": {failure}',
                stands=context.stands,
                result=None,
            )
            return
    result: Result = result_build(context)
    where: str = result.repoUrl or result.clonePath
    store.build_end(
        buildId,
        isDone=True,
        message=f"Built {context.spec.name} at {where}.",
        stands=context.stands,
        result=result,
    )
