"""Find the command-line tools a build needs, and the Python that runs bootstrap.

Key components:
    - tools_survey: git, python3 and uv, each with whether it is there and its version.
    - python_find: the interpreter that runs the template's ``bootstrap.py``.
    - version_parse: pick the version number out of a ``--version`` line.

Typical usage:
    tools = tools_survey(runner)
    missing = [tool.name for tool in tools if not tool.found]

Dependencies:
    A ``CommandRunner``. The template's bootstrap needs Python 3.11 or later;
    when ``python3`` on PATH is older, pf_build's own interpreter is used.
"""

from __future__ import annotations

import re
import sys

from pf_build.host.command import CommandRunner
from pf_build.models import CommandResult, PythonChoice, Tool

TOOL_NAMES: tuple[str, ...] = ("git", "python3", "uv")
PYTHON_COMMAND: str = "python3"
PYTHON_MINIMUM: tuple[int, int] = (3, 11)
VERSION_PATTERN: re.Pattern[str] = re.compile(r"\d+(?:\.\d+)+")


def version_parse(text: str) -> str:
    """Pick the version number out of what a tool prints for ``--version``.

    Args:
        text: The tool's output, such as ``git version 2.43.0``.

    Returns:
        The first dotted number, such as ``2.43.0``; empty if there is none.

    Example:
        >>> version_parse("uv 0.5.9 (0652800cb 2024-12-13)")
        '0.5.9'
        >>> version_parse("no numbers here")
        ''
    """
    found: re.Match[str] | None = VERSION_PATTERN.search(text)
    return found.group(0) if found else ""


def _version_checkIsEnough(version: str) -> bool:
    """Say whether a Python version can run the template's bootstrap.

    Args:
        version: A dotted version, such as ``3.12.3``; may be empty.

    Returns:
        True when it is ``PYTHON_MINIMUM`` or later.
    """
    parts: list[str] = version.split(".")
    if len(parts) < len(PYTHON_MINIMUM):
        return False
    return (int(parts[0]), int(parts[1])) >= PYTHON_MINIMUM


def python_find(runner: CommandRunner) -> PythonChoice:
    """Choose the interpreter that runs the template's ``bootstrap.py``.

    Args:
        runner: Runs ``python3 --version``.

    Returns:
        ``python3`` from PATH when it is 3.11 or later; otherwise the
        interpreter pf_build itself runs on, which always is.

    Example:
        >>> from pf_build.host.command import HostRunner, Redactor
        >>> python_find(HostRunner(Redactor())).version >= "3.11"
        True
    """
    result: CommandResult = runner.command_run([PYTHON_COMMAND, "--version"])
    version: str = version_parse(result.stdout + result.stderr)
    if result.isOk and _version_checkIsEnough(version):
        return PythonChoice(command=PYTHON_COMMAND, version=version)
    own: str = ".".join(str(part) for part in sys.version_info[:3])
    return PythonChoice(command=sys.executable, version=own)


def tools_survey(runner: CommandRunner) -> list[Tool]:
    """Report git, python3 and uv: whether each is there, and its version.

    Args:
        runner: Runs each tool with ``--version``.

    Returns:
        One ``Tool`` per name in ``TOOL_NAMES``, in that order. ``python3`` is
        the interpreter ``python_find`` chooses, so it is always found.

    Example:
        >>> from pf_build.host.command import HostRunner, Redactor
        >>> [tool.name for tool in tools_survey(HostRunner(Redactor()))]
        ['git', 'python3', 'uv']
    """
    tools: list[Tool] = []
    for name in TOOL_NAMES:
        if name == PYTHON_COMMAND:
            tools.append(Tool(name=name, found=True, version=python_find(runner).version))
            continue
        result: CommandResult = runner.command_run([name, "--version"])
        version: str = version_parse(result.stdout) if result.isOk else ""
        tools.append(Tool(name=name, found=result.isOk, version=version))
    return tools
