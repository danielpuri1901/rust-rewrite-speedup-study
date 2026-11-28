"""Pure Python twin of the accepted Rust port of mdurl 0.1.2.

Each function mirrors the function of the same name in
cases/mdurl/rust/src/lib.rs. Strings are read as generalized UTF-8
("surrogatepass"), so a lone surrogate keeps its own byte sequence, or as a
list of code points where the Rust code reads UTF-32 units.
"""

from __future__ import annotations

from mdurl._url import URL

DECODE_DEFAULT = b";/?:@&=+$,#"
ENCODE_DEFAULT = b";/?:@&=+$,-_.!~*'()#"
HEX = b"0123456789ABCDEF"

DECODE_DEFAULT_CHARS = ";/?:@&=+$,#"
ENCODE_DEFAULT_CHARS = ";/?:@&=+$,-_.!~*'()#"

REPLACEMENT = b"\xef\xbf\xbd"  # U+FFFD as UTF-8


def is_ascii_alphanumeric(c: int) -> bool:
    return 48 <= c <= 57 or 65 <= c <= 90 or 97 <= c <= 122


def is_ascii_hexdigit(c: int) -> bool:
    return 48 <= c <= 57 or 65 <= c <= 70 or 97 <= c <= 102


def is_ascii_digit(c: int) -> bool:
    return 48 <= c <= 57


def table(alnum: bool, extra: bytes) -> list:
    t = [False] * 128
    if alnum:
        i = 0
        while i < 128:
            t[i] = is_ascii_alphanumeric(i)
            i += 1
    j = 0
    while j < len(extra):
        t[extra[j]] = True
        j += 1
    return t


# Encode: True means the ASCII character passes unchanged.
ENCODE_BASE = table(True, b"")
ENCODE_DEFAULT_TABLE = table(True, ENCODE_DEFAULT)
# Decode: True means the decoded ASCII character is written back as %XX.
DECODE_BASE = table(False, b"")
DECODE_DEFAULT_TABLE = table(False, DECODE_DEFAULT)

# Exclude strings the original has already put in its cache. Only exclude
# strings with a non-ASCII character change behavior once cached, so only
# those are kept.
ENCODE_SEEN: set = set()
DECODE_SEEN: set = set()

_tuple_new = tuple.__new__

# ---------------------------------------------------------------- strings


def wtf8(s: str) -> bytes:
    return s.encode("utf-8", "surrogatepass")


def mkstr(b) -> str:
    return b.decode("utf-8", "surrogatepass")


def is_ascii_space(c: int) -> bool:
    """`str.isspace()` and the `\\s` class of `re`."""
    return 0x09 <= c <= 0x0D or 0x1C <= c <= 0x20


def is_space_cp(cp: int) -> bool:
    if cp < 0x80:
        return is_ascii_space(cp)
    return (
        cp == 0x85
        or cp == 0xA0
        or cp == 0x1680
        or 0x2000 <= cp <= 0x200A
        or cp == 0x2028
        or cp == 0x2029
        or cp == 0x202F
        or cp == 0x205F
        or cp == 0x3000
    )


def _not_str(name: str, v: object) -> TypeError:
    return TypeError(
        f"argument '{name}': '{type(v).__name__}' object cannot be converted to 'PyString'"
    )


# ---------------------------------------------------------------- caches


def exclude_table(ex: bytes, base: list, seen: set) -> list:
    t = base[:]
    for c in ex:
        if c >= 0x80:
            # The original stores the cache list before it fills it, and the fill
            # fails at the first non-ASCII character. A later call finds the
            # partly filled list and uses it without an error.
            if ex not in seen:
                seen.add(ex)
                raise IndexError("list assignment index out of range")
            break
        t[c] = True
    return t


# ---------------------------------------------------------------- encode


def pct_table() -> tuple:
    t = []
    i = 0
    while i < 256:
        t.append(bytes((37, HEX[i >> 4], HEX[i & 15])))
        i += 1
    return tuple(t)


PCT = pct_table()


def ascii_str(out: bytearray) -> str:
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        raise RuntimeError("mdurl: internal encode error") from None


def is_hex_cp(c: int) -> bool:
    return c < 128 and is_ascii_hexdigit(c)


