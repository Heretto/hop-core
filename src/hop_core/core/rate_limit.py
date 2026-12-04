"""Rate limiting configuration.

Limits are counted per client address. Behind a reverse proxy the TCP peer is
the proxy, the same for every request, so counting by peer would put every
user in one bucket: one client could lock everyone out of login, and the
limits would do nothing against a single attacker. :func:`client_ip` finds
the real client instead.
"""

import ipaddress
import logging
from functools import lru_cache
from typing import List, Optional, Tuple, Union

from slowapi import Limiter
from starlette.requests import Request

logger = logging.getLogger(__name__)

IPNetwork = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]
IPAddress = Union[ipaddress.IPv4Address, ipaddress.IPv6Address]

#: Trusted by default: loopback and the private ranges, where a reverse proxy
#: or Docker's port forwarding normally sits.
DEFAULT_TRUSTED_PROXIES = (
    "127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7"
)


@lru_cache(maxsize=8)
def parse_trusted_proxies(value: str) -> Tuple[IPNetwork, ...]:
    """CIDRs (or bare addresses) separated by commas; invalid entries are skipped."""
    networks: List[IPNetwork] = []
    for entry in (value or "").split(","):
        entry = entry.strip()
        if not entry:
            continue
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid TRUSTED_PROXIES entry %r", entry)
    return tuple(networks)


def _parse_ip(value: str) -> Optional[IPAddress]:
    value = (value or "").strip()
    # "[2001:db8::1]:443" and "203.0.113.7:51234" both occur in the wild.
    if value.startswith("[") and "]" in value:
        value = value[1:value.index("]")]
    elif value.count(":") == 1:
        value = value.split(":", 1)[0]
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _trusted(address: Optional[IPAddress], networks: Tuple[IPNetwork, ...]) -> bool:
    return address is not None and any(address in network for network in networks)


def resolve_client_ip(peer: str, forwarded_for: List[str], trusted: Tuple[IPNetwork, ...]) -> str:
    """The client address, given the TCP peer and any ``X-Forwarded-For`` values.

    The header is believed only when the peer is a trusted proxy, and it is
    read **from the right**: each proxy appends the address it received the
    request from, so the rightmost entry that is not itself a trusted proxy is
    the first address no trusted party vouches past. Reading from the left
    would take whatever the client wrote, which anyone can forge.
    """
    peer_ip = _parse_ip(peer)
    if not _trusted(peer_ip, trusted):
        return peer

    hops = [hop.strip() for header in forwarded_for for hop in header.split(",") if hop.strip()]
    client = peer
    for hop in reversed(hops):
        address = _parse_ip(hop)
        if address is None:
            # Garbage in the chain: stop at the last address we could vouch for.
            break
        client = str(address)
        if not _trusted(address, trusted):
            break
    return client


def client_ip(request: Request) -> str:
    """The rate-limit key: the client's address, seen through trusted proxies."""
    from hop_core.config import get_settings

    peer = request.client.host if request.client else "unknown"
    try:
        trusted = parse_trusted_proxies(get_settings().trusted_proxies)
    except RuntimeError:  # settings not configured (a bare import in a script)
        trusted = parse_trusted_proxies(DEFAULT_TRUSTED_PROXIES)
    return resolve_client_ip(peer, request.headers.getlist("x-forwarded-for"), trusted)


limiter = Limiter(key_func=client_ip)
