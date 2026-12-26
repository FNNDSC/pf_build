"""The data that crosses the HTTP boundary, in both directions.

Field names are lowerCamelCase and are the JSON names: there are no aliases.
The web UI is written against exactly these shapes.

Key components:
    - Spec: the few facts a plugin is made from; the body of every POST.
    - Plan, PlanAction: what a build would do, from a bootstrap dry run.
    - Build, Step, LogLine, Result: a build and its progress.
    - Station, Tool, Identity, Owner: what this machine can do right now.

Typical usage:
    spec = Spec(name="pl-x", description="Does x", owner="FNNDSC",
                email="dev@example.org", target="local")
    spec.model_dump_json()

Dependencies:
    Pydantic v2. Times are ISO 8601 in UTC, as strings ending in ``Z``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Target = Literal["github", "local"]
Visibility = Literal["public", "private"]
CredentialSource = Literal["environment", "gh", "none"]
OwnerKind = Literal["user", "organization"]
BuildState = Literal["running", "done", "failed"]
StepState = Literal["pending", "running", "done", "failed"]
LogKind = Literal["command", "out", "err", "note"]


class Tool(BaseModel):
    """One command-line tool a build needs, and whether this machine has it.

    Attributes:
        name: The command, such as ``git``.
        found: True when the command ran and reported a version.
        version: The version it reported, such as ``2.43.0``; empty if not found.

    Example:
        >>> Tool(name="git", found=True, version="2.43.0").found
        True
    """

    name: str
    found: bool
    version: str


class Owner(BaseModel):
    """A GitHub account a repository can be created under.

    Attributes:
        login: The account's name on GitHub.
        kind: Whether it is the user or one of their organizations.

    Example:
        >>> Owner(login="FNNDSC", kind="organization").kind
        'organization'
    """

    login: str
    kind: OwnerKind


class Identity(BaseModel):
    """Who the local GitHub credential belongs to.

    Attributes:
        login: The user's GitHub login.
        name: The user's display name, or ``None`` if they set none.
        owners: Accounts to create under: the user first, then their organizations.

    Example:
        >>> Identity(login="ada", name=None, owners=[Owner(login="ada", kind="user")]).login
        'ada'
    """

    login: str
    name: str | None
    owners: list[Owner]


class Station(BaseModel):
    """What this machine can do right now.

    Attributes:
        version: Version of pf_build.
        template: The template, as ``owner/repository``.
        workDir: Directory that clones land in.
        tools: The tools a build needs: git, python3 and uv.
        credential: Where the GitHub credential came from, or ``none``.
        identity: Whose credential it is; ``None`` without a working credential.
        targets: The targets that can be used now.
        notes: Plain sentences saying why anything is unavailable.

    Example:
        >>> station = Station(version="0.2.0", template="FNNDSC/python-chrisapp-template",
        ...     workDir="/home/u/pf_build", tools=[], credential="none", identity=None,
        ...     targets=["local"], notes=[])
        >>> station.targets
        ['local']
    """

    version: str
    template: str
    workDir: str
    tools: list[Tool]
    credential: CredentialSource
    identity: Identity | None
    targets: list[Target]
    notes: list[str]


class Spec(BaseModel):
    """The few facts a new plugin repository is made from.

    Nothing here is validated beyond its type: the template's ``bootstrap.py``
    is the judge of names, so an unusable name comes back as a problem in a
    ``Plan`` and not as a rejected request.

    Attributes:
        name: Name of the plugin and of its repository, such as ``pl-brain_volume``.
        package: Python package and command name; ``None`` derives it from ``name``.
        title: A few words shown as the plugin's title; ``None`` uses ``name``.
        description: One sentence saying what the plugin does.
        owner: GitHub user or organization that owns the plugin.
        email: Contact address of the authors.
        target: ``github`` to create and push a repository, ``local`` for a
            directory on this machine and nothing else.
        visibility: Whether the GitHub repository is public or private; unused
            by the ``local`` target.

    Example:
        >>> spec = Spec(name="pl-x", description="Does x", owner="FNNDSC",
        ...     email="dev@example.org", target="local")
        >>> spec.package is None, spec.visibility
        (True, 'public')
    """

    name: str
    package: str | None = None
    title: str | None = None
    description: str
    owner: str
    email: str
    target: Target
    visibility: Visibility = "public"


class PlanAction(BaseModel):
    """One change bootstrap makes to the template's files.

    Attributes:
        verb: ``remove``, ``rewrite``, ``move`` or ``write``.
        detail: The file acted on; for ``move``, ``old -> new``.

    Example:
        >>> PlanAction(verb="move", detail="plname/plname.py -> x/x.py").verb
        'move'
    """

    verb: str
    detail: str


class Plan(BaseModel):
    """What a build of a spec would do, worked out without doing any of it.

    Attributes:
        valid: True when a build of this spec can start.
        problems: Why not, one plain sentence each; empty when ``valid``.
        name: The plugin name as bootstrap resolved it.
        package: The package name as bootstrap resolved it.
        title: The title as bootstrap resolved it.
        destination: URL of the repository, or the local path; empty when the
            name cannot be part of either.
        actions: The file changes bootstrap would make, in order.
        templateCommit: Commit of the cached template clone the plan was made from.
        consequences: Plain sentences saying what a build will do to the world.

    Example:
        >>> plan = Plan(valid=False, problems=["email is not an address"], name="pl-x",
        ...     package="x", title="pl-x", destination="", actions=[], templateCommit="",
        ...     consequences=[])
        >>> plan.valid
        False
    """

    valid: bool
    problems: list[str]
    name: str
    package: str
    title: str
    destination: str
    actions: list[PlanAction]
    templateCommit: str
    consequences: list[str]


class LogLine(BaseModel):
    """One line of a step's log.

    Attributes:
        kind: ``command`` for a command about to run, as one readable line;
            ``out`` and ``err`` for a line it wrote; ``note`` for a remark by
            pf_build itself.
        text: The line, without its newline, with any credential redacted.

    Example:
        >>> LogLine(kind="command", text="git init -b main").kind
        'command'
    """

    kind: LogKind
    text: str


class Step(BaseModel):
    """One step of a build.

    Attributes:
        key: Stable name of the step, such as ``clone``.
        title: A few words for a person, in sentence case.
        state: ``pending`` until the build reaches it, then ``running``, then
            ``done`` or ``failed``.
        startedAt: When it started, or ``None``.
        endedAt: When it ended, or ``None``.
        message: How it ended, in one sentence; empty until it ends.
        log: What it ran and what that printed, growing while it runs.

    Example:
        >>> Step(key="clone", title="Clone the repository").state
        'pending'
    """

    key: str
    title: str
    state: StepState = "pending"
    startedAt: str | None = None
    endedAt: str | None = None
    message: str = ""
    log: list[LogLine] = []


class Result(BaseModel):
    """What a finished build made.

    Attributes:
        repoUrl: URL of the repository on GitHub; ``None`` for the local target.
        clonePath: Directory of the plugin on this machine.
        package: Name of the plugin's Python package.
        commit: Sha of the commit the build made.
        templateCommit: Commit of the template the plugin was made from.
        next: Shell lines a developer runs next, in order.

    Example:
        >>> Result(repoUrl=None, clonePath="/home/u/pf_build/pl-x", package="x",
        ...     commit="1a2b3c4", templateCommit="5d6e7f8", next=["cd /home/u/pf_build/pl-x"]).next
        ['cd /home/u/pf_build/pl-x']
    """

    repoUrl: str | None
    clonePath: str
    package: str
    commit: str
    templateCommit: str
    next: list[str]


class Build(BaseModel):
    """One build: its spec, its steps, and what it left behind.

    Attributes:
        id: Identifier of the build within this process.
        spec: The spec it was started with.
        state: ``running``, then ``done`` or ``failed``.
        steps: Every step of the target, in order.
        startedAt: When the build started.
        endedAt: When it ended, or ``None`` while it runs.
        message: Where the build stands, in one sentence.
        stands: What now exists because of this build, one plain sentence each.
            Nothing is deleted when a build fails, so this is the list of what
            to look at or remove by hand.
        result: What it made; ``None`` unless ``state`` is ``done``.

    Example:
        >>> spec = Spec(name="pl-x", description="Does x", owner="FNNDSC",
        ...     email="dev@example.org", target="local")
        >>> Build(id="b1", spec=spec, state="running", steps=[],
        ...     startedAt="2026-01-01T00:00:00.000Z").result is None
        True
    """

    id: str
    spec: Spec
    state: BuildState
    steps: list[Step]
    startedAt: str
    endedAt: str | None = None
    message: str = ""
    stands: list[str] = []
    result: Result | None = None
