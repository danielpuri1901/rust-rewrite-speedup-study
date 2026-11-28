from typing import List, Sequence, Tuple

from . import _core
from ._core import (
    get_comma_header,
    has_expect_100_continue,
    normalize_and_validate,
    set_comma_header,
)
from ._util import LocalProtocolError

CONTENT_LENGTH_MAX_DIGITS = 20  # allow up to 1 billion TB - 1


class Headers(Sequence[Tuple[bytes, bytes]]):
    """
    A list-like interface that allows iterating over headers as byte-pairs
    of (lowercased-name, value).

    Internally the items are three-tuples (raw name, lowercased name, value).
    """

    __slots__ = "_full_items"

    def __init__(self, full_items: List[Tuple[bytes, bytes, bytes]]) -> None:
        self._full_items = full_items

    def __bool__(self) -> bool:
        return bool(self._full_items)

    def __eq__(self, other: object) -> bool:
        return list(self) == list(other)  # type: ignore

    def __len__(self) -> int:
        return len(self._full_items)

    def __repr__(self) -> str:
        return "<Headers(%s)>" % repr(list(self))

    def __getitem__(self, idx: int) -> Tuple[bytes, bytes]:  # type: ignore[override]
        _, name, value = self._full_items[idx]
        return (name, value)

    def raw_items(self) -> List[Tuple[bytes, bytes]]:
        return [(raw_name, value) for raw_name, _, value in self._full_items]


_core.init(Headers=Headers, LocalProtocolError=LocalProtocolError)

__all__ = [
    "Headers",
    "normalize_and_validate",
    "get_comma_header",
    "set_comma_header",
    "has_expect_100_continue",
]
