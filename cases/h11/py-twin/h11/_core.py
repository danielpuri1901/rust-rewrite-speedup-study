# Pure-Python twin of the Rust core (src/lib.rs) of the h11 port: receive
# buffer, readers, writers, header handling, state machine and connection
# internals. Each function mirrors the Rust function of the same name.

# Python objects handed in by the Python layer at import time.
HEADERS = None
LPE = None
RPE = None
REQUEST = None
INFO = None
RESPONSE = None
DATA = None
EOM = None


def init(**kw):
    global HEADERS, LPE, RPE, REQUEST, INFO, RESPONSE, DATA, EOM
    for k, v in kw.items():
        if k == "Headers":
            if HEADERS is None:
                HEADERS = v
        elif k == "LocalProtocolError":
            if LPE is None:
                LPE = v
        elif k == "RemoteProtocolError":
            if RPE is None:
                RPE = v
        elif k == "Request":
            if REQUEST is None:
                REQUEST = v
        elif k == "InformationalResponse":
            if INFO is None:
                INFO = v
        elif k == "Response":
            if RESPONSE is None:
                RESPONSE = v
        elif k == "Data":
            if DATA is None:
                DATA = v
        elif k == "EndOfMessage":
            if EOM is None:
                EOM = v
        else:
            raise ValueError(k)


def make_err(cls, msg, hint=None):
    if hint is not None:
        return cls(msg, hint)
    return cls(msg)


def lpe(msg):
    return make_err(LPE, msg, None)


def bytes_repr(b):
    return repr(bytes(b))


def bytearray_repr(b):
    return repr(bytearray(b))


# ---------------------------------------------------------------- byte classes

_TCHAR_EXTRA = b"!#$%&'*+-.^_`|~"
_WS = (32, 9, 10, 13, 0x0B, 0x0C)
_NOT_FIELD_VCHAR = (0, 32, 9, 10, 13, 0x0B, 0x0C)


def is_ascii_digit(c):
    return 48 <= c <= 57


def is_ascii_alphabetic(c):
    return 65 <= c <= 90 or 97 <= c <= 122


def is_ascii_alphanumeric(c):
    return is_ascii_digit(c) or is_ascii_alphabetic(c)


def is_ascii_hexdigit(c):
    return is_ascii_digit(c) or 65 <= c <= 70 or 97 <= c <= 102


def is_tchar(c):
    return is_ascii_alphanumeric(c) or c in _TCHAR_EXTRA


def is_vchar(c):
    return 0x21 <= c <= 0x7E


# [^\x00\s] for a bytes pattern
def is_field_vchar(c):
    return c not in _NOT_FIELD_VCHAR


def is_ws(c):
    return c in _WS


def is_token(b):
    return len(b) > 0 and all(is_tchar(c) for c in b)


def strip_ws(b):
    s = 0
    e = len(b)
    while s < e and is_ws(b[s]):
        s += 1
    while e > s and is_ws(b[e - 1]):
        e -= 1
    return b[s:e]


# fullmatch of `(field_content)?`
def is_field_value(b):
    if not b:
        return True
    if not is_field_vchar(b[0]) or not is_field_vchar(b[len(b) - 1]):
        return False
    return all(c == 32 or c == 9 or is_field_vchar(c) for c in b)


def title(b):
    out = bytearray()
    prev_cased = False
    for c in b:
        if is_ascii_alphabetic(c):
            if prev_cased:
                out.append(c | 0x20)
            else:
                out.append(c & ~0x20)
            prev_cased = True
        else:
            out.append(c)
            prev_cased = False
    return out


# ---------------------------------------------------------------- headers


def bytesify(s):
    if type(s) is bytes:
        return s
    if isinstance(s, str):
        s = s.encode("ascii")
    if isinstance(s, int):
        raise TypeError("expected bytes-like object, not int")
    return bytes(s)


def header_row(raw, name, value):
    return (bytes(raw), bytes(name), bytes(value))


class Normalizer:
    __slots__ = ("seen_cl", "saw_te", "out")

    def __init__(self):
        self.seen_cl = None
        self.saw_te = False
        self.out = []

    def push(self, raw, value):
        name = raw.lower()
        if name == b"content-length":
            lengths = []
            for piece in value.split(b","):
                p = strip_ws(piece)
                if p not in lengths:
                    lengths.append(p)
            if len(lengths) != 1:
                raise lpe("conflicting Content-Length headers")
            v = lengths[0]
            if not v or not all(is_ascii_digit(c) for c in v) or len(v) > 20:
                raise lpe("bad Content-Length")
            if self.seen_cl is None:
                self.seen_cl = v
                self.out.append(header_row(raw, name, v))
            else:
                if self.seen_cl != v:
                    raise lpe("conflicting Content-Length headers")
        elif name == b"transfer-encoding":
            if self.saw_te:
                raise make_err(LPE, "multiple Transfer-Encoding headers", 501)
            v = value.lower()
            if v != b"chunked":
                raise make_err(
                    LPE, "Only Transfer-Encoding: chunked is supported", 501
                )
            self.saw_te = True
            self.out.append(header_row(raw, name, v))
        else:
            self.out.append(header_row(raw, name, value))

    def finish(self):
        return HEADERS(list(self.out))


