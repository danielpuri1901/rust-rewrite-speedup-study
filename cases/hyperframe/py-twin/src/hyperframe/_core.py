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
_unpack = None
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
    if isinstance(obj, int):
        v = obj if type(obj) is int else int.__index__(obj)
        if _I64_MIN <= v <= _I64_MAX:
            return v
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

def flag_set(c):
    """`self._flags` of one of our Flags objects, when it is a plain set."""
    if type(c) is not _flags_cls:
        return None
    try:
        f = c._flags
    except Exception:
        return None
    if type(f) is not set:
        return None
    return f


def add_checked(valid, flags, value):
    """`Flags.add`: check against `_valid_flags`, then add to `_flags`."""
    if value not in valid:
        raise ValueError(f"Unexpected flag: {value!s}. Valid flags are: {valid!s}")
    flags.add(value)


def flags_init(s, defined_flags):
    valid = set()
    flag_cls = _flag_cls
    for flag in defined_flags:
        if flag_cls is not None and isinstance(flag, tuple) and type(flag) is flag_cls:
            # A Flag NamedTuple: its name is item 0.
            valid.add(flag[0])
        else:
            valid.add(flag.name)
    s._valid_flags = valid
    s._flags = set()


def flags_add(s, value):
    add_checked(s._valid_flags, s._flags, value)


def flag_in(container, name):
    """`name in container`, with a fast path for our flag sets."""
    f = flag_set(container)
    if f is not None:
        return name in f
    return name in container


def flag_add(container, name):
    """`container.add(name)`, with a fast path for our flag sets."""
    f = flag_set(container)
    if f is not None:
        add_checked(container._valid_flags, f, name)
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


def plain_view(obj):
    """A 1-D memoryview of bytes with stride 1: `len`, slicing and struct all
    see its plain bytes, and so do all its slices. Any other object gives
    None. (A 1-item view with another stride is contiguous, but its empty
    slices are not, so it takes the slow path.)"""
    if not isinstance(obj, memoryview):
        return None
    try:
        fmt = obj.format
        itemsize = obj.itemsize
        ndim = obj.ndim
        strides = obj.strides
        suboffsets = obj.suboffsets
    except Exception:
        return None
    # pyo3 PyBuffer::<u8>::get: item size 1, format B or c, native byte order.
    if len(fmt) == 2 and fmt[0] in "@=<":
        fmt = fmt[1]
    if itemsize != 1 or fmt not in ("B", "c"):
        return None
    if ndim == 1 and not suboffsets and strides[0] == 1:
        return obj
    return None


def struct_view(obj, n):
    """What `unpack` of an `n`-byte struct format sees in `obj`: the bytes, or
    None where struct raises struct.error. Other errors pass through."""
    if type(obj) is bytes:
        return obj if len(obj) == n else None
    if type(obj) is bytearray:
        return bytes(obj) if len(obj) == n else None
    if plain_view(obj) is not None:
        b = obj.tobytes()
        return b if len(b) == n else None
    # Any other object: the struct module itself decides.
    try:
        t = _unpack(f">{n}s", obj)
    except _struct_error:
        return None
    b = t[0]
    return b if len(b) == n else None


def u16(r, i):
    return int.from_bytes(r[i:i + 2], "big")


def u32(r, i):
    return int.from_bytes(r[i:i + 4], "big")


