
"""Host validation and cross-origin request protection."""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit


_DEFAULT = {
    "localhost",
    "127.0.0.1",
    "::1",
    "backend",
    "testserver",
}


def allowed_hosts() -> set[str]:
    """Return permitted service hosts."""

    extra = {
        host.strip().lower().strip("[]")
        for host in os.getenv(
            "ACII_ALLOWED_HOSTS", ""
        ).split(",")
        if host.strip()
    }

    return _DEFAULT | extra


def _hostname(value: str) -> str:
    """Safely extract a hostname from a Host header."""

    if not value:
        return ""

    if value != value.strip():
        return ""

    if re.search(r"[\s/\\@?#,%]", value):
        return ""

    if value == "::1":
        return "::1"

    try:
        parsed = urlsplit("//" + value)

        if parsed.username or parsed.password:
            return ""

        if parsed.path or parsed.query or parsed.fragment:
            return ""

        # Accessing port validates its format and range.
        _ = parsed.port

        return (parsed.hostname or "").lower()

    except ValueError:
        return ""


def _valid_origin(origin: str, hosts: set[str]) -> bool:
    """Validate browser origins."""

    if not origin or origin == "null":
        return False

    if re.search(r"[\s\\]", origin):
        return False

    try:
        parsed = urlsplit(origin)

        if parsed.scheme not in ("http", "https"):
            return False

        if parsed.username or parsed.password:
            return False

        if parsed.path or parsed.query or parsed.fragment:
            return False

        _ = parsed.port

        hostname = (parsed.hostname or "").lower()

        return hostname in hosts

    except ValueError:
        return False


def check_request(
    method: str,
    host: str | None,
    origin: str | None,
) -> str | None:
    """Return None for allowed requests or a rejection reason."""

    hosts = allowed_hosts()

    if not host or _hostname(host) not in hosts:
        return (
            "host not allowed "
            "(this service is localhost-only)"
        )

    if method.upper() not in (
        "GET",
        "HEAD",
        "OPTIONS",
    ):
        if origin is not None:
            if not _valid_origin(origin, hosts):
                return "cross-origin request blocked"

    return None
