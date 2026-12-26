"""Whole plans and builds, on the fixture template and the fake GitHub."""

from __future__ import annotations

from pathlib import Path

import pytest

from pf_build.build import steps as steps_module
from pf_build.models import Build, Credential, Plan, Station
from tests.support import LOGIN, TOKEN, Rig, git_read, spec_make

AUTHENTICATED: frozenset[str] = frozenset({"clone", "push"})


def _states_list(build: Build) -> list[str]:
    """List the states of a build's steps, in order.

    Args:
        build: The build.

    Returns:
        One state per step.
    """
    return [step.state for step in build.steps]


def test_plan_local_is_valid_and_changes_nothing(rig: Rig) -> None:
    """A plan resolves the names and leaves only the cached template behind."""
    plan: Plan = rig.service.plan_make(spec_make(title=None))
    assert plan.valid
    assert plan.problems == []
    assert (plan.name, plan.package, plan.title) == ("pl-probe", "probe", "pl-probe")
    assert plan.destination == str(rig.settings.workDir / "pl-probe")
    assert [action.verb for action in plan.actions] == ["remove", "rewrite", "move", "write"]
    assert plan.templateCommit == git_read(["rev-parse", "HEAD"], rig.github.template)
    assert any("Sends nothing to GitHub" in sentence for sentence in plan.consequences)
    assert sorted(path.name for path in rig.settings.workDir.iterdir()) == [".template"]
    assert (rig.settings.templateCache / "bootstrap.py").is_file()


def test_plan_github_says_what_it_will_do(rig: Rig) -> None:
    """A github plan names the repository, who creates it, and the push."""
    plan: Plan = rig.service.plan_make(spec_make(target="github", visibility="private"))
    assert plan.valid
    assert plan.destination == "https://github.com/FNNDSC/pl-probe"
    assert plan.consequences[0] == (
        f"Creates the private repository FNNDSC/pl-probe on GitHub as {LOGIN}."
    )
    assert plan.consequences[-1] == "Pushes one commit to its main branch."
    assert rig.github.generated == []


def test_plan_reports_bootstrap_problems(rig: Rig) -> None:
    """Names bootstrap refuses come back as problems, with no destination."""
    plan: Plan = rig.service.plan_make(spec_make(name="pl bad name", email="nobody"))
    assert not plan.valid
    assert len(plan.problems) == 2
    assert all(not problem.startswith("bootstrap:") for problem in plan.problems)
    assert plan.destination == ""
    assert plan.consequences == []


def test_plan_refuses_name_with_trailing_newline(rig: Rig) -> None:
    """A name bootstrap's own pattern lets through is still refused."""
    plan: Plan = rig.service.plan_make(spec_make(name="pl-probe\n"))
    assert not plan.valid
    assert "may hold only letters" in plan.problems[0]


def test_plan_reports_taken_destinations(rig: Rig) -> None:
    """A directory or a repository that is already there is a problem in plain words."""
    (rig.settings.workDir / "pl-probe").mkdir(parents=True)
    (rig.github.remotes / "FNNDSC" / "pl-probe.git").mkdir(parents=True)
    plan: Plan = rig.service.plan_make(spec_make(target="github"))
    assert not plan.valid
    assert plan.problems == [
        f"{rig.settings.workDir / 'pl-probe'} already exists",
        "repository FNNDSC/pl-probe already exists on GitHub",
    ]


def test_plan_takes_only_a_404_as_free(rig: Rig) -> None:
    """An error from GitHub is never read as "the name is free"."""
    rig.github.existsStatus = 500
    plan: Plan = rig.service.plan_make(spec_make(target="github"))
    assert not plan.valid
    assert plan.problems == [
        "GitHub could not say whether FNNDSC/pl-probe is free: HTTP 500: Server Error"
    ]


def test_station_with_and_without_credential(rig: Rig) -> None:
    """With a credential both targets are offered; without one, only local, with a note."""
    station: Station = rig.service.station_survey()
    assert station.targets == ["github", "local"]
    assert station.credential == "environment"
    assert station.identity is not None
    assert [owner.kind for owner in station.identity.owners] == ["user", "organization"]
    assert [tool.name for tool in station.tools] == ["git", "python3", "uv"]
    assert station.notes == []
    rig.credential = Credential(source="none")
    bare: Station = rig.service.station_survey()
    assert (bare.targets, bare.credential, bare.identity) == (["local"], "none", None)
    assert len(bare.notes) == 1
    assert bare.notes[0].startswith("No GitHub credential")
    plan: Plan = rig.service.plan_make(spec_make(target="github"))
    assert not plan.valid
    assert plan.problems[0].startswith("no GitHub credential")


