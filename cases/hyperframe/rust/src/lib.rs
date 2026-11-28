//! Rust core of the hyperframe port: flag sets, frame header and body
//! parsing, and serialization. The Python layer keeps the class shells.
#![forbid(unsafe_code)]

use pyo3::buffer::PyBuffer;
use pyo3::exceptions::{PyOverflowError, PyTypeError, PyValueError};
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::sync::GILOnceCell;
use pyo3::types::{PyByteArray, PyBytes, PyDict, PyInt, PyList, PyMemoryView, PySet, PySlice, PyString, PyTuple, PyType};

macro_rules! set {
    ($s:expr, $name:literal, $v:expr) => {
        $s.setattr(intern!($s.py(), $name), $v)?
    };
}

type B<'a, 'py> = &'a Bound<'py, PyAny>;

struct State {
    flags_cls: Py<PyType>,
    invalid_data: Py<PyType>,
    invalid_frame: Py<PyType>,
    invalid_padding: Py<PyType>,
    unknown_frame: Py<PyType>,
    struct_error: Py<PyType>,
    /// `struct.unpack`, for inputs that are not plain bytes.
    unpack: Py<PyAny>,
    frames: Py<PyDict>,
    ext_cls: Py<PyType>,
    flag_cls: Py<PyType>,
    /// The frame classes in FRAMES order, so a parsed header can build its
    /// frame without a round trip through the Python constructor.
    classes: Vec<Py<PyType>>,
    frame_new: Py<PyAny>,
}

static STATE: GILOnceCell<State> = GILOnceCell::new();

fn st(py: Python<'_>) -> &State {
    STATE.get(py).expect("hyperframe._core.init was not called")
}

fn raise(py: Python<'_>, ty: &Py<PyType>, msg: String) -> PyErr {
    PyErr::from_type(ty.bind(py).clone(), msg)
}

fn invalid_frame(py: Python<'_>, msg: String) -> PyErr {
    raise(py, &st(py).invalid_frame, msg)
}

fn invalid_data(py: Python<'_>, msg: String) -> PyErr {
    raise(py, &st(py).invalid_data, msg)
}

fn struct_err(py: Python<'_>, msg: String) -> PyErr {
    raise(py, &st(py).struct_error, msg)
}

// ---------------------------------------------------------------- integers

/// Exact Python int that fits in i64, else None.
fn small_int(obj: &Bound<'_, PyAny>) -> Option<i64> {
    if obj.is_instance_of::<PyInt>() {
        obj.extract::<i64>().ok()
    } else {
        None
    }
}

/// Convert like the struct module does for an unsigned field of `max`.
fn pack_uint(obj: &Bound<'_, PyAny>, max: u64, fmt: char) -> PyResult<u64> {
    let py = obj.py();
    match obj.extract::<u64>() {
        Ok(v) if v <= max => Ok(v),
        Ok(_) => Err(struct_err(py, format!("'{fmt}' format requires 0 <= number <= {max}"))),
        Err(e) => {
            if e.is_instance_of::<PyOverflowError>(py) {
                Err(struct_err(py, format!("'{fmt}' format requires 0 <= number <= {max}")))
            } else if e.is_instance_of::<PyTypeError>(py) {
                Err(struct_err(py, "required argument is not an integer".to_string()))
            } else {
                Err(e)
            }
        }
    }
}

fn pack_u8(obj: &Bound<'_, PyAny>) -> PyResult<u8> {
    Ok(pack_uint(obj, 0xFF, 'B')? as u8)
}

fn pack_u16(obj: &Bound<'_, PyAny>) -> PyResult<u16> {
    Ok(pack_uint(obj, 0xFFFF, 'H')? as u16)
}

fn pack_u32(obj: &Bound<'_, PyAny>) -> PyResult<u32> {
    Ok(pack_uint(obj, 0xFFFF_FFFF, 'L')? as u32)
}

/// `obj & mask` with Python semantics, as a Python object.
fn and_mask<'py>(obj: &Bound<'py, PyAny>, mask: i64) -> PyResult<Bound<'py, PyAny>> {
    let py = obj.py();
    if let Some(v) = small_int(obj) {
        return Ok((v & mask).into_pyobject(py)?.into_any());
    }
    obj.bitand(mask)
}

/// `(obj >> shift) & mask` with Python semantics.
fn shr_mask<'py>(obj: &Bound<'py, PyAny>, shift: u32, mask: i64) -> PyResult<Bound<'py, PyAny>> {
    let py = obj.py();
    if let Some(v) = small_int(obj) {
        return Ok(((v >> shift) & mask).into_pyobject(py)?.into_any());
    }
    obj.rshift(shift)?.bitand(mask)
}

// ------------------------------------------------------------------- flags

/// `self._flags` of one of our Flags objects, when it is a plain set.
fn flag_set<'py>(c: &Bound<'py, PyAny>) -> Option<Bound<'py, PySet>> {
    let py = c.py();
    if !c.get_type().is(st(py).flags_cls.bind(py)) {
        return None;
    }
    c.getattr(intern!(py, "_flags")).ok()?.downcast_into_exact::<PySet>().ok()
}

/// `Flags.add`: check against `_valid_flags`, then add to `_flags`.
fn add_checked(valid: &Bound<'_, PyAny>, flags: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> PyResult<()> {
    let ok = match valid.downcast_exact::<PySet>() {
        Ok(v) => v.contains(value)?,
        Err(_) => valid.contains(value)?,
    };
    if !ok {
        return Err(PyValueError::new_err(format!(
            "Unexpected flag: {}. Valid flags are: {}",
            value.str()?,
            valid.str()?
        )));
    }
    match flags.downcast_exact::<PySet>() {
        Ok(f) => f.add(value),
        Err(_) => flags.call_method1(intern!(flags.py(), "add"), (value,)).map(|_| ()),
    }
}

#[pyfunction]
fn flags_init(s: B, defined_flags: B) -> PyResult<()> {
    let py = s.py();
    let valid = PySet::empty(py)?;
    let flag_cls = STATE.get(py).map(|s| s.flag_cls.bind(py));
    for flag in defined_flags.try_iter()? {
        let flag = flag?;
        match (flag_cls, flag.downcast::<PyTuple>()) {
            // A Flag NamedTuple: its name is item 0.
            (Some(fc), Ok(t)) if flag.get_type().is(fc) => valid.add(t.get_item(0)?)?,
            _ => valid.add(flag.getattr(intern!(py, "name"))?)?,
        }
    }
    set!(s, "_valid_flags", valid);
    set!(s, "_flags", PySet::empty(py)?);
    Ok(())
}

