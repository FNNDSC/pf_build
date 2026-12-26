"""The small parts: bootstrap's contract, redaction, credentials, the guard, the step lists."""

from __future__ import annotations

import io
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from pf_build.api.guard import request_check
from pf_build.build.service import credential_seek, service_make
from pf_build.build.steps import GITHUB_STEPS, LOCAL_STEPS, steps_select
from pf_build.github.auth import gitArgv_describe, gitAuth_build
from pf_build.github.client import GithubClient, GithubError
from pf_build.github.credential import credential_find
from pf_build.host.command import HostRunner, Redactor, environment_build
from pf_build.models import CommandResult, Credential, DryRun, LogLine, Settings, Spec
from pf_build.template.bootstrap import bootstrapArgv_build, dryRun_parse, name_checkIsSafe
from tests.support import TOKEN, FakeRunner, spec_make

HTTP_ERRORS_START: int = 400
REAL_DRY_RUN: str = """\
plugin   FNNDSC/pl-brain-volume
command  brain_volume
title    Brain volume

remove   README.md
remove   docs
remove   .github/workflows/template.yml
remove   bootstrap.py
rewrite  .github/workflows/ci.yml
move     README.plugin.md -> README.md
move     plname/plname.py -> brain_volume/brain_volume.py
write    brain_volume/data/banner.txt  (a plain box: run with uv for the slanted figlet title)

Dry run: nothing was changed.
"""


def test_dryRun_parses_names_and_actions() -> None:
    """A dry run gives the resolved names and one action per line, in order."""
    dryRun: DryRun = dryRun_parse(CommandResult(exitCode=0, stdout=REAL_DRY_RUN, stderr=""))
    assert dryRun.isValid
    assert (dryRun.name, dryRun.package, dryRun.title) == (
        "pl-brain-volume",
        "brain_volume",
        "Brain volume",
    )
    assert [action.verb for action in dryRun.actions] == [
        "remove",
        "remove",
        "remove",
        "remove",
        "rewrite",
        "move",
        "move",
        "write",
    ]
    assert dryRun.actions[5].detail == "README.plugin.md -> README.md"
    assert dryRun.actions[7].detail.startswith("brain_volume/data/banner.txt")


def test_dryRun_title_that_looks_like_an_action_is_a_title() -> None:
    """A title whose first word is a verb is still the title, not an action."""
    stdout: str = "plugin   a/pl-x\ncommand  x\ntitle    remove noise\n\nremove   docs\n"
    dryRun: DryRun = dryRun_parse(CommandResult(exitCode=0, stdout=stdout, stderr=""))
    assert dryRun.title == "remove noise"
    assert [action.detail for action in dryRun.actions] == ["docs"]


def test_dryRun_refusal_gives_problems_without_prefix() -> None:
    """Exit 2 turns each standard-error line into a problem, prefix removed."""
    stderr: str = (
        'bootstrap: package name "json" is taken\nbootstrap: email "x" is not an address\n'
    )
    dryRun: DryRun = dryRun_parse(CommandResult(exitCode=2, stdout="", stderr=stderr))
    assert dryRun.problems == ['package name "json" is taken', 'email "x" is not an address']
    assert dryRun.name == ""


def test_dryRun_silent_failure_still_has_a_problem() -> None:
    """A failed run that says nothing is still not valid."""
    dryRun: DryRun = dryRun_parse(CommandResult(exitCode=1, stdout="", stderr=""))
    assert dryRun.problems == ["bootstrap exited 1 without saying why"]


def test_bootstrapArgv_keeps_hostile_values_as_values() -> None:
    """A value that starts with dashes stays joined to its flag."""
    spec: Spec = spec_make(title="--dry-run")
    argv: list[str] = bootstrapArgv_build("python3", spec, isDryRun=False)
    assert "--title=--dry-run" in argv
    assert "--dry-run" not in argv
    assert not any(argument.startswith("--package") for argument in argv)


