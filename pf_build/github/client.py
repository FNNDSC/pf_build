"""A small GitHub REST client on the standard library.

It knows the four things pf_build asks of GitHub: who the credential belongs
to, whether a repository exists, whether a file has arrived in one, and making
a repository from a template. The token goes in the ``Authorization`` header
and nowhere else.

Key components:
    - GithubApi: the interface builds and plans use; tests supply a fake.
    - GithubClient: the implementation that talks to api.github.com.
    - GithubError: any answer that is not the one asked for.

Typical usage:
    client = GithubClient(token)
    identity = client.identity_get()
    if not client.repo_checkExists("FNNDSC", "pl-x"):
        ...

Dependencies:
    ``urllib.request`` and Pydantic. Only ``repo_generate`` writes to GitHub.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import Protocol

from pydantic import BaseModel, TypeAdapter, ValidationError

from pf_build.models import Identity, Owner, RepoCreated

GITHUB_API: str = "https://api.github.com"
API_VERSION: str = "2022-11-28"
USER_AGENT: str = "pf_build"
REQUEST_TIMEOUT_SECONDS: float = 30.0
ORGANIZATIONS_PER_PAGE: int = 100
NO_STATUS: int = 0


class GithubError(Exception):
    """GitHub did not give the answer that was asked for.

    Attributes:
        status: The HTTP status, or 0 if GitHub was not reached.

    Example:
        >>> error = GithubError(403, "Resource not accessible")
        >>> error.status, str(error)
        (403, 'HTTP 403: Resource not accessible')
    """

    status: int

    def __init__(self, status: int, reason: str) -> None:
        """Record the status and say what happened.

        Args:
            status: The HTTP status, or 0 if GitHub was not reached.
            reason: GitHub's message, or the network error.
        """
        super().__init__(f"HTTP {status}: {reason}" if status else reason)
        self.status = status


class GithubApi(Protocol):
    """What pf_build asks of GitHub.

    Example:
        >>> api: GithubApi = GithubClient("token")
        >>> api.repo_checkExists("FNNDSC", "pl-x")  # doctest: +SKIP
        False
    """

    def identity_get(self) -> Identity:
        """Say whose credential this is, and which organizations they are in.

        Returns:
            The user, with the accounts they can create repositories under.

        Raises:
            GithubError: If GitHub refuses the credential or cannot be reached.

        Example:
            >>> GithubClient("token").identity_get().login  # doctest: +SKIP
            'ada'
        """
        ...

    def repo_checkExists(self, owner: str, name: str) -> bool:
        """Say whether a repository exists.

        Args:
            owner: The user or organization.
            name: The repository's name.

        Returns:
            True if it exists; False only when GitHub answers 404.

        Raises:
            GithubError: On any other answer, so that an error is never taken
                for a free name.

        Example:
            >>> GithubClient("token").repo_checkExists("FNNDSC", "pl-x")  # doctest: +SKIP
            False
        """
        ...

    def file_checkExists(self, owner: str, name: str, path: str) -> bool:
        """Say whether a file is on a repository's default branch.

        Args:
            owner: The user or organization.
            name: The repository's name.
            path: Path of the file in the repository.

        Returns:
            True if it is there; False when GitHub answers 404.

        Raises:
            GithubError: On any other answer.

        Example:
            >>> GithubClient("token").file_checkExists("a", "b", "bootstrap.py")  # doctest: +SKIP
            True
        """
        ...

    def repo_generate(
        self, owner: str, name: str, description: str, isPrivate: bool
    ) -> RepoCreated:
        """Create a repository from the template. This writes to GitHub.

        Args:
            owner: The user or organization the new repository belongs to.
            name: The new repository's name.
            description: Its one-line description.
            isPrivate: True for a private repository.

        Returns:
            The new repository. Its files may take a moment to arrive.

        Raises:
            GithubError: If GitHub refuses.

        Example:
            >>> GithubClient("token").repo_generate("a", "pl-x", "X", False)  # doctest: +SKIP
            RepoCreated(htmlUrl='https://github.com/a/pl-x', ...)
        """
        ...


class _UserWire(BaseModel):
    """The part of GitHub's ``GET /user`` answer that is used.

    Attributes:
        login: The user's login.
        name: The user's display name, if any.
    """

    login: str
    name: str | None = None


class _OrganizationWire(BaseModel):
    """The part of one entry of GitHub's ``GET /user/orgs`` answer that is used.

    Attributes:
        login: The organization's login.
    """

    login: str


@dataclass(frozen=True)
class _Reply:
    """An HTTP answer from GitHub.

    Attributes:
        status: The HTTP status.
        body: The response body, decoded.
    """

    status: int
    body: str

    @property
    def reason(self) -> str:
        """GitHub's ``message`` if the body has one, else the status phrase."""
        try:
            parsed: object = json.loads(self.body)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and isinstance(parsed.get("message"), str):
            return str(parsed["message"])
        try:
            return HTTPStatus(self.status).phrase
        except ValueError:
            return "unexpected answer"


def _path_quote(*parts: str) -> str:
    """Join path segments into a URL path, quoting each one.

    Args:
        *parts: The segments; a segment may hold any character.

    Returns:
        The path with a leading slash; a slash inside a segment is escaped.
    """
    return "/" + "/".join(urllib.parse.quote(part, safe="") for part in parts)


