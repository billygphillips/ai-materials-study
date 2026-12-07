"""Which address a request came from, for the per-address rate limits.

The address is only a key in an in-memory rate limiter (never stored, never logged). Behind a
proxy the socket peer is the proxy, so the real client has to be read from a header, and a
client can send any header it likes. Three modes (the CLIENT_IP_MODE setting):

- `direct`: the socket peer. Right when nothing sits in front of the API. Headers are ignored.
- `forwarded_rightmost`: `X-Forwarded-For` with `TRUSTED_PROXIES` proxies in front of the API.
  Each proxy appends the address it saw to the end of the list, so the entry that the
  outermost trusted proxy appended is the Nth from the right. Entries further left were
  supplied by the client and are never used. Too few entries, or an entry that is not an
  address: fall back to the socket peer.
- `header`: one header that the hosting edge sets itself and overwrites (`CLIENT_IP_HEADER`,
  for example `CF-Connecting-IP` on Render). If it is missing, repeated or not a single
  address, the right-most `X-Forwarded-For` entry is used as in `forwarded_rightmost`
  (`TRUSTED_PROXIES`), and the socket peer only if that fails too. A warning (no address in
  it) is logged once per process the first time the header is missing.

The right-most entry was appended by the last proxy, so a client cannot forge it; at worst it
is a proxy's own address. The socket peer is the last resort because behind a proxy it puts
everyone in one bucket (too strict: it would lock a public demo out). IPv6 clients are
keyed by their /64 network, because one person normally controls a whole /64 and could
otherwise use a new address per request.
"""

from __future__ import annotations

import ipaddress
import logging

from fastapi import Request

from api.settings import Settings

UNKNOWN = "unknown"

logger = logging.getLogger(__name__)
_warned = False  # one warning per process


def parse_address(text: str) -> str | None:
    """A normalised address key from one header entry, or None if it is not an address.

    Accepts `1.2.3.4`, `1.2.3.4:5678`, `::1`, `[::1]` and `[::1]:5678`. Nothing else: the
    result is only ever built from a parsed address, so it holds no client-supplied text."""
    value = text.strip().strip('"')
    if not value or len(value) > 64:
        return None
    if value.startswith("["):  # bracketed IPv6, maybe with a port
        end = value.find("]")
        if end == -1:
            return None
        rest = value[end + 1 :]
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            return None
        value = value[1:end]
    elif value.count(":") == 1:  # IPv4 with a port
        value, _, port = value.partition(":")
        if not port.isdigit():
            return None
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def _peer(request: Request) -> str:
    host = request.client.host if request.client else None
    if not host:
        return UNKNOWN
    # The test client and unix sockets give names that are not addresses; keep them as they are
    # (they come from the socket, not from the client).
    return parse_address(host) or host


def _rightmost_forwarded(request: Request, count: int) -> str | None:
    entries = [
        part for line in request.headers.getlist("x-forwarded-for") for part in line.split(",")
    ]
    if len(entries) >= count:
        return parse_address(entries[-count])
    return None


def _warn_header_missing(name: str) -> None:
    global _warned
    if not _warned:
        _warned = True
        # Names the header only; never an address or a header value.
        logger.warning(
            "client address header %s is missing or not a single address; using the "
            "right-most X-Forwarded-For entry (or the socket peer)",
            name,
        )


def client_ip(request: Request) -> str:
    """The rate-limit key for the caller, per the app's CLIENT_IP_MODE. The one helper every
    per-address limit uses."""
    settings: Settings = request.app.state.settings
    mode = settings.client_ip_mode
    if mode == "header":
        values = request.headers.getlist(settings.client_ip_header)
        if len(values) == 1 and (found := parse_address(values[0])):
            return found
        _warn_header_missing(settings.client_ip_header)
    if mode in ("forwarded_rightmost", "header"):
        found = _rightmost_forwarded(request, settings.trusted_proxies)
        if found:
            return found
    return _peer(request)