def unpack2(item):
    if isinstance(item, tuple):
        if len(item) == 2:
            return (item[0], item[1])
    try:
        it = iter(item)
    except BaseException:
        raise TypeError(
            "cannot unpack non-iterable {} object".format(type(item).__name__)
        ) from None
    got = []
    for x in it:
        got.append(x)
        if len(got) > 2:
            raise ValueError("too many values to unpack (expected 2)")
    if len(got) < 2:
        raise ValueError(
            "not enough values to unpack (expected 2, got {})".format(len(got))
        )
    b = got.pop()
    a = got.pop()
    return (a, b)


def normalize_pairs(pairs, parsed):
    n = Normalizer()
    for name, value in pairs:
        if not parsed:
            name = bytesify(name)
            value = bytesify(value)
            if not is_token(name):
                raise lpe("Illegal header name {}".format(bytes_repr(name)))
            if not is_field_value(value):
                raise lpe("Illegal header value {}".format(bytes_repr(value)))
        else:
            if not isinstance(name, bytes):
                raise AssertionError
            if not isinstance(value, bytes):
                raise AssertionError
        n.push(name, value)
    return n.finish()


def normalize_and_validate(headers, _parsed=None):
    if _parsed is not None:
        parsed = bool(_parsed)
    else:
        parsed = False
    it = iter(headers)
    return normalize_pairs((unpack2(i) for i in it), parsed)


def _downcast_bytes(v):
    if not isinstance(v, bytes):
        raise TypeError(
            "'{}' object cannot be converted to 'PyBytes'".format(type(v).__name__)
        )
    return v


def comma_values(headers, name):
    items = headers._full_items
    out = []
    # Fast path: the list of 3-tuples that Headers always holds.
    if isinstance(items, list):
        ok = True
        fast = []
        for t in items:
            if not isinstance(t, tuple):
                ok = False
                break
            if len(t) != 3:
                ok = False
                break
            n = t[1]
            if not isinstance(n, bytes):
                continue
            if n == name:
                v = t[2]
                if not isinstance(v, bytes):
                    ok = False
                    break
                lower = v.lower()
                for piece in lower.split(b","):
                    p = strip_ws(piece)
                    if p:
                        fast.append(p)
        if ok:
            return fast
    for t in items:
        found_name = t[1]
        if not isinstance(found_name, bytes):
            continue
        if found_name == name:
            v = _downcast_bytes(t[2])
            lower = v.lower()
            for piece in lower.split(b","):
                p = strip_ws(piece)
                if p:
                    out.append(p)
    return out


def get_comma_header(headers, name):
    vals = comma_values(headers, name)
    return [bytes(v) for v in vals]


def set_comma_header(headers, name, new_values):
    items = headers._full_items
    pairs = []
    for t in items:
        found_name = t[1]
        if isinstance(found_name, bytes):
            same = found_name == name
        else:
            same = False
        if not same:
            pairs.append((t[0], t[2]))
    titled = bytes(title(name))
    for v in new_values:
        pairs.append((titled, v))
    return normalize_pairs(iter(pairs), False)


def version_lt_11(obj):
    v = obj.http_version
    return v < b"1.1"


def has_expect_100_continue(request):
    if version_lt_11(request):
        return False
    headers = request.headers
    return any(v == b"100-continue" for v in comma_values(headers, b"expect"))


# ---------------------------------------------------------------- receive buffer


class ReceiveBuffer:
    # A Rust slice `&data[start..]` is an (offset, length) view; here the
    # offset is kept as `start` and indexes go into `data` directly.
    __slots__ = ("data", "start", "next_line_search", "multiple_lines_search")
    __module__ = "h11._receivebuffer"

    def __init__(self):
        self.data = bytearray()
        self.start = 0
        self.next_line_search = 0
        self.multiple_lines_search = 0

    def buf_len(self):
        return len(self.data) - self.start

    def advance(self, count):
        self.start += count
        self.next_line_search = 0
        self.multiple_lines_search = 0
        if self.start == len(self.data):
            self.data.clear()
            self.start = 0
        elif self.start > 65536 and self.start * 2 > len(self.data):
            del self.data[: self.start]
            self.start = 0

    def take_vec(self, count):
        out = self.data[self.start : self.start + count]
        self.advance(count)
        return out

    def clamp(self, count):
        length = self.buf_len()
        if count < 0:
            n = max(length + count, 0)
        else:
            n = min(count, length)
        return n

    def at_most(self, count):
        n = min(count, self.buf_len())
        if n == 0:
            return None
        out = self.data[self.start : self.start + n]
        self.advance(n)
        return out

    def next_line_raw(self):
        start = max(self.next_line_search - 1, 0)
        blen = self.buf_len()
        found = None
        if start < blen:
            p = self.data.find(b"\r\n", self.start + start)
            if p >= 0:
                found = p - self.start
        if found is None:
            self.next_line_search = blen
            return None
        return self.take_vec(found + 2)

    # Everything up to the first blank line, as the region and the line ranges in it.
    def lines_raw(self):
        d = self.data
        s0 = self.start
        blen = len(d) - s0
        if blen > 0 and d[s0] == 10:
            self.advance(1)
            return (bytearray(), [])
        if blen >= 2 and d[s0] == 13 and d[s0 + 1] == 10:
            self.advance(2)
            return (bytearray(), [])
        end = None
        p = self.multiple_lines_search
        while p < blen:
            q = d.find(b"\n", s0 + p)
            if q < 0:
                break
            q -= s0
            if q + 1 < blen and d[s0 + q + 1] == 10:
                end = q + 2
                break
            if q + 2 < blen and d[s0 + q + 1] == 13 and d[s0 + q + 2] == 10:
                end = q + 3
                break
            p = q + 1
        if end is None:
            self.multiple_lines_search = max(blen - 2, 0)
            return None
        out = self.take_vec(end)
        ranges = []
        s = 0
        for i, c in enumerate(out):
            if c == 10:
                if i > s and out[i - 1] == 13:
                    e = i - 1
                else:
                    e = i
                ranges.append((s, e))
                s = i + 1
        # split() leaves a final empty piece; it and the blank line are dropped
        ranges.pop()
        return (out, ranges)

    def __iadd__(self, other):
        if isinstance(other, bytes):
            self.data.extend(other)
        elif isinstance(other, bytearray):
            self.data.extend(other)
        elif isinstance(other, memoryview):
            self.data.extend(bytes(other))
        else:
            raise TypeError(
                "can't concat {} to bytearray".format(type(other).__name__)
            )
        return self

    def __bool__(self):
        return self.buf_len() != 0

    def __len__(self):
        return self.buf_len()

    def __bytes__(self):
        return bytes(self.data[self.start :])

    def maybe_extract_at_most(self, count):
        n = self.clamp(count)
        return self.at_most(n)

    def maybe_extract_next_line(self):
        return self.next_line_raw()

    def maybe_extract_lines(self):
        r = self.lines_raw()
        if r is None:
            return None
        out, ranges = r
        return [out[s:e] for s, e in ranges]

    def is_next_line_obviously_invalid_request_line(self):
        if self.buf_len() > 0:
            return self.data[self.start] < 0x21
        return False


