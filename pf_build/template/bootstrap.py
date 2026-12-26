"""The contract of the template's ``bootstrap.py``: its flags and its dry-run output.

``bootstrap.py`` is run in the root of a copy of the template. With
``--dry-run`` it prints three header lines (``plugin``, ``command``,
``title``), a blank line, one line per file change, a blank line and a closing
sentence, and changes nothing. It exits 2 when the names cannot be used, with
one problem per line on standard error, each prefixed ``bootstrap: ``.

Key components:
    - bootstrapArgv_build: the argv for a spec.
    - dryRun_parse: a dry run's output as a ``DryRun``.
    - name_checkIsSafe: whether a plugin name can be a directory and repository name.

Typical usage:
    argv = bootstrapArgv_build("python3", spec, isDryRun=True)
    result = runner.command_run(argv, cwd=templateDirectory)
    dryRun = dryRun_parse(result)

Dependencies:
    python-chrisapp-template's ``bootstrap.py`` as of December 2026.
"""

from __future__ import annotations

import re

from pf_build.models import CommandResult, DryRun, PlanAction, Spec

BOOTSTRAP_SCRIPT: str = "bootstrap.py"
PROBLEM_PREFIX: str = "bootstrap: "
ACTION_VERBS: frozenset[str] = frozenset({"remove", "rewrite", "move", "write"})
HEADER_PLUGIN: str = "plugin"
HEADER_COMMAND: str = "command"
HEADER_TITLE: str = "title"
# The same characters bootstrap accepts, but anchored at the true end of the
# string: bootstrap's own pattern lets a trailing newline through.
NAME_PATTERN: re.Pattern[str] = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
NAME_PROBLEM: str = 'plugin name "{name}" may hold only letters, digits, . _ -'


def name_checkIsSafe(name: str) -> bool:
    r"""Say whether a plugin name can be a directory name and a repository name.

    Args:
        name: The plugin name from a spec.

    Returns:
        True when it holds only letters, digits, ``.``, ``_`` and ``-`` and
        starts with a letter or digit, so it cannot leave the work directory.

    Example:
        >>> name_checkIsSafe("pl-brain_volume"), name_checkIsSafe("../x"), name_checkIsSafe("x\n")
        (True, False, False)
    """
    return NAME_PATTERN.fullmatch(name) is not None


def bootstrapArgv_build(python: str, spec: Spec, isDryRun: bool) -> list[str]:
    """Build the argv that runs ``bootstrap.py`` for a spec.

    Every value is joined to its flag with ``=``, so a value that starts with
    ``--`` is still read as a value.

    Args:
        python: The interpreter to run it with.
        spec: The facts of the plugin. ``package`` and ``title`` are left to
            bootstrap's defaults when ``None``.
        isDryRun: Add ``--dry-run``, so that nothing is changed.

    Returns:
        The argv, to be run in the root of a copy of the template.

    Example:
        >>> spec = Spec(name="pl-x", title="X", description="Does x", owner="FNNDSC",
        ...     email="dev@example.org", target="local")
        >>> bootstrapArgv_build("python3", spec, isDryRun=True)[2:]
        ['--name=pl-x', '--title=X', '--description=Does x', '--organization=FNNDSC', \
'--email=dev@example.org', '--dry-run']
    """
    argv: list[str] = [python, BOOTSTRAP_SCRIPT, f"--name={spec.name}"]
    if spec.package is not None:
        argv.append(f"--package={spec.package}")
    if spec.title is not None:
        argv.append(f"--title={spec.title}")
    argv.extend(
        [
            f"--description={spec.description}",
            f"--organization={spec.owner}",
            f"--email={spec.email}",
        ]
    )
    if isDryRun:
        argv.append("--dry-run")
    return argv


def _problems_parse(result: CommandResult) -> list[str]:
    """Collect what bootstrap refused from a failed run.

    Args:
        result: A run that did not exit 0.

    Returns:
        Its standard-error lines without the ``bootstrap: `` prefix; if it
        wrote none, one sentence giving the exit code.
    """
    problems: list[str] = [
        line.strip().removeprefix(PROBLEM_PREFIX)
        for line in result.stderr.splitlines()
        if line.strip()
    ]
    return problems or [f"bootstrap exited {result.exitCode} without saying why"]


def dryRun_parse(result: CommandResult) -> DryRun:
    r"""Parse the output of ``bootstrap.py --dry-run``.

    Args:
        result: The finished dry run.

    Returns:
        The resolved names and the file changes; or, if bootstrap refused, its
        problems and empty names.

    Example:
        >>> stdout = "\n".join(["plugin   FNNDSC/pl-x", "command  x", "title    Brain volume", "",
        ...     "remove   docs", "move     plname/plname.py -> x/x.py", "",
        ...     "Dry run: nothing was changed."])
        >>> dryRun = dryRun_parse(CommandResult(exitCode=0, stdout=stdout, stderr=""))
        >>> dryRun.name, dryRun.package, dryRun.title
        ('pl-x', 'x', 'Brain volume')
        >>> [(action.verb, action.detail) for action in dryRun.actions]
        [('remove', 'docs'), ('move', 'plname/plname.py -> x/x.py')]
        >>> refused = CommandResult(exitCode=2, stdout="", stderr="bootstrap: email is wrong\n")
        >>> dryRun_parse(refused).problems
        ['email is wrong']
    """
    if not result.isOk:
        return DryRun(problems=_problems_parse(result), name="", package="", title="", actions=[])
    headers: dict[str, str] = {}
    actions: list[PlanAction] = []
    for line in result.stdout.splitlines():
        word, _, rest = line.partition(" ")
        detail: str = rest.strip()
        if word in ACTION_VERBS and detail:
            actions.append(PlanAction(verb=word, detail=detail))
        elif word in (HEADER_PLUGIN, HEADER_COMMAND, HEADER_TITLE) and not actions:
            headers.setdefault(word, detail)
    return DryRun(
        problems=[],
        name=headers.get(HEADER_PLUGIN, "").rpartition("/")[2],
        package=headers.get(HEADER_COMMAND, ""),
        title=headers.get(HEADER_TITLE, ""),
        actions=actions,
    )