#[pyfunction]
fn flags_add(s: B, value: B) -> PyResult<()> {
    let py = s.py();
    add_checked(&s.getattr(intern!(py, "_valid_flags"))?, &s.getattr(intern!(py, "_flags"))?, value)
}

/// `name in container`, with a fast path for our flag sets.
fn flag_in(container: &Bound<'_, PyAny>, name: &Bound<'_, PyString>) -> PyResult<bool> {
    if let Some(f) = flag_set(container) {
        return f.contains(name);
    }
    container.contains(name)
}

/// `container.add(name)`, with a fast path for our flag sets.
fn flag_add(container: &Bound<'_, PyAny>, name: &Bound<'_, PyAny>) -> PyResult<()> {
    let py = container.py();
    if let Some(f) = flag_set(container) {
        return add_checked(&container.getattr(intern!(py, "_valid_flags"))?, f.as_any(), name);
    }
    container.call_method1(intern!(py, "add"), (name,))?;
    Ok(())
}

/// `a, b = item`
fn unpack2<'py>(item: &Bound<'py, PyAny>) -> PyResult<(Bound<'py, PyAny>, Bound<'py, PyAny>)> {
    if let Ok(t) = item.downcast::<PyTuple>() {
        if t.len() == 2 {
            return Ok((t.get_item(0)?, t.get_item(1)?));
        }
    }
    let mut it = Vec::with_capacity(2);
    for x in item.try_iter()? {
        it.push(x?);
        if it.len() > 2 {
            return Err(PyValueError::new_err("too many values to unpack (expected 2)"));
        }
    }
    if it.len() < 2 {
        return Err(PyValueError::new_err(format!("not enough values to unpack (expected 2, got {})", it.len())));
    }
    let b = it.pop().unwrap_or_else(|| item.clone());
    let a = it.pop().unwrap_or_else(|| item.clone());
    Ok((a, b))
}

// ------------------------------------------------------------- body input

fn norm(len: isize, a: isize, b: isize) -> (usize, usize) {
    let fix = |x: isize| -> isize {
        if x < 0 {
            (x + len).max(0)
        } else {
            x.min(len)
        }
    };
    let s = fix(a);
    let e = fix(b).max(s);
    (s as usize, e as usize)
}

/// A 1-D memoryview of bytes with stride 1: `len`, slicing and struct all
/// see its plain bytes, and so do all its slices. Any other object gives
/// None. (A 1-item view with another stride is contiguous, but its empty
/// slices are not, so it takes the slow path.)
fn plain_view(obj: &Bound<'_, PyAny>) -> Option<PyBuffer<u8>> {
    if !obj.is_instance_of::<PyMemoryView>() {
        return None;
    }
    let buf = PyBuffer::<u8>::get(obj).ok()?;
    let ok = buf.dimensions() == 1 && buf.suboffsets().is_none() && buf.strides()[0] == 1;
    ok.then_some(buf)
}

/// What `unpack` of an `n`-byte struct format sees in `obj`: the bytes, or
/// None where struct raises struct.error. Other errors pass through.
fn struct_view(obj: &Bound<'_, PyAny>, n: usize) -> PyResult<Option<Raw>> {
    let py = obj.py();
    let fit = |s: &[u8]| (s.len() == n).then(|| Raw::from_slice(s));
    if let Ok(b) = obj.downcast_exact::<PyBytes>() {
        return Ok(fit(b.as_bytes()));
    }
    if let Ok(b) = obj.downcast_exact::<PyByteArray>() {
        return Ok(fit(&b.to_vec()));
    }
    if let Some(buf) = plain_view(obj) {
        return Ok(fit(&buf.to_vec(py)?));
    }
    // Any other object: the struct module itself decides.
    let state = st(py);
    match state.unpack.bind(py).call1((format!(">{n}s"), obj)) {
        Ok(t) => Ok(fit(t.get_item(0)?.downcast_into::<PyBytes>()?.as_bytes())),
        Err(e) if e.is_instance(py, state.struct_error.bind(py)) => Ok(None),
        Err(e) => Err(e),
    }
}

