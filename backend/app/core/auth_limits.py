"""Rate limits and helpers for authentication endpoints."""

from __future__ import annotations

import ipaddress

from fastapi import HTTPException, Request, status

import redis.asyncio as redis

AUTH_WINDOW_SEC = 900
AUTH_MAX_ATTEMPTS = 15


def _parse_ip(value: str) -> str | None:
    raw = (value or "").strip()
    if not raw:
        return None
    if raw.startswith("[") and "]" in raw:
        raw = raw[1 : raw.index("]")]
    elif raw.count(":") == 1 and "." in raw:
        raw = raw.rsplit(":", 1)[0]
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return None


def _is_trusted_proxy(host: str) -> bool:
    parsed = _parse_ip(host)
    if not parsed:
        return False
    ip = ipaddress.ip_address(parsed)
    return bool(ip.is_private or ip.is_loopback or ip.is_link_local)


def _is_proxy_hop(host: str) -> bool:
    parsed = _parse_ip(host)
    if not parsed:
        return False
    ip = ipaddress.ip_address(parsed)
    return bool(ip.is_private or ip.is_loopback or ip.is_link_local)


def client_ip(request: Request) -> str:
    """Client IP for rate limits.

    The app sits behind ISPmanager and Docker nginx. Those proxies append to
    X-Forwarded-For, so the first value can be supplied by the client.
    Trust forwarding headers only when the immediate peer is a private proxy.
    Prefer a public X-Real-IP set by the outer proxy. Otherwise take the
    rightmost forwarded address that is not one of our private proxy hops.
    """
    peer = ""
    if request.client and request.client.host:
        peer = request.client.host
    peer_ip = _parse_ip(peer) or peer or "unknown"

    if not peer or not _is_trusted_proxy(peer):
        return peer_ip

    real_ip = _parse_ip(request.headers.get("x-real-ip") or "")
    if real_ip and not _is_proxy_hop(real_ip):
        return real_ip

    forwarded = request.headers.get("x-forwarded-for") or ""
    hops = [_parse_ip(part) for part in forwarded.split(",")]
    public_hops = [hop for hop in hops if hop and not _is_proxy_hop(hop)]
    if public_hops:
        return public_hops[-1]

    if real_ip:
        return real_ip
    return peer_ip


async def check_auth_rate_limit(redis_client: redis.Redis, scope: str, identifier: str) -> None:
    key = f"auth_attempts:{scope}:{identifier.lower()}"
    attempts = await redis_client.incr(key)
    if attempts == 1:
        await redis_client.expire(key, AUTH_WINDOW_SEC)
    if attempts > AUTH_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Слишком много попыток. Попробуйте позже.",
        )


async def clear_auth_rate_limit(redis_client: redis.Redis, scope: str, identifier: str) -> None:
    await redis_client.delete(f"auth_attempts:{scope}:{identifier.lower()}")
