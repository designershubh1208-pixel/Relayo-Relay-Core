from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx


class SSRFBlockedError(ValueError):
    """Raised when an outbound URL resolves to a disallowed scheme, host, or private IP range."""


BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata",
    "postgres",
    "redis",
    "api",
    "scheduler",
    "worker-1",
    "worker-2",
    "worker-3",
    "ui",
    "portal",
}


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def validate_outbound_url(url: str, *, allow_private: bool = False) -> str:
    raw = str(url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise SSRFBlockedError(f"Blocked outbound URL scheme '{parsed.scheme}': only http/https allowed")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise SSRFBlockedError("Outbound URL must include a valid hostname")

    if allow_private:
        return raw

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith((".local", ".internal", ".localhost")):
        raise SSRFBlockedError(f"Blocked internal/metadata hostname '{hostname}'")

    # Literal IP check
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            raise SSRFBlockedError(f"Blocked private/link-local IP address '{hostname}'")
        return raw
    except ValueError:
        pass

    # DNS resolution check to prevent DNS rebinding / internal resolution
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    try:
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"Unable to resolve outbound host '{hostname}': {exc}") from exc

    resolved_ips = {info[4][0].split("%")[0] for info in infos if info[4]}
    if not resolved_ips:
        raise SSRFBlockedError(f"No IP addresses resolved for '{hostname}'")
    for ip_str in resolved_ips:
        if _is_disallowed_ip(ip_str):
            raise SSRFBlockedError(
                f"Blocked outbound URL '{hostname}': resolved to restricted IP '{ip_str}'"
            )
    return raw


async def safe_http_request(
    *,
    method: str,
    url: str,
    timeout: float = 15.0,
    allow_private: bool = False,
    follow_redirects: bool = True,
    max_redirects: int = 5,
    **kwargs,
) -> httpx.Response:
    """Execute an HTTP request while enforcing SSRF checks on initial and redirected URLs."""
    current_url = await validate_outbound_url(url, allow_private=allow_private)
    current_method = method.upper()
    req_kwargs = dict(kwargs)

    async with httpx.AsyncClient(timeout=timeout, trust_env=False, follow_redirects=False) as client:
        for _ in range(max_redirects + 1):
            resp = await client.request(current_method, current_url, **req_kwargs)
            if not follow_redirects or resp.status_code not in (301, 302, 303, 307, 308):
                return resp

            location = resp.headers.get("location")
            if not location:
                return resp

            next_url = urljoin(str(resp.url), location)
            current_url = await validate_outbound_url(next_url, allow_private=allow_private)
            if resp.status_code == 303 or (resp.status_code in (301, 302) and current_method == "POST"):
                current_method = "GET"
                req_kwargs.pop("json", None)
                req_kwargs.pop("content", None)
                req_kwargs.pop("data", None)

        raise SSRFBlockedError(f"Too many HTTP redirects (>{max_redirects})")
