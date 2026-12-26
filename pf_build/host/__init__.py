"""The machine pf_build runs on: running commands and finding tools.

Key components:
    - command: ``Redactor``, ``CommandRunner`` and ``HostRunner``.
    - tools: ``tools_survey`` and ``python_find``.

Typical usage:
    from pf_build.host.command import HostRunner, Redactor

Dependencies:
    Standard library only.
"""

from __future__ import annotations
