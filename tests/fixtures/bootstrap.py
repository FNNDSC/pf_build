"""A small stand-in for python-chrisapp-template's ``bootstrap.py``, for tests.

It honours the same contract: the same flags, the same dry-run output, exit 2
with ``bootstrap: `` lines on standard error when the names cannot be used,
no commit, and it deletes itself.

Key components:
    - main: command-line entry point.

Typical usage:
    python3 bootstrap.py --name pl-x --organization FNNDSC --email a@b.c --dry-run

Dependencies:
    Standard library only. Run in the root of the fixture template.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PLACEHOLDER: str = "plname"
EXIT_OK: int = 0
EXIT_USAGE: int = 2


def _package_derive(name: str) -> str:
    """Work out the package name a plugin name implies.

    Args:
        name: The plugin name, such as ``pl-brain-volume``.

    Returns:
        The name without ``pl-``, lowercase, with underscores.
    """
    return re.sub(r"[^a-z0-9]+", "_", name.removeprefix("pl-").lower()).strip("_")


def _problems_find(arguments: argparse.Namespace, package: str, root: Path) -> list[str]:
    """Find what is wrong with the names.

    Args:
        arguments: The parsed command line.
        package: The resolved package name.
        root: The template's directory.

    Returns:
        One sentence per problem.
    """
    problems: list[str] = []
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", arguments.name):
        problems.append(f'plugin name "{arguments.name}" may hold only letters, digits, . _ -')
    if not package.isidentifier():
        problems.append(f'package name "{package}" is not a lowercase Python name')
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", arguments.email):
        problems.append(f'email "{arguments.email}" is not an address')
    if not (root / PLACEHOLDER).is_dir():
        problems.append(f"no {PLACEHOLDER}/ directory here: already bootstrapped?")
    return problems


def main() -> int:
    """Run the script.

    Returns:
        0 when the template was converted, or would be; 2 when the names
        cannot be used.

    Example:
        >>> main()  # doctest: +SKIP
        0
    """
    root: Path = Path(__file__).resolve().parent
    parser: argparse.ArgumentParser = argparse.ArgumentParser()
    for flag in ("--name", "--package", "--title", "--description", "--organization", "--email"):
        parser.add_argument(flag, default=None)
    parser.add_argument("--dry-run", action="store_true")
    arguments: argparse.Namespace = parser.parse_args()
    package: str = arguments.package or _package_derive(arguments.name)
    title: str = arguments.title or arguments.name
    problems: list[str] = _problems_find(arguments, package, root)
    if problems:
        for problem in problems:
            print(f"bootstrap: {problem}", file=sys.stderr)
        return EXIT_USAGE
    print(f"plugin   {arguments.organization}/{arguments.name}")
    print(f"command  {package}")
    print(f"title    {title}")
    print()
    print("remove   bootstrap.py")
    print("rewrite  README.md")
    print(f"move     {PLACEHOLDER}/__init__.py -> {package}/__init__.py")
    print(f"write    {package}/data/banner.txt  (a plain box: run with uv for the slanted title)")
    print()
    if arguments.dry_run:
        print("Dry run: nothing was changed.")
        return EXIT_OK
    (root / "README.md").write_text(f"# {arguments.name}\n\n{title}\n", encoding="utf-8")
    (root / PLACEHOLDER).rename(root / package)
    (root / package / "data").mkdir()
    (root / package / "data" / "banner.txt").write_text(f"{arguments.name}\n", encoding="utf-8")
    Path(__file__).unlink()
    print("Done.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