@pytest.mark.parametrize("name", ["../escape", "a/b", ".hidden", "", "pl-x\n", "pl x", "-rf"])
def test_name_unsafe_is_refused(name: str) -> None:
    """A name that could leave the work directory or be read as a flag is not safe."""
    assert not name_checkIsSafe(name)


def test_steps_per_target() -> None:
    """Each target has its steps, in the contract's order, titled in sentence case."""
    assert [step.key for step in GITHUB_STEPS] == [
        "check",
        "create",
        "clone",
        "bootstrap",
        "lint",
        "commit",
        "push",
    ]
    assert [step.key for step in LOCAL_STEPS] == ["check", "clone", "bootstrap", "lint", "commit"]
    assert steps_select("github") is GITHUB_STEPS
    assert steps_select("local") is LOCAL_STEPS
    for step in (*GITHUB_STEPS, *LOCAL_STEPS):
        assert step.title[0].isupper()
        assert step.title[1:] == step.title[1:].lower()


def test_redactor_blanks_token_in_command_output() -> None:
    """A token a command prints is blanked in the result and in every log line."""
    redactor: Redactor = Redactor()
    redactor.secret_add(TOKEN)
    lines: list[LogLine] = []
    script: str = f"import sys; print('out {TOKEN}'); print('err {TOKEN}', file=sys.stderr)"
    result: CommandResult = HostRunner(redactor).command_run(
        ["python3", "-c", script], sink=lines.append
    )
    assert result.stdout == "out ***\n"
    assert result.stderr == "err ***\n"
    assert all(TOKEN not in line.text for line in lines)
    assert {line.kind for line in lines} == {"command", "out", "err"}


def test_runner_reports_missing_command_and_timeout() -> None:
    """A command that is not there gives 127; one that runs too long is killed with 124."""
    runner: HostRunner = HostRunner(Redactor(), timeoutSeconds=0.3)
    assert runner.command_run(["pf-build-no-such-command"]).exitCode == 127
    slow: CommandResult = runner.command_run(["python3", "-c", "import time; time.sleep(30)"])
    assert slow.exitCode == 124


def test_runner_streams_lines_while_the_command_runs() -> None:
    """A line reaches the sink when it is printed, not when the command ends."""
    arrivals: dict[str, float] = {}
    script: str = "import time; print('early', flush=True); time.sleep(0.6); print('late')"

    def arrival_note(line: LogLine) -> None:
        """Record when a line arrived.

        Args:
            line: A line from the runner.
        """
        arrivals[line.text] = time.monotonic()

    HostRunner(Redactor()).command_run(["python3", "-c", script], sink=arrival_note)
    assert arrivals["late"] - arrivals["early"] > 0.4


def test_environment_withholds_credentials() -> None:
    """A child never inherits a GitHub token; it gets one only when handed one."""
    base: dict[str, str] = {
        "PATH": "/bin",
        "GH_TOKEN": "a",
        "GITHUB_TOKEN": "b",
        "PF_BUILD_TOKEN": "c",
    }
    assert set(environment_build(base)) == {"PATH", "GIT_TERMINAL_PROMPT", "NO_COLOR"}
    assert environment_build(base, {"PF_BUILD_TOKEN": "t"})["PF_BUILD_TOKEN"] == "t"


def test_credential_prefers_environment_then_gh() -> None:
    """GH_TOKEN wins over GITHUB_TOKEN; with neither and no gh there is none."""
    runner: FakeRunner = FakeRunner(Redactor())
    both: Credential = credential_find({"GH_TOKEN": "one", "GITHUB_TOKEN": "two"}, runner)
    assert (both.source, both.token) == ("environment", "one")
    assert credential_find({"GITHUB_TOKEN": "two"}, runner).token == "two"
    assert runner.calls == []
    none: Credential = credential_find({}, runner)
    assert (none.source, none.isPresent) == ("none", False)
    assert runner.calls[0].argv == ["gh", "auth", "token"]
    assert TOKEN not in repr(Credential(source="gh", token=TOKEN))


