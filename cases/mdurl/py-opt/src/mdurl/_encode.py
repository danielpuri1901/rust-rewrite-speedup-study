from __future__ import annotations

from collections.abc import Sequence
import re
from string import ascii_letters, digits, hexdigits
from urllib.parse import quote as encode_uri_component

ASCII_LETTERS_AND_DIGITS = ascii_letters + digits

ENCODE_DEFAULT_CHARS = ";/?:@&=+$,-_.!~*'()#"
ENCODE_COMPONENT_CHARS = "-_.!~*'()"

encode_cache: dict[str, list[str]] = {}

# Per-exclude data derived from `encode_cache` entries (same keys).
# Value: (bytes that pass unchanged, replacement for "%", translate table).
_fast_cache: dict = {}

_SURROGATE = re.compile("[" + chr(0xD800) + "-" + chr(0xDFFF) + "]")
_SURROGATE_PAIR = re.compile(
    "[" + chr(0xD800) + "-" + chr(0xDBFF) + "][" + chr(0xDC00) + "-" + chr(0xDFFF) + "]"
)
_BAD_PERCENT = re.compile(rb"%(?![0-9A-Fa-f]{2})")
_REPLACEMENT_CHAR = chr(0xFFFD)
_ONE_BYTE = [bytes((i,)) for i in range(256)]
_PERCENT_BYTE = [b"%%%02X" % i for i in range(256)]


# Create a lookup array where anything but characters in `chars` string
# and alphanumeric chars is percent-encoded.
def get_encode_cache(exclude: str) -> Sequence[str]:
    if exclude in encode_cache:
        return encode_cache[exclude]

    cache: list[str] = []
    encode_cache[exclude] = cache

    for i in range(128):
        ch = chr(i)

        if ch in ASCII_LETTERS_AND_DIGITS:
            # always allow unencoded alphanumeric characters
            cache.append(ch)
        else:
            cache.append("%" + ("0" + hex(i)[2:].upper())[-2:])

    for i in range(len(exclude)):
        cache[ord(exclude[i])] = exclude[i]

    return cache


def _derive(cache: Sequence[str]) -> tuple:
    # Every cache entry is either the character itself or "%XX" (its
    # UTF-8 byte in upper-case hex), so all output is "keep or percent-encode
    # the UTF-8 bytes". "%" is handled first, then passes unchanged.
    safe = bytes(i for i in range(128) if cache[i] == chr(i) or i == 0x25)
    table = [
        cache[i] if i < 128 else "%" + ("0" + hex(i)[2:].upper())[-2:]
        for i in range(256)
    ]
    table[0x25] = "%"
    return safe, cache[0x25].encode(), table


# Encode unsafe characters with percent-encoding, skipping already
# encoded sequences.
#
#  - string       - string to encode
#  - exclude      - list of characters to ignore (in addition to a-zA-Z0-9)
#  - keepEscaped  - don't encode '%' in a correct escape sequence (default: true)
def encode(
    string: str, exclude: str = ENCODE_DEFAULT_CHARS, *, keep_escaped: bool = True
) -> str:
    cache = get_encode_cache(exclude)

    if type(string) is not str or (keep_escaped is not True and keep_escaped is not False):
        return _encode_loop(string, cache, keep_escaped)

    fast = _fast_cache.get(exclude)
    if fast is None:
        fast = _fast_cache[exclude] = _derive(cache)
    safe, percent, table = fast

    try:
        b = string.encode()
    except UnicodeEncodeError:
        pair = _SURROGATE_PAIR.search(string)
        if pair:
            # raises UnicodeEncodeError, like the original
            encode_uri_component(pair.group())
        b = _SURROGATE.sub(_REPLACEMENT_CHAR, string).encode()

    if percent != b"%" and b"%" in b:
        if keep_escaped:
            b = _BAD_PERCENT.sub(percent, b)
        else:
            b = b.replace(b"%", percent)

    rest = b.translate(None, safe)
    if not rest:
        return b.decode()
    unsafe = set(rest)
    if len(unsafe) > 40:
        # ponytail: many distinct bytes make one replace pass per byte
        # slower than one translate over all bytes.
        return b.decode("latin-1").translate(table)
    # One single-byte replace per distinct unsafe byte (memchr fast).
    # Inserted bytes are "%" and hex digits, which are always safe.
    for x in unsafe:
        b = b.replace(_ONE_BYTE[x], _PERCENT_BYTE[x])
    return b.decode()


def _encode_loop(string, cache, keep_escaped) -> str:  # type: ignore[no-untyped-def]
    # The original algorithm, used for arguments that are not exact `str`
    # and `bool`, so that their edge behavior stays the same.
    result = ""

    l = len(string)  # noqa: E741
    i = 0
    while i < l:
        code = ord(string[i])

        #                              %
        if keep_escaped and code == 0x25 and i + 2 < l:
            if all(c in hexdigits for c in string[i + 1 : i + 3]):
                result += string[i : i + 3]
                i += 2
                i += 1  # JS for loop statement3
                continue

        if code < 128:
            result += cache[code]
            i += 1  # JS for loop statement3
            continue

        if code >= 0xD800 and code <= 0xDFFF:
            if code >= 0xD800 and code <= 0xDBFF and i + 1 < l:
                next_code = ord(string[i + 1])
                if next_code >= 0xDC00 and next_code <= 0xDFFF:
                    result += encode_uri_component(string[i] + string[i + 1])
                    i += 1
                    i += 1  # JS for loop statement3
                    continue
            result += "%EF%BF%BD"
            i += 1  # JS for loop statement3
            continue

        result += encode_uri_component(string[i])
        i += 1  # JS for loop statement3

    return result
