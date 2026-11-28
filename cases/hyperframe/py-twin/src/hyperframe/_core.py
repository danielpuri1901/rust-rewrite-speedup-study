"""
Pure-Python twin of the Rust core (``src/lib.rs`` of the rust arm): flag
sets, frame header and body parsing, and serialization. It follows the Rust
code function by function; the Python layer keeps the class shells.
"""
import operator

_I64_MIN = -(1 << 63)
_I64_MAX = (1 << 63) - 1
# isize is 64 bits wide on the targets of the Rust arm.
_ISIZE_MIN = _I64_MIN
_ISIZE_MAX = _I64_MAX

# State (the Rust GILOnceCell), filled once by init().
_state_set = False
_flags_cls = None
_invalid_data = None
_invalid_frame = None
_invalid_padding = None
_unknown_frame = None
_struct_error = None
_frames = None
_ext_cls = None
_flag_cls = None
_classes = None
_frame_new = None

_MISSING = object()


def invalid_frame(msg):
    return _invalid_frame(msg)


def invalid_data(msg):
    return _invalid_data(msg)


def struct_err(msg):
    return _struct_error(msg)


# ---------------------------------------------------------------- integers

def small_int(obj):
    """Exact Python int that fits in i64, else None."""
    if isinstance(obj, int) and _I64_MIN <= obj <= _I64_MAX:
        return obj
    return None


def pack_uint(obj, max, fmt):
    """Convert like the struct module does for an unsigned field of `max`."""
    try:
        v = operator.index(obj)
    except OverflowError:
        raise struct_err(f"'{fmt}' format requires 0 <= number <= {max}") from None
    except TypeError:
        raise struct_err("required argument is not an integer") from None
    if 0 <= v <= max:
        return v
    raise struct_err(f"'{fmt}' format requires 0 <= number <= {max}")


def pack_u8(obj):
    return pack_uint(obj, 0xFF, "B")


def pack_u16(obj):
    return pack_uint(obj, 0xFFFF, "H")


def pack_u32(obj):
    return pack_uint(obj, 0xFFFFFFFF, "L")


def and_mask(obj, mask):
    """`obj & mask` with Python semantics."""
    v = small_int(obj)
    if v is not None:
        return v & mask
    return obj & mask


def shr_mask(obj, shift, mask):
    """`(obj >> shift) & mask` with Python semantics."""
    v = small_int(obj)
    if v is not None:
        return (v >> shift) & mask
    return (obj >> shift) & mask


# ------------------------------------------------------------------- flags

class FlagsBase:
    __slots__ = ("_valid_flags", "_flags")

    def __init__(self, defined_flags):
        valid = set()
        flag_cls = _flag_cls
        for flag in defined_flags:
            if flag_cls is not None and type(flag) is flag_cls:
                # A Flag NamedTuple: its name is item 0.
                valid.add(flag[0])
            else:
                valid.add(flag.name)
        self._valid_flags = valid
        self._flags = set()

    def __repr__(self):
        items = list(self._flags)
        items.sort()
        return repr(items)

    def __contains__(self, x):
        return x in self._flags

    def __iter__(self):
        return iter(self._flags)

    def __len__(self):
        return len(self._flags)

    def discard(self, value):
        self._flags.discard(value)

    def add(self, value):
        flags_add(self._valid_flags, self._flags, value)


def flags_add(valid, flags, value):
    if value not in valid:
        raise ValueError(f"Unexpected flag: {value!s}. Valid flags are: {valid!r}")
    flags.add(value)


def flag_in(container, name):
    """`name in container`, with a fast path for our flag sets."""
    if isinstance(container, FlagsBase):
        return name in container._flags
    return name in container


def flag_add(container, name):
    """`container.add(name)`, with a fast path for our flag sets."""
    if isinstance(container, FlagsBase):
        flags_add(container._valid_flags, container._flags, name)
        return
    container.add(name)


