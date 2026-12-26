"""What the tests build on: a fixture template, a fake GitHub, a runner that fakes uv and ruff.

Key components:
    - FakeRunner: runs git and python3 for real, and stands in for uv, ruff and gh.
    - FakeGithub: a ``GithubApi`` whose repositories are bare git repositories on disk.
    - Rig: a ``BuildService`` wired to both, with everything a test inspects.
    - rig_make: build a rig in a temporary directory.
    - spec_make: a usable spec, with overrides.

Typical usage:
    rig = rig_make(tmp_path)
    build = rig.service.build_start(spec_make(target="local"))

Dependencies:
    git and python3 on PATH. No network: the template is a local repository
    and GitHub is a directory.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pf_build.build.service import BuildService, Launcher, Work
from pf_build.github.client import GithubError
from pf_build.host.command import HostRunner, Redactor
from pf_build.models import (
    Build,
    CommandResult,
    Credential,
    Identity,
    LineSink,
    Owner,
    RepoCreated,
    Settings,
    Spec,
    Target,
    Visibility,
)

TOKEN: str = "ghp_FAKEtoken0123456789abcdefghijklmnop"
LOGIN: str = "ada"
PORT: int = 8000
BASE_URL: str = f"http://127.0.0.1:{PORT}"
FIXTURES: Path = Path(__file__).resolve().parent / "fixtures"
FAKED_COMMANDS: frozenset[str] = frozenset({"uv", "ruff", "gh"})
LOCK_ERROR: str = "error: Failed to parse `uv.lock`"
GIT_AUTHOR: tuple[str, ...] = ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.org")


@dataclass(frozen=True)
class Call:
    """One command a test's runner was asked to run.

    Attributes:
        argv: The command and its arguments.
        extraEnv: The variables it was given beyond the inherited ones.

    Example:
        >>> Call(argv=["git", "status"], extraEnv={}).argv[0]
        'git'
    """

    argv: list[str]
    extraEnv: dict[str, str]


class FakeRunner(HostRunner):
    r"""Runs git and python3 for real; stands in for uv, ruff and gh.

    Attributes:
        calls: Every command it was asked to run, in order.
        failing: First words of the faked commands that should exit 1, such
            as ``ruff``.
        missing: Faked commands that should be reported as not installed.
        isLockUnreadable: Whether ``uv tree`` fails as an old uv does on a newer lockfile.

    Example:
        >>> runner = FakeRunner(Redactor())
        >>> runner.command_run(["uv", "--version"]).stdout
        'uv 0.0.0\n'
    """

    calls: list[Call]
    failing: set[str]
    missing: set[str]
    isLockUnreadable: bool

    def __init__(self, redactor: Redactor) -> None:
        """Start with no calls recorded and nothing failing.

        Args:
            redactor: Blanks secrets out of what the runner reports.
        """
        super().__init__(redactor)
        self.calls = []
        self.failing = set()
        self.missing = set()
        self.isLockUnreadable = False

    def command_run(
        self,
        argv: list[str],
        cwd: Path | None = None,
        extraEnv: Mapping[str, str] | None = None,
        sink: LineSink | None = None,
        label: str | None = None,
    ) -> CommandResult:
        """Record the command; fake it if it is uv, ruff or gh, else run it.

        Args:
            argv: The command and its arguments.
            cwd: Directory to run in.
            extraEnv: Variables added to the child's environment.
            sink: Receives the log lines.
            label: What the log shows instead of the argv.

        Returns:
            How the command ended. The faked ``uv sync`` makes ``.venv/bin``
            and prints the test token, to prove that output is redacted.

        Example:
            >>> FakeRunner(Redactor()).command_run(["ruff", "format", "."]).isOk
            True
        """
        self.calls.append(Call(argv=list(argv), extraEnv=dict(extraEnv or {})))
        if argv[0] not in FAKED_COMMANDS:
            return super().command_run(argv, cwd=cwd, extraEnv=extraEnv, sink=sink, label=label)
        if argv[0] in self.missing or argv[0] == "gh":
            return CommandResult(exitCode=127, stdout="", stderr=f"{argv[0]}: not found")
        self._line_emit(sink, "command", label or " ".join(argv))
        if argv[:2] == ["uv", "tree"] and self.isLockUnreadable:
            lines: list[str] = ["Using CPython 3.11.18", LOCK_ERROR, "missing field `version`"]
            for line in lines:
                self._line_emit(sink, "err", line)
            return CommandResult(exitCode=2, stdout="", stderr="\n".join(lines) + "\n")
        if argv[0] in self.failing and "--version" not in argv:
            self._line_emit(sink, "err", f"{argv[0]} found a problem")
            return CommandResult(exitCode=1, stdout="", stderr=f"{argv[0]} found a problem\n")
        if argv[:2] == ["uv", "sync"] and cwd is not None:
            (cwd / ".venv" / "bin").mkdir(parents=True)
            (cwd / ".venv" / "bin" / "ruff").write_text("", encoding="utf-8")
            self._line_emit(sink, "out", f"Installed 3 packages (echoing {TOKEN})")
        return CommandResult(exitCode=0, stdout=f"{argv[0]} 0.0.0\n", stderr="")


class FakeGithub:
    """A GitHub whose repositories are bare git repositories in a directory.

    Attributes:
        remotes: Directory that holds ``<owner>/<name>.git``.
        template: The fixture template repository that ``repo_generate`` copies.
        generated: The ``owner/name`` of every repository it was asked to make.
        existsStatus: When not 0, ``repo_checkExists`` fails with this status.
        isArriving: Whether a generated repository's files ever arrive.

    Example:
        >>> FakeGithub(Path("/tmp/remotes"), Path("/tmp/template")).identity_get().login
        'ada'
    """

    remotes: Path
    template: Path
    generated: list[str]
    existsStatus: int
    isArriving: bool

    def __init__(self, remotes: Path, template: Path) -> None:
        """Start with no repositories.

        Args:
            remotes: Directory that will hold the bare repositories.
            template: The fixture template repository.
        """
        self.remotes = remotes
        self.template = template
        self.generated = []
        self.existsStatus = 0
        self.isArriving = True

    def identity_get(self) -> Identity:
        """Say whose credential this is.

        Returns:
            The user ``ada``, a member of ``FNNDSC``.

        Example:
            >>> FakeGithub(Path("/r"), Path("/t")).identity_get().owners[1].login
            'FNNDSC'
        """
        owners: list[Owner] = [
            Owner(login=LOGIN, kind="user"),
            Owner(login="FNNDSC", kind="organization"),
        ]
        return Identity(login=LOGIN, name="Ada Lovelace", owners=owners)

    def repo_checkExists(self, owner: str, name: str) -> bool:
        """Say whether a bare repository is there.

        Args:
            owner: The user or organization.
            name: The repository's name.

        Returns:
            True if ``<remotes>/<owner>/<name>.git`` exists.

        Raises:
            GithubError: With ``existsStatus``, when a test set one.

        Example:
            >>> FakeGithub(Path("/nowhere"), Path("/t")).repo_checkExists("a", "b")
            False
        """
        if self.existsStatus:
            raise GithubError(self.existsStatus, "Server Error")
        return (self.remotes / owner / f"{name}.git").is_dir()

    def file_checkExists(self, owner: str, name: str, path: str) -> bool:
        """Say whether the template's files have arrived.

        Args:
            owner: The user or organization.
            name: The repository's name.
            path: Path of the file; not looked at.

        Returns:
            ``isArriving`` when the repository exists, else False.

        Example:
            >>> FakeGithub(Path("/nowhere"), Path("/t")).file_checkExists("a", "b", "c")
            False
        """
        del path
        return self.isArriving and (self.remotes / owner / f"{name}.git").is_dir()

    def repo_generate(
        self, owner: str, name: str, description: str, isPrivate: bool
    ) -> RepoCreated:
        """Make a bare repository from the fixture template.

        Args:
            owner: The user or organization.
            name: The repository's name.
            description: Not used.
            isPrivate: Not used.

        Returns:
            The repository; its clone URL is the bare repository's path.

        Raises:
            GithubError: 422 if the repository already exists.

        Example:
            >>> FakeGithub(remotes, template).repo_generate("a", "b", "", False)  # doctest: +SKIP
            RepoCreated(htmlUrl='https://github.com/a/b', ...)
        """
        del description, isPrivate
        bare: Path = self.remotes / owner / f"{name}.git"
        if bare.exists():
            raise GithubError(422, "Name already exists on this account")
        self.generated.append(f"{owner}/{name}")
        bare.parent.mkdir(parents=True, exist_ok=True)
        _git_run(["clone", "--quiet", "--bare", str(self.template), str(bare)], self.remotes)
        return RepoCreated(
            htmlUrl=f"https://github.com/{owner}/{name}", cloneUrl=str(bare), defaultBranch="main"
        )


@dataclass
class Rig:
    """A service wired to the fakes, with everything a test inspects.

    Attributes:
        settings: The service's settings; the work directory is temporary.
        service: The service under test.
        runner: The runner it uses, with every call recorded.
        github: The fake GitHub it talks to.
        credential: The credential it finds; a test may replace it.
        pending: Builds a holding launcher has not run yet.

    Example:
        >>> rig = rig_make(tmp_path)  # doctest: +SKIP
        >>> rig.service.station_survey().targets  # doctest: +SKIP
        ['github', 'local']
    """

    settings: Settings
    service: BuildService
    runner: FakeRunner
    github: FakeGithub
    credential: Credential
    pending: list[Work] = field(default_factory=list)

    def build_finish(self, spec: Spec) -> Build:
        """Start a build and give it back as it stands once the launcher returns.

        Args:
            spec: The spec to build.

        Returns:
            The build, read from the store after the launcher ran.

        Example:
            >>> rig.build_finish(spec_make()).state  # doctest: +SKIP
            'done'
        """
        started: Build = self.service.build_start(spec)
        found: Build | None = self.service.store.build_get(started.id)
        assert found is not None
        return found


def _git_run(arguments: list[str], cwd: Path) -> str:
    """Run git for a test, failing loudly if it fails.

    Args:
        arguments: The subcommand and its arguments.
        cwd: Directory to run in.

    Returns:
        What it printed, stripped.
    """
    done: subprocess.CompletedProcess[str] = subprocess.run(
        ["git", *GIT_AUTHOR, *arguments], cwd=cwd, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def git_read(arguments: list[str], cwd: Path) -> str:
    """Run a git command for a test and give what it printed.

    Args:
        arguments: The subcommand and its arguments.
        cwd: Directory, or bare repository, to run in.

    Returns:
        Its standard output, stripped.

    Example:
        >>> git_read(["rev-parse", "--is-inside-work-tree"], Path("."))  # doctest: +SKIP
        'true'
    """
    return _git_run(arguments, cwd)


def template_make(root: Path) -> Path:
    """Make the fixture template: a small git repository that honours the contract.

    Args:
        root: Directory to make it in.

    Returns:
        The repository's directory, with one commit on ``main``.

    Example:
        >>> template_make(tmp_path).name  # doctest: +SKIP
        'template'
    """
    template: Path = root / "template"
    (template / "plname").mkdir(parents=True)
    shutil.copy(FIXTURES / "bootstrap.py", template / "bootstrap.py")
    (template / "plname" / "__init__.py").write_text('"""plname."""\n', encoding="utf-8")
    (template / "README.md").write_text("# The template\n", encoding="utf-8")
    (template / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (template / ".gitignore").write_text(".venv/\n__pycache__/\n", encoding="utf-8")
    _git_run(["init", "--quiet", "-b", "main"], template)
    _git_run(["add", "-A"], template)
    _git_run(["commit", "--quiet", "-m", "The template"], template)
    return template


def launch_run(work: Work) -> None:
    """Run a build's work before returning, so a test sees it finished.

    Args:
        work: The work the service hands its launcher.

    Example:
        >>> launch_run(lambda: None)
    """
    work()


def rig_make(root: Path, launch: Launcher = launch_run) -> Rig:
    """Build a service on the fakes, in a temporary directory.

    Args:
        root: A temporary directory; receives the template, the work
            directory and the fake GitHub's repositories.
        launch: Runs a build's work; the default runs it before returning.

    Returns:
        The rig.

    Example:
        >>> rig_make(tmp_path).settings.workDir.name  # doctest: +SKIP
        'work'
    """
    template: Path = template_make(root)
    settings: Settings = Settings(
        workDir=root / "work", templateUrl=str(template), port=PORT, uiDir=root / "no-ui"
    )
    redactor: Redactor = Redactor()
    runner: FakeRunner = FakeRunner(redactor)
    github: FakeGithub = FakeGithub(root / "remotes", template)
    rig: Rig = Rig(
        settings=settings,
        service=BuildService(
            settings=settings,
            runner=runner,
            redactor=redactor,
            credentialFind=lambda: rig.credential,
            githubMake=lambda token: github,
            launch=launch,
        ),
        runner=runner,
        github=github,
        credential=Credential(source="environment", token=TOKEN),
    )
    return rig


def spec_make(
    name: str = "pl-probe",
    target: Target = "local",
    owner: str = "FNNDSC",
    email: str = "dev@example.org",
    visibility: Visibility = "public",
    title: str | None = "A probe",
) -> Spec:
    """Make a usable spec, with overrides.

    Args:
        name: The plugin name.
        target: ``local`` or ``github``.
        owner: The owner.
        email: The contact address.
        visibility: ``public`` or ``private``.
        title: The title, or ``None`` to leave it to bootstrap.

    Returns:
        The spec.

    Example:
        >>> spec_make(target="github").owner
        'FNNDSC'
    """
    return Spec(
        name=name,
        package=None,
        title=title,
        description="Probes a thing",
        owner=owner,
        email=email,
        target=target,
        visibility=visibility,
    )
