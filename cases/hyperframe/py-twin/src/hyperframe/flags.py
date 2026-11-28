"""
Basic Flag and Flags data structures.
"""
from collections.abc import MutableSet
from typing import NamedTuple

from . import _core


class Flag(NamedTuple):
    name: str
    bit: int


class Flags(MutableSet):  # type: ignore
    """
    A simple MutableSet implementation that will only accept known flags as
    elements.

    Will behave like a regular set(), except that a ValueError will be thrown
    when .add()ing unexpected flags. The set building and checks run in Rust.
    """

    def __init__(self, defined_flags): _core.flags_init(self, defined_flags)
    def __repr__(self): return repr(sorted(self._flags))
    def __contains__(self, x): return self._flags.__contains__(x)
    def __iter__(self): return self._flags.__iter__()
    def __len__(self): return self._flags.__len__()
    def discard(self, value): return self._flags.discard(value)
    def add(self, value): return _core.flags_add(self, value)