def unpack2(item):
    """`a, b = item`"""
    if isinstance(item, tuple):
        if len(item) == 2:
            return item[0], item[1]
    it = []
    for x in item:
        it.append(x)
        if len(it) > 2:
            raise ValueError("too many values to unpack (expected 2)")
    if len(it) < 2:
        raise ValueError(f"not enough values to unpack (expected 2, got {len(it)})")
    return it[0], it[1]


# ------------------------------------------------------------- body input

def norm(n, a, b):
    s = max(a + n, 0) if a < 0 else min(a, n)
    e = max(b + n, 0) if b < 0 else min(b, n)
    e = max(e, s)
    return s, e


def u8_buffer(obj):
    """`PyBuffer::<u8>::get(obj)?.to_vec()`: the bytes of a buffer whose
    items are unsigned single bytes, else None."""
    try:
        m = memoryview(obj)
    except TypeError:
        return None
    fmt = m.format
    if len(fmt) == 2 and fmt[0] in "@=<>!":
        fmt = fmt[1]
    if m.itemsize != 1 or fmt not in ("B", "c"):
        return None
    return m.tobytes()


def buffer_bytes(obj):
    """The bytes of a buffer, like struct.unpack sees them."""
    if isinstance(obj, bytes):
        return obj
    if isinstance(obj, bytearray):
        return bytes(obj)
    b = u8_buffer(obj)
    if b is None:
        raise TypeError(f"a bytes-like object is required, not '{type(obj).__name__}'")
    return b


def u16(r, i):
    return int.from_bytes(r[i:i + 2], "big")


def u32(r, i):
    return int.from_bytes(r[i:i + 4], "big")


class Data:
    """A frame body: a memoryview (fast path, read once, `mem` is True) or
    any other object, which is then handled with Python operations as the
    original does."""

    __slots__ = ("mem", "b", "off", "n", "o")

    def __init__(self, mem, b, off, n, o):
        self.mem = mem
        self.b = b
        self.off = off
        self.n = n
        self.o = o

    def len(self):
        if self.mem:
            return self.n
        return len(self.o)

    @staticmethod
    def slice_obj(o, a, b):
        return o[slice(a, _ISIZE_MAX if b is None else b, 1)]

    def raw(self, a, b):
        """The bytes of `data[a:b]` for struct.unpack."""
        if self.mem:
            s, e = norm(self.n, a, _ISIZE_MAX if b is None else b)
            off = self.off
            return self.b[off + s:off + e]
        return buffer_bytes(Data.slice_obj(self.o, a, b))

    def raw_full(self):
        """The bytes of `data` itself for struct.unpack."""
        if self.mem:
            off = self.off
            return self.b[off:off + self.n]
        return buffer_bytes(self.o)

    def tobytes(self, a, b):
        """`data[a:b].tobytes()`"""
        if self.mem:
            s, e = norm(self.n, a, _ISIZE_MAX if b is None else b)
            allb = self.b
            off = self.off
            if off == 0 and s == 0 and e == len(allb):
                return allb
            return allb[off + s:off + e]
        return Data.slice_obj(self.o, a, b).tobytes()

    def tobytes_full(self):
        """`data.tobytes()`"""
        if self.mem:
            return self.tobytes(0, None)
        return self.o.tobytes()

    def sub(self, a):
        """`data[a:]`"""
        if self.mem:
            s, _ = norm(self.n, a, _ISIZE_MAX)
            return Data(True, self.b, self.off + s, self.n - s, None)
        return Data(False, None, 0, 0, Data.slice_obj(self.o, a, None))


def data_new(obj):
    if isinstance(obj, memoryview):
        b = obj.tobytes()
        return Data(True, b, 0, len(b), None)
    return Data(False, None, 0, 0, obj)


def len_minus(n, pad):
    """`len(data) - pad` as a slice index."""
    p = small_int(pad)
    if p is not None:
        v = n - p
        if _I64_MIN <= v <= _I64_MAX:
            return v
    r = n - pad
    try:
        v = operator.index(r)
    except OverflowError:
        v = None
    except Exception:
        raise TypeError("slice indices must be integers or None or have an __index__ method") from None
    if v is None or not _ISIZE_MIN <= v <= _ISIZE_MAX:
        # Python clamps slice indices that do not fit in a machine word.
        return _ISIZE_MIN if r < 0 else _ISIZE_MAX
    return v