/// A frame body: a plain memoryview (fast path, read once) or any other
/// object, which is then handled with Python operations as the original does.
enum Data<'py> {
    Mem { b: Bound<'py, PyBytes>, off: usize, len: usize },
    Obj(Bound<'py, PyAny>),
}

struct Raw {
    buf: [u8; 9],
}

impl Raw {
    fn from_slice(s: &[u8]) -> Raw {
        let mut buf = [0u8; 9];
        let k = s.len().min(9);
        buf[..k].copy_from_slice(&s[..k]);
        Raw { buf }
    }
    fn u16(&self, i: usize) -> u16 {
        u16::from_be_bytes([self.buf[i], self.buf[i + 1]])
    }
    fn u32(&self, i: usize) -> u32 {
        u32::from_be_bytes([self.buf[i], self.buf[i + 1], self.buf[i + 2], self.buf[i + 3]])
    }
}

impl<'py> Data<'py> {
    fn new(obj: &Bound<'py, PyAny>) -> PyResult<Self> {
        if let Some(buf) = plain_view(obj) {
            let py = obj.py();
            let len = buf.item_count();
            let b = PyBytes::new_with(py, len, |out| buf.copy_to_slice(py, out))?;
            return Ok(Data::Mem { b, off: 0, len });
        }
        Ok(Data::Obj(obj.clone()))
    }

    fn len(&self) -> PyResult<isize> {
        match self {
            Data::Mem { len, .. } => Ok(*len as isize),
            Data::Obj(o) => Ok(o.len()? as isize),
        }
    }

    fn slice_obj(o: &Bound<'py, PyAny>, a: isize, b: Option<isize>) -> PyResult<Bound<'py, PyAny>> {
        o.get_item(PySlice::new(o.py(), a, b.unwrap_or(isize::MAX), 1))
    }

    /// `struct.unpack` of an `n`-byte format on `data[a:b]`.
    fn raw(&self, a: isize, b: Option<isize>, n: usize) -> PyResult<Option<Raw>> {
        match self {
            Data::Mem { b: bytes, off, len } => {
                let (s, e) = norm(*len as isize, a, b.unwrap_or(isize::MAX));
                Ok((e - s == n).then(|| Raw::from_slice(&bytes.as_bytes()[off + s..off + e])))
            }
            Data::Obj(o) => struct_view(&Self::slice_obj(o, a, b)?, n),
        }
    }

    /// `struct.unpack` of an `n`-byte format on `data` itself.
    fn raw_full(&self, n: usize) -> PyResult<Option<Raw>> {
        match self {
            Data::Mem { b, off, len } => Ok((*len == n).then(|| Raw::from_slice(&b.as_bytes()[*off..off + len]))),
            Data::Obj(o) => struct_view(o, n),
        }
    }

    /// `data[a:b].tobytes()`
    fn tobytes(&self, a: isize, b: Option<isize>) -> PyResult<Bound<'py, PyAny>> {
        match self {
            Data::Mem { b: bytes, off, len } => {
                let (s, e) = norm(*len as isize, a, b.unwrap_or(isize::MAX));
                let all = bytes.as_bytes();
                if *off == 0 && s == 0 && e == all.len() {
                    return Ok(bytes.clone().into_any());
                }
                Ok(PyBytes::new(bytes.py(), &all[off + s..off + e]).into_any())
            }
            Data::Obj(o) => Self::slice_obj(o, a, b)?.call_method0(intern!(o.py(), "tobytes")),
        }
    }

    /// `data.tobytes()`
    fn tobytes_full(&self) -> PyResult<Bound<'py, PyAny>> {
        match self {
            Data::Mem { .. } => self.tobytes(0, None),
            Data::Obj(o) => o.call_method0(intern!(o.py(), "tobytes")),
        }
    }

    /// `data[a:]`
    fn sub(&self, a: isize) -> PyResult<Data<'py>> {
        match self {
            Data::Mem { b, off, len } => {
                let (s, _) = norm(*len as isize, a, isize::MAX);
                Ok(Data::Mem { b: b.clone(), off: off + s, len: len - s })
            }
            Data::Obj(o) => Ok(Data::Obj(Self::slice_obj(o, a, None)?)),
        }
    }
}

/// `len(data) - pad` as a slice index.
fn len_minus(len: isize, pad: &Bound<'_, PyAny>) -> PyResult<isize> {
    if let Some(p) = small_int(pad) {
        if let Some(v) = (len as i64).checked_sub(p) {
            return Ok(v.clamp(isize::MIN as i64, isize::MAX as i64) as isize);
        }
    }
    let r = len.into_pyobject(pad.py())?.sub(pad)?;
    match r.extract::<isize>() {
        Ok(v) => Ok(v),
        // Python clamps slice indices that do not fit in a machine word.
        Err(e) if e.is_instance_of::<PyOverflowError>(pad.py()) => {
            Ok(if r.lt(0)? { isize::MIN } else { isize::MAX })
        }
        Err(_) => Err(PyTypeError::new_err("slice indices must be integers or None or have an __index__ method")),
    }
}

/// `if self.pad_length and self.pad_length >= self.body_len: raise`
fn check_pad(pad: &Bound<'_, PyAny>, body_len: isize) -> PyResult<()> {
    let py = pad.py();
    let bad = match small_int(pad) {
        Some(p) => p != 0 && p >= body_len as i64,
        None => pad.is_truthy()? && pad.ge(body_len)?,
    };
    if bad {
        return Err(raise(py, &st(py).invalid_padding, "Padding is too long.".to_string()));
    }
    Ok(())
}

fn parse_padding(s: &Bound<'_, PyAny>, d: &Data<'_>) -> PyResult<isize> {
    let py = s.py();
    if flag_in(&s.getattr(intern!(py, "flags"))?, intern!(py, "PADDED"))? {
        let Some(r) = d.raw(0, Some(1), 1)? else {
            return Err(invalid_frame(py, "Invalid Padding data".to_string()));
        };
        s.setattr(intern!(py, "pad_length"), r.buf[0])?;
        return Ok(1);
    }
    Ok(0)
}

fn parse_priority(s: &Bound<'_, PyAny>, d: &Data<'_>) -> PyResult<isize> {
    let py = s.py();
    let Some(r) = d.raw(0, Some(5), 5)? else {
        return Err(invalid_frame(py, "Invalid Priority data".to_string()));
    };
    let dep = r.u32(0);
    s.setattr(intern!(py, "depends_on"), dep & 0x7FFF_FFFF)?;
    s.setattr(intern!(py, "stream_weight"), r.buf[4])?;
    s.setattr(intern!(py, "exclusive"), (dep >> 31) != 0)?;
    Ok(5)
}

// ----------------------------------------------------------- body output

/// Bytes of an item of `b"".join([...])`.
fn join_item(obj: &Bound<'_, PyAny>, idx: usize, out: &mut Vec<u8>) -> PyResult<()> {
    if let Ok(b) = obj.downcast::<PyBytes>() {
        out.extend_from_slice(b.as_bytes());
        return Ok(());
    }
    if let Ok(b) = obj.downcast::<PyByteArray>() {
        out.extend_from_slice(&b.to_vec());
        return Ok(());
    }
    let py = obj.py();
    if let Some(buf) = plain_view(obj) {
        out.extend_from_slice(&buf.to_vec(py)?);
        return Ok(());
    }
    // Any other object: bytes.join itself decides, at the same item index.
    let empty = PyBytes::new(py, b"");
    let mut items = vec![empty.clone().into_any(); idx];
    items.push(obj.clone());
    let joined = empty.call_method1(intern!(py, "join"), (PyList::new(py, items)?,))?;
    out.extend_from_slice(joined.downcast::<PyBytes>()?.as_bytes());
    Ok(())
}

fn padding_prefix(s: &Bound<'_, PyAny>) -> PyResult<Option<u8>> {
    let py = s.py();
    if flag_in(&s.getattr(intern!(py, "flags"))?, intern!(py, "PADDED"))? {
        return Ok(Some(pack_u8(&s.getattr(intern!(py, "pad_length"))?)?));
    }
    Ok(None)
}

