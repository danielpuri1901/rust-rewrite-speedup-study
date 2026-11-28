from __future__ import annotations

from typing import NamedTuple

from mdurl._core import _setup


class URL(NamedTuple):
    protocol: str | None
    slashes: bool
    auth: str | None
    port: str | None
    hostname: str | None
    hash: str | None  # noqa: A003
    search: str | None
    pathname: str | None


# parse() builds URL instances in Rust with tuple.__new__, and format() reads them.
_setup(URL, tuple.__new__)