# ---------------------------------------------------------------- readers


# Returns the colon index and the value range of a valid header line.
def parse_header_line(line):
    colon = line.find(b":")
    if colon < 0:
        raise lpe("illegal header line: {}".format(bytearray_repr(line)))
    if not is_token(line[:colon]):
        raise lpe("illegal header line: {}".format(bytearray_repr(line)))
    vs = colon + 1
    ve = len(line)
    while vs < ve and (line[vs] == 32 or line[vs] == 9):
        vs += 1
    while ve > vs and (line[ve - 1] == 32 or line[ve - 1] == 9):
        ve -= 1
    if not is_field_value(line[vs:ve]):
        raise lpe("illegal header line: {}".format(bytearray_repr(line)))
    return (colon, vs, ve)


def _leading_ws(line):
    ws = 0
    for c in line:
        if c == 32 or c == 9:
            ws += 1
        else:
            break
    return ws


def decode_header_lines(lines, n):
    # All lines are decoded before any is normalized, as in the original
    # (the header list is built before the event constructor runs).
    pairs = []
    last = None
    for line in lines:
        ws = _leading_ws(line)
        if ws > 0:
            if last is None:
                raise lpe("continuation line at start of headers")
            last.append(32)
            last.extend(line[ws:])
        else:
            if last is not None:
                c, vs, ve = parse_header_line(last)
                pairs.append((last, c, vs, ve))
            last = line
    if last is not None:
        c, vs, ve = parse_header_line(last)
        pairs.append((last, c, vs, ve))
    for l, c, vs, ve in pairs:
        n.push(l[:c], l[vs:ve])


def is_http_version(b):
    return (
        len(b) == 8
        and b[:5] == b"HTTP/"
        and is_ascii_digit(b[5])
        and b[6] == 46
        and is_ascii_digit(b[7])
    )


def parse_request_line(line):
    sp1 = line.find(b" ")
    if sp1 < 0:
        return None
    method = line[:sp1]
    rest = line[sp1 + 1 :]
    sp2 = rest.find(b" ")
    if sp2 < 0:
        return None
    target = rest[:sp2]
    version = rest[sp2 + 1 :]
    if (
        not is_token(method)
        or not target
        or not all(is_vchar(c) for c in target)
        or not is_http_version(version)
    ):
        return None
    return (method, target, version[5:])


def parse_status_line(line):
    if len(line) < 12 or not is_http_version(line[:8]) or line[8] != 32:
        return None
    code = line[9:12]
    if not all(is_ascii_digit(c) for c in code):
        return None
    status = 0
    for c in code:
        status = status * 10 + (c - 48)
    if len(line) == 12:
        reason = b""
    else:
        if line[12] != 32:
            return None
        r = line[13:]
        if not all(c == 32 or c == 9 or is_field_vchar(c) for c in r):
            return None
        reason = r
    return (line[5:8], status, reason)


def obviously_invalid(buf):
    if buf.buf_len() > 0:
        c = buf.data[buf.start]
        if c < 0x21:
            raise lpe("illegal request line")


def maybe_read_from_IDLE_client(buf):
    r = buf.lines_raw()
    if r is None:
        obviously_invalid(buf)
        return None
    out, ranges = r
    if not ranges:
        raise lpe("no request line received")
    first = out[ranges[0][0] : ranges[0][1]]
    p = parse_request_line(first)
    if p is None:
        raise lpe("illegal request line: {}".format(bytearray_repr(first)))
    method, target, version = p
    n = Normalizer()
    decode_header_lines((out[s:e] for s, e in ranges[1:]), n)
    headers = n.finish()
    obj = new_obj(REQUEST)
    init_request(obj, bytes(method), headers, bytes(target), bytes(version), True)
    return obj


