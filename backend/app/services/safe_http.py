"""Safe outbound HTTP for URLs that come from search results."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

_ALLOWED_SCHEMES = frozenset({"http", "https"})
_ALLOWED_PORTS = frozenset({80, 443})
_MAX_REDIRECTS = 5
_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)


class UnsafeURL(ValueError):
    pass


def _blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or (ip.version == 4 and ip in ipaddress.ip_network("169.254.0.0/16"))
        or (ip.version == 6 and ip in ipaddress.ip_network("fc00::/7"))
    )


def _host_blocked(host: str) -> bool:
    name = host.strip(".").lower()
    if not name or name in _BLOCKED_HOSTS or name.endswith(".localhost") or name.endswith(".local"):
        return True
    try:
        return _blocked_ip(ipaddress.ip_address(name))
    except ValueError:
        return False


def assert_public_http_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise UnsafeURL("scheme")
    if parsed.username or parsed.password:
        raise UnsafeURL("userinfo")
    host = parsed.hostname
    if not host or _host_blocked(host):
        raise UnsafeURL("host")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in _ALLOWED_PORTS:
        raise UnsafeURL("port")
    return url


def _resolve_public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURL("dns") from exc
    if not infos:
        raise UnsafeURL("dns")
    for info in infos:
        addr = info[4][0]
        if _blocked_ip(ipaddress.ip_address(addr)):
            raise UnsafeURL("resolved")


async def ensure_public_http_url(url: str) -> str:
    assert_public_http_url(url)
    host = urlparse(url).hostname
    if not host:
        raise UnsafeURL("host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        await asyncio.to_thread(_resolve_public, host)
    return url


async def safe_get(
    url: str,
    *,
    timeout: float,
    headers: dict[str, str] | None = None,
    max_bytes: int | None = None,
) -> httpx.Response:
    current = url
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as client:
        for _ in range(_MAX_REDIRECTS + 1):
            await ensure_public_http_url(current)
            response = await client.get(current)
            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise UnsafeURL("redirect")
                current = urljoin(str(response.url), location)
                continue
            if max_bytes is not None and len(response.content) > max_bytes:
                response._content = response.content[:max_bytes]  # noqa: SLF001
            return response
    raise UnsafeURL("redirects")