class Data:
    """A frame body: a plain memoryview (fast path, read once, `mem` is True)
    or any other object, which is then handled with Python operations as the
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

    def raw(self, a, b, n):
        """`struct.unpack` of an `n`-byte format on `data[a:b]`."""
        if self.mem:
            s, e = norm(self.n, a, _ISIZE_MAX if b is None else b)
            if e - s != n:
                return None
            off = self.off
            return self.b[off + s:off + e]
        return struct_view(Data.slice_obj(self.o, a, b), n)

    def raw_full(self, n):
        """`struct.unpack` of an `n`-byte format on `data` itself."""
        if self.mem:
            if self.n != n:
                return None
            off = self.off
            return self.b[off:off + self.n]
        return struct_view(self.o, n)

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
    if plain_view(obj) is not None:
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
        r = d.raw(0, 1, 1)
        if r is None:
            raise invalid_frame("Invalid Padding data")
        s.pad_length = r[0]
        return 1
    return 0


def parse_priority(s, d):
    r = d.raw(0, 5, 5)
    if r is None:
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
    if plain_view(obj) is not None:
        out += obj.tobytes()
        return
    # Any other object: bytes.join itself decides, at the same item index.
    items = [b""] * idx
    items.append(obj)
    out += b"".join(items)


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
    # Flags(self.defined_flags), without the round trip through Python.
    fl = _frame_new(_flags_cls)
    flags_init(fl, s.defined_flags)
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


# ---- constructors
def frame_init(s, stream_id, flags):
    base_init(s, stream_id, flags)


def data_init(s, stream_id, data, pad_length, flags):
    base_init(s, stream_id, flags)
    s.pad_length = pad_length
    s.data = data


def headers_init(s, stream_id, data, pad_length, depends_on, stream_weight, exclusive, flags):
    base_init(s, stream_id, flags)
    s.depends_on = depends_on
    s.stream_weight = stream_weight
    s.exclusive = exclusive
    s.pad_length = pad_length
    s.data = data


def priority_init(s, stream_id, depends_on, stream_weight, exclusive, flags):
    base_init(s, stream_id, flags)
    s.depends_on = depends_on
    s.stream_weight = stream_weight
    s.exclusive = exclusive


def rst_init(s, stream_id, error_code, flags):
    base_init(s, stream_id, flags)
    s.error_code = error_code


def settings_init(s, stream_id, settings, flags):
    base_init(s, stream_id, flags)
    if settings and "ACK" in flags:
        raise invalid_data("Settings must be empty if ACK flag is set.")
    if settings:
        s.settings = settings
    else:
        s.settings = {}


def push_init(s, stream_id, promised_stream_id, data, pad_length, flags):
    base_init(s, stream_id, flags)
    s.pad_length = pad_length
    s.promised_stream_id = promised_stream_id
    s.data = data


def ping_init(s, stream_id, opaque_data, flags):
    base_init(s, stream_id, flags)
    s.opaque_data = opaque_data


def goaway_init(s, stream_id, last_stream_id, error_code, additional_data, flags):
    base_init(s, stream_id, flags)
    s.last_stream_id = last_stream_id
    s.error_code = error_code
    s.additional_data = additional_data


def window_init(s, stream_id, window_increment, flags):
    base_init(s, stream_id, flags)
    s.window_increment = window_increment


def cont_init(s, stream_id, data, flags):
    base_init(s, stream_id, flags)
    s.data = data


def altsvc_init(s, stream_id, origin, field, flags):
    base_init(s, stream_id, flags)
    if not isinstance(origin, bytes):
        raise invalid_data("AltSvc origin must be a bytestring.")
    if not isinstance(field, bytes):
        raise invalid_data("AltSvc field must be a bytestring.")
    s.origin = origin
    s.field = field


def ext_init(s, typ, stream_id, flag_byte, body, flags):
    base_init(s, stream_id, flags)
    s.type = typ
    s.flag_byte = flag_byte
    s.body = body


# ---- shared
def serialize(s):
    body = s.serialize_body()
    body_len = len(body)
    s.body_len = body_len
    defined = s.defined_flags
    fl = s.flags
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
                raise OverflowError("Python int too large to convert to C long")
            flags |= v
    typ = s.type
    sid = and_mask(s.stream_id, 0x7FFFFFFF)
    t = pack_u8(typ)
    f = pack_u8(flags)
    sid = pack_u32(sid)
    header = make_header((body_len >> 8) & 0xFFFF, body_len & 0xFF, t, f, sid)
    return header_plus(header, body)


def ext_serialize(s):
    flags = s.flag_byte
    bl = s.body_len
    hi = shr_mask(bl, 8, 0xFFFF)
    lo = and_mask(bl, 0xFF)
    typ = s.type
    sid = and_mask(s.stream_id, 0x7FFFFFFF)
    header = make_header(pack_u16(hi), pack_u8(lo), pack_u8(typ), pack_u8(flags), pack_u32(sid))
    return header_plus(header, s.body)


def serialize_padding_data(s):
    p = padding_prefix(s)
    if p is not None:
        return bytes((p,))
    return b""


def parse_padding_data(s, data):
    return parse_padding(s, data_new(data))


def serialize_priority_data(s):
    return priority_bytes(s)


def parse_priority_data(s, data):
    return parse_priority(s, data_new(data))


def flow_controlled_length(s):
    padding_len = 0
    if flag_in(s.flags, "PADDED"):
        padding_len = s.pad_length + 1
    dlen = len(s.data)
    return dlen + padding_len


# ---- DATA
def data_serialize_body(s):
    pre = padding_prefix(s)
    n = pad_count(s)
    data = s.data
    if isinstance(data, memoryview):
        data = data.tobytes()
        s.data = data
    out = bytearray()
    if pre is not None:
        out.append(pre)
    join_item(data, 1, out)
    out += bytes(n)
    return bytes(out)


def data_parse_body(s, data):
    d = data_new(data)
    p = parse_padding(s, d)
    n = d.len()
    pad = s.pad_length
    stop = len_minus(n, pad)
    s.data = d.tobytes(p, stop)
    s.body_len = n
    check_pad(pad, n)


# ---- PRIORITY
def priority_parse_body(s, data):
    d = data_new(data)
    n = d.len()
    if n > 5:
        raise invalid_frame(f"PRIORITY must have 5 byte body: actual length {n}.")
    parse_priority(s, d)
    s.body_len = 5


# ---- RST_STREAM
def rst_serialize_body(s):
    v = pack_u32(s.error_code)
    return v.to_bytes(4, "big")


def rst_parse_body(s, data):
    d = data_new(data)
    n = d.len()
    if n != 4:
        raise invalid_frame(f"RST_STREAM must have 4 byte body: actual length {n}.")
    r = d.raw_full(4)
    if r is None:
        raise invalid_frame("Invalid RST_STREAM body")
    s.error_code = u32(r, 0)
    s.body_len = 4


# ---- SETTINGS
def _settings_push(out, k, v):
    km = and_mask(k, 0xFF)
    a = pack_u16(km)
    b = pack_u32(v)
    out += a.to_bytes(2, "big")
    out += b.to_bytes(4, "big")


def settings_serialize_body(s):
    settings = s.settings
    out = bytearray()
    if type(settings) is dict:
        for k, v in settings.items():
            _settings_push(out, k, v)
    else:
        for item in settings.items():
            k, v = unpack2(item)
            _settings_push(out, k, v)
    return bytes(out)


def settings_parse_body(s, data):
    d = data_new(data)
    if flag_in(s.flags, "ACK"):
        n = d.len()
        if n > 0:
            raise invalid_data(f"SETTINGS ack frame must not have payload: got {n} bytes")
    body_len = 0
    n = d.len()
    i = 0
    while i < n:
        r = d.raw(i, i + 6, 6)
        if r is None:
            raise invalid_frame("Invalid SETTINGS body")
        s.settings[u16(r, 0)] = u32(r, 2)
        body_len += 6
        i += 6
    s.body_len = body_len


# ---- PUSH_PROMISE
def push_serialize_body(s):
    pre = padding_prefix(s)
    n = pad_count(s)
    psid = pack_u32(s.promised_stream_id)
    data = s.data
    out = bytearray()
    if pre is not None:
        out.append(pre)
    out += psid.to_bytes(4, "big")
    join_item(data, 2, out)
    out += bytes(n)
    return bytes(out)


def push_parse_body(s, data):
    d = data_new(data)
    p = parse_padding(s, d)
    r = d.raw(p, p + 4, 4)
    if r is None:
        raise invalid_frame("Invalid PUSH_PROMISE body")
    psid = u32(r, 0)
    s.promised_stream_id = psid
    n = d.len()
    pad = s.pad_length
    stop = len_minus(n, pad)
    s.data = d.tobytes(p + 4, stop)
    s.body_len = n
    if psid == 0 or psid % 2 != 0:
        raise invalid_data(f"Invalid PUSH_PROMISE promised stream id: {psid}")
    check_pad(pad, n)


# ---- PING
_PLUS = "unsupported operand type(s) for +:"


def ping_serialize_body(s):
    od = s.opaque_data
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
    # `data += ...` names the operator `+=` when no operand supports it.
    try:
        return od + zeros
    except TypeError as e:
        msg = str(e)
        if msg.startswith(_PLUS):
            raise TypeError("unsupported operand type(s) for +=:" + msg[len(_PLUS):]) from None
        raise


def ping_parse_body(s, data):
    d = data_new(data)
    n = d.len()
    if n != 8:
        raise invalid_frame(f"PING frame must have 8 byte length: got {n}")
    s.opaque_data = d.tobytes_full()
    s.body_len = 8


# ---- GOAWAY
def goaway_serialize_body(s):
    lsid = and_mask(s.last_stream_id, 0x7FFFFFFF)
    ec = s.error_code
    a = pack_u32(lsid)
    b = pack_u32(ec)
    head = bytearray(8)
    head[:4] = a.to_bytes(4, "big")
    head[4:] = b.to_bytes(4, "big")
    ad = s.additional_data
    if isinstance(ad, bytes):
        out = bytearray()
        out += head
        out += ad
        return bytes(out)
    return bytes(head) + ad


def goaway_parse_body(s, data):
    d = data_new(data)
    r = d.raw(0, 8, 8)
    if r is None:
        raise invalid_frame("Invalid GOAWAY body.")
    s.last_stream_id = u32(r, 0)
    s.error_code = u32(r, 4)
    n = d.len()
    s.body_len = n
    if n > 8:
        s.additional_data = d.tobytes(8, None)


# ---- WINDOW_UPDATE
def window_serialize_body(s):
    v = and_mask(s.window_increment, 0x7FFFFFFF)
    return pack_u32(v).to_bytes(4, "big")


def window_parse_body(s, data):
    d = data_new(data)
    n = d.len()
    if n > 4:
        raise invalid_frame(f"WINDOW_UPDATE frame must have 4 byte length: got {n}")
    r = d.raw_full(4)
    if r is None:
        raise invalid_frame("Invalid WINDOW_UPDATE body")
    v = u32(r, 0)
    s.window_increment = v
    if not 1 <= v <= 0x7FFFFFFF:
        raise invalid_data("WINDOW_UPDATE increment must be between 1 to 2^31-1")
    s.body_len = 4


# ---- HEADERS
def headers_serialize_body(s):
    pre = padding_prefix(s)
    n = pad_count(s)
    if flag_in(s.flags, "PRIORITY"):
        prio = priority_bytes(s)
    else:
        prio = None
    data = s.data
    out = bytearray()
    if pre is not None:
        out.append(pre)
    if prio is not None:
        out += prio
    join_item(data, 2, out)
    out += bytes(n)
    return bytes(out)


def headers_parse_body(s, data):
    d0 = data_new(data)
    p = parse_padding(s, d0)
    d = d0.sub(p)
    if flag_in(s.flags, "PRIORITY"):
        q = parse_priority(s, d)
    else:
        q = 0
    n = d.len()
    s.body_len = n
    pad = s.pad_length
    stop = len_minus(n, pad)
    s.data = d.tobytes(q, stop)
    check_pad(pad, n)


# ---- CONTINUATION
def cont_serialize_body(s):
    return s.data


def cont_parse_body(s, data):
    d = data_new(data)
    s.data = d.tobytes_full()
    s.body_len = d.len()


# ---- ALTSVC
def altsvc_serialize_body(s):
    origin = s.origin
    olen = pack_u16(len(origin))
    field = s.field
    out = bytearray()
    out += olen.to_bytes(2, "big")
    join_item(origin, 1, out)
    join_item(field, 2, out)
    return bytes(out)


def altsvc_parse_body(s, data):
    d = data_new(data)
    r = d.raw(0, 2, 2)
    if r is None:
        raise invalid_frame("Invalid ALTSVC frame body.")
    olen = u16(r, 0)
    origin = d.tobytes(2, 2 + olen)
    s.origin = origin
    if len(origin) != olen:
        raise invalid_frame("Invalid ALTSVC frame body.")
    s.field = d.tobytes(2 + olen, None)
    s.body_len = d.len()


# ---- extension
def ext_parse_body(s, data):
    d = data_new(data)
    s.body = d.tobytes_full()
    s.body_len = d.len()


def parse_frame_header(header, strict=None):
    raw = struct_view(header, 9)
    if raw is None:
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
         unpack, frames, ext_cls, flag_cls, classes):
    global _state_set, _flags_cls, _invalid_data, _invalid_frame, _invalid_padding, _unknown_frame
    global _struct_error, _unpack, _frames, _ext_cls, _flag_cls, _classes, _frame_new
    # object.__new__: no class of the package defines its own.
    frame_new = ext_cls.__new__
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
    _unpack = unpack
    _frames = frames
    _ext_cls = ext_cls
    _flag_cls = flag_cls
    _classes = classes
    _frame_new = frame_new