def check_pad(pad, body_len):
    """`if self.pad_length and self.pad_length >= self.body_len: raise`"""
    p = small_int(pad)
    if p is not None:
        bad = p != 0 and p >= body_len
    else:
        bad = bool(pad) and bool(pad >= body_len)
    if bad:
        raise _invalid_padding("Padding is too long.")


def parse_padding(s, d):
    if flag_in(s.flags, "PADDED"):
        r = d.raw(0, 1)
        if len(r) != 1:
            raise invalid_frame("Invalid Padding data")
        s.pad_length = r[0]
        return 1
    return 0


def parse_priority(s, d):
    r = d.raw(0, 5)
    if len(r) != 5:
        raise invalid_frame("Invalid Priority data")
    dep = u32(r, 0)
    s.depends_on = dep & 0x7FFFFFFF
    s.stream_weight = r[4]
    s.exclusive = (dep >> 31) != 0
    return 5


# ----------------------------------------------------------- body output

def join_item(obj, idx, out):
    """Bytes of an item of `b"".join([...])`."""
    if isinstance(obj, bytes):
        out += obj
        return
    if isinstance(obj, bytearray):
        out += obj
        return
    b = u8_buffer(obj)
    if b is None:
        raise TypeError(f"sequence item {idx}: expected a bytes-like object, {type(obj).__name__} found")
    out += b


def padding_prefix(s):
    if flag_in(s.flags, "PADDED"):
        return pack_u8(s.pad_length)
    return None


def pad_count(s):
    """`len(b"\\0" * self.pad_length)`"""
    pad = s.pad_length
    v = small_int(pad)
    if v is not None:
        if v < (1 << 32):
            return max(v, 0)
    return len(b"\0" * pad)


def priority_bytes(s):
    dep = s.depends_on
    excl = bool(s.exclusive)
    extra = 0x80000000 if excl else 0
    v = small_int(dep)
    total = None
    if v is not None:
        t = v + extra
        if t <= _I64_MAX:
            total = t
    if total is None:
        total = dep + extra
    w = s.stream_weight
    a = pack_u32(total)
    b = pack_u8(w)
    out = bytearray(5)
    out[:4] = a.to_bytes(4, "big")
    out[4] = b
    return bytes(out)


def header_plus(header, body):
    """Header bytes plus the body, as `header + body`."""
    if isinstance(body, bytes):
        return b"".join((header, body))
    return bytes(header) + body


def make_header(len_hi, len_lo, typ, flags, sid):
    h = bytearray(9)
    h[:2] = len_hi.to_bytes(2, "big")
    h[2] = len_lo
    h[3] = typ
    h[4] = flags
    h[5:] = sid.to_bytes(4, "big")
    return h


# ------------------------------------------------------------------ frames

def base_init(s, stream_id, flags):
    s.stream_id = stream_id
    fl = _flags_cls(s.defined_flags)
    s.flags = fl
    s.body_len = 0
    for flag in flags:
        flag_add(fl, flag)
    assoc = s.stream_association
    # An exact int has a fixed truth value; other objects are asked each time.
    sid_int = small_int(stream_id)
    if not (sid_int != 0 if sid_int is not None else bool(stream_id)) and assoc == "has-stream":
        raise invalid_data(f"Stream ID must be non-zero for {type(s).__name__}")
    if (sid_int != 0 if sid_int is not None else bool(stream_id)) and assoc == "no-stream":
        raise invalid_data(f"Stream ID must be zero for {type(s).__name__} with stream_id={stream_id!s}")


def parse_flags(s, flag_byte):
    defined = s.defined_flags
    fl = s.flags
    fb = small_int(flag_byte)
    for item in defined:
        name, bit = unpack2(item)
        b = small_int(bit)
        if fb is not None and b is not None:
            hit = fb & b != 0
        else:
            hit = bool(flag_byte & bit)
        if hit:
            flag_add(fl, name)
    return fl