def test_gitAuth_keeps_token_out_of_argv() -> None:
    """The token is in the child's environment only; the log line abbreviates the helper."""
    auth = gitAuth_build(TOKEN)
    argv: list[str] = ["git", *auth.arguments, "push", "origin", "HEAD:refs/heads/main"]
    assert all(TOKEN not in argument for argument in argv)
    assert auth.environment == {"PF_BUILD_TOKEN": TOKEN}
    assert auth.arguments[:2] == ["-c", "credential.helper="]
    assert "f()" not in gitArgv_describe(argv)
    assert TOKEN not in repr(auth)


@pytest.mark.parametrize(
    ("host", "origin", "isAllowed"),
    [
        ("127.0.0.1:8000", None, True),
        ("localhost:8000", None, True),
        ("[::1]:8000", None, True),
        ("localhost:8000", "http://localhost:5173", True),
        ("127.0.0.1:8000", "http://127.0.0.1:8000", True),
        ("127.0.0.1:8000", "http://[::1]:5173", True),
        ("evil.example:8000", None, False),
        ("evil.example", None, False),
        ("127.0.0.1:9000", None, False),
        ("127.0.0.1", None, False),
        ("localhost.evil.example:8000", None, False),
        (None, None, False),
        ("127.0.0.1:8000", "https://evil.example", False),
        ("127.0.0.1:8000", "http://localhost.evil.example:5173", False),
        ("127.0.0.1:8000", "http://evil.example@localhost:5173", False),
        ("127.0.0.1:8000", "null", False),
        ("127.0.0.1:8000", "", False),
        ("127.0.0.1:8000", "file://localhost", False),
    ],
)
def test_guard_judges_host_and_origin(
    host: str | None, origin: str | None, isAllowed: bool
) -> None:
    """Only this service's loopback names, and only loopback origins, pass."""
    assert (request_check(host, origin, 8000) is None) is isAllowed