def test_station_without_uv_offers_nothing(rig: Rig) -> None:
    """A missing tool removes every target and says which tool."""
    rig.runner.missing.add("uv")
    station: Station = rig.service.station_survey()
    assert station.targets == []
    assert station.notes == ["uv was not found on PATH."]
    assert [tool.found for tool in station.tools] == [True, True, False]


def test_build_local_makes_a_committed_plugin(rig: Rig) -> None:
    """A local build copies, bootstraps, lints and commits, and touches no GitHub."""
    build: Build = rig.build_finish(spec_make())
    clone: Path = rig.settings.workDir / "pl-probe"
    assert build.state == "done", build.message
    assert [step.key for step in build.steps] == ["check", "clone", "bootstrap", "lint", "commit"]
    assert _states_list(build) == ["done"] * 5
    assert all(step.startedAt and step.endedAt and step.message for step in build.steps)
    assert build.endedAt is not None
    assert build.result is not None
    assert build.result.repoUrl is None
    assert build.result.clonePath == str(clone)
    assert build.result.package == "probe"
    assert build.result.commit == git_read(["rev-parse", "HEAD"], clone)
    assert build.result.templateCommit == git_read(["rev-parse", "HEAD"], rig.github.template)
    assert build.result.next == [
        f"cd {clone}",
        "uv sync --extra dev",
        "uv run pytest",
        "git remote add origin https://github.com/FNNDSC/pl-probe.git",
        "git push -u origin main",
    ]
    assert build.stands == [f"A clone is at {clone}, with the plugin committed."]
    assert git_read(["rev-list", "--count", "HEAD"], clone) == "1"
    assert git_read(["status", "--porcelain"], clone) == ""
    assert git_read(["branch", "--show-current"], clone) == "main"
    tracked: list[str] = git_read(["ls-files"], clone).splitlines()
    assert "probe/__init__.py" in tracked
    assert "bootstrap.py" not in tracked
    assert not any(path.startswith(".venv") for path in tracked)
    assert rig.github.generated == []
    assert not rig.github.remotes.exists()
    assert not any("push" in call.argv for call in rig.runner.calls)
    lintArgvs: list[list[str]] = [call.argv for call in rig.runner.calls if call.argv[0] != "git"]
    assert lintArgvs[-3:] == [
        ["uv", "sync", "--locked", "--extra", "dev"],
        ["ruff", "check", "--fix", "."],
        ["ruff", "format", "."],
    ]
    ruffCall = next(call for call in rig.runner.calls if call.argv[0] == "ruff")
    assert ruffCall.extraEnv["PATH"].startswith(str(clone / ".venv" / "bin"))


def test_build_local_commits_as_login_without_git_author(rig: Rig) -> None:
    """With no author in git's config, the commit is by the login and the spec's email."""
    rig.build_finish(spec_make())
    clone: Path = rig.settings.workDir / "pl-probe"
    assert git_read(["log", "-1", "--format=%an <%ae>"], clone) == f"{LOGIN} <dev@example.org>"