def set_defaults(s, kind, typ):
    """What `cls(stream_id)` sets after the base constructor, for the frame
    class at `kind` in FRAMES order (11 is ExtensionFrame)."""
    if kind == 0:
        s.pad_length = 0
        s.data = b""
    elif kind == 1:
        s.depends_on = 0
        s.stream_weight = 0
        s.exclusive = False
        s.pad_length = 0
        s.data = b""
    elif kind == 2:
        s.depends_on = 0
        s.stream_weight = 0
        s.exclusive = False
    elif kind == 3:
        s.error_code = 0
    elif kind == 4:
        s.settings = {}
    elif kind == 5:
        s.pad_length = 0
        s.promised_stream_id = 0
        s.data = b""
    elif kind == 6:
        s.opaque_data = b""
    elif kind == 7:
        s.last_stream_id = 0
        s.error_code = 0
        s.additional_data = b""
    elif kind == 8:
        s.window_increment = 0
    elif kind == 9:
        s.data = b""
    elif kind == 10:
        s.origin = b""
        s.field = b""
    else:
        s.type = typ
        s.flag_byte = 0
        s.body = b""


def _settings_push(out, k, v):
    km = and_mask(k, 0xFF)
    a = pack_u16(km)
    b = pack_u32(v)
    out += a.to_bytes(2, "big")
    out += b.to_bytes(4, "big")