def encode_units(u: list, t: list, keep: bool, out: bytearray):
    """The encode loop over code points. Returns i for a surrogate pair at i."""
    n = len(u)
    i = 0
    while i < n:
        c = u[i]
        if c < 0x80:
            if c == 0x25 and keep and i + 2 < n and is_hex_cp(u[i + 1]) and is_hex_cp(u[i + 2]):
                out += bytes((37, u[i + 1], u[i + 2]))
                i += 3
                continue
            if t[c]:
                out.append(c)
            else:
                out += PCT[c]
            i += 1
            continue
        if 0xD800 <= c <= 0xDFFF:
            if c <= 0xDBFF and i + 1 < n and 0xDC00 <= u[i + 1] <= 0xDFFF:
                return i
            out += b"%EF%BF%BD"
            i += 1
            continue
        if c < 0x800:
            out += PCT[0xC0 | (c >> 6)]
            out += PCT[0x80 | (c & 0x3F)]
        elif c < 0x10000:
            out += PCT[0xE0 | (c >> 12)]
            out += PCT[0x80 | ((c >> 6) & 0x3F)]
            out += PCT[0x80 | (c & 0x3F)]
        else:
            out += PCT[0xF0 | (c >> 18)]
            out += PCT[0x80 | ((c >> 12) & 0x3F)]
            out += PCT[0x80 | ((c >> 6) & 0x3F)]
            out += PCT[0x80 | (c & 0x3F)]
        i += 1
    return None


def encode(string: str, exclude: str = ENCODE_DEFAULT_CHARS, *, keep_escaped: bool = True) -> str:
    if not isinstance(string, str):
        raise _not_str("string", string)
    if exclude is ENCODE_DEFAULT_CHARS:
        t = ENCODE_DEFAULT_TABLE
    else:
        if not isinstance(exclude, str):
            raise _not_str("exclude", exclude)
        t = exclude_table(wtf8(exclude), ENCODE_BASE, ENCODE_SEEN)
    keep = bool(keep_escaped)
    # A long non-ASCII str is cheaper to read as code points than as UTF-8.
    ln = len(string)
    if ln >= 128 and not string.isascii():
        wide = list(map(ord, string))
        out = bytearray()
        i = encode_units(wide, t, keep, out)
        if i is not None:
            raise UnicodeEncodeError("utf-8", string[i : i + 2], 0, 2, "surrogates not allowed")
        return ascii_str(out)
    b = wtf8(string)
    n = len(b)
    out = bytearray()
    i = 0
    while i < n:
        c = b[i]
        if c < 0x80:
            if c == 0x25 and keep and i + 2 < n and is_ascii_hexdigit(b[i + 1]) and is_ascii_hexdigit(b[i + 2]):
                out += b[i : i + 3]
                i += 3
                continue
            if t[c]:
                out.append(c)
            else:
                out += PCT[c]
            i += 1
            continue
        if c == 0xED and b[i + 1] >= 0xA0:
            # A surrogate code point. A high one followed by a low one goes to
            # urllib.parse.quote as two code points, which cannot be encoded.
            if b[i + 1] < 0xB0 and i + 3 < n and b[i + 3] == 0xED and b[i + 4] >= 0xB0:
                pair = mkstr(b[i : i + 6])
                raise UnicodeEncodeError("utf-8", pair, 0, 2, "surrogates not allowed")
            out += b"%EF%BF%BD"
            i += 3
            continue
        ln = 4 if c >= 0xF0 else 3 if c >= 0xE0 else 2
        for k in range(ln):
            out += PCT[b[i + k]]
        i += ln
    return ascii_str(out)


# ---------------------------------------------------------------- decode


def hexval_table() -> tuple:
    t = [0xFF] * 256
    i = 0
    while i < 10:
        t[48 + i] = i
        i += 1
    j = 0
    while j < 6:
        t[97 + j] = 10 + j
        t[65 + j] = 10 + j
        j += 1
    return tuple(t)


HEXVAL = hexval_table()


def triple(b: bytes, j: int):
    """The byte of a %XX triple at j (where b[j] is %), or None."""
    if j + 2 < len(b):
        h, l = HEXVAL[b[j + 1]], HEXVAL[b[j + 2]]  # noqa: E741
        if (h | l) < 16:
            return (h << 4) | l
    return None