def maybe_read_from_SEND_RESPONSE_server(buf):
    r = buf.lines_raw()
    if r is None:
        obviously_invalid(buf)
        return None
    out, ranges = r
    if not ranges:
        raise lpe("no response line received")
    first = out[ranges[0][0] : ranges[0][1]]
    p = parse_status_line(first)
    if p is None:
        raise lpe("illegal status line: {}".format(bytearray_repr(first)))
    version, status, reason = p
    n = Normalizer()
    decode_header_lines((out[s:e] for s, e in ranges[1:]), n)
    headers = n.finish()
    if status < 200:
        cls = INFO
    else:
        cls = RESPONSE
    obj = new_obj(cls)
    init_response(obj, headers, status, bytes(version), bytes(reason), True)
    obj.__post_init__()
    return obj


def expect_nothing(buf):
    if buf.buf_len() != 0:
        raise lpe("Got data when expecting EOF")
    return None


# object.__new__(cls): the event __init__ methods only forward to the init_* functions,
# so the readers build events directly.
OBJ_NEW = object.__new__


def new_obj(cls):
    return OBJ_NEW(cls)


def new_data(data, start, end):
    obj = new_obj(DATA)
    set_field(obj, "data", data)
    set_field(obj, "chunk_start", start)
    set_field(obj, "chunk_end", end)
    return obj


def new_eom(headers):
    obj = new_obj(EOM)
    if headers is None:
        h = HEADERS([])
    else:
        h = headers
    set_field(obj, "headers", h)
    return obj


ISIZE_MAX = 2**63 - 1


class ContentLengthReader:
    __slots__ = ("length", "remaining")
    __module__ = "h11._readers"

    def __init__(self, length):
        self.length = length
        self.remaining = length

    def __call__(self, buf):
        if self.remaining == 0:
            return new_eom(None)
        if self.remaining > ISIZE_MAX:
            count = ISIZE_MAX
        else:
            count = self.remaining
        n = buf.clamp(count)
        data = buf.at_most(n)
        if data is None:
            return None
        self.remaining -= len(data)
        return new_data(data, False, False)

    def read_eof(self):
        raise make_err(
            RPE,
            "peer closed connection without sending complete message body "
            "(received {} bytes, expected {})".format(
                self.length - self.remaining, self.length
            ),
            None,
        )


def parse_chunk_header(line):
    # line ends with \r\n
    body = line[: len(line) - 2]
    digits = 0
    for c in body:
        if is_ascii_hexdigit(c):
            digits += 1
        else:
            break
    if digits == 0 or digits > 20:
        return None
    rest = body[digits:]
    if rest[:1] == b";":
        ok = 10 not in rest
    else:
        ok = all(c == 32 or c == 9 for c in rest)
    if not ok:
        return None
    return int(bytes(body[:digits]), 16)


class ChunkedReader:
    __slots__ = ("bytes_in_chunk", "bytes_to_discard", "reading_trailer")
    __module__ = "h11._readers"

    def __init__(self):
        self.bytes_in_chunk = 0
        self.bytes_to_discard = bytearray()
        self.reading_trailer = False

    def __call__(self, buf):
        if self.reading_trailer:
            r = buf.lines_raw()
            if r is None:
                return None
            out, ranges = r
            n = Normalizer()
            decode_header_lines((out[s:e] for s, e in ranges), n)
            headers = n.finish()
            return new_eom(headers)
        if self.bytes_to_discard:
            want = len(self.bytes_to_discard)
            n = min(want, buf.buf_len())
            if n == 0:
                return None
            data = buf.take_vec(n)
            if data != self.bytes_to_discard[:n]:
                raise lpe(
                    "malformed chunk footer: {} (expected {})".format(
                        bytearray_repr(data), bytes_repr(self.bytes_to_discard)
                    )
                )
            del self.bytes_to_discard[:n]
            if self.bytes_to_discard:
                return None
        if self.bytes_in_chunk == 0:
            line = buf.next_line_raw()
            if line is None:
                return None
            size = parse_chunk_header(line)
            if size is None:
                raise lpe("illegal chunk header: {}".format(bytearray_repr(line)))
            self.bytes_in_chunk = size
            if self.bytes_in_chunk == 0:
                self.reading_trailer = True
                return self.__call__(buf)
            chunk_start = True
        else:
            chunk_start = False
        if self.bytes_in_chunk > ISIZE_MAX:
            count = ISIZE_MAX
        else:
            count = self.bytes_in_chunk
        n = buf.clamp(count)
        data = buf.at_most(n)
        if data is None:
            return None
        self.bytes_in_chunk -= len(data)
        if self.bytes_in_chunk == 0:
            self.bytes_to_discard = bytearray(b"\r\n")
            chunk_end = True
        else:
            chunk_end = False
        return new_data(data, chunk_start, chunk_end)

    def read_eof(self):
        raise make_err(
            RPE,
            "peer closed connection without sending complete message body "
            "(incomplete chunked read)",
            None,
        )


class Http10Reader:
    __slots__ = ()
    __module__ = "h11._readers"

    def __call__(self, buf):
        data = buf.at_most(999999999)
        if data is None:
            return None
        return new_data(data, False, False)

    def read_eof(self):
        return new_eom(None)


def obsolete_line_fold(lines):
    out = []
    last = None
    for line in lines:
        if isinstance(line, bytes):
            raw = line
        elif isinstance(line, bytearray):
            raw = bytes(line)
        elif isinstance(line, str):
            raise TypeError("cannot use a bytes pattern on a string-like object")
        elif isinstance(line, memoryview):
            raw = bytes(line)
        else:
            raise TypeError(
                "expected string or bytes-like object, got '{}'".format(
                    type(line).__name__
                )
            )
        ws = _leading_ws(raw)
        if ws > 0:
            l = last
            last = None
            if l is None:
                raise lpe("continuation line at start of headers")
            if not isinstance(l, bytearray):
                l = bytearray(l)
            add = bytearray(b" ")
            add.extend(raw[ws:])
            l.extend(bytes(add))
            last = l
        else:
            if last is not None:
                out.append(last)
            last = line
    if last is not None:
        out.append(last)
    return out