/// `len(b"\0" * self.pad_length)`
fn pad_count(s: &Bound<'_, PyAny>) -> PyResult<usize> {
    let py = s.py();
    let pad = s.getattr(intern!(py, "pad_length"))?;
    if let Some(v) = small_int(&pad) {
        if v < (1i64 << 32) {
            return Ok(v.max(0) as usize);
        }
    }
    Ok(PyBytes::new(py, b"\0").mul(&pad)?.len()?)
}

fn priority_bytes(s: &Bound<'_, PyAny>) -> PyResult<[u8; 5]> {
    let py = s.py();
    let dep = s.getattr(intern!(py, "depends_on"))?;
    let excl = s.getattr(intern!(py, "exclusive"))?.is_truthy()?;
    let extra: i64 = if excl { 0x8000_0000 } else { 0 };
    let sum = match small_int(&dep).and_then(|v| v.checked_add(extra)) {
        Some(v) => v.into_pyobject(py)?.into_any(),
        None => dep.add(extra)?,
    };
    let w = s.getattr(intern!(py, "stream_weight"))?;
    let a = pack_u32(&sum)?;
    let b = pack_u8(&w)?;
    let mut out = [0u8; 5];
    out[..4].copy_from_slice(&a.to_be_bytes());
    out[4] = b;
    Ok(out)
}

fn to_bytes<'py>(py: Python<'py>, v: &[u8]) -> Bound<'py, PyAny> {
    PyBytes::new(py, v).into_any()
}

/// Header bytes plus the body, as `header + body`.
fn header_plus<'py>(py: Python<'py>, header: &[u8; 9], body: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    if let Ok(b) = body.downcast::<PyBytes>() {
        let bb = b.as_bytes();
        let out = PyBytes::new_with(py, 9 + bb.len(), |buf| {
            buf[..9].copy_from_slice(header);
            buf[9..].copy_from_slice(bb);
            Ok(())
        })?;
        return Ok(out.into_any());
    }
    PyBytes::new(py, header).add(body)
}

fn make_header(len_hi: u16, len_lo: u8, typ: u8, flags: u8, sid: u32) -> [u8; 9] {
    let mut h = [0u8; 9];
    h[..2].copy_from_slice(&len_hi.to_be_bytes());
    h[2] = len_lo;
    h[3] = typ;
    h[4] = flags;
    h[5..].copy_from_slice(&sid.to_be_bytes());
    h
}

// ------------------------------------------------------------------ frames

fn base_init(s: &Bound<'_, PyAny>, stream_id: &Bound<'_, PyAny>, flags: &Bound<'_, PyAny>) -> PyResult<()> {
    let py = s.py();
    let state = st(py);
    s.setattr(intern!(py, "stream_id"), stream_id)?;
    // Flags(self.defined_flags), without the round trip through Python.
    let fl = state.frame_new.bind(py).call1((state.flags_cls.bind(py),))?;
    flags_init(&fl, &s.getattr(intern!(py, "defined_flags"))?)?;
    s.setattr(intern!(py, "flags"), &fl)?;
    s.setattr(intern!(py, "body_len"), 0)?;
    if let Ok(t) = flags.downcast_exact::<PyTuple>() {
        for flag in t.iter() {
            flag_add(&fl, &flag)?;
        }
    } else {
        for flag in flags.try_iter()? {
            flag_add(&fl, &flag?)?;
        }
    }
    let assoc = s.getattr(intern!(py, "stream_association"))?;
    // An exact int has a fixed truth value; other objects are asked each time.
    let sid_int = small_int(stream_id);
    let truthy = |o: &Bound<'_, PyAny>| -> PyResult<bool> {
        match sid_int {
            Some(v) => Ok(v != 0),
            None => o.is_truthy(),
        }
    };
    if !truthy(stream_id)? && assoc.eq(intern!(py, "has-stream"))? {
        return Err(invalid_data(py, format!("Stream ID must be non-zero for {}", s.get_type().name()?)));
    }
    if truthy(stream_id)? && assoc.eq(intern!(py, "no-stream"))? {
        return Err(invalid_data(
            py,
            format!("Stream ID must be zero for {} with stream_id={}", s.get_type().name()?, stream_id.str()?),
        ));
    }
    Ok(())
}

#[pyfunction]
fn parse_flags<'py>(s: &Bound<'py, PyAny>, flag_byte: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let py = s.py();
    let defined = s.getattr(intern!(py, "defined_flags"))?;
    let fl = s.getattr(intern!(py, "flags"))?;
    let fb = small_int(flag_byte);
    for item in defined.try_iter()? {
        let (name, bit) = unpack2(&item?)?;
        let hit = match (fb, small_int(&bit)) {
            (Some(a), Some(b)) => a & b != 0,
            _ => flag_byte.bitand(&bit)?.is_truthy()?,
        };
        if hit {
            flag_add(&fl, &name)?;
        }
    }
    Ok(fl)
}

/// What `cls(stream_id)` sets after the base constructor, for the frame
/// class at `kind` in FRAMES order (11 is ExtensionFrame).
fn set_defaults(s: &Bound<'_, PyAny>, kind: usize, typ: u8) -> PyResult<()> {
    let py = s.py();
    let zero = 0i64.into_pyobject(py)?.into_any();
    let empty = PyBytes::new(py, b"").into_any();
    let no = false.into_pyobject(py)?.to_owned().into_any();
    let names_values: &[(&Bound<'_, PyString>, &Bound<'_, PyAny>)] = match kind {
        0 => &[(intern!(py, "pad_length"), &zero), (intern!(py, "data"), &empty)],
        1 => &[
            (intern!(py, "depends_on"), &zero),
            (intern!(py, "stream_weight"), &zero),
            (intern!(py, "exclusive"), &no),
            (intern!(py, "pad_length"), &zero),
            (intern!(py, "data"), &empty),
        ],
        2 => &[
            (intern!(py, "depends_on"), &zero),
            (intern!(py, "stream_weight"), &zero),
            (intern!(py, "exclusive"), &no),
        ],
        3 => &[(intern!(py, "error_code"), &zero)],
        4 => {
            s.setattr(intern!(py, "settings"), PyDict::new(py))?;
            &[]
        }
        5 => &[
            (intern!(py, "pad_length"), &zero),
            (intern!(py, "promised_stream_id"), &zero),
            (intern!(py, "data"), &empty),
        ],
        6 => &[(intern!(py, "opaque_data"), &empty)],
        7 => &[
            (intern!(py, "last_stream_id"), &zero),
            (intern!(py, "error_code"), &zero),
            (intern!(py, "additional_data"), &empty),
        ],
        8 => &[(intern!(py, "window_increment"), &zero)],
        9 => &[(intern!(py, "data"), &empty)],
        10 => &[(intern!(py, "origin"), &empty), (intern!(py, "field"), &empty)],
        _ => {
            s.setattr(intern!(py, "type"), typ)?;
            &[(intern!(py, "flag_byte"), &zero), (intern!(py, "body"), &empty)]
        }
    };
    for (n, v) in names_values {
        s.setattr(*n, *v)?;
    }
    Ok(())
}

