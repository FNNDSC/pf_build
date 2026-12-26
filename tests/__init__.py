"""Tests of pf_build. Nothing here touches the network or GitHub.

Key components:
    - support: a fixture template, a fake GitHub and a runner that fakes uv and ruff.
    - fixtures/bootstrap.py: a small script that honours the template's contract.

Typical usage:
    pytest

Dependencies:
    pytest, git and python3.
"""

from __future__ import annotations