# ---------------------------------------------------------------- writers


def pybytes_of(obj):
    if isinstance(obj, bytes):
        return bytes(obj)
    if isinstance(obj, bytearray):
        return bytes(obj)
    return bytes(obj)


def write_headers(headers, write):
    items = headers._full_items
    rows = []
    for t in items:
        raw = pybytes_of(t[0])
        name = t[1]
        is_host = isinstance(name, bytes) and name == b"host"
        value = pybytes_of(t[2])
        line = raw + b": " + value + b"\r\n"
        rows.append((is_host, line))
    for h, line in rows:
        if h:
            write(line)
    for h, line in rows:
        if not h:
            write(line)
    write(b"\r\n")


def check_version_11(event):
    v = event.http_version
    if not (v == b"1.1"):
        raise lpe("I only send HTTP/1.1")


def write_request(request, write):
    check_version_11(request)
    line = pybytes_of(request.method)
    line = line + b" " + pybytes_of(request.target) + b" HTTP/1.1\r\n"
    write(line)
    write_headers(request.headers, write)


def write_any_response(response, write):
    check_version_11(response)
    status = str(response.status_code)
    line = (
        b"HTTP/1.1 "
        + status.encode("utf-8")
        + b" "
        + pybytes_of(response.reason)
        + b"\r\n"
    )
    write(line)
    write_headers(response.headers, write)


# enum Body { Chunked, Length(i128), Http10 } as a mutable [tag, length] pair.
BODY_CHUNKED = 0
BODY_LENGTH = 1
BODY_HTTP10 = 2


def body_write(kind, event, write):
    t = type(event)
    if t is DATA:
        data = event.data
        tag = kind[0]
        if tag == BODY_LENGTH:
            kind[1] -= len(data)
            if kind[1] < 0:
                raise lpe("Too much data for declared Content-Length")
            write(data)
        elif tag == BODY_CHUNKED:
            if not data:
                return None
            head = "{:x}\r\n".format(len(data))
            write(head.encode("ascii"))
            write(data)
            write(b"\r\n")
        else:
            write(data)
        return None
    elif t is EOM:
        headers = event.headers
        tag = kind[0]
        if tag == BODY_LENGTH:
            if kind[1] != 0:
                raise lpe("Too little data for declared Content-Length")
            if headers:
                raise lpe("Content-Length and trailers don't mix")
        elif tag == BODY_CHUNKED:
            write(b"0\r\n")
            write_headers(headers, write)
        else:
            if headers:
                raise lpe("can't send trailers to HTTP/1.0 client")
        return None
    else:
        raise AssertionError


class ChunkedWriter:
    __slots__ = ()
    __module__ = "h11._writers"

    def __call__(self, event, write):
        return body_write([BODY_CHUNKED, 0], event, write)


class ContentLengthWriter:
    __slots__ = ("length",)
    __module__ = "h11._writers"

    def __init__(self, length):
        self.length = length

    def __call__(self, event, write):
        kind = [BODY_LENGTH, self.length]
        try:
            return body_write(kind, event, write)
        finally:
            self.length = kind[1]


class Http10Writer:
    __slots__ = ()
    __module__ = "h11._writers"

    def __call__(self, event, write):
        return body_write([BODY_HTTP10, 0], event, write)


# ---------------------------------------------------------------- connection helpers


def _keep_alive(event):
    headers = event.headers
    if any(v == b"close" for v in comma_values(headers, b"connection")):
        return False
    try:
        v = event.http_version
    except BaseException:
        v = b"1.1"
    return not (v < b"1.1")


def _body_framing(request_method, event):
    t = type(event)
    is_response = t is RESPONSE
    if not is_response and t is not REQUEST:
        raise AssertionError
    if is_response:
        status = event.status_code
        s204 = bool(status == 204) or bool(status == 304)
        if (
            s204
            or bool(request_method == b"HEAD")
            or (
                bool(request_method == b"CONNECT")
                and bool(status >= 200)
                and bool(status < 300)
            )
        ):
            return ("content-length", (0,))
        if not (status >= 200):
            raise AssertionError
    headers = event.headers
    te = comma_values(headers, b"transfer-encoding")
    if te:
        if len(te) != 1 or te[0] != b"chunked":
            raise AssertionError
        return ("chunked", ())
    cl = comma_values(headers, b"content-length")
    if cl:
        n = int(bytes(cl[0]))
        return ("content-length", (n,))
    if not is_response:
        return ("content-length", (0,))
    else:
        return ("http/1.0", ())


# ---------------------------------------------------------------- event constructors

OBJ_SETATTR = object.__setattr__


def set_field(obj, name, v):
    OBJ_SETATTR(obj, name, v)


def headers_arg(headers, parsed):
    if isinstance(headers, HEADERS):
        return headers
    it = iter(headers)
    return normalize_pairs((unpack2(i) for i in it), parsed)


