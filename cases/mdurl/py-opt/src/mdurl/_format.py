from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mdurl._url import URL


def format(url: URL) -> str:  # noqa: A001
    result = ""

    result += url.protocol or ""
    if url.slashes:
        result += "//"
    auth = url.auth
    if auth:
        result += auth + "@"

    hostname = url.hostname
    if hostname and ":" in hostname:
        # ipv6 address
        result += "[" + hostname + "]"
    else:
        result += hostname or ""

    port = url.port
    if port:
        result += ":" + port
    result += url.pathname or ""
    result += url.search or ""
    result += url.hash or ""

    return result
