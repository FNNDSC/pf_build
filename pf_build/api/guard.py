"""Refuse requests that a hostile web page could have caused.

The service acts with the developer's GitHub credential and has no login, so
its only protection is that requests must come from this machine and be meant
for it. A page on another site can make the browser send requests to
``127.0.0.1``, directly or by pointing its own host name at the loopback
address (DNS rebinding). Two checks stop both: the ``Host`` header must name
this service on a loopback name, and an ``Origin`` header, which browsers add
to every cross-site request that can change anything, must be a loopback origin.

Key components:
    - request_check: judge one request's ``Host`` and ``Origin`` headers.
    - host_checkIsOurs: whether a ``Host`` header names this service.
    - origin_checkIsLocal: whether an ``Origin`` header is a loopback origin.

Typical usage:
    reason = request_check(request.headers.get("host"), request.headers.get("origin"), port)
    if reason is not None:
        return JSONResponse({"detail": reason}, status_code=403)

Dependencies:
    Standard library only. There is deliberately no CORS support: the UI's
    development server proxies ``/api`` to this service, rewriting ``Host``.
"""

from __future__ import annotations

from urllib.parse import SplitResult, urlsplit

LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "[::1]"})
LOOPBACK_HOSTNAMES: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})
ORIGIN_SCHEMES: frozenset[str] = frozenset({"http", "https"})
HTTP_DEFAULT_PORT: int = 80


def host_checkIsOurs(host: str | None, port: int) -> bool:
    """Say whether a ``Host`` header names this service.

    Args:
        host: The header's value, or ``None`` if the request has none.
        port: The port the service listens on.

    Returns:
        True for ``localhost``, ``127.0.0.1`` or ``[::1]`` with exactly this
        port; the port may be left out only when it is 80.

    Example:
        >>> host_checkIsOurs("127.0.0.1:8000", 8000), host_checkIsOurs("LOCALHOST:8000", 8000)
        (True, True)
        >>> host_checkIsOurs("evil.example:8000", 8000), host_checkIsOurs("localhost:5173", 8000)
        (False, False)
    """
    if host is None:
        return False
    text: str = host.strip().lower()
    if text in LOOPBACK_HOSTS:
        return port == HTTP_DEFAULT_PORT
    name, _, portText = text.rpartition(":")
    return name in LOOPBACK_HOSTS and portText == str(port)


def origin_checkIsLocal(origin: str) -> bool:
    """Say whether an ``Origin`` header is a loopback origin.

    Args:
        origin: The header's value.

    Returns:
        True for ``http`` or ``https`` on ``localhost``, ``127.0.0.1`` or
        ``[::1]``, on any port: the UI's development server has its own.
        False for anything else, ``null`` included.

    Example:
        >>> origin_checkIsLocal("http://localhost:5173"), origin_checkIsLocal("http://[::1]:8000")
        (True, True)
        >>> origin_checkIsLocal("https://evil.example"), origin_checkIsLocal("null")
        (False, False)
        >>> origin_checkIsLocal("http://localhost.evil.example")
        False
    """
    try:
        parts: SplitResult = urlsplit(origin.strip())
        _ = parts.port
    except ValueError:
        return False
    if parts.scheme not in ORIGIN_SCHEMES or parts.username is not None:
        return False
    return parts.hostname in LOOPBACK_HOSTNAMES and parts.path in ("", "/")


def request_check(host: str | None, origin: str | None, port: int) -> str | None:
    """Judge one request by its ``Host`` and ``Origin`` headers.

    Args:
        host: The ``Host`` header, or ``None``.
        origin: The ``Origin`` header, or ``None`` if the request has none.
        port: The port the service listens on.

    Returns:
        ``None`` if the request may proceed; otherwise why it is refused.

    Example:
        >>> request_check("127.0.0.1:8000", None, 8000) is None
        True
        >>> request_check("127.0.0.1:8000", "https://evil.example", 8000)
        'requests from the origin https://evil.example are refused'
        >>> request_check("rebound.evil.example:8000", None, 8000)
        'this service answers only as localhost, 127.0.0.1 or [::1] on port 8000'
    """
    if not host_checkIsOurs(host, port):
        return f"this service answers only as localhost, 127.0.0.1 or [::1] on port {port}"
    if origin is not None and not origin_checkIsLocal(origin):
        return f"requests from the origin {origin} are refused"
    return None