def init_request(slf, method, headers, target, http_version, _parsed):
    parsed = bool(_parsed)
    h = headers_arg(headers, parsed)
    set_field(slf, "headers", h)
    if not parsed:
        m = bytesify(method)
        set_field(slf, "method", m)
        t = bytesify(target)
        set_field(slf, "target", t)
        v = bytesify(http_version)
        set_field(slf, "http_version", v)
    else:
        set_field(slf, "method", method)
        set_field(slf, "target", target)
        set_field(slf, "http_version", http_version)
        m, t, v = method, target, http_version
    host_count = 0
    for item in h._full_items:
        name = item[1]
        if isinstance(name, bytes) and name == b"host":
            host_count += 1
    if bool(v == b"1.1") and host_count == 0:
        raise lpe("Missing mandatory Host: header")
    if host_count > 1:
        raise lpe("Found multiple Host: headers")
    if not is_token(pybytes_of(m)):
        raise lpe("Illegal method characters")
    tb = pybytes_of(t)
    if not tb or not all(is_vchar(c) for c in tb):
        raise lpe("Illegal target characters")


def init_response(slf, headers, status_code, http_version, reason, _parsed):
    parsed = bool(_parsed)
    h = headers_arg(headers, parsed)
    set_field(slf, "headers", h)
    if not parsed:
        set_field(slf, "reason", bytesify(reason))
        set_field(slf, "http_version", bytesify(http_version))
        if not isinstance(status_code, int):
            raise lpe("status code must be integer")
        s = int(status_code)
        set_field(slf, "status_code", s)
    else:
        set_field(slf, "reason", reason)
        set_field(slf, "http_version", http_version)
        set_field(slf, "status_code", status_code)


def init_data(slf, data, chunk_start, chunk_end):
    set_field(slf, "data", data)
    set_field(slf, "chunk_start", chunk_start)
    set_field(slf, "chunk_end", chunk_end)


def init_eom(slf, headers, _parsed):
    if headers is None:
        h = HEADERS([])
    else:
        h = headers_arg(headers, bool(_parsed))
    set_field(slf, "headers", h)


def clean_up_response(response, request_method, their_http_version, keep_alive):
    head = b"HEAD"
    is_head = bool(request_method == head)
    if is_head:
        method_for = b"GET"
    else:
        method_for = request_method
    framing = _body_framing(method_for, response)
    kind = framing[0]
    headers = response.headers
    need_close = False
    if kind == "chunked" or kind == "http/1.0":
        headers = set_comma_header(headers, b"content-length", [])
        if their_http_version is None or bool(their_http_version < b"1.1"):
            headers = set_comma_header(headers, b"transfer-encoding", [])
            if not is_head:
                need_close = True
        else:
            headers = set_comma_header(headers, b"transfer-encoding", [b"chunked"])
    if not keep_alive or need_close:
        conn = comma_values(headers, b"connection")
        conn = [v for v in conn if v != b"keep-alive"]
        conn.append(b"close")
        conn.sort()
        deduped = []
        for v in conn:
            if not deduped or deduped[-1] != v:
                deduped.append(v)
        headers = set_comma_header(headers, b"connection", [bytes(v) for v in deduped])
    return RESPONSE(
        headers=headers,
        status_code=response.status_code,
        http_version=response.http_version,
        reason=response.reason,
    )


# ---------------------------------------------------------------- state machine

# Sentinels in this order: CLIENT, SERVER, IDLE, SEND_RESPONSE, SEND_BODY, DONE,
# MUST_CLOSE, CLOSED, ERROR, MIGHT_SWITCH_PROTOCOL, SWITCHED_PROTOCOL,
# _SWITCH_UPGRADE, _SWITCH_CONNECT, then the ConnectionClosed class.
SENT = None
CLIENT = 0
SERVER = 1
IDLE = 2
SEND_RESPONSE = 3
SEND_BODY = 4
DONE = 5
MUST_CLOSE = 6
CLOSED = 7
ERROR = 8
MIGHT_SWITCH = 9
SWITCHED = 10
SW_UPGRADE = 11
SW_CONNECT = 12
CLOSED_EVENT = 13


def init_state(objs):
    global SENT
    if SENT is None:
        SENT = list(objs)


def sent(i):
    return SENT[i]


def sent_index(obj):
    v = SENT
    for i in range(CLOSED_EVENT):
        if v[i] is obj:
            return i
    return None


EV_REQUEST = 0
EV_INFO = 1
EV_RESPONSE = 2
EV_DATA = 3
EV_EOM = 4
EV_CLOSED = 5
EV_OTHER = 6


def ev_kind(t):
    if t is REQUEST:
        return EV_REQUEST
    elif t is INFO:
        return EV_INFO
    elif t is RESPONSE:
        return EV_RESPONSE
    elif t is DATA:
        return EV_DATA
    elif t is EOM:
        return EV_EOM
    elif t is sent(CLOSED_EVENT):
        return EV_CLOSED
    else:
        return EV_OTHER


