"""
Framing logic for HTTP/2.

Provides both classes to represent framed
data and logic for aiding the connection when it comes to reading from the
socket. Parsing and serializing run in the Rust extension ``_core``; the
classes here hold the class attributes and the reprs.
"""
import binascii
import struct

from . import _core
from .exceptions import InvalidDataError, InvalidFrameError, InvalidPaddingError, UnknownFrameError
from .flags import Flag, Flags

# The maximum initial length of a frame. Some frames have shorter maximum
# lengths.
FRAME_MAX_LEN = (2 ** 14)

# The maximum allowed length of a frame.
FRAME_MAX_ALLOWED_LEN = (2 ** 24) - 1

# Stream association enumerations.
_STREAM_ASSOC_HAS_STREAM = "has-stream"
_STREAM_ASSOC_NO_STREAM = "no-stream"
_STREAM_ASSOC_EITHER = "either"

class Frame:
    """
    The base class for all HTTP/2 frames.
    """

    #: The flags defined on this type of frame.
    defined_flags = []

    #: The byte used to define the type of the frame.
    type = None

    # If 'has-stream', the frame's stream_id must be non-zero. If 'no-stream',
    # it must be zero. If 'either', it's not checked.
    stream_association = None

    def __init__(self, stream_id, flags=()):
        _core.frame_init(self, stream_id, flags)

    def __repr__(self):
        return f"{type(self).__name__}(stream_id={self.stream_id}, flags={self.flags!r}): {self._body_repr()}"

    def _body_repr(self):
        # More specific implementation may be provided by subclasses of Frame.
        # This fallback shows the serialized (and truncated) body content.
        return _raw_data_repr(self.serialize_body())

    @staticmethod
    def explain(data):
        """
        Takes a bytestring and tries to parse a single frame and print it.

        This function is only provided for debugging purposes.
        """
        frame, length = Frame.parse_frame_header(data[:9])
        frame.parse_body(data[9:9 + length])
        print(frame)  # noqa: T201
        return frame, length

    parse_frame_header = staticmethod(_core.parse_frame_header)
    def parse_flags(self, flag_byte): return _core.parse_flags(self, flag_byte)
    def serialize(self): return _core.serialize(self)
    def serialize_body(self): raise NotImplementedError
    def parse_body(self, data): raise NotImplementedError


