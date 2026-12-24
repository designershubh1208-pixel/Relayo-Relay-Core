from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
from httpcore._backends.auto import AutoBackend


class SSRFBlockedError(ValueError):
    """Raised when an outbound URL resolves to a disallowed scheme, host, or private IP range."""


DEFAULT_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MiB cap per outbound HTTP response

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata.azure.com",
    "metadata",
    "host.docker.internal",
    "gateway.docker.internal",
    "postgres",
    "redis",
    "mailpit",
    "api",
    "scheduler",
    "worker-1",
    "worker-2",
    "worker-3",
    "ui",
    "portal",
    "tasksched_postgres",
    "tasksched_redis",
    "tasksched_smtp",
    "tasksched_api",
    "tasksched_scheduler",
    "tasksched_worker_1",
    "tasksched_worker_2",
    "tasksched_worker_3",
    "tasksched_ui",
}

BLOCKED_IP_NETWORKS = (
    ipaddress.ip_network("100.64.0.0/10"),    # RFC 6598 CGNAT / Tailscale / internal overlays
    ipaddress.ip_network("168.63.129.16/32"), # Azure WireServer / host metadata & DNS
    ipaddress.ip_network("169.254.0.0/16"),   # IPv4 link-local & cloud IMDS
    ipaddress.ip_network("fe80::/10"),        # IPv6 link-local
    ipaddress.ip_network("fc00::/7"),         # IPv6 unique local
)


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    return any(ip in net for net in BLOCKED_IP_NETWORKS)


async def _resolve_and_validate_url(
    url: str,
    *,
    allow_private: bool = False,
) -> tuple[str, str, str | None]:
    raw = str(url or "").strip()
    if "\\" in raw:
        raise SSRFBlockedError("Outbound URL contains disallowed backslash character")
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise SSRFBlockedError(f"Blocked outbound URL scheme '{parsed.scheme}': only http/https allowed")
    if parsed.username is not None or parsed.password is not None:
        raise SSRFBlockedError("Outbound URL must not include embedded credentials")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise SSRFBlockedError("Outbound URL must include a valid hostname")

    if allow_private:
        return raw, hostname, None

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(
        (".local", ".internal", ".localhost", ".localdomain")
    ):
        raise SSRFBlockedError(f"Blocked internal/metadata hostname '{hostname}'")

    # Literal IP check
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            raise SSRFBlockedError("Blocked outbound URL: restricted network address")
        return raw, hostname, hostname
    except ValueError:
        pass

    # Single DNS resolution check + IP pinning to prevent DNS rebinding (TOCTOU)
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    try:
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"Unable to resolve outbound host '{hostname}'") from exc

    resolved_ips: list[str] = []
    for info in infos:
        if info[4]:
            ip_str = info[4][0].split("%")[0]
            if ip_str not in resolved_ips:
                resolved_ips.append(ip_str)

    if not resolved_ips:
        raise SSRFBlockedError(f"No IP addresses resolved for '{hostname}'")
    for ip_str in resolved_ips:
        if _is_disallowed_ip(ip_str):
            raise SSRFBlockedError(
                f"Blocked outbound URL '{hostname}': resolved to restricted network address"
            )
    return raw, hostname, resolved_ips[0]


async def validate_outbound_url(url: str, *, allow_private: bool = False) -> str:
    clean_url, _hostname, _pinned_ip = await _resolve_and_validate_url(url, allow_private=allow_private)
    return clean_url


class _PinnedNetworkBackend(AutoBackend):
    """Forces httpcore TCP connections to use the pre-validated IP address without re-resolving DNS."""

    def __init__(self, pinned_map: dict[str, str], *, allow_private: bool = False) -> None:
        super().__init__()
        self._pinned_map = pinned_map
        self._allow_private = allow_private

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options=None,
    ):
        clean_host = host.strip().lower()
        target = self._pinned_map.get(clean_host)
        if target is None:
            if not self._allow_private:
                raise SSRFBlockedError(f"Blocked unpinned outbound connection to '{clean_host}'")
            target = host
        return await super().connect_tcp(
            target,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )


async def _read_bounded_response(
    resp: httpx.Response,
    max_response_bytes: int,
) -> httpx.Response:
    content_length_hdr = resp.headers.get("content-length")
    if content_length_hdr:
        try:
            if int(content_length_hdr) > max_response_bytes:
                raise SSRFBlockedError(
                    f"Outbound HTTP response exceeds {max_response_bytes} byte limit"
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total = 0
    async for chunk in resp.aiter_bytes():
        total += len(chunk)
        if total > max_response_bytes:
            raise SSRFBlockedError(
                f"Outbound HTTP response exceeds {max_response_bytes} byte limit"
            )
        chunks.append(chunk)

    clean_headers = httpx.Headers(
        [
            (k, v)
            for k, v in resp.headers.raw
            if k.lower() not in (b"content-encoding", b"transfer-encoding", b"content-length")
        ]
    )
    body = b"".join(chunks)
    clean_headers["Content-Length"] = str(len(body))
    return httpx.Response(
        status_code=resp.status_code,
        headers=clean_headers,
        content=body,
        request=resp.request,
    )


async def safe_http_request(
    *,
    method: str,
    url: str,
    timeout: float = 15.0,
    allow_private: bool = False,
    follow_redirects: bool = True,
    max_redirects: int = 5,
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
    **kwargs,
) -> httpx.Response:
    """Execute an HTTP request with single-DNS IP pinning and bounded response size."""
    current_url = str(url or "").strip()
    current_method = method.upper()
    req_kwargs = dict(kwargs)

    for _ in range(max_redirects + 1):
        current_url, hostname, pinned_ip = await _resolve_and_validate_url(
            current_url,
            allow_private=allow_private,
        )
        transport = httpx.AsyncHTTPTransport(trust_env=False)
        if pinned_ip is not None:
            transport._pool._network_backend = _PinnedNetworkBackend(
                {hostname: pinned_ip},
                allow_private=allow_private,
            )

        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        ) as client:
            async with client.stream(current_method, current_url, **req_kwargs) as resp:
                is_redirect = follow_redirects and resp.status_code in (301, 302, 303, 307, 308)
                location = resp.headers.get("location") if is_redirect else None
                if not is_redirect or not location:
                    return await _read_bounded_response(resp, max_response_bytes)

                next_url = urljoin(str(resp.url), location)
                status_code = resp.status_code

        current_url = next_url
        if status_code == 303 or (status_code in (301, 302) and current_method == "POST"):
            current_method = "GET"
            req_kwargs.pop("json", None)
            req_kwargs.pop("content", None)
            req_kwargs.pop("data", None)

    raise SSRFBlockedError(f"Too many HTTP redirects (>{max_redirects})")
