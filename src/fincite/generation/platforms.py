"""Validation for user-configured OpenAI-compatible model endpoints."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class EndpointValidationError(ValueError):
    """Raised when a model base URL is unsafe or malformed."""


def validate_model_base_url(
    value: str,
    *,
    allow_private: bool,
) -> str:
    normalized = value.strip().rstrip("/")
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise EndpointValidationError("Base URL must use HTTP(S) and include a host")
    if parsed.username or parsed.password or parsed.fragment:
        raise EndpointValidationError("Base URL cannot contain credentials or fragments")
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith(".local"):
        if not allow_private:
            raise EndpointValidationError("Private model endpoints are disabled")
        return normalized
    addresses = _resolve(host)
    if any(_is_private(address) for address in addresses) and not allow_private:
        raise EndpointValidationError("Private model endpoints are disabled")
    if parsed.scheme == "http" and not allow_private:
        raise EndpointValidationError("Public model endpoints must use HTTPS")
    return normalized


def _resolve(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        return [
            ipaddress.ip_address(host)
        ]
    except ValueError:
        pass
    try:
        records = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise EndpointValidationError(f"Cannot resolve model endpoint: {host}") from exc
    addresses = []
    for record in records:
        try:
            addresses.append(ipaddress.ip_address(record[4][0]))
        except ValueError:
            continue
    if not addresses:
        raise EndpointValidationError(f"Cannot resolve model endpoint: {host}")
    return addresses


def _is_private(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> bool:
    return (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
    )