class Padding:
    """
    Mixin for frames that contain padding. Defines extra fields that can be
    used and set by frames that can be padded.
    """

    def __init__(self, stream_id, pad_length=0, **kwargs):
        super().__init__(stream_id, **kwargs)  # type: ignore
        self.pad_length = pad_length

    def serialize_padding_data(self): return _core.serialize_padding_data(self)
    def parse_padding_data(self, data): return _core.parse_padding_data(self, data)

    #: .. deprecated:: 5.2.1
    #:    Use self.pad_length instead.
    @property
    def total_padding(self):  # pragma: no cover
        import warnings
        warnings.warn(
            "total_padding contains the same information as pad_length.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.pad_length


class Priority:
    """
    Mixin for frames that contain priority data. Defines extra fields that can
    be used and set by frames that contain priority data.
    """

    def __init__(self, stream_id, depends_on=0x0, stream_weight=0x0, exclusive=False, **kwargs):
        super().__init__(stream_id, **kwargs)  # type: ignore
        self.depends_on = depends_on
        self.stream_weight = stream_weight
        self.exclusive = exclusive

    def serialize_priority_data(self): return _core.serialize_priority_data(self)
    def parse_priority_data(self, data): return _core.parse_priority_data(self, data)


class DataFrame(Padding, Frame):
    """
    DATA frames convey arbitrary, variable-length sequences of octets
    associated with a stream.
    """

    defined_flags = [Flag("END_STREAM", 0x01), Flag("PADDED", 0x08)]
    type = 0x0
    stream_association = _STREAM_ASSOC_HAS_STREAM

    def __init__(self, stream_id, data=b"", *, pad_length=0, flags=()):
        _core.data_init(self, stream_id, data, pad_length, flags)

    def serialize_body(self): return _core.data_serialize_body(self)
    def parse_body(self, data): return _core.data_parse_body(self, data)

    @property
    def flow_controlled_length(self):
        """
        The length of the frame that needs to be accounted for when considering
        flow control.
        """
        return _core.flow_controlled_length(self)


class PriorityFrame(Priority, Frame):
    """
    The PRIORITY frame specifies the sender-advised priority of a stream.
    """

    defined_flags = []
    type = 0x02
    stream_association = _STREAM_ASSOC_HAS_STREAM

    def __init__(self, stream_id, depends_on=0x0, stream_weight=0x0, exclusive=False, *, flags=()):
        _core.priority_init(self, stream_id, depends_on, stream_weight, exclusive, flags)

    def _body_repr(self):
        return f"exclusive={self.exclusive}, depends_on={self.depends_on}, stream_weight={self.stream_weight}"

    def serialize_body(self): return _core.serialize_priority_data(self)
    def parse_body(self, data): return _core.priority_parse_body(self, data)


class RstStreamFrame(Frame):
    """
    The RST_STREAM frame allows for abnormal termination of a stream.
    """

    defined_flags = []
    type = 0x03
    stream_association = _STREAM_ASSOC_HAS_STREAM

    def __init__(self, stream_id, error_code=0, *, flags=()):
        _core.rst_init(self, stream_id, error_code, flags)

    def _body_repr(self):
        return f"error_code={self.error_code}"

    def serialize_body(self): return _core.rst_serialize_body(self)
    def parse_body(self, data): return _core.rst_parse_body(self, data)


class SettingsFrame(Frame):
    """
    The SETTINGS frame conveys configuration parameters that affect how
    endpoints communicate.
    """

    defined_flags = [Flag("ACK", 0x01)]
    type = 0x04
    stream_association = _STREAM_ASSOC_NO_STREAM

    #: The byte that signals the SETTINGS_HEADER_TABLE_SIZE setting.
    HEADER_TABLE_SIZE = 0x01
    #: The byte that signals the SETTINGS_ENABLE_PUSH setting.
    ENABLE_PUSH = 0x02
    #: The byte that signals the SETTINGS_MAX_CONCURRENT_STREAMS setting.
    MAX_CONCURRENT_STREAMS = 0x03
    #: The byte that signals the SETTINGS_INITIAL_WINDOW_SIZE setting.
    INITIAL_WINDOW_SIZE = 0x04
    #: The byte that signals the SETTINGS_MAX_FRAME_SIZE setting.
    MAX_FRAME_SIZE = 0x05
    #: The byte that signals the SETTINGS_MAX_HEADER_LIST_SIZE setting.
    MAX_HEADER_LIST_SIZE = 0x06
    #: The byte that signals SETTINGS_ENABLE_CONNECT_PROTOCOL setting.
    ENABLE_CONNECT_PROTOCOL = 0x08

    def __init__(self, stream_id=0, settings=None, *, flags=()):
        _core.settings_init(self, stream_id, settings, flags)

    def _body_repr(self):
        return f"settings={self.settings}"

    def serialize_body(self): return _core.settings_serialize_body(self)
    def parse_body(self, data): return _core.settings_parse_body(self, data)


class PushPromiseFrame(Padding, Frame):
    """
    The PUSH_PROMISE frame is used to notify the peer endpoint in advance of
    streams the sender intends to initiate.
    """

    defined_flags = [Flag("END_HEADERS", 0x04), Flag("PADDED", 0x08)]
    type = 0x05
    stream_association = _STREAM_ASSOC_HAS_STREAM

    def __init__(self, stream_id, promised_stream_id=0, data=b"", *, pad_length=0, flags=()):
        _core.push_init(self, stream_id, promised_stream_id, data, pad_length, flags)

    def _body_repr(self):
        return f"promised_stream_id={self.promised_stream_id}, data={_raw_data_repr(self.data)}"

    def serialize_body(self): return _core.push_serialize_body(self)
    def parse_body(self, data): return _core.push_parse_body(self, data)


class PingFrame(Frame):
    """
    The PING frame is a mechanism for measuring a minimal round-trip time from
    the sender.
    """

    defined_flags = [Flag("ACK", 0x01)]
    type = 0x06
    stream_association = _STREAM_ASSOC_NO_STREAM

    def __init__(self, stream_id=0, opaque_data=b"", *, flags=()):
        _core.ping_init(self, stream_id, opaque_data, flags)

    def _body_repr(self):
        return f"opaque_data={self.opaque_data!r}"

    def serialize_body(self): return _core.ping_serialize_body(self)
    def parse_body(self, data): return _core.ping_parse_body(self, data)


class GoAwayFrame(Frame):
    """
    The GOAWAY frame informs the remote peer to stop creating streams on this
    connection.
    """

    defined_flags = []
    type = 0x07
    stream_association = _STREAM_ASSOC_NO_STREAM

    def __init__(self, stream_id=0, last_stream_id=0, error_code=0, additional_data=b"", *, flags=()):
        _core.goaway_init(self, stream_id, last_stream_id, error_code, additional_data, flags)

    def _body_repr(self):
        return f"last_stream_id={self.last_stream_id}, error_code={self.error_code}, additional_data={self.additional_data!r}"

    def serialize_body(self): return _core.goaway_serialize_body(self)
    def parse_body(self, data): return _core.goaway_parse_body(self, data)


class WindowUpdateFrame(Frame):
    """
    The WINDOW_UPDATE frame is used to implement flow control.
    """

    defined_flags = []
    type = 0x08
    stream_association = _STREAM_ASSOC_EITHER

    def __init__(self, stream_id, window_increment=0, *, flags=()):
        _core.window_init(self, stream_id, window_increment, flags)

    def _body_repr(self):
        return f"window_increment={self.window_increment}"

    def serialize_body(self): return _core.window_serialize_body(self)
    def parse_body(self, data): return _core.window_parse_body(self, data)


class HeadersFrame(Padding, Priority, Frame):
    """
    The HEADERS frame carries name-value pairs. It is used to open a stream.
    """

    defined_flags = [Flag("END_STREAM", 0x01), Flag("END_HEADERS", 0x04), Flag("PADDED", 0x08), Flag("PRIORITY", 0x20)]
    type = 0x01
    stream_association = _STREAM_ASSOC_HAS_STREAM

    def __init__(self, stream_id, data=b"", *, pad_length=0, depends_on=0x0, stream_weight=0x0, exclusive=False, flags=()):
        _core.headers_init(self, stream_id, data, pad_length, depends_on, stream_weight, exclusive, flags)

    def _body_repr(self):
        return f"exclusive={self.exclusive}, depends_on={self.depends_on}, stream_weight={self.stream_weight}, data={_raw_data_repr(self.data)}"

    def serialize_body(self): return _core.headers_serialize_body(self)
    def parse_body(self, data): return _core.headers_parse_body(self, data)


class ContinuationFrame(Frame):
    """
    The CONTINUATION frame is used to continue a sequence of header block
    fragments.
    """

    defined_flags = [Flag("END_HEADERS", 0x04)]
    type = 0x09
    stream_association = _STREAM_ASSOC_HAS_STREAM

    def __init__(self, stream_id, data=b"", *, flags=()):
        _core.cont_init(self, stream_id, data, flags)

    def _body_repr(self):
        return f"data={_raw_data_repr(self.data)}"

    def serialize_body(self): return _core.cont_serialize_body(self)
    def parse_body(self, data): return _core.cont_parse_body(self, data)


class AltSvcFrame(Frame):
    """
    The ALTSVC frame is used to advertise alternate services that the current
    host, or a different one, can understand (RFC 7838).
    """

    type = 0x0A
    stream_association = _STREAM_ASSOC_EITHER

    def __init__(self, stream_id, origin=b"", field=b"", *, flags=()):
        _core.altsvc_init(self, stream_id, origin, field, flags)

    def _body_repr(self):
        return f"origin={self.origin!r}, field={self.field!r}"

    def serialize_body(self): return _core.altsvc_serialize_body(self)
    def parse_body(self, data): return _core.altsvc_parse_body(self, data)


class ExtensionFrame(Frame):
    """
    ExtensionFrame is used to wrap frames which are not natively interpretable
    by hyperframe.
    """

    stream_association = _STREAM_ASSOC_EITHER

    def __init__(self, type, stream_id, flag_byte=0x0, body=b"", *, flags=()):  # noqa: A002
        _core.ext_init(self, type, stream_id, flag_byte, body, flags)

    def _body_repr(self):
        return f"type={self.type}, flag_byte={self.flag_byte}, body={_raw_data_repr(self.body)}"

    def parse_flags(self, flag_byte):
        """
        For extension frames, we parse the flags by just storing a flag byte.
        """
        self.flag_byte = flag_byte

    def parse_body(self, data): return _core.ext_parse_body(self, data)
    def serialize(self): return _core.ext_serialize(self)


def _raw_data_repr(data):
    if not data:
        return "None"
    r = binascii.hexlify(data).decode("ascii")
    if len(r) > 20:
        r = r[:20] + "..."
    return "<hex:" + r + ">"


_FRAME_CLASSES = [
    DataFrame, HeadersFrame, PriorityFrame, RstStreamFrame, SettingsFrame, PushPromiseFrame,
    PingFrame, GoAwayFrame, WindowUpdateFrame, ContinuationFrame, AltSvcFrame,
]
#: FRAMES maps the type byte for each frame to the class used to represent that
#: frame.
FRAMES = {cls.type: cls for cls in _FRAME_CLASSES}

_core.init(Flags, InvalidDataError, InvalidFrameError, InvalidPaddingError, UnknownFrameError, struct.error, struct.unpack, FRAMES, ExtensionFrame, Flag, _FRAME_CLASSES)
