"""Find the developer's own GitHub credential on this machine.

Key components:
    - credential_find: the token from the environment, else from ``gh``, else none.

Typical usage:
    credential = credential_find(os.environ, runner)
    if credential.isPresent:
        ...

Dependencies:
    A ``CommandRunner`` to ask the ``gh`` command-line tool, if it is installed.
    The token is never logged: ``gh`` is run without a sink.
"""

from __future__ import annotations

from collections.abc import Mapping

from pf_build.host.command import CommandRunner
from pf_build.models import CommandResult, Credential

ENVIRONMENT_VARIABLES: tuple[str, ...] = ("GH_TOKEN", "GITHUB_TOKEN")
GH_TOKEN_ARGV: tuple[str, ...] = ("gh", "auth", "token")


def credential_find(environ: Mapping[str, str], runner: CommandRunner) -> Credential:
    """Find a GitHub token: the environment first, then ``gh auth token``.

    Args:
        environ: The process environment, usually ``os.environ``.
        runner: Runs ``gh auth token`` when the environment has no token.

    Returns:
        The credential with its source; source ``none`` and an empty token if
        neither place has one or ``gh`` is not installed.

    Example:
        >>> from pf_build.host.command import HostRunner, Redactor
        >>> credential_find({"GH_TOKEN": " abc "}, HostRunner(Redactor()))
        Credential(source='environment')
    """
    for name in ENVIRONMENT_VARIABLES:
        token: str = environ.get(name, "").strip()
        if token:
            return Credential(source="environment", token=token)
    result: CommandResult = runner.command_run(list(GH_TOKEN_ARGV))
    token = result.stdout.strip()
    if result.isOk and token:
        return Credential(source="gh", token=token)
    return Credential(source="none")