def test_settings_read_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Settings come from PF_BUILD_* variables, and the host must be loopback."""
    monkeypatch.setenv("PF_BUILD_WORK_DIR", str(tmp_path / "w"))
    monkeypatch.setenv("PF_BUILD_PORT", "8123")
    monkeypatch.setenv("PF_BUILD_TEMPLATE_URL", "/some/where")
    settings: Settings = Settings()
    assert settings.workDir == tmp_path / "w"
    assert settings.templateCache == tmp_path / "w" / ".template"
    assert (settings.port, settings.templateSource) == (8123, "/some/where")
    monkeypatch.setenv("PF_BUILD_HOST", "0.0.0.0")
    with pytest.raises(ValueError, match="host"):
        Settings()


def test_gitAuth_helper_hands_git_the_token_from_the_environment() -> None:
    """Git, asked for a credential, gets the token from the helper and the environment."""
    auth = gitAuth_build(TOKEN)
    filled: subprocess.CompletedProcess[str] = subprocess.run(
        ["git", *auth.arguments, "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        env=environment_build({"PATH": "/usr/bin:/bin"}, auth.environment),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "username=x-access-token" in filled.stdout.splitlines()
    assert f"password={TOKEN}" in filled.stdout.splitlines()


class _Answer(io.BytesIO):
    """One HTTP answer to play: a body that also carries its status.

    Attributes:
        status: The HTTP status.
    """

    status: int

    def __init__(self, status: int, body: str) -> None:
        """Hold a status and a body.

        Args:
            status: The HTTP status.
            body: The response body.
        """
        super().__init__(body.encode())
        self.status = status


class _Wire:
    """A stand-in for ``urllib.request.urlopen`` that records requests and plays answers.

    Attributes:
        requests: Every request it was given.
        answers: The answers to play, in order.
    """

    requests: list[urllib.request.Request]
    answers: list[_Answer]

    def __init__(self, answers: list[_Answer]) -> None:
        """Load the answers to play.

        Args:
            answers: The answers, in the order they are needed.
        """
        self.requests = []
        self.answers = answers

    def request_answer(self, request: urllib.request.Request, timeout: float) -> _Answer:
        """Record a request and play the next answer.

        Args:
            request: The request the client built.
            timeout: Not used.

        Returns:
            The answer, for a status below 400.

        Raises:
            HTTPError: For any other status, as ``urlopen`` does.
        """
        del timeout
        self.requests.append(request)
        answer: _Answer = self.answers.pop(0)
        if answer.status >= HTTP_ERRORS_START:
            raise urllib.error.HTTPError(
                request.full_url, answer.status, "", request.headers, answer
            )
        return answer


def test_githubClient_asks_and_understands(monkeypatch: pytest.MonkeyPatch) -> None:
    """The client sends the token as a header only, and reads GitHub's answers strictly."""
    created: str = json.dumps(
        {"html_url": "https://github.com/a/pl-x", "clone_url": "https://github.com/a/pl-x.git"}
    )
    wire: _Wire = _Wire(
        [
            _Answer(200, '{"login": "ada", "name": null}'),
            _Answer(200, '[{"login": "FNNDSC"}]'),
            _Answer(404, '{"message": "Not Found"}'),
            _Answer(200, "{}"),
            _Answer(403, '{"message": "rate limit exceeded"}'),
            _Answer(201, created),
            _Answer(422, '{"message": "Name already exists on this account"}'),
        ]
    )
    monkeypatch.setattr(urllib.request, "urlopen", wire.request_answer)
    client: GithubClient = GithubClient(TOKEN, "FNNDSC", "python-chrisapp-template")
    identity = client.identity_get()
    assert (identity.login, identity.name) == ("ada", None)
    assert [(owner.login, owner.kind) for owner in identity.owners] == [
        ("ada", "user"),
        ("FNNDSC", "organization"),
    ]
    assert client.repo_checkExists("a", "pl-x") is False
    assert client.file_checkExists("a", "pl/../x", "bootstrap.py") is True
    with pytest.raises(GithubError, match="HTTP 403: rate limit exceeded"):
        client.repo_checkExists("a", "pl-x")
    repo = client.repo_generate("a", "pl-x", "Does x", isPrivate=True)
    assert (repo.cloneUrl, repo.defaultBranch) == ("https://github.com/a/pl-x.git", "main")
    with pytest.raises(GithubError, match="HTTP 422: Name already exists"):
        client.repo_generate("a", "pl-x", "Does x", isPrivate=False)
    urls: list[str] = [request.full_url for request in wire.requests]
    assert urls[2] == "https://api.github.com/repos/a/pl-x"
    assert urls[3] == "https://api.github.com/repos/a/pl%2F..%2Fx/contents/bootstrap.py"
    assert urls[5] == "https://api.github.com/repos/FNNDSC/python-chrisapp-template/generate"
    assert all(TOKEN not in url for url in urls)
    assert all(
        request.get_header("Authorization") == f"Bearer {TOKEN}" for request in wire.requests
    )
    assert [request.get_method() for request in wire.requests][5:] == ["POST", "POST"]
    assert json.loads(wire.requests[5].data or b"") == {
        "owner": "a",
        "name": "pl-x",
        "description": "Does x",
        "private": True,
        "include_all_branches": False,
    }


def test_credential_from_gh_survives_being_redacted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The token is found again, whole, after the service has learned to redact it."""
    fakeBin: Path = tmp_path / "bin"
    fakeBin.mkdir()
    gh: Path = fakeBin / "gh"
    gh.write_text(f"#!/bin/sh\necho {TOKEN}\n", encoding="utf-8")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fakeBin}{os.pathsep}{os.environ['PATH']}")
    service = service_make(Settings(workDir=tmp_path / "work"))
    finder = service._credentialFind
    assert finder is credential_seek
    service._redactor.secret_add(finder().token)
    again: Credential = finder()
    assert (again.source, again.token) == ("gh", TOKEN)
    assert service._redactor.text_redact(f"x {TOKEN}") == "x ***"
