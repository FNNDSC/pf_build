"""The command line: the ``pf_build`` console script.

Key components:
    - main: ``main``, which serves the API and the UI on the loopback interface.

Typical usage:
    pf_build --port 8000

Dependencies:
    uvicorn.
"""

from __future__ import annotations
