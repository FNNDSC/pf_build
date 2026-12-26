"""Hand git a token for one command, without putting it in a URL or an argv.

The token travels in the child's environment. An inline credential helper,
given to git with ``-c``, reads it from there when git asks for a password.
The helper is a small shell function that git itself runs; its text holds the
name of the variable, never the token.

Key components:
    - gitAuth_build: the ``-c`` options and the environment for one git command.
    - gitArgv_describe: a git argv as a readable line, the helper abbreviated.

Typical usage:
    auth = gitAuth_build(token)
    runner.command_run(["git", *auth.arguments, "push", "origin", "HEAD"],
                       extraEnv=auth.environment)

Dependencies:
    git 2.x. The first, empty ``credential.helper`` clears any helper the
    machine has configured, so git asks this one alone.
"""

from __future__ import annotations

from pf_build.host.command import TOKEN_VARIABLE, argv_render
from pf_build.models import GitAuth

HELPER_PREFIX: str = "credential.helper=!"
HELPER: str = (
    HELPER_PREFIX
    + 'f() { echo username=x-access-token; echo "password=$'
    + TOKEN_VARIABLE
    + '"; }; f'
)
HELPER_SHOWN: str = f"credential.helper=<token from ${TOKEN_VARIABLE}>"


def gitAuth_build(token: str) -> GitAuth:
    """Build the git options and environment that authenticate one command.

    Args:
        token: The GitHub token.

    Returns:
        Options to put between ``git`` and its subcommand, and the variables
        to add to the child's environment. The token is only in the latter.

    Example:
        >>> auth = gitAuth_build("s3cret")
        >>> any("s3cret" in argument for argument in auth.arguments)
        False
        >>> auth.environment
        {'PF_BUILD_TOKEN': 's3cret'}
    """
    return GitAuth(
        arguments=["-c", "credential.helper=", "-c", HELPER],
        environment={TOKEN_VARIABLE: token},
    )


def gitArgv_describe(argv: list[str]) -> str:
    """Render a git argv as one readable line, with the helper abbreviated.

    Args:
        argv: A git command, possibly holding the options of ``gitAuth_build``.

    Returns:
        The line, with the helper's shell text replaced by a short marker.

    Example:
        >>> gitArgv_describe(["git", *gitAuth_build("t").arguments, "push"])
        "git -c credential.helper= -c 'credential.helper=<token from $PF_BUILD_TOKEN>' push"
    """
    shown: list[str] = [
        HELPER_SHOWN if argument.startswith(HELPER_PREFIX) else argument for argument in argv
    ]
    return argv_render(shown)
