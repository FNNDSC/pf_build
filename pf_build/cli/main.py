"""The ``pf_build`` command: serve the API and the UI on this machine only.

Key components:
    - parser_build: the command line.
    - main: the entry point of the console script.

Typical usage:
    pf_build
    pf_build --port 8001 --work-dir ~/plugins

Dependencies:
    uvicorn. Settings come from ``PF_BUILD_*`` environment variables; the
    flags override them. The service binds to a loopback address, never to
    all interfaces.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from pf_build import __version__
from pf_build.api.app import app_build
from pf_build.build.service import service_make
from pf_build.models import Settings

EXIT_OK: int = 0
EXIT_USAGE: int = 2
DESCRIPTION: str = (
    "Serve pf_build on this machine: a web UI and API that make a ChRIS plugin "
    "repository from python-chrisapp-template, under your own GitHub credential."
)


def parser_build() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The parser. Every flag defaults to ``None``, meaning "as configured".

    Example:
        >>> parser_build().parse_args(["--port", "8001"]).port
        8001
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        prog="pf_build", description=DESCRIPTION
    )
    parser.add_argument("--port", type=int, default=None, help="port to listen on (default 8000)")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="directory that new plugins are made in (default ~/pf_build)",
    )
    parser.add_argument("--version", action="version", version=f"pf_build {__version__}")
    return parser


def settings_resolve(arguments: argparse.Namespace) -> Settings:
    """Combine the environment's settings with the command line's.

    Args:
        arguments: Parsed flags of ``parser_build``.

    Returns:
        The settings, flags taking precedence over ``PF_BUILD_*`` variables.

    Raises:
        ValidationError: If a variable or a flag has a value that cannot be used.

    Example:
        >>> settings_resolve(parser_build().parse_args(["--port", "8001"])).port
        8001
    """
    settings: Settings = Settings()
    overrides: dict[str, int | Path] = {}
    if arguments.port is not None:
        overrides["port"] = arguments.port
    if arguments.work_dir is not None:
        overrides["workDir"] = arguments.work_dir
    if not overrides:
        return settings
    return Settings.model_validate({**settings.model_dump(), **overrides})


def main(argv: list[str] | None = None) -> int:
    """Serve pf_build until interrupted.

    Args:
        argv: Command-line arguments; the process's own if omitted.

    Returns:
        0 when the server stops, 2 when the settings cannot be used.

    Example:
        >>> main(["--port", "0"])
        pf_build: port: Input should be greater than or equal to 1
        2
    """
    arguments: argparse.Namespace = parser_build().parse_args(argv)
    try:
        settings: Settings = settings_resolve(arguments)
    except ValidationError as error:
        for problem in error.errors():
            where: str = ".".join(str(part) for part in problem["loc"])
            print(f"pf_build: {where}: {problem['msg']}")
        return EXIT_USAGE
    print(f"pf_build {__version__}: http://{_host_render(settings.host)}:{settings.port}")
    print(f"new plugins are made in {settings.workDir}")
    uvicorn.run(app_build(service_make(settings)), host=settings.host, port=settings.port)
    return EXIT_OK


def _host_render(host: str) -> str:
    """Write a host as it appears in a URL.

    Args:
        host: A host name or address.

    Returns:
        The host, in brackets if it is an IPv6 address.
    """
    return f"[{host}]" if ":" in host else host


if __name__ == "__main__":
    sys.exit(main())