class FrameBase:
    __slots__ = ()

    # ---- constructors
    def _frame_init(self, stream_id, flags):
        base_init(self, stream_id, flags)

    def _data_init(self, stream_id, data, pad_length, flags):
        base_init(self, stream_id, flags)
        self.pad_length = pad_length
        self.data = data

    def _headers_init(self, stream_id, data, pad_length, depends_on, stream_weight, exclusive, flags):
        base_init(self, stream_id, flags)
        self.depends_on = depends_on
        self.stream_weight = stream_weight
        self.exclusive = exclusive
        self.pad_length = pad_length
        self.data = data

    def _priority_init(self, stream_id, depends_on, stream_weight, exclusive, flags):
        base_init(self, stream_id, flags)
        self.depends_on = depends_on
        self.stream_weight = stream_weight
        self.exclusive = exclusive

    def _rst_init(self, stream_id, error_code, flags):
        base_init(self, stream_id, flags)
        self.error_code = error_code

    def _settings_init(self, stream_id, settings, flags):
        base_init(self, stream_id, flags)
        if settings and "ACK" in flags:
            raise invalid_data("Settings must be empty if ACK flag is set.")
        if settings:
            self.settings = settings
        else:
            self.settings = {}

    def _push_init(self, stream_id, promised_stream_id, data, pad_length, flags):
        base_init(self, stream_id, flags)
        self.pad_length = pad_length
        self.promised_stream_id = promised_stream_id
        self.data = data

    def _ping_init(self, stream_id, opaque_data, flags):
        base_init(self, stream_id, flags)
        self.opaque_data = opaque_data

    def _goaway_init(self, stream_id, last_stream_id, error_code, additional_data, flags):
        base_init(self, stream_id, flags)
        self.last_stream_id = last_stream_id
        self.error_code = error_code
        self.additional_data = additional_data

    def _window_init(self, stream_id, window_increment, flags):
        base_init(self, stream_id, flags)
        self.window_increment = window_increment

    def _cont_init(self, stream_id, data, flags):
        base_init(self, stream_id, flags)
        self.data = data

    def _altsvc_init(self, stream_id, origin, field, flags):
        base_init(self, stream_id, flags)
        if not isinstance(origin, bytes):
            raise invalid_data("AltSvc origin must be a bytestring.")
        if not isinstance(field, bytes):
            raise invalid_data("AltSvc field must be a bytestring.")
        self.origin = origin
        self.field = field

    def _ext_init(self, typ, stream_id, flag_byte, body, flags):
        base_init(self, stream_id, flags)
        self.type = typ
        self.flag_byte = flag_byte
        self.body = body

    # ---- shared
    def _not_implemented(self, *_args):
        raise NotImplementedError()

    def _parse_flags(self, flag_byte):
        return parse_flags(self, flag_byte)

    def _serialize(self):
        body = self.serialize_body()
        body_len = len(body)
        self.body_len = body_len
        defined = self.defined_flags
        fl = self.flags
        flags = 0
        for item in defined:
            name, bit = unpack2(item)
            if isinstance(name, str):
                hit = flag_in(fl, name)
            else:
                hit = name in fl
            if hit:
                v = operator.index(bit)
                if not _I64_MIN <= v <= _I64_MAX:
                    raise OverflowError("int too big to convert")
                flags |= v
        typ = self.type
        sid = and_mask(self.stream_id, 0x7FFFFFFF)
        t = pack_u8(typ)
        f = pack_u8(flags)
        sid = pack_u32(sid)
        header = make_header((body_len >> 8) & 0xFFFF, body_len & 0xFF, t, f, sid)
        return header_plus(header, body)

    def _ext_serialize(self):
        flags = self.flag_byte
        bl = self.body_len
        hi = shr_mask(bl, 8, 0xFFFF)
        lo = and_mask(bl, 0xFF)
        typ = self.type
        sid = and_mask(self.stream_id, 0x7FFFFFFF)
        header = make_header(pack_u16(hi), pack_u8(lo), pack_u8(typ), pack_u8(flags), pack_u32(sid))
        return header_plus(header, self.body)

    def _serialize_padding_data(self):
        p = padding_prefix(self)
        if p is not None:
            return bytes((p,))
        return b""

    def _parse_padding_data(self, data):
        return parse_padding(self, data_new(data))

    def _serialize_priority_data(self):
        return priority_bytes(self)

    def _parse_priority_data(self, data):
        return parse_priority(self, data_new(data))

    def _flow_controlled_length(self):
        padding_len = 0
        if flag_in(self.flags, "PADDED"):
            padding_len = self.pad_length + 1
        dlen = len(self.data)
        return dlen + padding_len

    # ---- DATA
    def _data_serialize_body(self):
        pre = padding_prefix(self)
        n = pad_count(self)
        data = self.data
        if isinstance(data, memoryview):
            data = data.tobytes()
            self.data = data
        out = bytearray()
        if pre is not None:
            out.append(pre)
        join_item(data, 1, out)
        out += bytes(n)
        return bytes(out)

    def _data_parse_body(self, data):
        d = data_new(data)
        p = parse_padding(self, d)
        n = d.len()
        pad = self.pad_length
        stop = len_minus(n, pad)
        self.data = d.tobytes(p, stop)
        self.body_len = n
        check_pad(pad, n)

    # ---- PRIORITY
    def _priority_parse_body(self, data):
        d = data_new(data)
        n = d.len()
        if n > 5:
            raise invalid_frame(f"PRIORITY must have 5 byte body: actual length {n}.")
        parse_priority(self, d)
        self.body_len = 5

    # ---- RST_STREAM
    def _rst_serialize_body(self):
        v = pack_u32(self.error_code)
        return v.to_bytes(4, "big")

    def _rst_parse_body(self, data):
        d = data_new(data)
        n = d.len()
        if n != 4:
            raise invalid_frame(f"RST_STREAM must have 4 byte body: actual length {n}.")
        r = d.raw_full()
        if len(r) != 4:
            raise invalid_frame("Invalid RST_STREAM body")
        self.error_code = u32(r, 0)
        self.body_len = 4

    # ---- SETTINGS
    def _settings_serialize_body(self):
        settings = self.settings
        out = bytearray()
        if type(settings) is dict:
            for k, v in settings.items():
                _settings_push(out, k, v)
        else:
            for item in settings.items():
                k, v = unpack2(item)
                _settings_push(out, k, v)
        return bytes(out)

    def _settings_parse_body(self, data):
        d = data_new(data)
        if flag_in(self.flags, "ACK"):
            n = d.len()
            if n > 0:
                raise invalid_data(f"SETTINGS ack frame must not have payload: got {n} bytes")
        body_len = 0
        n = d.len()
        i = 0
        while i < n:
            r = d.raw(i, i + 6)
            if len(r) != 6:
                raise invalid_frame("Invalid SETTINGS body")
            self.settings[u16(r, 0)] = u32(r, 2)
            body_len += 6
            i += 6
        self.body_len = body_len

    # ---- PUSH_PROMISE
    def _push_serialize_body(self):
        pre = padding_prefix(self)
        n = pad_count(self)
        psid = pack_u32(self.promised_stream_id)
        data = self.data
        out = bytearray()
        if pre is not None:
            out.append(pre)
        out += psid.to_bytes(4, "big")
        join_item(data, 2, out)
        out += bytes(n)
        return bytes(out)

    def _push_parse_body(self, data):
        d = data_new(data)
        p = parse_padding(self, d)
        r = d.raw(p, p + 4)
        if len(r) != 4:
            raise invalid_frame("Invalid PUSH_PROMISE body")
        psid = u32(r, 0)
        self.promised_stream_id = psid
        n = d.len()
        pad = self.pad_length
        stop = len_minus(n, pad)
        self.data = d.tobytes(p + 4, stop)
        self.body_len = n
        if psid == 0 or psid % 2 != 0:
            raise invalid_data(f"Invalid PUSH_PROMISE promised stream id: {psid}")
        check_pad(pad, n)

    # ---- PING
    def _ping_serialize_body(self):
        od = self.opaque_data
        n = len(od)
        if n > 8:
            raise invalid_frame(f"PING frame may not have more than 8 bytes of data, got {n}")
        if isinstance(od, bytes) and type(od) is bytes:
            out = bytearray(8)
            out[:n] = od
            return bytes(out)
        zeros = bytes(8 - n)
        try:
            m = od.__iadd__
        except Exception:
            m = None
        if m is not None:
            r = m(zeros)
            if r is not NotImplemented:
                return r
        return od + zeros

    def _ping_parse_body(self, data):
        d = data_new(data)
        n = d.len()
        if n != 8:
            raise invalid_frame(f"PING frame must have 8 byte length: got {n}")
        self.opaque_data = d.tobytes_full()
        self.body_len = 8

    # ---- GOAWAY
    def _goaway_serialize_body(self):
        lsid = and_mask(self.last_stream_id, 0x7FFFFFFF)
        ec = self.error_code
        a = pack_u32(lsid)
        b = pack_u32(ec)
        head = bytearray(8)
        head[:4] = a.to_bytes(4, "big")
        head[4:] = b.to_bytes(4, "big")
        ad = self.additional_data
        if isinstance(ad, bytes):
            out = bytearray()
            out += head
            out += ad
            return bytes(out)
        return bytes(head) + ad

    def _goaway_parse_body(self, data):
        d = data_new(data)
        r = d.raw(0, 8)
        if len(r) != 8:
            raise invalid_frame("Invalid GOAWAY body.")
        self.last_stream_id = u32(r, 0)
        self.error_code = u32(r, 4)
        n = d.len()
        self.body_len = n
        if n > 8:
            self.additional_data = d.tobytes(8, None)

    # ---- WINDOW_UPDATE
    def _window_serialize_body(self):
        v = and_mask(self.window_increment, 0x7FFFFFFF)
        return pack_u32(v).to_bytes(4, "big")

    def _window_parse_body(self, data):
        d = data_new(data)
        n = d.len()
        if n > 4:
            raise invalid_frame(f"WINDOW_UPDATE frame must have 4 byte length: got {n}")
        r = d.raw_full()
        if len(r) != 4:
            raise invalid_frame("Invalid WINDOW_UPDATE body")
        v = u32(r, 0)
        self.window_increment = v
        if not 1 <= v <= 0x7FFFFFFF:
            raise invalid_data("WINDOW_UPDATE increment must be between 1 to 2^31-1")
        self.body_len = 4

    # ---- HEADERS
    def _headers_serialize_body(self):
        pre = padding_prefix(self)
        n = pad_count(self)
        if flag_in(self.flags, "PRIORITY"):
            prio = priority_bytes(self)
        else:
            prio = None
        data = self.data
        out = bytearray()
        if pre is not None:
            out.append(pre)
        if prio is not None:
            out += prio
        join_item(data, 2, out)
        out += bytes(n)
        return bytes(out)

    def _headers_parse_body(self, data):
        d0 = data_new(data)
        p = parse_padding(self, d0)
        d = d0.sub(p)
        if flag_in(self.flags, "PRIORITY"):
            q = parse_priority(self, d)
        else:
            q = 0
        n = d.len()
        self.body_len = n
        pad = self.pad_length
        stop = len_minus(n, pad)
        self.data = d.tobytes(q, stop)
        check_pad(pad, n)

    # ---- CONTINUATION
    def _cont_serialize_body(self):
        return self.data

    def _cont_parse_body(self, data):
        d = data_new(data)
        self.data = d.tobytes_full()
        self.body_len = d.len()

    # ---- ALTSVC
    def _altsvc_serialize_body(self):
        origin = self.origin
        olen = pack_u16(len(origin))
        field = self.field
        out = bytearray()
        out += olen.to_bytes(2, "big")
        join_item(origin, 1, out)
        join_item(field, 2, out)
        return bytes(out)

    def _altsvc_parse_body(self, data):
        d = data_new(data)
        r = d.raw(0, 2)
        if len(r) != 2:
            raise invalid_frame("Invalid ALTSVC frame body.")
        olen = u16(r, 0)
        origin = d.tobytes(2, 2 + olen)
        self.origin = origin
        if len(origin) != olen:
            raise invalid_frame("Invalid ALTSVC frame body.")
        self.field = d.tobytes(2 + olen, None)
        self.body_len = d.len()

    # ---- extension
    def _ext_parse_body(self, data):
        d = data_new(data)
        self.body = d.tobytes_full()
        self.body_len = d.len()


