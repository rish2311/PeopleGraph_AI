"""SSRF protection for outbound HTTP requests to untrusted domains."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeURLError(ValueError):
    """Raised when a URL fails scheme, host, or IP safety checks."""


ALLOWED_SCHEMES = frozenset({"http", "https"})
BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.goog",
    }
)


def _is_public_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    if ip.is_private or ip.is_loopback or ip.is_link_local:
        return False
    if ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    if getattr(ip, "is_site_local", False):
        return False
    return True


def validate_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate that ``url`` is an http(s) URL pointing strictly to public IPs.

    Raises ``UnsafeURLError`` if the scheme, hostname, or resolved IP is unsafe.
    """
    if not url or not isinstance(url, str):
        raise UnsafeURLError("Empty URL.")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURLError(f"Disallowed URL scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise UnsafeURLError("URL is missing a hostname.")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are not allowed.")

    hostname = parsed.hostname.strip().lower().rstrip(".")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise UnsafeURLError(f"Blocked hostname: {hostname!r}")

    # Literal IP check
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None  # Not a literal IP; resolve via DNS if requested.

    if ip is not None:
        if not _is_public_ip(hostname):
            raise UnsafeURLError(f"Non-public IP address blocked: {hostname}")
        return url.strip()

    if not resolve_dns:
        return url.strip()

    try:
        infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"DNS resolution failed for {hostname}: {exc}") from exc

    if not infos:
        raise UnsafeURLError(f"DNS returned no addresses for {hostname}")

    for info in infos:
        addr = info[4][0]
        if not _is_public_ip(addr):
            raise UnsafeURLError(f"Hostname {hostname!r} resolved to non-public IP {addr}")

    return url.strip()
