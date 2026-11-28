# Code to read HTTP data
#
# Strategy: each reader is a callable which takes a ReceiveBuffer object, and
# either:
# 1) consumes some of it and returns an Event
# 2) raises a LocalProtocolError (for consistency -- e.g. we call validate()
#    and it might raise a LocalProtocolError, so simpler just to always use
#    this)
# 3) returns None, meaning "I need more data"
#
# If they have a .read_eof attribute, then this will be called if an EOF is
# received -- but this is optional. Either way, the actual ConnectionClosed
# event will be generated afterwards.
#
# READERS is a dict describing how to pick a reader. It maps states to either:
# - a reader
# - or, for body readers, a dict of per-framing reader factories

import re
from typing import Any, Callable, Dict, Iterable, List, NoReturn, Optional, Tuple, Type, Union

from ._abnf import chunk_header, field_name, header_field, OWS, request_line, status_line
from ._events import Data, EndOfMessage, InformationalResponse, Request, Response
from ._headers import _fixed_framing_headers, Headers, normalize_and_validate
from ._receivebuffer import ReceiveBuffer
from ._state import (
    CLIENT,
    CLOSED,
    DONE,
    IDLE,
    MUST_CLOSE,
    SEND_BODY,
    SEND_RESPONSE,
    SERVER,
)
from ._util import LocalProtocolError, RemoteProtocolError, Sentinel, validate

__all__ = ["READERS"]

header_field_re = re.compile(header_field.encode("ascii"))
obs_fold_re = re.compile(rb"[ \t]+")


def _obsolete_line_fold(lines: Iterable[bytes]) -> Iterable[bytes]:
    it = iter(lines)
    last: Optional[bytes] = None
    for line in it:
        match = obs_fold_re.match(line)
        if match:
            if last is None:
                raise LocalProtocolError("continuation line at start of headers")
            if not isinstance(last, bytearray):
                # Cast to a mutable type, avoiding copy on append to ensure O(n) time
                last = bytearray(last)
            last += b" "
            last += line[match.end() :]
        else:
            if last is not None:
                yield last
            last = line
    if last is not None:
        yield last


def _decode_header_lines(
    lines: Iterable[bytes],
) -> Iterable[Tuple[bytes, bytes]]:
    for line in _obsolete_line_fold(lines):
        matches = validate(header_field_re, line, "illegal header line: {!r}", line)
        yield (matches["field_name"], matches["field_value"])


request_line_re = re.compile(request_line.encode("ascii"))
_request_line_fullmatch = request_line_re.fullmatch


# Fast path: one regex pass over the whole header block. It accepts exactly
# the lines that header_field_re accepts (same language, same groups), and
# the count check makes sure that every line matched from its start. Anything
# else (obs-fold, bare CR, bad characters) goes through the original code.
_header_line_re = re.compile(
    (
        r"^({field_name}):{OWS}"
        r"((?:[^\x00\s](?:[^\x00\n\r\x0b\x0c]*[^\x00\s])?)?)"
        r"{OWS}\r?\n"
    )
    .format(field_name=field_name, OWS=OWS)
    .encode("ascii"),
    re.MULTILINE,
)
_header_lines_findall = _header_line_re.findall
# Quicker variant for the common case: a run of non-CR bytes is cheap in the
# regex engine. It is only trusted when the block has no NUL, VT or FF, and
# the line count matches. A match cannot hold a CR inside, and it cannot hold
# a LF inside without covering two lines (the lookbehind stops it from eating
# the final blank line), which the count check catches. Values with trailing
# whitespace and bare-LF lines go to the precise pattern above.
_quick_header_lines_findall = re.compile(
    r"^({field_name}):{OWS}([^\r]*)(?<![ \t\n])\r\n".format(
        field_name=field_name, OWS=OWS
    ).encode("ascii"),
    re.MULTILINE,
).findall
_new = object.__new__
_set = object.__setattr__


def _split_lines(block: bytearray) -> List[bytearray]:
    # The post-processing of ReceiveBuffer.maybe_extract_lines.
    lines = block.split(b"\n")
    for line in lines:
        if line.endswith(b"\r"):
            del line[-1]
    assert lines[-2] == lines[-1] == b""
    del lines[-2:]
    return lines


def _fast_headers(block: bytearray, start: int) -> Any:
    # Returns (Headers, host_count), or None when the slow path must decide.
    pairs = _quick_header_lines_findall(block, start)
    nlines = block.count(b"\n", start) - 1
    if (
        len(pairs) != nlines
        or b"\x00" in block
        or b"\x0b" in block
        or b"\x0c" in block
    ):
        pairs = _header_lines_findall(block, start)
        if len(pairs) != nlines:
            return None
    full = [(n, n.lower(), v) for n, v in pairs]
    lnames = [t[1] for t in full]
    headers = _fixed_framing_headers(full, lnames)
    if headers is None:
        headers = normalize_and_validate(pairs, _parsed=True)
    return headers, lnames.count(b"host")