def parse_frame_header(header, strict=None):
    raw = buffer_bytes(header)
    if len(raw) != 9:
        raise invalid_frame("Invalid frame header")
    length = (raw[0] << 16) | (raw[1] << 8) | raw[2]
    typ = raw[3]
    flags = raw[4]
    sid = int.from_bytes(raw[5:9], "big") & 0x7FFFFFFF
    cls = _frames.get(typ, _MISSING)
    if cls is _MISSING:
        if strict is not None:
            if strict:
                raise _unknown_frame(typ, length)
        cls = _ext_cls
    flags_obj = flags
    if cls is _ext_cls:
        kind = 11
    else:
        kind = None
        i = 0
        for c in _classes:
            if cls is c:
                kind = i
                break
            i += 1
    if kind is not None:
        # Same steps as the constructor with default arguments.
        frame = _frame_new(cls)
        base_init(frame, sid, ())
        set_defaults(frame, kind, typ)
        if kind == 11:
            frame.flag_byte = flags_obj
        else:
            parse_flags(frame, flags_obj)
    else:
        frame = cls(typ, sid) if cls is _ext_cls else cls(sid)
        frame.parse_flags(flags_obj)
    return (frame, length)


def init(flags_cls, invalid_data, invalid_frame, invalid_padding, unknown_frame, struct_error,
         frames, ext_cls, flag_cls, classes):
    global _state_set, _flags_cls, _invalid_data, _invalid_frame, _invalid_padding, _unknown_frame
    global _struct_error, _frames, _ext_cls, _flag_cls, _classes, _frame_new
    frame_new = FrameBase.__new__
    classes = list(classes)
    if _state_set:
        return
    _state_set = True
    _flags_cls = flags_cls
    _invalid_data = invalid_data
    _invalid_frame = invalid_frame
    _invalid_padding = invalid_padding
    _unknown_frame = unknown_frame
    _struct_error = struct_error
    _frames = frames
    _ext_cls = ext_cls
    _flag_cls = flag_cls
    _classes = classes
    _frame_new = frame_new
