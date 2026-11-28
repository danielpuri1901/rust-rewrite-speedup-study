from __future__ import annotations

from binascii import a2b_qp
from collections.abc import Sequence
import functools
import re

DECODE_DEFAULT_CHARS = ";/?:@&=+$,#"
DECODE_COMPONENT_CHARS = ""

decode_cache: dict[str, list[str]] = {}

# Per-exclude data derived from `decode_cache` entries (same keys).
# Value: a plan for _decode_bulk, or False when only the per-run
# algorithm applies to that exclude.
_fast_cache: dict = {}

# "=" (was "%") that does not start an escape
_BAD_ESCAPE = re.compile(rb"=(?![0-9A-Fa-f]{2})")
# Bytes that never occur in UTF-8. They stand in for literal characters
# that the bulk decoder must not confuse with decoded ones.
_MARKER_BYTES = bytes((0xC0, 0xC1)) + bytes(range(0xF5, 0x100))
_HEX_CODES = frozenset(b"0123456789abcdefABCDEF")
_ONE_BYTE = [bytes((i,)) for i in range(256)]
_HEX_CHARS = "0123456789abcdefABCDEF"
_HIGH_HEX_CHARS = "89abcdefABCDEF"
_RUN = re.compile(r"(%[a-f0-9]{2})+", flags=re.IGNORECASE)


def get_decode_cache(exclude: str) -> Sequence[str]:
    if exclude in decode_cache:
        return decode_cache[exclude]

    cache: list[str] = []
    decode_cache[exclude] = cache

    for i in range(128):
        ch = chr(i)
        cache.append(ch)

    for i in range(len(exclude)):
        ch_code = ord(exclude[i])
        cache[ch_code] = "%" + ("0" + hex(ch_code)[2:].upper())[-2:]

    return cache


def _derive(cache: Sequence[str]):  # type: ignore[no-untyped-def]
    # An excluded character decodes to its upper-case escape. Literal
    # excluded characters and literal "=" get a marker byte, "%" becomes "=".
    excluded = [i for i in range(128) if cache[i] != chr(i)]
    marked = excluded + ([] if 0x3D in excluded else [0x3D])
    if (
        len(marked) > len(_MARKER_BYTES)
        or 0x25 in excluded
        or any(i in _HEX_CODES for i in excluded)
    ):
        return False
    to_mark = bytearray(range(256))
    back = bytearray(range(256))
    for i, m in zip(marked, _MARKER_BYTES):
        to_mark[i] = m
        back[m] = i
    to_mark[0x25] = 0x3D
    fix = [(bytes((i,)), cache[i].encode()) for i in excluded]
    fix_by_code = {i: cache[i].encode() for i in excluded}
    not_excluded = bytes(i for i in range(256) if i not in fix_by_code)
    return (
        bytes(to_mark),
        _MARKER_BYTES[: len(marked)],
        fix,
        fix_by_code,
        not_excluded,
        bytes(back),
    )


# Decode percent-encoded string.
#
def decode(string: str, exclude: str = DECODE_DEFAULT_CHARS) -> str:
    cache = get_decode_cache(exclude)
    if type(string) is str:
        if "%" not in string:
            return string
        plan = _fast_cache.get(exclude)
        if plan is None:
            plan = _fast_cache[exclude] = _derive(cache)
        if plan:
            # A text cut at its end often ends in a broken escape run. Runs
            # decode independently, so decode the last run (with a cut
            # escape after it) on its own with the per-run algorithm.
            # Split only when the end is a cut escape or a high byte.
            n = len(string)
            i = n
            if string[-1] == "%":
                i = n - 1
            elif n >= 2 and string[-2] == "%":
                i = n - 2
            if i < n or string[-2] in _HIGH_HEX_CHARS:
                while (
                    i >= 3
                    and string[i - 3] == "%"
                    and string[i - 2] in _HEX_CHARS
                    and string[i - 1] in _HEX_CHARS
                ):
                    i -= 3
            if 0 < i < n and n - i <= 64:
                head = _decode_bulk(string[:i], plan)
                if head is not None:
                    m = _RUN.match(string, i)
                    if m is None:
                        return head + string[i:]
                    # the rest after the run is a cut escape, kept as is
                    return head + repl_func_with_cache(m, cache) + string[m.end() :]
            else:
                result = _decode_bulk(string, plan)
                if result is not None:
                    return result
    return _decode_runs(string, cache)