def emit(out: bytearray, cp: int, mn: int, ln: int) -> None:
    """Strict UTF-8 decoding of one sequence whose continuation bytes are
    already checked: overlong forms, surrogates and values above U+10FFFF fail,
    and each byte then becomes U+FFFD, as in the original."""
    if cp <= 0x10FFFF and not (0xD800 <= cp <= 0xDFFF) and cp >= mn:
        out += chr(cp).encode("utf-8")
    else:
        for _ in range(ln):
            out += REPLACEMENT


def decode_run(v: bytearray, t: list, out: bytearray) -> None:
    """One maximal run of %XX triples, as repl_func_with_cache treats it."""
    m = len(v)
    k = 0
    while k < m:
        b1 = v[k]
        if b1 < 0x80:
            if t[b1]:
                out.append(37)
                out.append(HEX[b1 >> 4])
                out.append(HEX[b1 & 15])
            else:
                out.append(b1)
            k += 1
            continue
        if (b1 & 0xE0) == 0xC0 and k + 1 < m:
            b2 = v[k + 1]
            if (b2 & 0xC0) == 0x80:
                emit(out, ((b1 & 0x1F) << 6) | (b2 & 0x3F), 0x80, 2)
                k += 2
                continue
        if (b1 & 0xF0) == 0xE0 and k + 2 < m:
            b2, b3 = v[k + 1], v[k + 2]
            if (b2 & 0xC0) == 0x80 and (b3 & 0xC0) == 0x80:
                emit(out, ((b1 & 0x0F) << 12) | ((b2 & 0x3F) << 6) | (b3 & 0x3F), 0x800, 3)
                k += 3
                continue
        if (b1 & 0xF8) == 0xF0 and k + 3 < m:
            b2, b3, b4 = v[k + 1], v[k + 2], v[k + 3]
            if (b2 & 0xC0) == 0x80 and (b3 & 0xC0) == 0x80 and (b4 & 0xC0) == 0x80:
                cp = ((b1 & 0x07) << 18) | ((b2 & 0x3F) << 12) | ((b3 & 0x3F) << 6) | (b4 & 0x3F)
                emit(out, cp, 0x10000, 4)
                k += 4
                continue
        out += REPLACEMENT
        k += 1


def decode_core(b: bytes, t: list, out: bytearray) -> bool:
    """re.sub(r"(%[a-f0-9]{2})+", repl, string, flags=re.IGNORECASE). Returns
    False when there was no match."""
    n = len(b)
    vals = bytearray()
    last = 0
    i = 0
    while True:
        j = find(b, i, n, 0x25)
        if j is None:
            break
        first = triple(b, j)
        if first is None:
            i = j + 1
            continue
        vals.clear()
        vals.append(first)
        end = j + 3
        while end < n and b[end] == 0x25:
            v = triple(b, end)
            if v is None:
                break
            vals.append(v)
            end += 3
        out += b[last:j]
        decode_run(vals, t, out)
        last = end
        i = end
    if last == 0:
        return False
    out += b[last:n]
    return True


def decode(string: str, exclude: str = DECODE_DEFAULT_CHARS) -> str:
    if not isinstance(string, str):
        raise _not_str("string", string)
    if exclude is DECODE_DEFAULT_CHARS:
        t = DECODE_DEFAULT_TABLE
    else:
        if not isinstance(exclude, str):
            raise _not_str("exclude", exclude)
        t = exclude_table(wtf8(exclude), DECODE_BASE, DECODE_SEEN)
    b = wtf8(string)
    out = bytearray()
    if not decode_core(b, t, out):
        out += b
    return mkstr(out)


# ---------------------------------------------------------------- parse
#
# The parser works on code points: the bytes of an ASCII str, or the code
# points of any other str. All positions are code point indices, so the result
# fields are slices of the input str and need no transcoding.


class Parsed:
    __slots__ = (
        "protocol",
        "slashes",
        "auth",
        "port",
        "hostname",
        "hash",
        "search",
        "pathname",
        "rebuilt",
    )

    def __init__(self) -> None:
        self.protocol = None
        self.slashes = False
        self.auth = None
        self.port = None
        self.hostname = None
        self.hash = None
        self.search = None
        self.pathname = None
        # When set, rest was rebuilt as url[a] + url[b], and hash, search and
        # pathname index into that new string.
        self.rebuilt = None


NON_HOST = b"%/?;#'{}|\\^`<>\" \r\n\t"


