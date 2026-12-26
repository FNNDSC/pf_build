"""Builds: the plan, the steps, the runner and the job store.

Key components:
    - workshop: ``Workshop``, everything a plan or a build works with.
    - plan: ``plan_make``.
    - steps: ``GITHUB_STEPS``, ``LOCAL_STEPS`` and ``BuildContext``.
    - store: ``JobStore``.
    - service: ``BuildService``, what the HTTP routes call.

Typical usage:
    from pf_build.build.service import BuildService

Dependencies:
    The ``host``, ``github`` and ``template`` packages.
"""

from __future__ import annotations
