# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""HTTP for model endpoints and remote MCP servers, with the two safety rules niveuler keeps.

1. A redirect may not take headers to another host. urllib copies every header, keys included, to
   wherever a 301/302/303/307/308 points; here a redirect is followed only to the same scheme, host and
   port, and anything else is refused with the target named.
2. Keys and media never travel over plain http to a machine other than this one.
"""
from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}  # noqa: S104 - a destination, not a bind  # 0.0.0.0 as a destination is this machine


class UnsafeRequest(PermissionError):
    """The request would expose a key or media: plain http off this machine, or a redirect to another host."""


def is_local(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host in LOCAL_HOSTS or host.endswith(".localhost")


def _origin(url: str) -> tuple[str, str, int | None]:
    u = urllib.parse.urlparse(url)
    port = u.port or {"http": 80, "https": 443}.get(u.scheme)
    return u.scheme, (u.hostname or "").lower(), port


class _SameOrigin(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _origin(newurl) != _origin(req.full_url):
            raise UnsafeRequest(f"{req.full_url} redirected to {newurl}, another host; not followed, so the "
                                f"key and data stay put. Use the final address directly if you trust it.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SameOrigin)


def check(url: str, *, sends_secret: bool) -> None:
    """Refuse plain http to another machine when a key or media is in the request."""
    scheme = urllib.parse.urlparse(url).scheme
    if scheme not in ("http", "https"):
        raise UnsafeRequest(f"{url}: only http and https addresses are used")
    if sends_secret and scheme == "http" and not is_local(url):
        raise UnsafeRequest(f"{url} is plain http on another machine; a key or media would cross the network "
                            f"readable. Use https.")


def open(req: urllib.request.Request, timeout: float, *, sends_secret: bool):  # noqa: A001 - mirrors urlopen
    check(req.full_url, sends_secret=sends_secret)
    return _opener.open(req, timeout=timeout)


MAX_BODY = 32 * 1024 * 1024   # bytes in one reply from a model or connector (review finding 16)


class ReplyTooLarge(ValueError):
    """A server sent more than MAX_BODY bytes; niveuler stops reading instead of filling memory."""


def read(r, limit: int = MAX_BODY) -> bytes:
    """Read a response body, refusing one larger than `limit` bytes."""
    data = r.read(limit + 1)
    if len(data) > limit:
        raise ReplyTooLarge(f"the reply is over {limit // (1024 * 1024)} MB; niveuler stopped reading it: ask the service for less")
    return data
