"""Make a ChRIS plugin repository from python-chrisapp-template, from a local web service.

pf_build runs on the developer's own machine, under the developer's own GitHub
credential, and is kept as a working reference and design sandbox.

Key components:
    - __version__: the package version, read by ``pyproject.toml``.

Typical usage:
    pf_build            # serve the API and the UI on http://127.0.0.1:8000

Dependencies:
    FastAPI, Pydantic v2, pydantic-settings and uvicorn; ``git``, ``python3``
    and ``uv`` on PATH for the builds themselves.
"""

from __future__ import annotations

__version__: str = "0.2.0"
