"""The HTTP API: the FastAPI application, its routes and its request guard.

Key components:
    - app: ``app_build`` and ``app_make``.
    - routes: ``router_build``.
    - guard: ``request_check``.

Typical usage:
    from pf_build.api.app import app_make

Dependencies:
    FastAPI.
"""

from __future__ import annotations