def _slow_read_request(block: bytearray) -> Request:
    lines = _split_lines(block)
    matches = validate(
        request_line_re, lines[0], "illegal request line: {!r}", lines[0]
    )
    return Request(
        headers=list(_decode_header_lines(lines[1:])), _parsed=True, **matches
    )


def maybe_read_from_IDLE_client(buf: ReceiveBuffer) -> Optional[Request]:
    block = buf._maybe_extract_block()
    if block is None:
        if buf.is_next_line_obviously_invalid_request_line():
            raise LocalProtocolError("illegal request line")
        return None
    if not block:
        raise LocalProtocolError("no request line received")
    nl = block.find(b"\n")
    first = block[: nl - 1] if block[nl - 1 : nl] == b"\r" else block[:nl]
    m = _request_line_fullmatch(first)
    if m is None:
        return _slow_read_request(block)
    got = _fast_headers(block, nl + 1)
    if got is None:
        return _slow_read_request(block)
    headers, host_count = got
    method, target, http_version = m.groups()
    if http_version == b"1.1" and host_count == 0:
        raise LocalProtocolError("Missing mandatory Host: header")
    if host_count > 1:
        raise LocalProtocolError("Found multiple Host: headers")
    # method and target were matched by the same token / vchar+ patterns that
    # Request validates, so its checks always pass here.
    event = _new(Request)
    _set(event, "method", method)
    _set(event, "headers", headers)
    _set(event, "target", target)
    _set(event, "http_version", http_version)
    return event


status_line_re = re.compile(status_line.encode("ascii"))
_status_line_fullmatch = status_line_re.fullmatch


def _slow_read_response(
    block: bytearray,
) -> Union[InformationalResponse, Response]:
    lines = _split_lines(block)
    matches = validate(status_line_re, lines[0], "illegal status line: {!r}", lines[0])
    http_version = (
        b"1.1" if matches["http_version"] is None else matches["http_version"]
    )
    reason = b"" if matches["reason"] is None else matches["reason"]
    status_code = int(matches["status_code"])
    class_: Union[Type[InformationalResponse], Type[Response]] = (
        InformationalResponse if status_code < 200 else Response
    )
    return class_(
        headers=list(_decode_header_lines(lines[1:])),
        _parsed=True,
        status_code=status_code,
        reason=reason,
        http_version=http_version,
    )


def maybe_read_from_SEND_RESPONSE_server(
    buf: ReceiveBuffer,
) -> Union[InformationalResponse, Response, None]:
    block = buf._maybe_extract_block()
    if block is None:
        if buf.is_next_line_obviously_invalid_request_line():
            raise LocalProtocolError("illegal request line")
        return None
    if not block:
        raise LocalProtocolError("no response line received")
    nl = block.find(b"\n")
    first = block[: nl - 1] if block[nl - 1 : nl] == b"\r" else block[:nl]
    m = _status_line_fullmatch(first)
    if m is None:
        return _slow_read_response(block)
    got = _fast_headers(block, nl + 1)
    if got is None:
        return _slow_read_response(block)
    headers = got[0]
    http_version, status_code, reason = m.group("http_version", "status_code", "reason")
    if http_version is None:
        http_version = b"1.1"
    if reason is None:
        reason = b""
    status_code = int(status_code)
    event = _new(InformationalResponse if status_code < 200 else Response)
    _set(event, "headers", headers)
    _set(event, "reason", reason)
    _set(event, "http_version", http_version)
    _set(event, "status_code", status_code)
    event.__post_init__()
    return event


class ContentLengthReader:
    def __init__(self, length: int) -> None:
        self._length = length
        self._remaining = length

    def __call__(self, buf: ReceiveBuffer) -> Union[Data, EndOfMessage, None]:
        remaining = self._remaining
        if remaining == 0:
            # EndOfMessage(), without the constructor call
            event = _new(EndOfMessage)
            _set(event, "headers", Headers([]))
            return event
        data_buf = buf._data
        data = data_buf[:remaining]
        if not data:
            return None
        del data_buf[:remaining]
        buf._next_line_search = 0
        buf._multiple_lines_search = 0
        self._remaining = remaining - len(data)
        event = _new(Data)
        _set(event, "data", data)
        _set(event, "chunk_start", False)
        _set(event, "chunk_end", False)
        return event

    def read_eof(self) -> NoReturn:
        raise RemoteProtocolError(
            "peer closed connection without sending complete message body "
            "(received {} bytes, expected {})".format(
                self._length - self._remaining, self._length
            )
        )


chunk_header_re = re.compile(chunk_header.encode("ascii"))
_chunk_header_fullmatch = chunk_header_re.fullmatch
_chunk_header_match = chunk_header_re.match
_footer_and_chunk_header_match = re.compile(
    b"\r\n" + chunk_header.encode("ascii")
).match