// ---- constructors
#[pyfunction]
fn frame_init(slf: &Bound<'_, PyAny>, stream_id: B, flags: B) -> PyResult<()> {
    base_init(slf.as_any(), stream_id, flags)
}

#[pyfunction]
fn data_init(slf: &Bound<'_, PyAny>, stream_id: B, data: B, pad_length: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "pad_length", pad_length);
    set!(s, "data", data);
    Ok(())
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn headers_init(
    slf: &Bound<'_, PyAny>,
    stream_id: B,
    data: B,
    pad_length: B,
    depends_on: B,
    stream_weight: B,
    exclusive: B,
    flags: B,
) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "depends_on", depends_on);
    set!(s, "stream_weight", stream_weight);
    set!(s, "exclusive", exclusive);
    set!(s, "pad_length", pad_length);
    set!(s, "data", data);
    Ok(())
}

#[pyfunction]
fn priority_init(
    slf: &Bound<'_, PyAny>,
    stream_id: B,
    depends_on: B,
    stream_weight: B,
    exclusive: B,
    flags: B,
) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "depends_on", depends_on);
    set!(s, "stream_weight", stream_weight);
    set!(s, "exclusive", exclusive);
    Ok(())
}

#[pyfunction]
fn rst_init(slf: &Bound<'_, PyAny>, stream_id: B, error_code: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "error_code", error_code);
    Ok(())
}

#[pyfunction]
fn settings_init(slf: &Bound<'_, PyAny>, stream_id: B, settings: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    base_init(s, stream_id, flags)?;
    if settings.is_truthy()? && flags.contains(intern!(py, "ACK"))? {
        return Err(invalid_data(py, "Settings must be empty if ACK flag is set.".to_string()));
    }
    if settings.is_truthy()? {
        set!(s, "settings", settings);
    } else {
        set!(s, "settings", PyDict::new(py));
    }
    Ok(())
}

#[pyfunction]
fn push_init(
    slf: &Bound<'_, PyAny>,
    stream_id: B,
    promised_stream_id: B,
    data: B,
    pad_length: B,
    flags: B,
) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "pad_length", pad_length);
    set!(s, "promised_stream_id", promised_stream_id);
    set!(s, "data", data);
    Ok(())
}

#[pyfunction]
fn ping_init(slf: &Bound<'_, PyAny>, stream_id: B, opaque_data: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "opaque_data", opaque_data);
    Ok(())
}

#[pyfunction]
fn goaway_init(
    slf: &Bound<'_, PyAny>,
    stream_id: B,
    last_stream_id: B,
    error_code: B,
    additional_data: B,
    flags: B,
) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "last_stream_id", last_stream_id);
    set!(s, "error_code", error_code);
    set!(s, "additional_data", additional_data);
    Ok(())
}

#[pyfunction]
fn window_init(slf: &Bound<'_, PyAny>, stream_id: B, window_increment: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "window_increment", window_increment);
    Ok(())
}

#[pyfunction]
fn cont_init(slf: &Bound<'_, PyAny>, stream_id: B, data: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "data", data);
    Ok(())
}

#[pyfunction]
fn altsvc_init(slf: &Bound<'_, PyAny>, stream_id: B, origin: B, field: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    base_init(s, stream_id, flags)?;
    if !origin.is_instance_of::<PyBytes>() {
        return Err(invalid_data(py, "AltSvc origin must be a bytestring.".to_string()));
    }
    if !field.is_instance_of::<PyBytes>() {
        return Err(invalid_data(py, "AltSvc field must be a bytestring.".to_string()));
    }
    set!(s, "origin", origin);
    set!(s, "field", field);
    Ok(())
}

#[pyfunction]
fn ext_init(slf: &Bound<'_, PyAny>, typ: B, stream_id: B, flag_byte: B, body: B, flags: B) -> PyResult<()> {
    let s = slf.as_any();
    base_init(s, stream_id, flags)?;
    set!(s, "type", typ);
    set!(s, "flag_byte", flag_byte);
    set!(s, "body", body);
    Ok(())
}

// ---- shared
#[pyfunction]
fn serialize<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let body = s.call_method0(intern!(py, "serialize_body"))?;
    let body_len = body.len()?;
    set!(s, "body_len", body_len);
    let defined = s.getattr(intern!(py, "defined_flags"))?;
    let fl = s.getattr(intern!(py, "flags"))?;
    let mut flags: i64 = 0;
    for item in defined.try_iter()? {
        let (name, bit) = unpack2(&item?)?;
        let hit = match name.downcast::<PyString>() {
            Ok(n) => flag_in(&fl, n)?,
            Err(_) => fl.contains(&name)?,
        };
        if hit {
            flags |= bit.extract::<i64>()?;
        }
    }
    let typ = s.getattr(intern!(py, "type"))?;
    let sid = and_mask(&s.getattr(intern!(py, "stream_id"))?, 0x7FFF_FFFF)?;
    let t = pack_u8(&typ)?;
    let f = pack_u8(&flags.into_pyobject(py)?.into_any())?;
    let sid = pack_u32(&sid)?;
    let header = make_header(((body_len >> 8) & 0xFFFF) as u16, (body_len & 0xFF) as u8, t, f, sid);
    header_plus(py, &header, &body)
}