# EVENT_TRIGGERED_TRANSITIONS; `pair` is the second element of a tuple key.
def event_transition(role, state, ev, pair):
    if role == CLIENT and state == IDLE and ev == EV_REQUEST and pair is None:
        return SEND_BODY
    if role == CLIENT and state == IDLE and ev == EV_CLOSED and pair is None:
        return CLOSED
    if state == SEND_BODY and ev == EV_DATA and pair is None:
        return SEND_BODY
    if state == SEND_BODY and ev == EV_EOM and pair is None:
        return DONE
    if state in (DONE, MUST_CLOSE, CLOSED) and ev == EV_CLOSED and pair is None:
        return CLOSED
    if role == SERVER and state == IDLE and ev == EV_CLOSED and pair is None:
        return CLOSED
    if role == SERVER and state == IDLE and ev == EV_RESPONSE and pair is None:
        return SEND_BODY
    if role == SERVER and state == IDLE and ev == EV_REQUEST and pair == CLIENT:
        return SEND_RESPONSE
    if role == SERVER and state == SEND_RESPONSE and ev == EV_INFO and pair is None:
        return SEND_RESPONSE
    if (
        role == SERVER
        and state == SEND_RESPONSE
        and ev == EV_RESPONSE
        and pair is None
    ):
        return SEND_BODY
    if (
        role == SERVER
        and state == SEND_RESPONSE
        and ev == EV_INFO
        and pair == SW_UPGRADE
    ):
        return SWITCHED
    if (
        role == SERVER
        and state == SEND_RESPONSE
        and ev == EV_RESPONSE
        and pair == SW_CONNECT
    ):
        return SWITCHED
    return None


# STATE_TRIGGERED_TRANSITIONS
def state_transition(c, s):
    if c == MIGHT_SWITCH and s == SWITCHED:
        return (SWITCHED, s)
    if (
        (c == CLOSED and s == DONE)
        or (c == CLOSED and s == IDLE)
        or (c == ERROR and s == DONE)
    ):
        return (c, MUST_CLOSE)
    if (
        (c == DONE and s == CLOSED)
        or (c == IDLE and s == CLOSED)
        or (c == DONE and s == ERROR)
    ):
        return (MUST_CLOSE, s)
    return (c, s)


class ConnectionState:
    __slots__ = ("keep_alive", "pending_switch_proposals", "states")
    __module__ = "h11._state"

    def __init__(self):
        states = {}
        states[sent(CLIENT)] = sent(IDLE)
        states[sent(SERVER)] = sent(IDLE)
        self.keep_alive = True
        self.pending_switch_proposals = set()
        self.states = states

    def fire_state(self):
        states = self.states
        client = sent(CLIENT)
        server = sent(SERVER)
        while True:
            c_obj = states[client]
            s_obj = states[server]
            c0 = sent_index(c_obj)
            s0 = sent_index(s_obj)
            c, s = c0, s0
            pending = bool(self.pending_switch_proposals)
            if pending and c == DONE:
                c = MIGHT_SWITCH
            if not pending and c == MIGHT_SWITCH:
                c = DONE
            if not self.keep_alive:
                if c == DONE:
                    c = MUST_CLOSE
                if s == DONE:
                    s = MUST_CLOSE
            c, s = state_transition(c, s)
            if c == c0 and s == s0:
                return None
            if c != c0:
                states[client] = sent(c)
            if s != s0:
                states[server] = sent(s)

    def fire_event(self, role, event_type, pair):
        states = self.states
        state = states[role]
        r = sent_index(role)
        st = sent_index(state)
        p = sent_index(pair) if pair is not None else None
        found = None
        if (r == CLIENT or r == SERVER) and st is not None:
            pair_ok = pair is None or p is not None
            if pair_ok:
                found = event_transition(r, st, ev_kind(event_type), p)
        if found is not None:
            states[role] = sent(found)
            return None
        if pair is None:
            key = event_type
        else:
            key = (event_type, pair)
        name = key.__name__
        cur = states[role]
        raise lpe(
            "can't handle event type {} when role={} and state={}".format(
                str(name), str(role), str(cur)
            )
        )

    def process_error(self, role):
        self.states[role] = sent(ERROR)
        self.fire_state()

    def process_keep_alive_disabled(self):
        self.keep_alive = False
        self.fire_state()

    def process_client_switch_proposal(self, switch_event):
        self.pending_switch_proposals.add(switch_event)
        self.fire_state()

    def process_event(self, role, event_type, server_switch_event=None):
        sse = server_switch_event
        if sse is not None:
            if role is not sent(SERVER):
                raise AssertionError
            if sse not in self.pending_switch_proposals:
                raise lpe(
                    "Received server _SWITCH_UPGRADE event without a pending proposal"
                )
        if sse is None and event_type is RESPONSE:
            self.pending_switch_proposals = set()
        self.fire_event(role, event_type, sse)
        if sse is None and event_type is REQUEST:
            if role is not sent(CLIENT):
                raise AssertionError
            self.fire_event(sent(SERVER), event_type, sent(CLIENT))
        self.fire_state()

    def _fire_state_triggered_transitions(self):
        self.fire_state()

    def start_next_cycle(self):
        want = {}
        want[sent(CLIENT)] = sent(DONE)
        want[sent(SERVER)] = sent(DONE)
        states = self.states
        if not (states == want):
            raise lpe(
                "not in a reusable state. self.states={}".format(str(states))
            )
        if not self.keep_alive or bool(self.pending_switch_proposals):
            raise AssertionError
        fresh = {}
        fresh[sent(CLIENT)] = sent(IDLE)
        fresh[sent(SERVER)] = sent(IDLE)
        self.states = fresh


# ---------------------------------------------------------------- connection internals

READERS = None
WRITERS = None


def init_io(readers, writers):
    global READERS, WRITERS
    if READERS is None:
        READERS = readers
    if WRITERS is None:
        WRITERS = writers


def cstate_states(conn):
    return conn._cstate.states


def get_io_object(conn, role, event, io_dict):
    state = cstate_states(conn)[role]
    if state is sent(SEND_BODY):
        method = conn._request_method
        framing = _body_framing(method, event)
        table = io_dict[sent(SEND_BODY)]
        factory = table[framing[0]]
        return factory(*framing[1])
    else:
        key = (role, state)
        return io_dict.get(key)


