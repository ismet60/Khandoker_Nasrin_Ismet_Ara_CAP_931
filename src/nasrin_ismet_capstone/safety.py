"""Network safety for server-side fetching (SSRF protection).

An agent that can fetch any URL could be tricked - by a user or by text on a
web page - into reading internal addresses such as http://127.0.0.1 or a
cloud metadata endpoint. Every URL is checked here before AND after each
redirect.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

BLOCKED_HOSTS = {"localhost", "metadata.google.internal"}
BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".home", ".corp")


class UnsafeURLError(ValueError):
    """Raised when a URL must not be fetched."""


def _ip_is_public(ip_text: str) -> bool:
    ip = ipaddress.ip_address(ip_text)
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified)


def check_public_url(url: str, *, resolve: bool = True) -> str:
    """Return the URL if it is safe to fetch, otherwise raise UnsafeURLError."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise UnsafeURLError("Only http(s) URLs can be fetched.")
    if parts.username or parts.password:
        raise UnsafeURLError("URLs with credentials are not allowed.")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeURLError("URL has no host.")
    if host in BLOCKED_HOSTS or host.endswith(BLOCKED_SUFFIXES):
        raise UnsafeURLError("Internal host names are blocked.")
    if parts.port not in (None, 80, 443):
        raise UnsafeURLError("Only standard web ports are allowed.")
    try:  # A literal IP address in the URL
        if not _ip_is_public(host):
            raise UnsafeURLError("Private or local IP addresses are blocked.")
        return url
    except ValueError as exc:
        if isinstance(exc, UnsafeURLError):
            raise
    if resolve:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror as exc:
            raise UnsafeURLError(f"Host could not be resolved: {host}") from exc
        if not infos or not all(_ip_is_public(info[4][0]) for info in infos):
            raise UnsafeURLError("Host resolves to a private or local address.")
    return url
