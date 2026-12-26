"""Fixtures shared by every test: a hermetic git, and a rig on the fakes."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support import Rig, rig_make

AUTHOR_VARIABLES: tuple[str, ...] = (
    "GIT_AUTHOR_NAME",
    "GIT_AUTHOR_EMAIL",
    "GIT_COMMITTER_NAME",
    "GIT_COMMITTER_EMAIL",
    "EMAIL",
)


@pytest.fixture(autouse=True)
def _git_isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Hide the machine's git configuration and credentials from every test.

    Args:
        monkeypatch: Sets the environment for the test's duration.
        tmp_path: Receives an empty global git configuration.
    """
    empty: Path = tmp_path / "gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    for name in (*AUTHOR_VARIABLES, "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(name="rig")
def _rig_provide(tmp_path: Path) -> Rig:
    """Give a service on the fakes whose builds finish before ``build_start`` returns.

    Args:
        tmp_path: The test's temporary directory.

    Returns:
        The rig.
    """
    return rig_make(tmp_path)