def respond_to_state_changes(conn, old_states, event=None):
    our_role = conn.our_role
    old_our = old_states[our_role]
    respond_our(conn, our_role, old_our, event)
    their_role = conn.their_role
    old_their = old_states[their_role]
    respond_their(conn, their_role, old_their, event)


def respond_our(conn, role, old, event):
    if cstate_states(conn)[role] is not old:
        w = get_io_object(conn, role, event, WRITERS)
        conn._writer = w


def respond_their(conn, role, old, event):
    if cstate_states(conn)[role] is not old:
        r = get_io_object(conn, role, event, READERS)
        conn._reader = r


def process_event(conn, role, event):
    cstate = conn._cstate
    # The original copies the whole dict; only the two role entries are read back.
    our_role = conn.our_role
    their_role = conn.their_role
    st = cstate.states
    old_our = st[our_role]
    old_their = st[their_role]
    et = type(event)
    kind = ev_kind(et)
    is_client = role is sent(CLIENT)
    if is_client and kind == EV_REQUEST:
        if bool(event.method == b"CONNECT"):
            cstate.process_client_switch_proposal(sent(SW_CONNECT))
        headers = event.headers
        if comma_values(headers, b"upgrade"):
            cstate.process_client_switch_proposal(sent(SW_UPGRADE))
    sse = None
    if role is sent(SERVER):
        if kind == EV_INFO and bool(event.status_code == 101):
            sse = sent(SW_UPGRADE)
        elif kind == EV_RESPONSE:
            pending = cstate.pending_switch_proposals
            if sent(SW_CONNECT) in pending:
                status = event.status_code
                if bool(status >= 200) and bool(status < 300):
                    sse = sent(SW_CONNECT)
    cstate.process_event(role, et, sse)
    if kind == EV_REQUEST:
        conn._request_method = event.method
    if role is their_role and kind in (EV_REQUEST, EV_RESPONSE, EV_INFO):
        conn.their_http_version = event.http_version
    if kind in (EV_REQUEST, EV_RESPONSE) and not _keep_alive(event):
        cstate.process_keep_alive_disabled()
    if kind == EV_REQUEST and has_expect_100_continue(event):
        conn.client_is_waiting_for_100_continue = True
    if kind in (EV_INFO, EV_RESPONSE) or (is_client and kind in (EV_DATA, EV_EOM)):
        conn.client_is_waiting_for_100_continue = False
    respond_our(conn, our_role, old_our, event)
    respond_their(conn, their_role, old_their, event)


NEED_DATA = None
PAUSED = None


def init_flow(need_data, paused):
    global NEED_DATA, PAUSED
    if NEED_DATA is None:
        NEED_DATA = need_data
    if PAUSED is None:
        PAUSED = paused


def process_error(conn, role):
    cstate = conn._cstate
    old = cstate.states.copy()
    cstate.process_error(role)
    respond_to_state_changes(conn, old, None)


def next_event_inner(conn, their_role):
    buf = conn._receive_buffer
    state = cstate_states(conn)[their_role]
    need_data = NEED_DATA
    paused = PAUSED
    if (
        (state is sent(DONE) and bool(buf))
        or state is sent(MIGHT_SWITCH)
        or state is sent(SWITCHED)
    ):
        ev = paused
    else:
        reader = conn._reader
        if reader is None:
            raise AssertionError
        ev = reader(buf)
        if ev is None and not bool(buf) and bool(conn._receive_buffer_closed):
            if hasattr(reader, "read_eof"):
                ev = reader.read_eof()
            else:
                ev = sent(CLOSED_EVENT)()
        if ev is None:
            ev = need_data
    if ev is not need_data and ev is not paused:
        process_event(conn, their_role, ev)
    if ev is need_data:
        max_size = conn._max_incomplete_event_size
        if len(buf) > max_size:
            raise make_err(RPE, "Receive buffer too long", 431)
        if bool(conn._receive_buffer_closed):
            raise make_err(RPE, "peer unexpectedly closed connection", None)
    return ev


def next_event(conn):
    their_role = conn.their_role
    if cstate_states(conn)[their_role] is sent(ERROR):
        raise make_err(RPE, "Can't receive data when peer state is ERROR", None)
    try:
        return next_event_inner(conn, their_role)
    except BaseException as e:
        process_error(conn, their_role)
        if isinstance(e, LPE):
            e._reraise_as_remote_protocol_error()
        raise


def send_inner(conn, our_role, event):
    if type(event) is RESPONSE:
        method = conn._request_method
        thv = conn.their_http_version
        keep_alive = conn._cstate.keep_alive
        event = clean_up_response(event, method, thv, keep_alive)
    writer = conn._writer
    process_event(conn, our_role, event)
    if type(event) is sent(CLOSED_EVENT):
        return None
    if writer is None:
        raise AssertionError
    lst = []
    writer(event, lst.append)
    return lst


def send_with_data_passthrough(conn, event):
    our_role = conn.our_role
    if cstate_states(conn)[our_role] is sent(ERROR):
        raise lpe("Can't send data when our state is ERROR")
    try:
        return send_inner(conn, our_role, event)
    except BaseException:
        process_error(conn, our_role)
        raise


def send(conn, event):
    lst = send_with_data_passthrough(conn, event)
    if lst is None:
        return None
    return b"".join(lst)