#[pyfunction]
fn ext_serialize<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let flags = s.getattr(intern!(py, "flag_byte"))?;
    let bl = s.getattr(intern!(py, "body_len"))?;
    let hi = shr_mask(&bl, 8, 0xFFFF)?;
    let lo = and_mask(&bl, 0xFF)?;
    let typ = s.getattr(intern!(py, "type"))?;
    let sid = and_mask(&s.getattr(intern!(py, "stream_id"))?, 0x7FFF_FFFF)?;
    let header = make_header(pack_u16(&hi)?, pack_u8(&lo)?, pack_u8(&typ)?, pack_u8(&flags)?, pack_u32(&sid)?);
    header_plus(py, &header, &s.getattr(intern!(py, "body"))?)
}

#[pyfunction]
fn serialize_padding_data<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let py = slf.py();
    Ok(match padding_prefix(slf.as_any())? {
        Some(p) => to_bytes(py, &[p]),
        None => to_bytes(py, b""),
    })
}

#[pyfunction]
fn parse_padding_data(slf: &Bound<'_, PyAny>, data: B) -> PyResult<isize> {
    parse_padding(slf.as_any(), &Data::new(data)?)
}

#[pyfunction]
fn serialize_priority_data<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(to_bytes(slf.py(), &priority_bytes(slf.as_any())?))
}

#[pyfunction]
fn parse_priority_data(slf: &Bound<'_, PyAny>, data: B) -> PyResult<isize> {
    parse_priority(slf.as_any(), &Data::new(data)?)
}

#[pyfunction]
fn flow_controlled_length<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let mut padding_len = 0i64.into_pyobject(py)?.into_any();
    if flag_in(&s.getattr(intern!(py, "flags"))?, intern!(py, "PADDED"))? {
        padding_len = s.getattr(intern!(py, "pad_length"))?.add(1)?;
    }
    let dlen = s.getattr(intern!(py, "data"))?.len()?;
    dlen.into_pyobject(py)?.add(padding_len)
}

// ---- DATA
#[pyfunction]
fn data_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let pre = padding_prefix(s)?;
    let n = pad_count(s)?;
    let mut data = s.getattr(intern!(py, "data"))?;
    if data.is_instance_of::<PyMemoryView>() {
        data = data.call_method0(intern!(py, "tobytes"))?;
        set!(s, "data", &data);
    }
    let mut out = Vec::with_capacity(1 + n + 64);
    if let Some(p) = pre {
        out.push(p);
    }
    join_item(&data, 1, &mut out)?;
    out.resize(out.len() + n, 0);
    Ok(to_bytes(py, &out))
}

#[pyfunction]
fn data_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let p = parse_padding(s, &d)?;
    let len = d.len()?;
    let pad = s.getattr(intern!(py, "pad_length"))?;
    let stop = len_minus(len, &pad)?;
    set!(s, "data", d.tobytes(p, Some(stop))?);
    set!(s, "body_len", len);
    check_pad(&pad, len)
}

// ---- PRIORITY
#[pyfunction]
fn priority_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let len = d.len()?;
    if len > 5 {
        return Err(invalid_frame(py, format!("PRIORITY must have 5 byte body: actual length {len}.")));
    }
    parse_priority(s, &d)?;
    set!(s, "body_len", 5);
    Ok(())
}

// ---- RST_STREAM
#[pyfunction]
fn rst_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let v = pack_u32(&s.getattr(intern!(s.py(), "error_code"))?)?;
    Ok(to_bytes(s.py(), &v.to_be_bytes()))
}

#[pyfunction]
fn rst_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let len = d.len()?;
    if len != 4 {
        return Err(invalid_frame(py, format!("RST_STREAM must have 4 byte body: actual length {len}.")));
    }
    let Some(r) = d.raw_full(4)? else {
        return Err(invalid_frame(py, "Invalid RST_STREAM body".to_string()));
    };
    set!(s, "error_code", r.u32(0));
    set!(s, "body_len", 4);
    Ok(())
}

// ---- SETTINGS
#[pyfunction]
fn settings_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let settings = s.getattr(intern!(py, "settings"))?;
    let mut out = Vec::new();
    let mut push = |k: &Bound<'py, PyAny>, v: &Bound<'py, PyAny>| -> PyResult<()> {
        let km = and_mask(k, 0xFF)?;
        let a = pack_u16(&km)?;
        let b = pack_u32(v)?;
        out.extend_from_slice(&a.to_be_bytes());
        out.extend_from_slice(&b.to_be_bytes());
        Ok(())
    };
    if settings.is_exact_instance_of::<PyDict>() {
        for (k, v) in settings.downcast::<PyDict>()?.iter() {
            push(&k, &v)?;
        }
    } else {
        for item in settings.call_method0(intern!(py, "items"))?.try_iter()? {
            let (k, v) = unpack2(&item?)?;
            push(&k, &v)?;
        }
    }
    Ok(to_bytes(py, &out))
}

#[pyfunction]
fn settings_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    if flag_in(&s.getattr(intern!(py, "flags"))?, intern!(py, "ACK"))? {
        let len = d.len()?;
        if len > 0 {
            return Err(invalid_data(py, format!("SETTINGS ack frame must not have payload: got {len} bytes")));
        }
    }
    let mut body_len = 0isize;
    let len = d.len()?;
    let mut i = 0isize;
    while i < len {
        let Some(r) = d.raw(i, Some(i + 6), 6)? else {
            return Err(invalid_frame(py, "Invalid SETTINGS body".to_string()));
        };
        s.getattr(intern!(py, "settings"))?.set_item(r.u16(0), r.u32(2))?;
        body_len += 6;
        i += 6;
    }
    set!(s, "body_len", body_len);
    Ok(())
}

// ---- PUSH_PROMISE
#[pyfunction]
fn push_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let pre = padding_prefix(s)?;
    let n = pad_count(s)?;
    let psid = pack_u32(&s.getattr(intern!(py, "promised_stream_id"))?)?;
    let data = s.getattr(intern!(py, "data"))?;
    let mut out = Vec::with_capacity(5 + n + 64);
    if let Some(p) = pre {
        out.push(p);
    }
    out.extend_from_slice(&psid.to_be_bytes());
    join_item(&data, 2, &mut out)?;
    out.resize(out.len() + n, 0);
    Ok(to_bytes(py, &out))
}

