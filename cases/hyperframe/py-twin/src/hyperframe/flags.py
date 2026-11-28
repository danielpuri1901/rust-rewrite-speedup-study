"""
Basic Flag and Flags data structures.
"""
from collections.abc import MutableSet
from typing import NamedTuple

from ._core import FlagsBase


class Flag(NamedTuple):
    name: str
    bit: int


class Flags(FlagsBase, MutableSet):  # type: ignore
    """
    A simple MutableSet implementation that will only accept known flags as
    elements.

    Will behave like a regular set(), except that a ValueError will be thrown
    when .add()ing unexpected flags. The storage and checks live in Rust.
    """
