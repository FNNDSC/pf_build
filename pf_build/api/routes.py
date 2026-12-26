"""The routes of the HTTP API, all under ``/api/v1``.

Key components:
    - router_build: the router, bound to a ``BuildService``.

Typical usage:
    app.include_router(router_build(service), prefix=API_PREFIX)

Dependencies:
    FastAPI and a ``BuildService``. Bodies and responses are the models of
    ``pf_build.models.api``; errors are FastAPI's ``{"detail": "..."}``.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from pf_build.build.service import BuildService
from pf_build.build.store import DestinationBusyError
from pf_build.models import Build, Plan, Spec, Station

API_PREFIX: str = "/api/v1"


def router_build(service: BuildService) -> APIRouter:
    """Build the API's router, bound to a service.

    Args:
        service: Answers every route.

    Returns:
        A router with ``GET /station``, ``POST /plans``, ``POST /builds``,
        ``GET /builds`` and ``GET /builds/{buildId}``.

    Example:
        >>> from pf_build.build.service import service_make
        >>> from pf_build.models import Settings
        >>> sorted({route.path for route in router_build(service_make(Settings())).routes})
        ['/builds', '/builds/{buildId}', '/plans', '/station']
    """
    router: APIRouter = APIRouter()

    @router.get("/station")
    def station_get() -> Station:
        """Report what this machine can do right now.

        Returns:
            The station.
        """
        return service.station_survey()

    @router.post("/plans")
    def plan_create(spec: Spec) -> Plan:
        """Work out what a build of a spec would do, and do none of it.

        Args:
            spec: The facts of the plugin.

        Returns:
            The plan; an unusable spec gives ``valid`` false, not an error.
        """
        return service.plan_make(spec)

    @router.post("/builds", status_code=status.HTTP_202_ACCEPTED)
    def build_create(spec: Spec) -> Build:
        """Start a build of a spec.

        Args:
            spec: The facts of the plugin.

        Returns:
            The build as it starts.

        Raises:
            HTTPException: 409 if a build for the same destination is running.
        """
        try:
            return service.build_start(spec)
        except DestinationBusyError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error

    @router.get("/builds")
    def builds_list() -> list[Build]:
        """List every build of this process.

        Returns:
            The builds, newest first.
        """
        return service.store.builds_list()

    @router.get("/builds/{buildId}")
    def build_get(buildId: str) -> Build:
        """Read one build.

        Args:
            buildId: The build's identifier.

        Returns:
            The build as it stands.

        Raises:
            HTTPException: 404 if there is no such build.
        """
        build: Build | None = service.store.build_get(buildId)
        if build is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"no build {buildId}")
        return build

    return router