def test_build_commits_as_configured_author(
    rig: Rig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With an author in git's config, that author is used and none is passed."""
    config: Path = tmp_path / "authorconfig"
    config.write_text("[user]\n\tname = Grace\n\temail = grace@example.org\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    build: Build = rig.build_finish(spec_make())
    assert build.state == "done", build.message
    clone: Path = rig.settings.workDir / "pl-probe"
    assert git_read(["log", "-1", "--format=%an <%ae>"], clone) == "Grace <grace@example.org>"
    commit = next(call for call in rig.runner.calls if "commit" in call.argv)
    assert not any(argument.startswith("user.") for argument in commit.argv)


def test_build_github_creates_clones_and_pushes(rig: Rig) -> None:
    """A github build makes the repository, pushes one commit, and never shows the token."""
    build: Build = rig.build_finish(spec_make(target="github"))
    clone: Path = rig.settings.workDir / "pl-probe"
    remote: Path = rig.github.remotes / "FNNDSC" / "pl-probe.git"
    assert build.state == "done", build.message
    assert [step.key for step in build.steps] == [
        "check",
        "create",
        "clone",
        "bootstrap",
        "lint",
        "commit",
        "push",
    ]
    assert _states_list(build) == ["done"] * 7
    assert rig.github.generated == ["FNNDSC/pl-probe"]
    assert build.result is not None
    assert build.result.repoUrl == "https://github.com/FNNDSC/pl-probe"
    assert build.result.next == [f"cd {clone}", "uv sync --extra dev", "uv run pytest"]
    assert git_read(["rev-parse", "refs/heads/main"], remote) == build.result.commit
    assert git_read(["rev-list", "--count", "refs/heads/main"], remote) == "2"
    assert "bootstrap.py" not in git_read(["ls-tree", "--name-only", "refs/heads/main"], remote)
    assert build.stands == [
        "Repository FNNDSC/pl-probe exists on GitHub and holds the bootstrapped plugin.",
        f"A clone is at {clone}, with the plugin committed.",
    ]
    assert all(TOKEN not in argument for call in rig.runner.calls for argument in call.argv)
    handed: list[list[str]] = [
        call.argv for call in rig.runner.calls if "PF_BUILD_TOKEN" in call.extraEnv
    ]
    assert [argv[0] for argv in handed] == ["git", "git"]
    assert [AUTHENTICATED.intersection(argv) for argv in handed] == [{"clone"}, {"push"}]
    assert handed[0][-2:] == [str(remote), str(clone)]
    dumped: str = build.model_dump_json()
    assert TOKEN not in dumped
    assert "echoing ***" in dumped
    assert "credential.helper=<token from $PF_BUILD_TOKEN>" in dumped
    assert "f()" not in dumped
    assert TOKEN not in git_read(["config", "--list"], clone)
    assert git_read(["remote", "get-url", "origin"], clone) == str(remote)


def test_build_log_holds_commands_and_output(rig: Rig) -> None:
    """Each step's log has the commands it ran and what they printed."""
    build: Build = rig.build_finish(spec_make())
    bootstrap = next(step for step in build.steps if step.key == "bootstrap")
    kinds: list[str] = [line.kind for line in bootstrap.log]
    assert kinds[0] == "command"
    assert "--name=pl-probe" in bootstrap.log[0].text
    assert "out" in kinds
    assert any(line.text == "Done." for line in bootstrap.log)
    copy = next(step for step in build.steps if step.key == "clone")
    assert copy.log[0].kind == "note"
    assert copy.log[1].text == "git init -b main"


def test_build_failure_keeps_everything_and_says_what_stands(rig: Rig) -> None:
    """A failed lint stops the build, deletes nothing, and lists what now exists."""
    rig.runner.failing.add("ruff")
    build: Build = rig.build_finish(spec_make(target="github"))
    clone: Path = rig.settings.workDir / "pl-probe"
    remote: Path = rig.github.remotes / "FNNDSC" / "pl-probe.git"
    assert build.state == "failed"
    assert _states_list(build) == ["done", "done", "done", "done", "failed", "pending", "pending"]
    assert build.steps[4].message == "ruff exited 1: ruff found a problem"
    assert build.message == 'Stopped at "Install and lint": ruff exited 1: ruff found a problem'
    assert build.steps[5].startedAt is None
    assert build.result is None
    assert build.endedAt is not None
    assert build.stands == [
        "Repository FNNDSC/pl-probe exists on GitHub and holds the unmodified template.",
        f"A clone is at {clone}, bootstrapped as pl-probe but not committed.",
    ]
    assert (clone / "probe" / "__init__.py").is_file()
    assert (clone / ".venv").is_dir()
    assert remote.is_dir()
    assert git_read(["rev-list", "--count", "refs/heads/main"], remote) == "1"
    assert not any("push" in call.argv for call in rig.runner.calls)
    assert TOKEN not in build.model_dump_json()


def test_build_with_unusable_names_creates_nothing(rig: Rig) -> None:
    """When the check fails, nothing is created anywhere and nothing stands."""
    build: Build = rig.build_finish(spec_make(target="github", email="nobody"))
    assert build.state == "failed"
    assert _states_list(build) == ["failed"] + ["pending"] * 6
    assert 'email "nobody" is not an address' in build.steps[0].message
    assert build.stands == []
    assert rig.github.generated == []
    assert sorted(path.name for path in rig.settings.workDir.iterdir()) == [".template"]


def test_build_refuses_taken_repository_before_creating(rig: Rig) -> None:
    """A repository that already exists fails the check; generate is never called."""
    (rig.github.remotes / "FNNDSC" / "pl-probe.git").mkdir(parents=True)
    build: Build = rig.build_finish(spec_make(target="github"))
    assert build.state == "failed"
    assert build.steps[0].message == "repository FNNDSC/pl-probe already exists on GitHub"
    assert rig.github.generated == []
    assert not (rig.settings.workDir / "pl-probe").exists()


def test_build_whose_template_never_arrives_says_the_repository_exists(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the new repository stays empty, the build stops and says the repository exists."""
    monkeypatch.setattr(steps_module, "ARRIVAL_ATTEMPTS", 2)
    monkeypatch.setattr(steps_module, "ARRIVAL_PAUSE_SECONDS", 0.0)
    rig.github.isArriving = False
    build: Build = rig.build_finish(spec_make(target="github"))
    assert build.state == "failed"
    assert _states_list(build)[:3] == ["done", "failed", "pending"]
    assert build.stands == [
        "Repository FNNDSC/pl-probe exists on GitHub; "
        "the template's files may not have arrived in it."
    ]
    assert (rig.github.remotes / "FNNDSC" / "pl-probe.git").is_dir()


def test_build_github_without_credential_fails_the_check(rig: Rig) -> None:
    """Without a credential a github build stops at the check and creates nothing."""
    rig.credential = Credential(source="none")
    build: Build = rig.build_finish(spec_make(target="github"))
    assert build.state == "failed"
    assert build.steps[0].message.startswith("no GitHub credential")
    assert rig.github.generated == []


LOCK_PROBLEM: str = (
    "uv 0.0.0 cannot read the template's lockfile (error: Failed to parse `uv.lock`); "
    "a newer uv is needed"
)


def test_plan_runs_the_lockfile_check_in_the_cached_template(rig: Rig) -> None:
    """A readable lockfile leaves the plan valid; the check ran offline in the cache."""
    assert rig.service.plan_make(spec_make()).valid
    check = next(call for call in rig.runner.calls if call.argv[:2] == ["uv", "tree"])
    assert check.argv == ["uv", "tree", "--frozen", "--offline"]


def test_plan_refuses_when_uv_cannot_read_the_lockfile(rig: Rig) -> None:
    """An old uv makes the plan invalid, in plain words, for both targets."""
    rig.runner.isLockUnreadable = True
    for target in ("local", "github"):
        plan: Plan = rig.service.plan_make(spec_make(target=target))
        assert not plan.valid
        assert plan.problems == [LOCK_PROBLEM]
        assert plan.consequences == []


def test_build_with_unreadable_lockfile_stops_at_check_and_creates_nothing(rig: Rig) -> None:
    """The check step fails with the same words, logs uv's output, and nothing is created."""
    rig.runner.isLockUnreadable = True
    build: Build = rig.build_finish(spec_make(target="github"))
    assert build.state == "failed"
    assert _states_list(build) == ["failed"] + ["pending"] * 6
    assert build.steps[0].message == LOCK_PROBLEM
    logged: list[str] = [f"{line.kind} {line.text}" for line in build.steps[0].log]
    assert "command uv tree --frozen --offline" in logged
    assert "err error: Failed to parse `uv.lock`" in logged
    assert build.stands == []
    assert rig.github.generated == []
    assert not (rig.settings.workDir / "pl-probe").exists()


def test_build_logs_the_lockfile_check_when_it_passes(rig: Rig) -> None:
    """A passing lockfile check is in the check step's log like any other command."""
    build: Build = rig.build_finish(spec_make())
    assert build.state == "done", build.message
    assert any(line.text == "uv tree --frozen --offline" for line in build.steps[0].log)


def test_station_reflects_the_lockfile_once_the_template_is_cached(rig: Rig) -> None:
    """Before the cache exists the station does not ask; after, an old uv removes every target."""
    rig.runner.isLockUnreadable = True
    early: Station = rig.service.station_survey()
    assert early.targets == ["github", "local"]
    assert not any(call.argv[:2] == ["uv", "tree"] for call in rig.runner.calls)
    rig.service.plan_make(spec_make())
    late: Station = rig.service.station_survey()
    assert late.targets == []
    assert late.notes == [LOCK_PROBLEM[0].upper() + LOCK_PROBLEM[1:] + "."]
    rig.runner.isLockUnreadable = False
    healed: Station = rig.service.station_survey()
    assert (healed.targets, healed.notes) == (["github", "local"], [])