def is_non_host(c: int) -> bool:
    return c < 128 and c in NON_HOST


def is_host_char(c: int) -> bool:
    return c < 128 and (is_ascii_alphanumeric(c) or c == 43 or c == 95 or c == 45)


def is_proto_char(c: int) -> bool:
    """[a-z0-9.+-] with re.IGNORECASE. Under Unicode case folding the class
    also holds U+0130, U+0131, U+017F and U+212A."""
    if c < 128:
        return is_ascii_alphanumeric(c) or c == 46 or c == 43 or c == 45
    return c == 0x130 or c == 0x131 or c == 0x17F or c == 0x212A


SLASHED = (b"http:", b"https:", b"ftp:", b"gopher:", b"file:")


def is_slashed(proto, lower: bool) -> bool:
    # str.lower() maps a non-ASCII character to ASCII only for U+212A (to "k"),
    # and no key holds a "k", so only an ASCII protocol can match.
    return any(
        len(key) == len(proto)
        and all(
            c < 128 and ((c + 32 if 65 <= c <= 90 else c) if lower else c) == k
            for k, c in zip(key, proto)
        )
        for key in SLASHED
    )


def find(u, a: int, b: int, ch: int):
    """First ch in u[a:b], or None."""
    try:
        return u.index(ch, a, b)
    except ValueError:
        return None


def tail(u, a: int, b: int, p: Parsed) -> None:
    """hash, search and pathname from rest."""
    end = b
    h = find(u, a, end, 0x23)
    if h is not None:
        p.hash = (h, end)
        end = h
    q = find(u, a, end, 0x3F)
    if q is not None:
        p.search = (q, end)
        end = q
    if end > a:
        p.pathname = (a, end)


def parse_impl(u, slashes_denote_host: bool) -> Parsed:
    p = Parsed()

    # rest.strip()
    rs = 0
    re = len(u)
    while rs < re and is_space_cp(u[rs]):
        rs += 1
    while re > rs and is_space_cp(u[re - 1]):
        re -= 1

    if not slashes_denote_host and find(u, 0, len(u), 0x23) is None:
        # ^(//?(?!/)[^?\s]*)(\?[^\s]*)?$
        if rs < re and u[rs] == 0x2F:
            ok = True
            s = rs + 1
            if s < re and u[s] == 0x2F:
                s += 1
                if s < re and u[s] == 0x2F:
                    ok = False
            if ok and not any(is_space_cp(u[i]) for i in range(s, re)):
                e = find(u, s, re, 0x3F)
                if e is None:
                    e = re
                p.pathname = (rs, e)
                if e < re:
                    p.search = (e, re)
                return p

    # ^([a-z0-9.+-]+:) with re.IGNORECASE
    k = rs
    while k < re and is_proto_char(u[k]):
        k += 1
    proto = u[0:0]
    if k > rs and k < re and u[k] == 0x3A:
        proto = u[rs : k + 1]
        p.protocol = (rs, k + 1)
        rs = k + 1
    has_proto = len(proto) > 0
    lower_slashed = is_slashed(proto, True)
    hostless = len(proto) == 11 and all(x == y for x, y in zip(proto, b"javascript:"))

    starts_slashes = re - rs >= 2 and u[rs] == 0x2F and u[rs + 1] == 0x2F

    # ^//[^@/]+@[^@/]+
    def user_at_host() -> bool:
        if not starts_slashes:
            return False
        s = rs + 2
        j = next((i for i in range(s, re) if u[i] == 0x40 or u[i] == 0x2F), None)
        if j is None:
            return False
        return u[j] == 0x40 and j > s and j + 1 < re and u[j + 1] != 0x40 and u[j + 1] != 0x2F

    slashes = False
    if slashes_denote_host or has_proto or user_at_host():
        slashes = starts_slashes
        if slashes and not (has_proto and hostless):
            rs += 2
            p.slashes = True

    if not hostless and (slashes or (has_proto and not is_slashed(proto, False))):
        lim = next(
            (i for i in range(rs, re) if u[i] == 0x2F or u[i] == 0x3F or u[i] == 0x23),
            re,
        )
        a = next((i for i in range(lim - 1, rs - 1, -1) if u[i] == 0x40), None)
        if a is not None:
            p.auth = (rs, a)
            rs = a + 1

        he = next((i for i in range(rs, re) if is_non_host(u[i])), re)
        if he > rs and u[he - 1] == 0x3A:
            he -= 1
        hs, he2 = rs, he
        rs = he

        # parse_host: `:[0-9]*$`
        q = next((i for i in range(he2 - 1, hs - 1, -1) if u[i] == 0x3A), None)
        if q is not None:
            if all(u[i] < 128 and is_ascii_digit(u[i]) for i in range(q + 1, he2)):
                if he2 - q > 1:
                    p.port = (q + 1, he2)
                he2 = q
        ns, ne = hs, he2
        ipv6 = ne > ns and u[ns] == 0x5B and u[ne - 1] == 0x5D

        if not ipv6:
            start = ns
            while start <= ne:
                end = find(u, start, ne, 0x2E)
                if end is None:
                    end = ne
                ln = end - start
                if (
                    ln > 0
                    and not (ln <= 63 and all(is_host_char(u[i]) for i in range(start, end)))
                    and not (
                        ln <= 63 and all(u[i] >= 0x80 or is_host_char(u[i]) for i in range(start, end))
                    )
                ):
                    g1 = 0
                    for i in range(start, min(end, start + 63)):
                        if not is_host_char(u[i]):
                            break
                        g1 += 1
                    p.rebuilt = ((start + g1, ne), (rs, re))
                    ne = start + g1
                    break
                start = end + 1
        if ne - ns > 255:
            ne = ns
        if ipv6 and ne > ns:
            ns += 1
            ne -= 1
        p.hostname = (ns, ne)

    if p.rebuilt is not None:
        (a1, b1), (a2, b2) = p.rebuilt
        joined = u[a1:b1] + u[a2:b2]
        tail(joined, 0, len(joined), p)
    else:
        tail(u, rs, re, p)
    if lower_slashed and p.hostname is not None and p.hostname[1] > p.hostname[0] and p.pathname is None:
        p.pathname = (0, 0)
    return p


