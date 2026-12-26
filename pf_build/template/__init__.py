"""The template: its cached clone, and its bootstrap's flags and dry-run output.

Key components:
    - bootstrap: ``bootstrapArgv_build`` and ``dryRun_parse``.
    - cache: ``TemplateCache``.

Typical usage:
    from pf_build.template.cache import TemplateCache

Dependencies:
    git, and the contract of python-chrisapp-template's ``bootstrap.py``.
"""

from __future__ import annotations
