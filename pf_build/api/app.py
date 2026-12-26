"""The FastAPI application: the guard, the API, and the built UI if there is one.

Key components:
    - app_build: the application for a given service.
    - app_make: the application for the real machine, from the environment.

Typical usage:
    uvicorn.run(app_make(), host="127.0.0.1", port=8000)

Dependencies:
    FastAPI. No CORS middleware: every request passes the guard of
    ``pf_build.api.guard`` instead.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from pf_build import __version__
from pf_build.api.guard import request_check
from pf_build.api.routes import API_PREFIX, router_build
from pf_build.build.service import BuildService, service_make
from pf_build.models import Settings

TITLE: str = "pf_build"
DESCRIPTION: str = "Make a ChRIS plugin repository from python-chrisapp-template."
UI_ENTRY: str = "index.html"


def app_build(service: BuildService) -> FastAPI:
    """Build the application for a service.

    Args:
        service: Answers the API; its settings give the port the guard
            insists on and the directory of the built UI.

    Returns:
        The application: every request guarded, the API under ``/api/v1``,
        and the built UI at ``/`` when ``uiDir`` holds one.

    Example:
        >>> from fastapi.testclient import TestClient
        >>> app = app_build(service_make(Settings(port=8000)))
        >>> TestClient(app, base_url="http://evil.example").get("/api/v1/builds").status_code
        403
        >>> TestClient(app, base_url="http://127.0.0.1:8000").get("/api/v1/builds").json()
        []
    """
    settings: Settings = service.settings
    app: FastAPI = FastAPI(title=TITLE, version=__version__, description=DESCRIPTION)

    @app.middleware("http")
    async def request_guard(
        request: Request, proceed: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Refuse a request that did not come from this machine for this service.

        Args:
            request: The incoming request.
            proceed: Passes the request on to the routes.

        Returns:
            A 403 with the reason, or the route's own response.
        """
        reason: str | None = request_check(
            request.headers.get("host"), request.headers.get("origin"), settings.port
        )
        if reason is not None:
            return JSONResponse({"detail": reason}, status_code=status.HTTP_403_FORBIDDEN)
        return await proceed(request)

    app.include_router(router_build(service), prefix=API_PREFIX)
    if (settings.uiDir / UI_ENTRY).is_file():
        app.mount("/", StaticFiles(directory=settings.uiDir, html=True), name="ui")
    return app


def app_make() -> FastAPI:
    """Build the application for the real machine, from ``PF_BUILD_*`` variables.

    Returns:
        The application, for ``uvicorn --factory pf_build.api.app:app_make``.

    Example:
        >>> app_make().title
        'pf_build'
    """
    return app_build(service_make(Settings()))