class GithubClient:
    """Talks to api.github.com with one token.

    Attributes:
        templateOwner: Owner of the template repository.
        templateRepo: Name of the template repository.

    Example:
        >>> client = GithubClient("token", "FNNDSC", "python-chrisapp-template")
        >>> client.templateRepo
        'python-chrisapp-template'
    """

    templateOwner: str
    templateRepo: str

    def __init__(
        self,
        token: str,
        templateOwner: str = "FNNDSC",
        templateRepo: str = "python-chrisapp-template",
    ) -> None:
        """Bind the client to a token and a template.

        Args:
            token: The GitHub token, sent only as an ``Authorization`` header.
            templateOwner: Owner of the template repository.
            templateRepo: Name of the template repository.
        """
        self._token: str = token
        self.templateOwner = templateOwner
        self.templateRepo = templateRepo

    def identity_get(self) -> Identity:
        """Say whose credential this is, and which organizations they are in.

        Returns:
            The user, with owners listed user first, then organizations in
            the order GitHub gives them (the first hundred).

        Raises:
            GithubError: If GitHub refuses the credential, cannot be reached,
                or answers in a shape that is not understood.

        Example:
            >>> GithubClient("token").identity_get().owners[0].kind  # doctest: +SKIP
            'user'
        """
        userReply: _Reply = self._reply_require("GET", "/user")
        orgsReply: _Reply = self._reply_require(
            "GET", f"/user/orgs?per_page={ORGANIZATIONS_PER_PAGE}"
        )
        try:
            user: _UserWire = _UserWire.model_validate_json(userReply.body)
            organizations: list[_OrganizationWire] = TypeAdapter(
                list[_OrganizationWire]
            ).validate_json(orgsReply.body)
        except ValidationError as error:
            raise GithubError(NO_STATUS, "GitHub's answer was not understood") from error
        owners: list[Owner] = [Owner(login=user.login, kind="user")]
        owners.extend(Owner(login=each.login, kind="organization") for each in organizations)
        return Identity(login=user.login, name=user.name, owners=owners)

    def repo_checkExists(self, owner: str, name: str) -> bool:
        """Say whether a repository exists.

        Args:
            owner: The user or organization.
            name: The repository's name.

        Returns:
            True if it exists; False only when GitHub answers 404.

        Raises:
            GithubError: On any other answer.

        Example:
            >>> GithubClient("token").repo_checkExists("FNNDSC", "pl-x")  # doctest: +SKIP
            False
        """
        return self._resource_checkExists(_path_quote("repos", owner, name))

    def file_checkExists(self, owner: str, name: str, path: str) -> bool:
        """Say whether a file is on a repository's default branch.

        Args:
            owner: The user or organization.
            name: The repository's name.
            path: Path of the file in the repository.

        Returns:
            True if it is there; False when GitHub answers 404.

        Raises:
            GithubError: On any other answer.

        Example:
            >>> GithubClient("token").file_checkExists("a", "b", "bootstrap.py")  # doctest: +SKIP
            True
        """
        segments: list[str] = ["repos", owner, name, "contents", *path.split("/")]
        return self._resource_checkExists(_path_quote(*segments))

    def repo_generate(
        self, owner: str, name: str, description: str, isPrivate: bool
    ) -> RepoCreated:
        """Create a repository from the template. This writes to GitHub.

        Args:
            owner: The user or organization the new repository belongs to.
            name: The new repository's name.
            description: Its one-line description.
            isPrivate: True for a private repository.

        Returns:
            The new repository. Its files may take a moment to arrive.

        Raises:
            GithubError: If GitHub refuses, cannot be reached, or answers in a
                shape that is not understood.

        Example:
            >>> GithubClient("token").repo_generate("a", "pl-x", "X", False)  # doctest: +SKIP
            RepoCreated(htmlUrl='https://github.com/a/pl-x', ...)
        """
        path: str = _path_quote("repos", self.templateOwner, self.templateRepo, "generate")
        body: dict[str, object] = {
            "owner": owner,
            "name": name,
            "description": description,
            "private": isPrivate,
            "include_all_branches": False,
        }
        reply: _Reply = self._request_send("POST", path, body)
        if reply.status != HTTPStatus.CREATED:
            raise GithubError(reply.status, reply.reason)
        try:
            return RepoCreated.model_validate_json(reply.body)
        except ValidationError as error:
            raise GithubError(NO_STATUS, "GitHub's answer was not understood") from error

    def _resource_checkExists(self, path: str) -> bool:
        """Say whether a GET of a path answers 200 or 404.

        Args:
            path: An API path, already quoted.

        Returns:
            True for 200, False for 404.

        Raises:
            GithubError: On any other answer.
        """
        reply: _Reply = self._request_send("GET", path)
        if reply.status == HTTPStatus.OK:
            return True
        if reply.status == HTTPStatus.NOT_FOUND:
            return False
        raise GithubError(reply.status, reply.reason)

    def _reply_require(self, method: str, path: str) -> _Reply:
        """Send a request and insist on a 200.

        Args:
            method: The HTTP method.
            path: An API path, already quoted.

        Returns:
            The answer.

        Raises:
            GithubError: If the status is not 200.
        """
        reply: _Reply = self._request_send(method, path)
        if reply.status != HTTPStatus.OK:
            raise GithubError(reply.status, reply.reason)
        return reply

    def _request_send(
        self, method: str, path: str, body: Mapping[str, object] | None = None
    ) -> _Reply:
        """Send one request to api.github.com.

        Args:
            method: The HTTP method.
            path: An API path, already quoted, with its leading slash.
            body: A JSON body, for a POST.

        Returns:
            The answer, whatever its status.

        Raises:
            GithubError: If GitHub could not be reached at all.
        """
        headers: dict[str, str] = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self._token}",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": API_VERSION,
        }
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request: urllib.request.Request = urllib.request.Request(
            GITHUB_API + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return _Reply(status=response.status, body=response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return _Reply(status=error.code, body=error.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            reason: object = getattr(error, "reason", error)
            raise GithubError(NO_STATUS, f"GitHub could not be reached: {reason}") from error