def _decode_runs(string: str, cache: Sequence[str]) -> str:
    repl_func = functools.partial(repl_func_with_cache, cache=cache)
    return re.sub(r"(%[a-f0-9]{2})+", repl_func, string, flags=re.IGNORECASE)


def _decode_bulk(string: str, plan) -> str | None:  # type: ignore[no-untyped-def]
    # Decode all escapes at once with the quoted-printable decoder ("=XX").
    # Valid only when the result is strict UTF-8: then every run of escapes
    # is valid UTF-8 on its own, and the per-run algorithm gives the same
    # result. Return None when the per-run algorithm must decide.
    if "%" not in string:
        return string
    to_mark, markers, fix, fix_by_code, not_excluded, back = plan
    try:
        b = string.encode().translate(to_mark)
    except UnicodeEncodeError:
        return None
    o = None
    if b"\n" not in b and b"\r" not in b:
        o = a2b_qp(b)
        # each "=" that starts an escape removes two bytes
        if len(b) - len(o) != 2 * b.count(b"="):
            o = None
    if o is None:
        b = _BAD_ESCAPE.sub(b"=25", b)
        o = a2b_qp(b)
    # an escape that decoded to a marker byte is invalid UTF-8
    if len(o.translate(None, markers)) - len(b.translate(None, markers)) != len(
        o
    ) - len(b):
        return None
    if len(o) < 1024:
        for x in set(o.translate(None, not_excluded)):
            o = o.replace(_ONE_BYTE[x], fix_by_code[x])
    else:
        for ch, escape in fix:
            if ch in o:
                o = o.replace(ch, escape)
    try:
        return o.translate(back).decode()
    except UnicodeDecodeError:
        return None


def repl_func_with_cache(match: re.Match, cache: Sequence[str]) -> str:
    seq = match.group()
    result = ""

    i = 0
    l = len(seq)  # noqa: E741
    while i < l:
        b1 = int(seq[i + 1 : i + 3], 16)

        if b1 < 0x80:
            result += cache[b1]
            i += 3  # emulate JS for loop statement3
            continue

        if (b1 & 0xE0) == 0xC0 and (i + 3 < l):
            # 110xxxxx 10xxxxxx
            b2 = int(seq[i + 4 : i + 6], 16)

            if (b2 & 0xC0) == 0x80:
                all_bytes = bytes((b1, b2))
                try:
                    result += all_bytes.decode()
                except UnicodeDecodeError:
                    result += "\ufffd" * 2

                i += 3
                i += 3  # emulate JS for loop statement3
                continue

        if (b1 & 0xF0) == 0xE0 and (i + 6 < l):
            # 1110xxxx 10xxxxxx 10xxxxxx
            b2 = int(seq[i + 4 : i + 6], 16)
            b3 = int(seq[i + 7 : i + 9], 16)

            if (b2 & 0xC0) == 0x80 and (b3 & 0xC0) == 0x80:
                all_bytes = bytes((b1, b2, b3))
                try:
                    result += all_bytes.decode()
                except UnicodeDecodeError:
                    result += "\ufffd" * 3

                i += 6
                i += 3  # emulate JS for loop statement3
                continue

        if (b1 & 0xF8) == 0xF0 and (i + 9 < l):
            # 111110xx 10xxxxxx 10xxxxxx 10xxxxxx
            b2 = int(seq[i + 4 : i + 6], 16)
            b3 = int(seq[i + 7 : i + 9], 16)
            b4 = int(seq[i + 10 : i + 12], 16)

            if (b2 & 0xC0) == 0x80 and (b3 & 0xC0) == 0x80 and (b4 & 0xC0) == 0x80:
                all_bytes = bytes((b1, b2, b3, b4))
                try:
                    result += all_bytes.decode()
                except UnicodeDecodeError:
                    result += "\ufffd" * 4

                i += 9
                i += 3  # emulate JS for loop statement3
                continue

        result += "\ufffd"
        i += 3  # emulate JS for loop statement3

    return result