#[pyfunction]
fn push_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let p = parse_padding(s, &d)?;
    let Some(r) = d.raw(p, Some(p + 4), 4)? else {
        return Err(invalid_frame(py, "Invalid PUSH_PROMISE body".to_string()));
    };
    let psid = r.u32(0);
    set!(s, "promised_stream_id", psid);
    let len = d.len()?;
    let pad = s.getattr(intern!(py, "pad_length"))?;
    let stop = len_minus(len, &pad)?;
    set!(s, "data", d.tobytes(p + 4, Some(stop))?);
    set!(s, "body_len", len);
    if psid == 0 || psid % 2 != 0 {
        return Err(invalid_data(py, format!("Invalid PUSH_PROMISE promised stream id: {psid}")));
    }
    check_pad(&pad, len)
}

// ---- PING
#[pyfunction]
fn ping_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let od = s.getattr(intern!(py, "opaque_data"))?;
    let n = od.len()?;
    if n > 8 {
        return Err(invalid_frame(py, format!("PING frame may not have more than 8 bytes of data, got {n}")));
    }
    if let Ok(b) = od.downcast::<PyBytes>() {
        if od.is_exact_instance_of::<PyBytes>() {
            let mut out = [0u8; 8];
            out[..n].copy_from_slice(b.as_bytes());
            return Ok(to_bytes(py, &out));
        }
    }
    let zeros = PyBytes::new(py, &[0u8; 8][..8 - n]);
    if let Ok(m) = od.getattr(intern!(py, "__iadd__")) {
        let r = m.call1((&zeros,))?;
        if !r.is(&py.NotImplemented()) {
            return Ok(r);
        }
    }
    // `data += ...` names the operator `+=` when no operand supports it.
    od.add(zeros).map_err(|e| {
        if e.is_instance_of::<PyTypeError>(py) {
            let msg = e.value(py).to_string();
            if let Some(rest) = msg.strip_prefix("unsupported operand type(s) for +:") {
                return PyTypeError::new_err(format!("unsupported operand type(s) for +=:{rest}"));
            }
        }
        e
    })
}

#[pyfunction]
fn ping_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let len = d.len()?;
    if len != 8 {
        return Err(invalid_frame(py, format!("PING frame must have 8 byte length: got {len}")));
    }
    set!(s, "opaque_data", d.tobytes_full()?);
    set!(s, "body_len", 8);
    Ok(())
}

// ---- GOAWAY
#[pyfunction]
fn goaway_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let lsid = and_mask(&s.getattr(intern!(py, "last_stream_id"))?, 0x7FFF_FFFF)?;
    let ec = s.getattr(intern!(py, "error_code"))?;
    let a = pack_u32(&lsid)?;
    let b = pack_u32(&ec)?;
    let mut head = [0u8; 8];
    head[..4].copy_from_slice(&a.to_be_bytes());
    head[4..].copy_from_slice(&b.to_be_bytes());
    let ad = s.getattr(intern!(py, "additional_data"))?;
    if let Ok(x) = ad.downcast::<PyBytes>() {
        let mut out = Vec::with_capacity(8 + x.as_bytes().len());
        out.extend_from_slice(&head);
        out.extend_from_slice(x.as_bytes());
        return Ok(to_bytes(py, &out));
    }
    PyBytes::new(py, &head).add(ad)
}

#[pyfunction]
fn goaway_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let Some(r) = d.raw(0, Some(8), 8)? else {
        return Err(invalid_frame(py, "Invalid GOAWAY body.".to_string()));
    };
    set!(s, "last_stream_id", r.u32(0));
    set!(s, "error_code", r.u32(4));
    let len = d.len()?;
    set!(s, "body_len", len);
    if len > 8 {
        set!(s, "additional_data", d.tobytes(8, None)?);
    }
    Ok(())
}

// ---- WINDOW_UPDATE
#[pyfunction]
fn window_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let v = and_mask(&s.getattr(intern!(s.py(), "window_increment"))?, 0x7FFF_FFFF)?;
    Ok(to_bytes(s.py(), &pack_u32(&v)?.to_be_bytes()))
}

#[pyfunction]
fn window_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let len = d.len()?;
    if len > 4 {
        return Err(invalid_frame(py, format!("WINDOW_UPDATE frame must have 4 byte length: got {len}")));
    }
    let Some(r) = d.raw_full(4)? else {
        return Err(invalid_frame(py, "Invalid WINDOW_UPDATE body".to_string()));
    };
    let v = r.u32(0);
    set!(s, "window_increment", v);
    if !(1..=0x7FFF_FFFF).contains(&v) {
        return Err(invalid_data(py, "WINDOW_UPDATE increment must be between 1 to 2^31-1".to_string()));
    }
    set!(s, "body_len", 4);
    Ok(())
}

// ---- HEADERS
#[pyfunction]
fn headers_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let pre = padding_prefix(s)?;
    let n = pad_count(s)?;
    let prio = if flag_in(&s.getattr(intern!(py, "flags"))?, intern!(py, "PRIORITY"))? {
        Some(priority_bytes(s)?)
    } else {
        None
    };
    let data = s.getattr(intern!(py, "data"))?;
    let mut out = Vec::with_capacity(6 + n + 64);
    if let Some(p) = pre {
        out.push(p);
    }
    if let Some(p) = prio {
        out.extend_from_slice(&p);
    }
    join_item(&data, 2, &mut out)?;
    out.resize(out.len() + n, 0);
    Ok(to_bytes(py, &out))
}

#[pyfunction]
fn headers_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d0 = Data::new(data)?;
    let p = parse_padding(s, &d0)?;
    let d = d0.sub(p)?;
    let q = if flag_in(&s.getattr(intern!(py, "flags"))?, intern!(py, "PRIORITY"))? {
        parse_priority(s, &d)?
    } else {
        0
    };
    let len = d.len()?;
    set!(s, "body_len", len);
    let pad = s.getattr(intern!(py, "pad_length"))?;
    let stop = len_minus(len, &pad)?;
    set!(s, "data", d.tobytes(q, Some(stop))?);
    check_pad(&pad, len)
}

// ---- CONTINUATION
#[pyfunction]
fn cont_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    slf.as_any().getattr(intern!(slf.py(), "data"))
}

#[pyfunction]
fn cont_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let d = Data::new(data)?;
    set!(s, "data", d.tobytes_full()?);
    set!(s, "body_len", d.len()?);
    Ok(())
}

