"""GitHub: the local credential, the REST client, and handing git a token.

Key components:
    - credential: ``credential_find``.
    - client: ``GithubApi``, ``GithubClient`` and ``GithubError``.
    - auth: ``gitAuth_build`` and ``gitArgv_describe``.

Typical usage:
    from pf_build.github.client import GithubClient

Dependencies:
    Standard library and Pydantic; no GitHub library.
"""

from __future__ import annotations