class ChunkedReader:
    def __init__(self) -> None:
        self._bytes_in_chunk = 0
        # After reading a chunk, we have to throw away the trailing \r\n.
        # This tracks the bytes that we need to match and throw away.
        self._bytes_to_discard = b""
        self._reading_trailer = False

    def __call__(self, buf: ReceiveBuffer) -> Union[Data, EndOfMessage, None]:
        if self._reading_trailer:
            block = buf._maybe_extract_block()
            if block is None:
                return None
            if block:
                got = _fast_headers(block, 0)
                if got is None:
                    return EndOfMessage(
                        headers=list(_decode_header_lines(_split_lines(block)))
                    )
                headers = got[0]
            else:
                headers = Headers([])
            event = _new(EndOfMessage)
            _set(event, "headers", headers)
            return event
        # The ReceiveBuffer operations are inlined below, with the same
        # effects on the buffer and its search positions.
        data_buf = buf._data
        discard = self._bytes_to_discard
        count = self._bytes_in_chunk
        # Common case: the chunk footer (if due) and the whole next chunk
        # header are already buffered. One anchored match does what the
        # discard step plus maybe_extract_next_line plus the fullmatch below
        # do: no pattern part before the final CRLF can consume LF, so a
        # match ends at the first LF, which then ends the first CRLF.
        match = None
        if count == 0:
            if discard == b"\r\n":
                match = _footer_and_chunk_header_match(data_buf)
            elif not discard:
                match = _chunk_header_match(data_buf)
        if match is not None:
            # Read the group before the delete: a match reads its subject.
            count = self._bytes_in_chunk = int(match.group("chunk_size"), 16)
            self._bytes_to_discard = b""
            del data_buf[: match.end()]
            buf._next_line_search = 0
            buf._multiple_lines_search = 0
            if count == 0:
                self._reading_trailer = True
                return self(buf)
            chunk_start = True
        else:
            if discard:
                data = data_buf[: len(discard)]
                if not data:
                    return None
                del data_buf[: len(discard)]
                buf._next_line_search = 0
                buf._multiple_lines_search = 0
                if data != discard[: len(data)]:
                    raise LocalProtocolError(
                        f"malformed chunk footer: {data!r} (expected {discard!r})"
                    )
                discard = discard[len(data) :]
                self._bytes_to_discard = discard
                if discard:
                    return None
                # else, fall through and read some more
            assert self._bytes_to_discard == b""
            if count == 0:
                # We need to refill our chunk count
                idx = data_buf.find(b"\r\n", max(0, buf._next_line_search - 1))
                if idx == -1:
                    buf._next_line_search = len(data_buf)
                    return None
                idx += 2
                chunk_header = data_buf[:idx]
                del data_buf[:idx]
                buf._next_line_search = 0
                buf._multiple_lines_search = 0
                match = _chunk_header_fullmatch(chunk_header)
                if match is None:
                    raise LocalProtocolError(
                        "illegal chunk header: {!r}".format(chunk_header)
                    )
                # XX FIXME: we discard chunk extensions. Does anyone care?
                count = self._bytes_in_chunk = int(
                    match.group("chunk_size"), base=16
                )
                if count == 0:
                    self._reading_trailer = True
                    return self(buf)
                chunk_start = True
            else:
                chunk_start = False
        assert count > 0
        data = data_buf[:count]
        if not data:
            return None
        del data_buf[:count]
        buf._next_line_search = 0
        buf._multiple_lines_search = 0
        count -= len(data)
        self._bytes_in_chunk = count
        event = _new(Data)
        _set(event, "data", data)
        _set(event, "chunk_start", chunk_start)
        if count == 0:
            self._bytes_to_discard = b"\r\n"
            _set(event, "chunk_end", True)
        else:
            _set(event, "chunk_end", False)
        return event

    def read_eof(self) -> NoReturn:
        raise RemoteProtocolError(
            "peer closed connection without sending complete message body "
            "(incomplete chunked read)"
        )


class Http10Reader:
    def __call__(self, buf: ReceiveBuffer) -> Optional[Data]:
        data = buf.maybe_extract_at_most(999999999)
        if data is None:
            return None
        return Data(data=data)

    def read_eof(self) -> EndOfMessage:
        return EndOfMessage()


def expect_nothing(buf: ReceiveBuffer) -> None:
    if buf:
        raise LocalProtocolError("Got data when expecting EOF")
    return None


ReadersType = Dict[
    Union[Type[Sentinel], Tuple[Type[Sentinel], Type[Sentinel]]],
    Union[Callable[..., Any], Dict[str, Callable[..., Any]]],
]

READERS: ReadersType = {
    (CLIENT, IDLE): maybe_read_from_IDLE_client,
    (SERVER, IDLE): maybe_read_from_SEND_RESPONSE_server,
    (SERVER, SEND_RESPONSE): maybe_read_from_SEND_RESPONSE_server,
    (CLIENT, DONE): expect_nothing,
    (CLIENT, MUST_CLOSE): expect_nothing,
    (CLIENT, CLOSED): expect_nothing,
    (SERVER, DONE): expect_nothing,
    (SERVER, MUST_CLOSE): expect_nothing,
    (SERVER, CLOSED): expect_nothing,
    SEND_BODY: {
        "chunked": ChunkedReader,
        "content-length": ContentLengthReader,
        "http/1.0": Http10Reader,
    },
}