// ---- ALTSVC
#[pyfunction]
fn altsvc_serialize_body<'py>(slf: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let s = slf.as_any();
    let py = s.py();
    let origin = s.getattr(intern!(py, "origin"))?;
    let olen = pack_u16(&origin.len()?.into_pyobject(py)?.into_any())?;
    let field = s.getattr(intern!(py, "field"))?;
    let mut out = Vec::new();
    out.extend_from_slice(&olen.to_be_bytes());
    join_item(&origin, 1, &mut out)?;
    join_item(&field, 2, &mut out)?;
    Ok(to_bytes(py, &out))
}

#[pyfunction]
fn altsvc_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let py = s.py();
    let d = Data::new(data)?;
    let Some(r) = d.raw(0, Some(2), 2)? else {
        return Err(invalid_frame(py, "Invalid ALTSVC frame body.".to_string()));
    };
    let olen = r.u16(0) as isize;
    let origin = d.tobytes(2, Some(2 + olen))?;
    set!(s, "origin", &origin);
    if origin.len()? as isize != olen {
        return Err(invalid_frame(py, "Invalid ALTSVC frame body.".to_string()));
    }
    set!(s, "field", d.tobytes(2 + olen, None)?);
    set!(s, "body_len", d.len()?);
    Ok(())
}

// ---- extension
#[pyfunction]
fn ext_parse_body(slf: &Bound<'_, PyAny>, data: B) -> PyResult<()> {
    let s = slf.as_any();
    let d = Data::new(data)?;
    set!(s, "body", d.tobytes_full()?);
    set!(s, "body_len", d.len()?);
    Ok(())
}

#[pyfunction]
#[pyo3(signature = (header, strict=None))]
fn parse_frame_header<'py>(
    py: Python<'py>,
    header: &Bound<'py, PyAny>,
    strict: Option<&Bound<'py, PyAny>>,
) -> PyResult<(Bound<'py, PyAny>, u32)> {
    let Some(Raw { buf: raw }) = struct_view(header, 9)? else {
        return Err(invalid_frame(py, "Invalid frame header".to_string()));
    };
    let length = ((raw[0] as u32) << 16) | ((raw[1] as u32) << 8) | raw[2] as u32;
    let typ = raw[3];
    let flags = raw[4];
    let sid = u32::from_be_bytes([raw[5], raw[6], raw[7], raw[8]]) & 0x7FFF_FFFF;
    let state = st(py);
    let cls = match state.frames.bind(py).get_item(typ)? {
        Some(cls) => cls,
        None => {
            if let Some(s) = strict {
                if s.is_truthy()? {
                    let e = state.unknown_frame.bind(py).call1((typ, length))?;
                    return Err(PyErr::from_value(e));
                }
            }
            state.ext_cls.bind(py).clone().into_any()
        }
    };
    let flags_obj = flags.into_pyobject(py)?.into_any();
    let kind = if cls.is(state.ext_cls.bind(py)) {
        Some(11)
    } else {
        state.classes.iter().position(|c| cls.is(c.bind(py)))
    };
    let frame = match kind {
        Some(kind) => {
            // Same steps as the constructor with default arguments.
            let frame = state.frame_new.bind(py).call1((&cls,))?;
            base_init(&frame, &sid.into_pyobject(py)?.into_any(), &PyTuple::empty(py).into_any())?;
            set_defaults(&frame, kind, typ)?;
            if kind == 11 {
                frame.setattr(intern!(py, "flag_byte"), &flags_obj)?;
            } else {
                parse_flags(&frame, &flags_obj)?;
            }
            frame
        }
        None => {
            let frame = if cls.is(state.ext_cls.bind(py)) { cls.call1((typ, sid))? } else { cls.call1((sid,))? };
            frame.call_method1(intern!(py, "parse_flags"), (&flags_obj,))?;
            frame
        }
    };
    Ok((frame, length))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn init(
    py: Python<'_>,
    flags_cls: Bound<'_, PyType>,
    invalid_data: Bound<'_, PyType>,
    invalid_frame: Bound<'_, PyType>,
    invalid_padding: Bound<'_, PyType>,
    unknown_frame: Bound<'_, PyType>,
    struct_error: Bound<'_, PyType>,
    unpack: Bound<'_, PyAny>,
    frames: Bound<'_, PyDict>,
    ext_cls: Bound<'_, PyType>,
    flag_cls: Bound<'_, PyType>,
    classes: Vec<Bound<'_, PyType>>,
) -> PyResult<()> {
    // object.__new__: no class of the package defines its own.
    let frame_new = ext_cls.getattr(intern!(py, "__new__"))?.unbind();
    let classes = classes.into_iter().map(|c| c.unbind()).collect();
    let _ = STATE.set(
        py,
        State {
            flags_cls: flags_cls.unbind(),
            invalid_data: invalid_data.unbind(),
            invalid_frame: invalid_frame.unbind(),
            invalid_padding: invalid_padding.unbind(),
            unknown_frame: unknown_frame.unbind(),
            struct_error: struct_error.unbind(),
            unpack: unpack.unbind(),
            frames: frames.unbind(),
            ext_cls: ext_cls.unbind(),
            flag_cls: flag_cls.unbind(),
            classes,
            frame_new,
        },
    );
    Ok(())
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    macro_rules! add {
        ($($f:ident),* $(,)?) => { $( m.add_function(wrap_pyfunction!($f, m)?)?; )* };
    }
    add!(
        flags_init, flags_add, parse_flags, frame_init, data_init, headers_init, priority_init, rst_init,
        settings_init, push_init, ping_init, goaway_init, window_init, cont_init, altsvc_init, ext_init,
        serialize, ext_serialize, serialize_padding_data, parse_padding_data, serialize_priority_data,
        parse_priority_data, flow_controlled_length, data_serialize_body, data_parse_body,
        priority_parse_body, rst_serialize_body, rst_parse_body, settings_serialize_body,
        settings_parse_body, push_serialize_body, push_parse_body, ping_serialize_body, ping_parse_body,
        goaway_serialize_body, goaway_parse_body, window_serialize_body, window_parse_body,
        headers_serialize_body, headers_parse_body, cont_serialize_body, cont_parse_body,
        altsvc_serialize_body, altsvc_parse_body, ext_parse_body, parse_frame_header, init,
    );
    Ok(())
}
