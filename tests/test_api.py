"""The HTTP API through FastAPI's TestClient: routes, status codes, guard, JSON names."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pf_build.api.app import app_build
from tests.support import BASE_URL, TOKEN, Rig, rig_make

Json = dict[str, object]
SPEC: Json = {
    "name": "pl-probe",
    "description": "Probes a thing",
    "owner": "FNNDSC",
    "email": "dev@example.org",
    "target": "local",
}


@pytest.fixture(name="client")
def _client_provide(rig: Rig) -> TestClient:
    """Give a client that speaks to the rig's service as a local browser would.

    Args:
        rig: The service on the fakes.

    Returns:
        The client, addressing ``127.0.0.1`` on the configured port.
    """
    return TestClient(app_build(rig.service), base_url=BASE_URL)


def test_station_has_the_contract_fields(client: TestClient) -> None:
    """GET /station gives the station, in lowerCamelCase."""
    response = client.get("/api/v1/station")
    assert response.status_code == 200
    body: Json = response.json()
    assert set(body) == {
        "version",
        "template",
        "workDir",
        "tools",
        "credential",
        "identity",
        "targets",
        "notes",
    }
    assert body["version"] == "0.2.0"
    assert body["template"] == "FNNDSC/python-chrisapp-template"
    assert body["targets"] == ["github", "local"]
    assert body["identity"] == {
        "login": "ada",
        "name": "Ada Lovelace",
        "owners": [
            {"login": "ada", "kind": "user"},
            {"login": "FNNDSC", "kind": "organization"},
        ],
    }
    assert TOKEN not in response.text


def test_plans_valid_and_invalid_are_both_200(client: TestClient) -> None:
    """POST /plans answers 200 for a usable spec and for an unusable one."""
    good = client.post("/api/v1/plans", json=SPEC)
    assert good.status_code == 200
    plan: Json = good.json()
    assert set(plan) == {
        "valid",
        "problems",
        "name",
        "package",
        "title",
        "destination",
        "actions",
        "templateCommit",
        "consequences",
    }
    assert plan["valid"] is True
    assert plan["actions"][0] == {"verb": "remove", "detail": "bootstrap.py"}
    bad = client.post("/api/v1/plans", json={**SPEC, "email": "nobody"})
    assert bad.status_code == 200
    assert bad.json()["valid"] is False
    assert bad.json()["problems"] == ['email "nobody" is not an address']
    assert client.post("/api/v1/plans", json={"name": "pl-x"}).status_code == 422
    assert client.post("/api/v1/plans", json={**SPEC, "target": "elsewhere"}).status_code == 422


def test_builds_start_read_and_list(client: TestClient) -> None:
    """POST /builds answers 202 with the build; it can then be read and listed."""
    started = client.post("/api/v1/builds", json={**SPEC, "target": "github"})
    assert started.status_code == 202
    build: Json = started.json()
    assert set(build) == {
        "id",
        "spec",
        "state",
        "steps",
        "startedAt",
        "endedAt",
        "message",
        "stands",
        "result",
    }
    assert build["state"] == "running"
    assert build["spec"]["visibility"] == "public"
    assert [step["state"] for step in build["steps"]] == ["pending"] * 7
    assert set(build["steps"][0]) == {
        "key",
        "title",
        "state",
        "startedAt",
        "endedAt",
        "message",
        "log",
    }
    assert str(build["startedAt"]).endswith("Z")
    read = client.get(f"/api/v1/builds/{build['id']}")
    assert read.status_code == 200
    done: Json = read.json()
    assert done["state"] == "done"
    assert set(done["result"]) == {
        "repoUrl",
        "clonePath",
        "package",
        "commit",
        "templateCommit",
        "next",
    }
    assert set(done["steps"][3]["log"][0]) == {"kind", "text"}
    second = client.post("/api/v1/builds", json={**SPEC, "name": "pl-second"})
    listed = client.get("/api/v1/builds")
    assert [each["id"] for each in listed.json()] == [second.json()["id"], build["id"]]
    for response in (started, read, listed):
        assert TOKEN not in response.text
    assert client.get("/api/v1/builds/nope").status_code == 404
    assert client.get("/api/v1/builds/nope").json() == {"detail": "no build nope"}


def test_build_for_a_busy_destination_is_409(tmp_path: Path) -> None:
    """A second build for a destination that is still being built is refused."""
    held: list[object] = []
    rig: Rig = rig_make(tmp_path, launch=held.append)
    client: TestClient = TestClient(app_build(rig.service), base_url=BASE_URL)
    assert client.post("/api/v1/builds", json=SPEC).status_code == 202
    again = client.post("/api/v1/builds", json={**SPEC, "target": "github"})
    assert again.status_code == 409
    assert "already running" in again.json()["detail"]
    assert client.post("/api/v1/builds", json={**SPEC, "name": "pl-other"}).status_code == 202
    assert len(held) == 2


def test_guard_refuses_foreign_hosts_and_origins(rig: Rig, client: TestClient) -> None:
    """A request for another host, or from another site, is refused before any route runs."""
    rebound: TestClient = TestClient(app_build(rig.service), base_url="http://evil.example:8000")
    assert rebound.get("/api/v1/station").status_code == 403
    assert rebound.post("/api/v1/builds", json=SPEC).status_code == 403
    hostile = client.post("/api/v1/builds", json=SPEC, headers={"Origin": "https://evil.example"})
    assert hostile.status_code == 403
    assert "evil.example" in hostile.json()["detail"]
    assert client.get("/api/v1/builds").json() == []
    proxied = client.get("/api/v1/builds", headers={"Origin": "http://localhost:5173"})
    assert proxied.status_code == 200
    assert "access-control-allow-origin" not in proxied.headers
    preflight = client.options(
        "/api/v1/builds",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert preflight.status_code == 403


def test_ui_is_served_when_built_and_api_takes_precedence(tmp_path: Path) -> None:
    """With a built UI its files are served at /, and /api still answers."""
    rig: Rig = rig_make(tmp_path)
    rig.settings.uiDir.mkdir()
    (rig.settings.uiDir / "index.html").write_text("<h1>pf_build</h1>", encoding="utf-8")
    client: TestClient = TestClient(app_build(rig.service), base_url=BASE_URL)
    assert client.get("/").text == "<h1>pf_build</h1>"
    assert client.get("/api/v1/builds").json() == []
    foreign: TestClient = TestClient(app_build(rig.service), base_url="http://evil.example")
    assert foreign.get("/").status_code == 403


def test_no_ui_means_no_root(client: TestClient) -> None:
    """Without a built UI there is nothing at /."""
    assert client.get("/").status_code == 404