def cut(src: str, span):
    """A field cut from src, or None."""
    if span is None:
        return None
    return src[span[0] : span[1]]


def parse(url: URL | str, *, slashes_denote_host: bool = False) -> URL:
    if not isinstance(url, str):
        if isinstance(url, URL):
            return url
        raise AttributeError("object has no attribute 'strip'")
    sdh = bool(slashes_denote_host)

    ascii = url.isascii()
    if ascii:
        p = parse_impl(url.encode("ascii"), sdh)
    else:
        p = parse_impl(list(map(ord, url)), sdh)

    head = url
    if p.rebuilt is None:
        tsrc = head
    else:
        (a1, b1), (a2, b2) = p.rebuilt
        tsrc = cut(head, (a1, b1)) + cut(head, (a2, b2))
    pathname = "" if p.pathname == (0, 0) else None

    fields = (
        cut(head, p.protocol),
        p.slashes,
        cut(head, p.auth),
        cut(head, p.port),
        cut(head, p.hostname),
        cut(tsrc, p.hash),
        cut(tsrc, p.search),
        pathname if pathname is not None else cut(tsrc, p.pathname),
    )
    return _tuple_new(URL, fields)


# ---------------------------------------------------------------- format


def add_text(parts: list, v: object) -> bool:
    """Adds `value or ""` to the parts: nothing for a false value, the str for a
    non-empty str, TypeError for any other true value."""
    if v is None:
        return False
    is_str = isinstance(v, str)
    if not v:
        return False
    if not is_str:
        raise TypeError("can only concatenate str to str")
    parts.append(v)
    return True


def format(url: URL) -> str:  # noqa: A001
    fast = type(url) is URL
    parts: list = []
    add_text(parts, url[0] if fast else url.protocol)
    if url[1] if fast else url.slashes:
        parts.append("//")
    if add_text(parts, url[2] if fast else url.auth):
        parts.append("@")
    host = url[4] if fast else url.hostname
    if host and isinstance(host, str) and ":" in host:
        parts.append("[")
        parts.append(host)
        parts.append("]")
    else:
        add_text(parts, host)
    port = url[3] if fast else url.port
    if port:
        parts.append(":")
        add_text(parts, port)
    add_text(parts, url[7] if fast else url.pathname)
    add_text(parts, url[6] if fast else url.search)
    add_text(parts, url[5] if fast else url.hash)
    return "".join(parts)
