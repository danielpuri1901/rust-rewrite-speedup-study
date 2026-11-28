#![forbid(unsafe_code)]
#![allow(non_snake_case)]
//! Rust core of the h11 port: receive buffer, readers, writers and header handling.

use std::borrow::Cow;

use pyo3::exceptions::{PyAssertionError, PyTypeError, PyValueError};
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::sync::GILOnceCell;
use pyo3::types::{PyByteArray, PyBytes, PyDict, PyInt, PyList, PyString, PyTuple};

// Python objects handed in by the Python layer at import time.
static HEADERS: GILOnceCell<PyObject> = GILOnceCell::new();
static LPE: GILOnceCell<PyObject> = GILOnceCell::new();
static RPE: GILOnceCell<PyObject> = GILOnceCell::new();
static REQUEST: GILOnceCell<PyObject> = GILOnceCell::new();
static INFO: GILOnceCell<PyObject> = GILOnceCell::new();
static RESPONSE: GILOnceCell<PyObject> = GILOnceCell::new();
static DATA: GILOnceCell<PyObject> = GILOnceCell::new();
static EOM: GILOnceCell<PyObject> = GILOnceCell::new();

#[pyfunction]
#[pyo3(signature = (**kw))]
fn init(py: Python<'_>, kw: Option<&Bound<'_, PyDict>>) -> PyResult<()> {
    if let Some(kw) = kw {
        for (k, v) in kw.iter() {
            let k: String = k.extract()?;
            let cell = match k.as_str() {
                "Headers" => &HEADERS,
                "LocalProtocolError" => &LPE,
                "RemoteProtocolError" => &RPE,
                "Request" => &REQUEST,
                "InformationalResponse" => &INFO,
                "Response" => &RESPONSE,
                "Data" => &DATA,
                "EndOfMessage" => &EOM,
                _ => return Err(PyValueError::new_err(k)),
            };
            let _ = cell.set(py, v.unbind());
        }
    }
    Ok(())
}

fn get<'py>(py: Python<'py>, cell: &'static GILOnceCell<PyObject>) -> &'py Bound<'py, PyAny> {
    cell.get(py).expect("h11._core used before registration").bind(py)
}

fn make_err(py: Python<'_>, cell: &'static GILOnceCell<PyObject>, msg: String, hint: Option<i64>) -> PyErr {
    let cls = get(py, cell);
    let r = match hint {
        Some(h) => cls.call1((msg, h)),
        None => cls.call1((msg,)),
    };
    match r {
        Ok(v) => PyErr::from_value(v),
        Err(e) => e,
    }
}

fn lpe(py: Python<'_>, msg: impl Into<String>) -> PyErr {
    make_err(py, &LPE, msg.into(), None)
}

fn bytes_repr(py: Python<'_>, b: &[u8]) -> String {
    PyBytes::new(py, b).repr().map(|r| r.to_string()).unwrap_or_default()
}

fn bytearray_repr(py: Python<'_>, b: &[u8]) -> String {
    PyByteArray::new(py, b).repr().map(|r| r.to_string()).unwrap_or_default()
}

// ---------------------------------------------------------------- byte classes

fn is_tchar(c: u8) -> bool {
    c.is_ascii_alphanumeric() || b"!#$%&'*+-.^_`|~".contains(&c)
}

fn is_vchar(c: u8) -> bool {
    (0x21..=0x7e).contains(&c)
}

// [^\x00\s] for a bytes pattern
fn is_field_vchar(c: u8) -> bool {
    !matches!(c, 0 | b' ' | b'\t' | b'\n' | b'\r' | 0x0b | 0x0c)
}

fn is_ws(c: u8) -> bool {
    matches!(c, b' ' | b'\t' | b'\n' | b'\r' | 0x0b | 0x0c)
}

fn is_token(b: &[u8]) -> bool {
    !b.is_empty() && b.iter().all(|&c| is_tchar(c))
}

fn strip_ws(b: &[u8]) -> &[u8] {
    let mut s = 0;
    let mut e = b.len();
    while s < e && is_ws(b[s]) {
        s += 1;
    }
    while e > s && is_ws(b[e - 1]) {
        e -= 1;
    }
    &b[s..e]
}

// fullmatch of `(field_content)?`
fn is_field_value(b: &[u8]) -> bool {
    if b.is_empty() {
        return true;
    }
    if !is_field_vchar(b[0]) || !is_field_vchar(b[b.len() - 1]) {
        return false;
    }
    b.iter().all(|&c| c == b' ' || c == b'\t' || is_field_vchar(c))
}

fn title(b: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(b.len());
    let mut prev_cased = false;
    for &c in b {
        if c.is_ascii_alphabetic() {
            out.push(if prev_cased { c.to_ascii_lowercase() } else { c.to_ascii_uppercase() });
            prev_cased = true;
        } else {
            out.push(c);
            prev_cased = false;
        }
    }
    out
}

// ---------------------------------------------------------------- headers

fn bytesify<'py>(py: Python<'py>, s: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    if s.is_exact_instance_of::<PyBytes>() {
        return Ok(s.downcast::<PyBytes>()?.clone());
    }
    let mut s = s.clone();
    if s.is_instance_of::<PyString>() {
        s = s.call_method1(intern!(py, "encode"), ("ascii",))?;
    }
    if s.is_instance_of::<PyInt>() {
        return Err(PyTypeError::new_err("expected bytes-like object, not int"));
    }
    Ok(py.get_type::<PyBytes>().call1((s,))?.downcast_into::<PyBytes>()?)
}

struct Normalizer {
    seen_cl: Option<Vec<u8>>,
    saw_te: bool,
    out: Vec<PyObject>,
}

fn header_row(py: Python<'_>, raw: &[u8], name: &[u8], value: &[u8]) -> PyResult<PyObject> {
    Ok(PyTuple::new(py, [PyBytes::new(py, raw), PyBytes::new(py, name), PyBytes::new(py, value)])?
        .into_any()
        .unbind())
}

impl Normalizer {
    fn new() -> Self {
        Normalizer { seen_cl: None, saw_te: false, out: Vec::new() }
    }

    fn push(&mut self, py: Python<'_>, raw: &[u8], value: &[u8]) -> PyResult<()> {
        let name = raw.to_ascii_lowercase();
        if name == b"content-length" {
            let mut lengths: Vec<&[u8]> = Vec::new();
            for piece in value.split(|&c| c == b',') {
                let p = strip_ws(piece);
                if !lengths.contains(&p) {
                    lengths.push(p);
                }
            }
            if lengths.len() != 1 {
                return Err(lpe(py, "conflicting Content-Length headers"));
            }
            let v = lengths[0];
            if v.is_empty() || !v.iter().all(|c| c.is_ascii_digit()) || v.len() > 20 {
                return Err(lpe(py, "bad Content-Length"));
            }
            match &self.seen_cl {
                None => {
                    self.seen_cl = Some(v.to_vec());
                    self.out.push(header_row(py, raw, &name, v)?);
                }
                Some(seen) => {
                    if seen.as_slice() != v {
                        return Err(lpe(py, "conflicting Content-Length headers"));
                    }
                }
            }
        } else if name == b"transfer-encoding" {
            if self.saw_te {
                return Err(make_err(py, &LPE, "multiple Transfer-Encoding headers".into(), Some(501)));
            }
            let v = value.to_ascii_lowercase();
            if v != b"chunked" {
                return Err(make_err(py, &LPE, "Only Transfer-Encoding: chunked is supported".into(), Some(501)));
            }
            self.saw_te = true;
            self.out.push(header_row(py, raw, &name, &v)?);
        } else {
            self.out.push(header_row(py, raw, &name, value)?);
        }
        Ok(())
    }

    fn finish<'py>(self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        let list = PyList::new(py, self.out.iter().map(|o| o.bind(py)))?;
        get(py, &HEADERS).call1((list,))
    }
}

fn unpack2<'py>(item: &Bound<'py, PyAny>) -> PyResult<(Bound<'py, PyAny>, Bound<'py, PyAny>)> {
    if let Ok(t) = item.downcast::<PyTuple>() {
        if t.len() == 2 {
            return Ok((t.get_item(0)?, t.get_item(1)?));
        }
    }
    let it = match item.try_iter() {
        Ok(it) => it,
        Err(_) => {
            return Err(PyTypeError::new_err(format!(
                "cannot unpack non-iterable {} object",
                item.get_type().name()?
            )))
        }
    };
    let mut got: Vec<Bound<'py, PyAny>> = Vec::new();
    for x in it {
        got.push(x?);
        if got.len() > 2 {
            return Err(PyValueError::new_err("too many values to unpack (expected 2)"));
        }
    }
    if got.len() < 2 {
        return Err(PyValueError::new_err(format!(
            "not enough values to unpack (expected 2, got {})",
            got.len()
        )));
    }
    let b = got.pop().unwrap();
    let a = got.pop().unwrap();
    Ok((a, b))
}

fn normalize_pairs<'py>(
    py: Python<'py>,
    pairs: impl Iterator<Item = PyResult<(Bound<'py, PyAny>, Bound<'py, PyAny>)>>,
    parsed: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let mut n = Normalizer::new();
    for pair in pairs {
        let (name, value) = pair?;
        let (name, value) = if !parsed {
            let name = bytesify(py, &name)?;
            let value = bytesify(py, &value)?;
            if !is_token(name.as_bytes()) {
                return Err(lpe(py, format!("Illegal header name {}", bytes_repr(py, name.as_bytes()))));
            }
            if !is_field_value(value.as_bytes()) {
                return Err(lpe(py, format!("Illegal header value {}", bytes_repr(py, value.as_bytes()))));
            }
            (name, value)
        } else {
            let name = name.downcast_into::<PyBytes>().map_err(|_| PyAssertionError::new_err(()))?;
            let value = value.downcast_into::<PyBytes>().map_err(|_| PyAssertionError::new_err(()))?;
            (name, value)
        };
        n.push(py, name.as_bytes(), value.as_bytes())?;
    }
    n.finish(py)
}

#[pyfunction]
#[pyo3(signature = (headers, _parsed = None))]
fn normalize_and_validate<'py>(
    py: Python<'py>,
    headers: &Bound<'py, PyAny>,
    _parsed: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let parsed = match _parsed {
        Some(p) => p.is_truthy()?,
        None => false,
    };
    let it = headers.try_iter()?;
    normalize_pairs(py, it.map(|item| item.and_then(|i| unpack2(&i))), parsed)
}

fn comma_values(py: Python<'_>, headers: &Bound<'_, PyAny>, name: &[u8]) -> PyResult<Vec<Vec<u8>>> {
    let items = headers.getattr(intern!(py, "_full_items"))?;
    let mut out = Vec::new();
    // Fast path: the list of 3-tuples that Headers always holds.
    if let Ok(list) = items.downcast::<PyList>() {
        let mut ok = true;
        let mut fast = Vec::new();
        for t in list.iter() {
            let Ok(t) = t.downcast_into::<PyTuple>() else { ok = false; break };
            if t.len() != 3 {
                ok = false;
                break;
            }
            let n = t.get_borrowed_item(1)?;
            let Ok(nb) = n.downcast::<PyBytes>() else { continue };
            if nb.as_bytes() == name {
                let v = t.get_borrowed_item(2)?;
                let Ok(vb) = v.downcast::<PyBytes>() else { ok = false; break };
                let lower = vb.as_bytes().to_ascii_lowercase();
                for piece in lower.split(|&c| c == b',') {
                    let p = strip_ws(piece);
                    if !p.is_empty() {
                        fast.push(p.to_vec());
                    }
                }
            }
        }
        if ok {
            return Ok(fast);
        }
    }
    for t in items.try_iter()? {
        let t = t?;
        let found_name = t.get_item(1)?;
        let found_name = match found_name.downcast::<PyBytes>() {
            Ok(b) => b.clone(),
            Err(_) => continue,
        };
        if found_name.as_bytes() == name {
            let v = t.get_item(2)?;
            let v = v.downcast::<PyBytes>()?;
            let lower = v.as_bytes().to_ascii_lowercase();
            for piece in lower.split(|&c| c == b',') {
                let p = strip_ws(piece);
                if !p.is_empty() {
                    out.push(p.to_vec());
                }
            }
        }
    }
    Ok(out)
}

#[pyfunction]
fn get_comma_header<'py>(py: Python<'py>, headers: &Bound<'py, PyAny>, name: &[u8]) -> PyResult<Bound<'py, PyList>> {
    let vals = comma_values(py, headers, name)?;
    PyList::new(py, vals.iter().map(|v| PyBytes::new(py, v)))
}

#[pyfunction]
fn set_comma_header<'py>(
    py: Python<'py>,
    headers: &Bound<'py, PyAny>,
    name: &[u8],
    new_values: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let items = headers.getattr(intern!(py, "_full_items"))?;
    let mut pairs: Vec<(Bound<'py, PyAny>, Bound<'py, PyAny>)> = Vec::new();
    for t in items.try_iter()? {
        let t = t?;
        let found_name = t.get_item(1)?;
        let same = match found_name.downcast::<PyBytes>() {
            Ok(b) => b.as_bytes() == name,
            Err(_) => false,
        };
        if !same {
            pairs.push((t.get_item(0)?, t.get_item(2)?));
        }
    }
    let titled = PyBytes::new(py, &title(name)).into_any();
    for v in new_values.try_iter()? {
        pairs.push((titled.clone(), v?));
    }
    normalize_pairs(py, pairs.into_iter().map(Ok), false)
}

fn version_lt_11(py: Python<'_>, obj: &Bound<'_, PyAny>) -> PyResult<bool> {
    let v = obj.getattr(intern!(py, "http_version"))?;
    v.lt(PyBytes::new(py, b"1.1"))
}

#[pyfunction]
fn has_expect_100_continue(py: Python<'_>, request: &Bound<'_, PyAny>) -> PyResult<bool> {
    if version_lt_11(py, request)? {
        return Ok(false);
    }
    let headers = request.getattr(intern!(py, "headers"))?;
    Ok(comma_values(py, &headers, b"expect")?.iter().any(|v| v == b"100-continue"))
}

// ---------------------------------------------------------------- receive buffer

#[pyclass(module = "h11._receivebuffer")]
struct ReceiveBuffer {
    data: Vec<u8>,
    start: usize,
    next_line_search: usize,
    multiple_lines_search: usize,
}

impl ReceiveBuffer {
    fn buf(&self) -> &[u8] {
        &self.data[self.start..]
    }

    fn advance(&mut self, count: usize) {
        self.start += count;
        self.next_line_search = 0;
        self.multiple_lines_search = 0;
        if self.start == self.data.len() {
            self.data.clear();
            self.start = 0;
        } else if self.start > 65536 && self.start * 2 > self.data.len() {
            self.data.drain(..self.start);
            self.start = 0;
        }
    }

    fn take_vec(&mut self, count: usize) -> Vec<u8> {
        let out = self.buf()[..count].to_vec();
        self.advance(count);
        out
    }

    fn clamp(&self, count: isize) -> usize {
        let len = self.buf().len() as isize;
        let n = if count < 0 { (len + count).max(0) } else { count.min(len) };
        n as usize
    }

    fn at_most<'py>(&mut self, py: Python<'py>, count: usize) -> Option<Bound<'py, PyByteArray>> {
        let n = count.min(self.buf().len());
        if n == 0 {
            return None;
        }
        let out = PyByteArray::new(py, &self.buf()[..n]);
        self.advance(n);
        Some(out)
    }

    fn next_line_raw(&mut self) -> Option<Vec<u8>> {
        let start = self.next_line_search.saturating_sub(1);
        let b = self.buf();
        let found = if start < b.len() {
            b[start..].windows(2).position(|w| w == b"\r\n").map(|p| p + start)
        } else {
            None
        };
        match found {
            None => {
                self.next_line_search = b.len();
                None
            }
            Some(p) => Some(self.take_vec(p + 2)),
        }
    }

    // Everything up to the first blank line, as the region and the line ranges in it.
    fn lines_raw(&mut self) -> Option<(Vec<u8>, Vec<(usize, usize)>)> {
        let b = self.buf();
        if b.first() == Some(&b'\n') {
            self.advance(1);
            return Some((Vec::new(), Vec::new()));
        }
        if b.len() >= 2 && &b[..2] == b"\r\n" {
            self.advance(2);
            return Some((Vec::new(), Vec::new()));
        }
        let mut end = None;
        let mut p = self.multiple_lines_search;
        while p < b.len() {
            match b[p..].iter().position(|&c| c == b'\n') {
                None => break,
                Some(off) => {
                    let q = p + off;
                    if q + 1 < b.len() && b[q + 1] == b'\n' {
                        end = Some(q + 2);
                        break;
                    }
                    if q + 2 < b.len() && b[q + 1] == b'\r' && b[q + 2] == b'\n' {
                        end = Some(q + 3);
                        break;
                    }
                    p = q + 1;
                }
            }
        }
        let end = match end {
            None => {
                self.multiple_lines_search = b.len().saturating_sub(2);
                return None;
            }
            Some(e) => e,
        };
        let out = self.take_vec(end);
        let mut ranges = Vec::new();
        let mut s = 0;
        for (i, &c) in out.iter().enumerate() {
            if c == b'\n' {
                let e = if i > s && out[i - 1] == b'\r' { i - 1 } else { i };
                ranges.push((s, e));
                s = i + 1;
            }
        }
        // split() leaves a final empty piece; it and the blank line are dropped
        ranges.pop();
        Some((out, ranges))
    }
}

#[pymethods]
impl ReceiveBuffer {
    #[new]
    fn new() -> Self {
        ReceiveBuffer { data: Vec::new(), start: 0, next_line_search: 0, multiple_lines_search: 0 }
    }

    fn __iadd__(&mut self, py: Python<'_>, other: &Bound<'_, PyAny>) -> PyResult<()> {
        if let Ok(b) = other.downcast::<PyBytes>() {
            self.data.extend_from_slice(b.as_bytes());
        } else if let Ok(b) = other.downcast::<PyByteArray>() {
            self.data.extend_from_slice(&b.to_vec());
        } else if other.is_instance_of::<pyo3::types::PyMemoryView>() {
            let b = py.get_type::<PyBytes>().call1((other,))?;
            self.data.extend_from_slice(b.downcast::<PyBytes>()?.as_bytes());
        } else {
            return Err(PyTypeError::new_err(format!(
                "can't concat {} to bytearray",
                other.get_type().name()?
            )));
        }
        Ok(())
    }

    fn __bool__(&self) -> bool {
        !self.buf().is_empty()
    }

    fn __len__(&self) -> usize {
        self.buf().len()
    }

    fn __bytes__<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, self.buf())
    }

    fn maybe_extract_at_most<'py>(&mut self, py: Python<'py>, count: isize) -> Option<Bound<'py, PyByteArray>> {
        let n = self.clamp(count);
        self.at_most(py, n)
    }

    fn maybe_extract_next_line<'py>(&mut self, py: Python<'py>) -> Option<Bound<'py, PyByteArray>> {
        self.next_line_raw().map(|v| PyByteArray::new(py, &v))
    }

    fn maybe_extract_lines<'py>(&mut self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyList>>> {
        match self.lines_raw() {
            None => Ok(None),
            Some((out, ranges)) => Ok(Some(PyList::new(
                py,
                ranges.iter().map(|&(s, e)| PyByteArray::new(py, &out[s..e])),
            )?)),
        }
    }

    fn is_next_line_obviously_invalid_request_line(&self) -> bool {
        match self.buf().first() {
            Some(&c) => c < 0x21,
            None => false,
        }
    }
}

// ---------------------------------------------------------------- readers

// Returns the colon index and the value range of a valid header line.
fn parse_header_line(py: Python<'_>, line: &[u8]) -> PyResult<(usize, usize, usize)> {
    let bad = || lpe(py, format!("illegal header line: {}", bytearray_repr(py, line)));
    let colon = line.iter().position(|&c| c == b':').ok_or_else(bad)?;
    if !is_token(&line[..colon]) {
        return Err(bad());
    }
    let mut vs = colon + 1;
    let mut ve = line.len();
    while vs < ve && (line[vs] == b' ' || line[vs] == b'\t') {
        vs += 1;
    }
    while ve > vs && (line[ve - 1] == b' ' || line[ve - 1] == b'\t') {
        ve -= 1;
    }
    if !is_field_value(&line[vs..ve]) {
        return Err(bad());
    }
    Ok((colon, vs, ve))
}

fn decode_header_lines<'a>(
    py: Python<'_>,
    lines: impl Iterator<Item = &'a [u8]>,
    n: &mut Normalizer,
) -> PyResult<()> {
    // All lines are decoded before any is normalized, as in the original
    // (the header list is built before the event constructor runs).
    let mut pairs: Vec<(Cow<'a, [u8]>, usize, usize, usize)> = Vec::new();
    let mut last: Option<Cow<'a, [u8]>> = None;
    for line in lines {
        let ws = line.iter().take_while(|&&c| c == b' ' || c == b'\t').count();
        if ws > 0 {
            match last.as_mut() {
                None => return Err(lpe(py, "continuation line at start of headers")),
                Some(l) => {
                    let v = l.to_mut();
                    v.push(b' ');
                    v.extend_from_slice(&line[ws..]);
                }
            }
        } else {
            if let Some(l) = last.take() {
                let (c, vs, ve) = parse_header_line(py, &l)?;
                pairs.push((l, c, vs, ve));
            }
            last = Some(Cow::Borrowed(line));
        }
    }
    if let Some(l) = last {
        let (c, vs, ve) = parse_header_line(py, &l)?;
        pairs.push((l, c, vs, ve));
    }
    for (l, c, vs, ve) in pairs.iter() {
        n.push(py, &l[..*c], &l[*vs..*ve])?;
    }
    Ok(())
}

fn is_http_version(b: &[u8]) -> bool {
    b.len() == 8 && &b[..5] == b"HTTP/" && b[5].is_ascii_digit() && b[6] == b'.' && b[7].is_ascii_digit()
}

fn parse_request_line(line: &[u8]) -> Option<(&[u8], &[u8], &[u8])> {
    let sp1 = line.iter().position(|&c| c == b' ')?;
    let method = &line[..sp1];
    let rest = &line[sp1 + 1..];
    let sp2 = rest.iter().position(|&c| c == b' ')?;
    let target = &rest[..sp2];
    let version = &rest[sp2 + 1..];
    if !is_token(method) || target.is_empty() || !target.iter().all(|&c| is_vchar(c)) || !is_http_version(version) {
        return None;
    }
    Some((method, target, &version[5..]))
}

fn parse_status_line(line: &[u8]) -> Option<(&[u8], u16, &[u8])> {
    if line.len() < 12 || !is_http_version(&line[..8]) || line[8] != b' ' {
        return None;
    }
    let code = &line[9..12];
    if !code.iter().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let status = code.iter().fold(0u16, |a, &c| a * 10 + (c - b'0') as u16);
    let reason: &[u8] = if line.len() == 12 {
        b""
    } else {
        if line[12] != b' ' {
            return None;
        }
        let r = &line[13..];
        if !r.iter().all(|&c| c == b' ' || c == b'\t' || is_field_vchar(c)) {
            return None;
        }
        r
    };
    Some((&line[5..8], status, reason))
}

fn obviously_invalid(py: Python<'_>, buf: &ReceiveBuffer) -> PyResult<()> {
    if let Some(&c) = buf.buf().first() {
        if c < 0x21 {
            return Err(lpe(py, "illegal request line"));
        }
    }
    Ok(())
}

#[pyfunction]
fn maybe_read_from_IDLE_client<'py>(py: Python<'py>, buf: &Bound<'py, ReceiveBuffer>) -> PyResult<Option<Bound<'py, PyAny>>> {
    let mut b = buf.borrow_mut();
    let (out, ranges) = match b.lines_raw() {
        None => {
            obviously_invalid(py, &b)?;
            return Ok(None);
        }
        Some(x) => x,
    };
    drop(b);
    if ranges.is_empty() {
        return Err(lpe(py, "no request line received"));
    }
    let first = &out[ranges[0].0..ranges[0].1];
    let (method, target, version) = parse_request_line(first)
        .ok_or_else(|| lpe(py, format!("illegal request line: {}", bytearray_repr(py, first))))?;
    let mut n = Normalizer::new();
    decode_header_lines(py, ranges[1..].iter().map(|&(s, e)| &out[s..e]), &mut n)?;
    let headers = n.finish(py)?;
    let obj = new_obj(py, get(py, &REQUEST))?;
    let yes = pyo3::types::PyBool::new(py, true);
    init_request(
        py,
        &obj,
        PyBytes::new(py, method).as_any(),
        &headers,
        PyBytes::new(py, target).as_any(),
        PyBytes::new(py, version).as_any(),
        yes.as_any(),
    )?;
    Ok(Some(obj))
}

#[pyfunction]
fn maybe_read_from_SEND_RESPONSE_server<'py>(
    py: Python<'py>,
    buf: &Bound<'py, ReceiveBuffer>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let mut b = buf.borrow_mut();
    let (out, ranges) = match b.lines_raw() {
        None => {
            obviously_invalid(py, &b)?;
            return Ok(None);
        }
        Some(x) => x,
    };
    drop(b);
    if ranges.is_empty() {
        return Err(lpe(py, "no response line received"));
    }
    let first = &out[ranges[0].0..ranges[0].1];
    let (version, status, reason) = parse_status_line(first)
        .ok_or_else(|| lpe(py, format!("illegal status line: {}", bytearray_repr(py, first))))?;
    let mut n = Normalizer::new();
    decode_header_lines(py, ranges[1..].iter().map(|&(s, e)| &out[s..e]), &mut n)?;
    let headers = n.finish(py)?;
    let cls = if status < 200 { get(py, &INFO) } else { get(py, &RESPONSE) };
    let obj = new_obj(py, cls)?;
    let yes = pyo3::types::PyBool::new(py, true);
    init_response(
        py,
        &obj,
        &headers,
        status.into_pyobject(py)?.as_any(),
        PyBytes::new(py, version).as_any(),
        PyBytes::new(py, reason).as_any(),
        yes.as_any(),
    )?;
    obj.call_method0(intern!(py, "__post_init__"))?;
    Ok(Some(obj))
}

#[pyfunction]
fn expect_nothing(py: Python<'_>, buf: &Bound<'_, ReceiveBuffer>) -> PyResult<()> {
    if !buf.borrow().buf().is_empty() {
        return Err(lpe(py, "Got data when expecting EOF"));
    }
    Ok(())
}

static OBJ_NEW: GILOnceCell<PyObject> = GILOnceCell::new();

// object.__new__(cls): the event __init__ methods only forward to the init_* functions,
// so the readers build events directly.
fn new_obj<'py>(py: Python<'py>, cls: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let new = OBJ_NEW.get_or_try_init(py, || -> PyResult<PyObject> {
        Ok(py.get_type::<PyAny>().getattr("__new__")?.unbind())
    })?;
    new.bind(py).call1((cls,))
}

fn new_data<'py>(py: Python<'py>, data: Bound<'py, PyByteArray>, start: bool, end: bool) -> PyResult<Bound<'py, PyAny>> {
    let obj = new_obj(py, get(py, &DATA))?;
    set_field(py, &obj, intern!(py, "data"), data.as_any())?;
    set_field(py, &obj, intern!(py, "chunk_start"), pyo3::types::PyBool::new(py, start).as_any())?;
    set_field(py, &obj, intern!(py, "chunk_end"), pyo3::types::PyBool::new(py, end).as_any())?;
    Ok(obj)
}

fn new_eom<'py>(py: Python<'py>, headers: Option<Bound<'py, PyAny>>) -> PyResult<Bound<'py, PyAny>> {
    let obj = new_obj(py, get(py, &EOM))?;
    let h = match headers {
        None => get(py, &HEADERS).call1((PyList::empty(py),))?,
        Some(h) => h,
    };
    set_field(py, &obj, intern!(py, "headers"), &h)?;
    Ok(obj)
}

#[pyclass(module = "h11._readers")]
struct ContentLengthReader {
    length: i128,
    remaining: i128,
}

#[pymethods]
impl ContentLengthReader {
    #[new]
    fn new(length: i128) -> Self {
        ContentLengthReader { length, remaining: length }
    }

    fn __call__<'py>(&mut self, py: Python<'py>, buf: &Bound<'py, ReceiveBuffer>) -> PyResult<Option<Bound<'py, PyAny>>> {
        if self.remaining == 0 {
            return Ok(Some(new_eom(py, None)?));
        }
        let count = if self.remaining > isize::MAX as i128 { isize::MAX } else { self.remaining as isize };
        let data = {
            let mut b = buf.borrow_mut();
            let n = b.clamp(count);
            b.at_most(py, n)
        };
        match data {
            None => Ok(None),
            Some(d) => {
                self.remaining -= d.len() as i128;
                Ok(Some(new_data(py, d, false, false)?))
            }
        }
    }

    fn read_eof(&self, py: Python<'_>) -> PyResult<()> {
        Err(make_err(
            py,
            &RPE,
            format!(
                "peer closed connection without sending complete message body (received {} bytes, expected {})",
                self.length - self.remaining,
                self.length
            ),
            None,
        ))
    }
}

#[pyclass(module = "h11._readers")]
struct ChunkedReader {
    bytes_in_chunk: u128,
    bytes_to_discard: Vec<u8>,
    reading_trailer: bool,
}

fn parse_chunk_header(line: &[u8]) -> Option<u128> {
    // line ends with \r\n
    let body = &line[..line.len() - 2];
    let digits = body.iter().take_while(|c| c.is_ascii_hexdigit()).count();
    if digits == 0 || digits > 20 {
        return None;
    }
    let rest = &body[digits..];
    let ok = if rest.first() == Some(&b';') {
        !rest.contains(&b'\n')
    } else {
        rest.iter().all(|&c| c == b' ' || c == b'\t')
    };
    if !ok {
        return None;
    }
    let s = std::str::from_utf8(&body[..digits]).ok()?;
    u128::from_str_radix(s, 16).ok()
}

#[pymethods]
impl ChunkedReader {
    #[new]
    fn new() -> Self {
        ChunkedReader { bytes_in_chunk: 0, bytes_to_discard: Vec::new(), reading_trailer: false }
    }

    fn __call__<'py>(&mut self, py: Python<'py>, buf: &Bound<'py, ReceiveBuffer>) -> PyResult<Option<Bound<'py, PyAny>>> {
        let mut b = buf.borrow_mut();
        if self.reading_trailer {
            let (out, ranges) = match b.lines_raw() {
                None => return Ok(None),
                Some(x) => x,
            };
            drop(b);
            let mut n = Normalizer::new();
            decode_header_lines(py, ranges.iter().map(|&(s, e)| &out[s..e]), &mut n)?;
            let headers = n.finish(py)?;
            return Ok(Some(new_eom(py, Some(headers))?));
        }
        if !self.bytes_to_discard.is_empty() {
            let want = self.bytes_to_discard.len();
            let n = want.min(b.buf().len());
            if n == 0 {
                return Ok(None);
            }
            let data = b.take_vec(n);
            if data[..] != self.bytes_to_discard[..n] {
                drop(b);
                return Err(lpe(
                    py,
                    format!(
                        "malformed chunk footer: {} (expected {})",
                        bytearray_repr(py, &data),
                        bytes_repr(py, &self.bytes_to_discard)
                    ),
                ));
            }
            self.bytes_to_discard.drain(..n);
            if !self.bytes_to_discard.is_empty() {
                return Ok(None);
            }
        }
        let chunk_start;
        if self.bytes_in_chunk == 0 {
            let line = match b.next_line_raw() {
                None => return Ok(None),
                Some(l) => l,
            };
            match parse_chunk_header(&line) {
                None => {
                    drop(b);
                    return Err(lpe(py, format!("illegal chunk header: {}", bytearray_repr(py, &line))));
                }
                Some(size) => self.bytes_in_chunk = size,
            }
            if self.bytes_in_chunk == 0 {
                self.reading_trailer = true;
                drop(b);
                return self.__call__(py, buf);
            }
            chunk_start = true;
        } else {
            chunk_start = false;
        }
        let count = if self.bytes_in_chunk > isize::MAX as u128 { isize::MAX } else { self.bytes_in_chunk as isize };
        let n = b.clamp(count);
        let data = match b.at_most(py, n) {
            None => return Ok(None),
            Some(d) => d,
        };
        drop(b);
        self.bytes_in_chunk -= data.len() as u128;
        let chunk_end = if self.bytes_in_chunk == 0 {
            self.bytes_to_discard = b"\r\n".to_vec();
            true
        } else {
            false
        };
        Ok(Some(new_data(py, data, chunk_start, chunk_end)?))
    }

    fn read_eof(&self, py: Python<'_>) -> PyResult<()> {
        Err(make_err(
            py,
            &RPE,
            "peer closed connection without sending complete message body (incomplete chunked read)".into(),
            None,
        ))
    }
}

#[pyclass(module = "h11._readers")]
struct Http10Reader {}

#[pymethods]
impl Http10Reader {
    #[new]
    fn new() -> Self {
        Http10Reader {}
    }

    fn __call__<'py>(&mut self, py: Python<'py>, buf: &Bound<'py, ReceiveBuffer>) -> PyResult<Option<Bound<'py, PyAny>>> {
        let data = buf.borrow_mut().at_most(py, 999999999);
        match data {
            None => Ok(None),
            Some(d) => Ok(Some(new_data(py, d, false, false)?)),
        }
    }

    fn read_eof<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        new_eom(py, None)
    }
}

#[pyfunction]
fn obsolete_line_fold<'py>(py: Python<'py>, lines: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let out = PyList::empty(py);
    let mut last: Option<Bound<'py, PyAny>> = None;
    for line in lines.try_iter()? {
        let line = line?;
        let raw: Vec<u8> = if let Ok(b) = line.downcast::<PyBytes>() {
            b.as_bytes().to_vec()
        } else if let Ok(b) = line.downcast::<PyByteArray>() {
            b.to_vec()
        } else if line.is_instance_of::<PyString>() {
            return Err(PyTypeError::new_err("cannot use a bytes pattern on a string-like object"));
        } else if line.is_instance_of::<pyo3::types::PyMemoryView>() {
            py.get_type::<PyBytes>().call1((&line,))?.downcast::<PyBytes>()?.as_bytes().to_vec()
        } else {
            return Err(PyTypeError::new_err(format!(
                "expected string or bytes-like object, got '{}'",
                line.get_type().name()?
            )));
        };
        let ws = raw.iter().take_while(|&&c| c == b' ' || c == b'\t').count();
        if ws > 0 {
            let l = match last.take() {
                None => return Err(lpe(py, "continuation line at start of headers")),
                Some(l) => l,
            };
            let l = if l.is_instance_of::<PyByteArray>() {
                l
            } else {
                py.get_type::<PyByteArray>().call1((l,))?.into_any()
            };
            let mut add = vec![b' '];
            add.extend_from_slice(&raw[ws..]);
            l.call_method1(intern!(py, "extend"), (PyBytes::new(py, &add),))?;
            last = Some(l);
        } else {
            if let Some(l) = last.take() {
                out.append(l)?;
            }
            last = Some(line);
        }
    }
    if let Some(l) = last {
        out.append(l)?;
    }
    Ok(out)
}

// ---------------------------------------------------------------- writers

fn pybytes_of<'py>(obj: &Bound<'py, PyAny>) -> PyResult<Vec<u8>> {
    if let Ok(b) = obj.downcast::<PyBytes>() {
        return Ok(b.as_bytes().to_vec());
    }
    if let Ok(b) = obj.downcast::<PyByteArray>() {
        return Ok(b.to_vec());
    }
    Ok(obj.py().get_type::<PyBytes>().call1((obj,))?.downcast::<PyBytes>()?.as_bytes().to_vec())
}

#[pyfunction]
fn write_headers(py: Python<'_>, headers: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
    let items = headers.getattr(intern!(py, "_full_items"))?;
    let mut rows: Vec<(bool, Vec<u8>)> = Vec::new();
    for t in items.try_iter()? {
        let t = t?;
        let raw = pybytes_of(&t.get_item(0)?)?;
        let name = t.get_item(1)?;
        let is_host = name.downcast::<PyBytes>().map(|b| b.as_bytes() == b"host").unwrap_or(false);
        let value = pybytes_of(&t.get_item(2)?)?;
        let mut line = raw;
        line.extend_from_slice(b": ");
        line.extend_from_slice(&value);
        line.extend_from_slice(b"\r\n");
        rows.push((is_host, line));
    }
    for (h, line) in rows.iter() {
        if *h {
            write.call1((PyBytes::new(py, line),))?;
        }
    }
    for (h, line) in rows.iter() {
        if !*h {
            write.call1((PyBytes::new(py, line),))?;
        }
    }
    write.call1((PyBytes::new(py, b"\r\n"),))?;
    Ok(())
}

fn check_version_11(py: Python<'_>, event: &Bound<'_, PyAny>) -> PyResult<()> {
    let v = event.getattr(intern!(py, "http_version"))?;
    if !v.eq(PyBytes::new(py, b"1.1"))? {
        return Err(lpe(py, "I only send HTTP/1.1"));
    }
    Ok(())
}

#[pyfunction]
fn write_request(py: Python<'_>, request: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
    check_version_11(py, request)?;
    let mut line = pybytes_of(&request.getattr(intern!(py, "method"))?)?;
    line.push(b' ');
    line.extend_from_slice(&pybytes_of(&request.getattr(intern!(py, "target"))?)?);
    line.extend_from_slice(b" HTTP/1.1\r\n");
    write.call1((PyBytes::new(py, &line),))?;
    write_headers(py, &request.getattr(intern!(py, "headers"))?, write)
}

#[pyfunction]
fn write_any_response(py: Python<'_>, response: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
    check_version_11(py, response)?;
    let status = response.getattr(intern!(py, "status_code"))?.str()?;
    let mut line = b"HTTP/1.1 ".to_vec();
    line.extend_from_slice(status.to_str()?.as_bytes());
    line.push(b' ');
    line.extend_from_slice(&pybytes_of(&response.getattr(intern!(py, "reason"))?)?);
    line.extend_from_slice(b"\r\n");
    write.call1((PyBytes::new(py, &line),))?;
    write_headers(py, &response.getattr(intern!(py, "headers"))?, write)
}

enum Body {
    Chunked,
    Length(i128),
    Http10,
}

fn body_write(py: Python<'_>, kind: &mut Body, event: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
    let t = event.get_type();
    if t.is(get(py, &DATA)) {
        let data = event.getattr(intern!(py, "data"))?;
        match kind {
            Body::Length(n) => {
                *n -= data.len()? as i128;
                if *n < 0 {
                    return Err(lpe(py, "Too much data for declared Content-Length"));
                }
                write.call1((data,))?;
            }
            Body::Chunked => {
                if !data.is_truthy()? {
                    return Ok(());
                }
                let head = format!("{:x}\r\n", data.len()?);
                write.call1((PyBytes::new(py, head.as_bytes()),))?;
                write.call1((data,))?;
                write.call1((PyBytes::new(py, b"\r\n"),))?;
            }
            Body::Http10 => {
                write.call1((data,))?;
            }
        }
        Ok(())
    } else if t.is(get(py, &EOM)) {
        let headers = event.getattr(intern!(py, "headers"))?;
        match kind {
            Body::Length(n) => {
                if *n != 0 {
                    return Err(lpe(py, "Too little data for declared Content-Length"));
                }
                if headers.is_truthy()? {
                    return Err(lpe(py, "Content-Length and trailers don't mix"));
                }
            }
            Body::Chunked => {
                write.call1((PyBytes::new(py, b"0\r\n"),))?;
                write_headers(py, &headers, write)?;
            }
            Body::Http10 => {
                if headers.is_truthy()? {
                    return Err(lpe(py, "can't send trailers to HTTP/1.0 client"));
                }
            }
        }
        Ok(())
    } else {
        Err(PyAssertionError::new_err(()))
    }
}

#[pyclass(module = "h11._writers")]
struct ChunkedWriter {}

#[pymethods]
impl ChunkedWriter {
    #[new]
    fn new() -> Self {
        ChunkedWriter {}
    }
    fn __call__(&self, py: Python<'_>, event: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
        body_write(py, &mut Body::Chunked, event, write)
    }
}

#[pyclass(module = "h11._writers")]
struct ContentLengthWriter {
    length: i128,
}

#[pymethods]
impl ContentLengthWriter {
    #[new]
    fn new(length: i128) -> Self {
        ContentLengthWriter { length }
    }
    fn __call__(&mut self, py: Python<'_>, event: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
        let mut kind = Body::Length(self.length);
        let r = body_write(py, &mut kind, event, write);
        if let Body::Length(n) = kind {
            self.length = n;
        }
        r
    }
}

#[pyclass(module = "h11._writers")]
struct Http10Writer {}

#[pymethods]
impl Http10Writer {
    #[new]
    fn new() -> Self {
        Http10Writer {}
    }
    fn __call__(&self, py: Python<'_>, event: &Bound<'_, PyAny>, write: &Bound<'_, PyAny>) -> PyResult<()> {
        body_write(py, &mut Body::Http10, event, write)
    }
}

// ---------------------------------------------------------------- connection helpers

#[pyfunction]
fn _keep_alive(py: Python<'_>, event: &Bound<'_, PyAny>) -> PyResult<bool> {
    let headers = event.getattr(intern!(py, "headers"))?;
    if comma_values(py, &headers, b"connection")?.iter().any(|v| v == b"close") {
        return Ok(false);
    }
    let v = match event.getattr(intern!(py, "http_version")) {
        Ok(v) => v,
        Err(_) => PyBytes::new(py, b"1.1").into_any(),
    };
    Ok(!v.lt(PyBytes::new(py, b"1.1"))?)
}

#[pyfunction]
fn _body_framing<'py>(py: Python<'py>, request_method: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let t = event.get_type();
    let is_response = t.is(get(py, &RESPONSE));
    if !is_response && !t.is(get(py, &REQUEST)) {
        return Err(PyAssertionError::new_err(()));
    }
    let framing = |name: &str, args: Bound<'py, PyTuple>| -> PyResult<Bound<'py, PyTuple>> {
        PyTuple::new(py, [PyString::new(py, name).into_any(), args.into_any()])
    };
    if is_response {
        let status = event.getattr(intern!(py, "status_code"))?;
        let s204 = status.eq(204)? || status.eq(304)?;
        if s204
            || request_method.eq(PyBytes::new(py, b"HEAD"))?
            || (request_method.eq(PyBytes::new(py, b"CONNECT"))? && status.ge(200)? && status.lt(300)?)
        {
            return framing("content-length", PyTuple::new(py, [0])?);
        }
        if !status.ge(200)? {
            return Err(PyAssertionError::new_err(()));
        }
    }
    let headers = event.getattr(intern!(py, "headers"))?;
    let te = comma_values(py, &headers, b"transfer-encoding")?;
    if !te.is_empty() {
        if te.len() != 1 || te[0] != b"chunked" {
            return Err(PyAssertionError::new_err(()));
        }
        return framing("chunked", PyTuple::empty(py));
    }
    let cl = comma_values(py, &headers, b"content-length")?;
    if let Some(first) = cl.first() {
        let n = py.get_type::<PyInt>().call1((PyBytes::new(py, first),))?;
        return framing("content-length", PyTuple::new(py, [n])?);
    }
    if !is_response {
        framing("content-length", PyTuple::new(py, [0])?)
    } else {
        framing("http/1.0", PyTuple::empty(py))
    }
}

// ---------------------------------------------------------------- event constructors

static OBJ_SETATTR: GILOnceCell<PyObject> = GILOnceCell::new();

fn set_field(py: Python<'_>, obj: &Bound<'_, PyAny>, name: &Bound<'_, PyString>, v: &Bound<'_, PyAny>) -> PyResult<()> {
    let sa = OBJ_SETATTR.get_or_try_init(py, || -> PyResult<PyObject> {
        Ok(py.get_type::<PyAny>().getattr("__setattr__")?.unbind())
    })?;
    sa.bind(py).call1((obj, name, v))?;
    Ok(())
}

fn headers_arg<'py>(py: Python<'py>, headers: &Bound<'py, PyAny>, parsed: bool) -> PyResult<Bound<'py, PyAny>> {
    if headers.is_instance(get(py, &HEADERS))? {
        Ok(headers.clone())
    } else {
        let it = headers.try_iter()?;
        normalize_pairs(py, it.map(|item| item.and_then(|i| unpack2(&i))), parsed)
    }
}

#[pyfunction]
fn init_request<'py>(
    py: Python<'py>,
    slf: &Bound<'py, PyAny>,
    method: &Bound<'py, PyAny>,
    headers: &Bound<'py, PyAny>,
    target: &Bound<'py, PyAny>,
    http_version: &Bound<'py, PyAny>,
    _parsed: &Bound<'py, PyAny>,
) -> PyResult<()> {
    let parsed = _parsed.is_truthy()?;
    let h = headers_arg(py, headers, parsed)?;
    set_field(py, slf, intern!(py, "headers"), &h)?;
    let (m, t, v) = if !parsed {
        let m = bytesify(py, method)?.into_any();
        set_field(py, slf, intern!(py, "method"), &m)?;
        let t = bytesify(py, target)?.into_any();
        set_field(py, slf, intern!(py, "target"), &t)?;
        let v = bytesify(py, http_version)?.into_any();
        set_field(py, slf, intern!(py, "http_version"), &v)?;
        (m, t, v)
    } else {
        set_field(py, slf, intern!(py, "method"), method)?;
        set_field(py, slf, intern!(py, "target"), target)?;
        set_field(py, slf, intern!(py, "http_version"), http_version)?;
        (method.clone(), target.clone(), http_version.clone())
    };
    let mut host_count = 0;
    for item in h.getattr(intern!(py, "_full_items"))?.try_iter()? {
        let name = item?.get_item(1)?;
        if name.downcast::<PyBytes>().map(|b| b.as_bytes() == b"host").unwrap_or(false) {
            host_count += 1;
        }
    }
    if v.eq(PyBytes::new(py, b"1.1"))? && host_count == 0 {
        return Err(lpe(py, "Missing mandatory Host: header"));
    }
    if host_count > 1 {
        return Err(lpe(py, "Found multiple Host: headers"));
    }
    if !is_token(&pybytes_of(&m)?) {
        return Err(lpe(py, "Illegal method characters"));
    }
    let tb = pybytes_of(&t)?;
    if tb.is_empty() || !tb.iter().all(|&c| is_vchar(c)) {
        return Err(lpe(py, "Illegal target characters"));
    }
    Ok(())
}

#[pyfunction]
fn init_response<'py>(
    py: Python<'py>,
    slf: &Bound<'py, PyAny>,
    headers: &Bound<'py, PyAny>,
    status_code: &Bound<'py, PyAny>,
    http_version: &Bound<'py, PyAny>,
    reason: &Bound<'py, PyAny>,
    _parsed: &Bound<'py, PyAny>,
) -> PyResult<()> {
    let parsed = _parsed.is_truthy()?;
    let h = headers_arg(py, headers, parsed)?;
    set_field(py, slf, intern!(py, "headers"), &h)?;
    if !parsed {
        set_field(py, slf, intern!(py, "reason"), &bytesify(py, reason)?.into_any())?;
        set_field(py, slf, intern!(py, "http_version"), &bytesify(py, http_version)?.into_any())?;
        if !status_code.is_instance_of::<PyInt>() {
            return Err(lpe(py, "status code must be integer"));
        }
        let s = py.get_type::<PyInt>().call1((status_code,))?;
        set_field(py, slf, intern!(py, "status_code"), &s)?;
    } else {
        set_field(py, slf, intern!(py, "reason"), reason)?;
        set_field(py, slf, intern!(py, "http_version"), http_version)?;
        set_field(py, slf, intern!(py, "status_code"), status_code)?;
    }
    Ok(())
}

#[pyfunction]
fn init_data<'py>(
    py: Python<'py>,
    slf: &Bound<'py, PyAny>,
    data: &Bound<'py, PyAny>,
    chunk_start: &Bound<'py, PyAny>,
    chunk_end: &Bound<'py, PyAny>,
) -> PyResult<()> {
    set_field(py, slf, intern!(py, "data"), data)?;
    set_field(py, slf, intern!(py, "chunk_start"), chunk_start)?;
    set_field(py, slf, intern!(py, "chunk_end"), chunk_end)
}

#[pyfunction]
fn init_eom<'py>(py: Python<'py>, slf: &Bound<'py, PyAny>, headers: &Bound<'py, PyAny>, _parsed: &Bound<'py, PyAny>) -> PyResult<()> {
    let h = if headers.is_none() {
        get(py, &HEADERS).call1((PyList::empty(py),))?
    } else {
        headers_arg(py, headers, _parsed.is_truthy()?)?
    };
    set_field(py, slf, intern!(py, "headers"), &h)
}

#[pyfunction]
fn clean_up_response<'py>(
    py: Python<'py>,
    response: &Bound<'py, PyAny>,
    request_method: &Bound<'py, PyAny>,
    their_http_version: &Bound<'py, PyAny>,
    keep_alive: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let head = PyBytes::new(py, b"HEAD");
    let is_head = request_method.eq(&head)?;
    let method_for = if is_head { PyBytes::new(py, b"GET").into_any() } else { request_method.clone() };
    let framing = _body_framing(py, &method_for, response)?;
    let kind: String = framing.get_item(0)?.extract()?;
    let mut headers = response.getattr(intern!(py, "headers"))?;
    let mut need_close = false;
    let none: Vec<Bound<'py, PyAny>> = Vec::new();
    if kind == "chunked" || kind == "http/1.0" {
        headers = set_comma_header(py, &headers, b"content-length", &PyList::new(py, &none)?.into_any())?;
        if their_http_version.is_none() || their_http_version.lt(PyBytes::new(py, b"1.1"))? {
            headers = set_comma_header(py, &headers, b"transfer-encoding", &PyList::new(py, &none)?.into_any())?;
            if !is_head {
                need_close = true;
            }
        } else {
            headers = set_comma_header(py, &headers, b"transfer-encoding", &PyList::new(py, [PyBytes::new(py, b"chunked")])?.into_any())?;
        }
    }
    if !keep_alive || need_close {
        let mut conn = comma_values(py, &headers, b"connection")?;
        conn.retain(|v| v != b"keep-alive");
        conn.push(b"close".to_vec());
        conn.sort();
        conn.dedup();
        let vals = PyList::new(py, conn.iter().map(|v| PyBytes::new(py, v)))?;
        headers = set_comma_header(py, &headers, b"connection", &vals.into_any())?;
    }
    let kw = PyDict::new(py);
    kw.set_item(intern!(py, "headers"), headers)?;
    kw.set_item(intern!(py, "status_code"), response.getattr(intern!(py, "status_code"))?)?;
    kw.set_item(intern!(py, "http_version"), response.getattr(intern!(py, "http_version"))?)?;
    kw.set_item(intern!(py, "reason"), response.getattr(intern!(py, "reason"))?)?;
    get(py, &RESPONSE).call((), Some(&kw))
}

// ---------------------------------------------------------------- state machine

// Sentinels in this order: CLIENT, SERVER, IDLE, SEND_RESPONSE, SEND_BODY, DONE,
// MUST_CLOSE, CLOSED, ERROR, MIGHT_SWITCH_PROTOCOL, SWITCHED_PROTOCOL,
// _SWITCH_UPGRADE, _SWITCH_CONNECT, then the ConnectionClosed class.
static SENT: GILOnceCell<Vec<PyObject>> = GILOnceCell::new();
const CLIENT: usize = 0;
const SERVER: usize = 1;
const IDLE: usize = 2;
const SEND_RESPONSE: usize = 3;
const SEND_BODY: usize = 4;
const DONE: usize = 5;
const MUST_CLOSE: usize = 6;
const CLOSED: usize = 7;
const ERROR: usize = 8;
const MIGHT_SWITCH: usize = 9;
const SWITCHED: usize = 10;
const SW_UPGRADE: usize = 11;
const SW_CONNECT: usize = 12;
const CLOSED_EVENT: usize = 13;

#[pyfunction]
fn init_state(py: Python<'_>, objs: Vec<PyObject>) -> PyResult<()> {
    let _ = SENT.set(py, objs);
    Ok(())
}

fn sent<'py>(py: Python<'py>, i: usize) -> &'py Bound<'py, PyAny> {
    SENT.get(py).expect("h11._core used before init_state")[i].bind(py)
}

fn sent_index(py: Python<'_>, obj: &Bound<'_, PyAny>) -> Option<usize> {
    let v = SENT.get(py)?;
    (0..CLOSED_EVENT).find(|&i| v[i].bind(py).is(obj))
}

#[derive(Clone, Copy, PartialEq)]
enum Ev {
    Request,
    Info,
    Response,
    Data,
    Eom,
    Closed,
    Other,
}

fn ev_kind(py: Python<'_>, t: &Bound<'_, PyAny>) -> Ev {
    if t.is(get(py, &REQUEST)) {
        Ev::Request
    } else if t.is(get(py, &INFO)) {
        Ev::Info
    } else if t.is(get(py, &RESPONSE)) {
        Ev::Response
    } else if t.is(get(py, &DATA)) {
        Ev::Data
    } else if t.is(get(py, &EOM)) {
        Ev::Eom
    } else if t.is(sent(py, CLOSED_EVENT)) {
        Ev::Closed
    } else {
        Ev::Other
    }
}

// EVENT_TRIGGERED_TRANSITIONS; `pair` is the second element of a tuple key.
fn event_transition(role: usize, state: usize, ev: Ev, pair: Option<usize>) -> Option<usize> {
    match (role, state, ev, pair) {
        (CLIENT, IDLE, Ev::Request, None) => Some(SEND_BODY),
        (CLIENT, IDLE, Ev::Closed, None) => Some(CLOSED),
        (_, SEND_BODY, Ev::Data, None) => Some(SEND_BODY),
        (_, SEND_BODY, Ev::Eom, None) => Some(DONE),
        (_, DONE | MUST_CLOSE | CLOSED, Ev::Closed, None) => Some(CLOSED),
        (SERVER, IDLE, Ev::Closed, None) => Some(CLOSED),
        (SERVER, IDLE, Ev::Response, None) => Some(SEND_BODY),
        (SERVER, IDLE, Ev::Request, Some(CLIENT)) => Some(SEND_RESPONSE),
        (SERVER, SEND_RESPONSE, Ev::Info, None) => Some(SEND_RESPONSE),
        (SERVER, SEND_RESPONSE, Ev::Response, None) => Some(SEND_BODY),
        (SERVER, SEND_RESPONSE, Ev::Info, Some(SW_UPGRADE)) => Some(SWITCHED),
        (SERVER, SEND_RESPONSE, Ev::Response, Some(SW_CONNECT)) => Some(SWITCHED),
        _ => None,
    }
}

// STATE_TRIGGERED_TRANSITIONS
fn state_transition(c: Option<usize>, s: Option<usize>) -> (Option<usize>, Option<usize>) {
    match (c, s) {
        (Some(MIGHT_SWITCH), Some(SWITCHED)) => (Some(SWITCHED), s),
        (Some(CLOSED), Some(DONE)) | (Some(CLOSED), Some(IDLE)) | (Some(ERROR), Some(DONE)) => (c, Some(MUST_CLOSE)),
        (Some(DONE), Some(CLOSED)) | (Some(IDLE), Some(CLOSED)) | (Some(DONE), Some(ERROR)) => (Some(MUST_CLOSE), s),
        _ => (c, s),
    }
}

#[pyclass(module = "h11._state")]
struct ConnectionState {
    #[pyo3(get, set)]
    keep_alive: bool,
    #[pyo3(get, set)]
    pending_switch_proposals: PyObject,
    #[pyo3(get, set)]
    states: PyObject,
}

impl ConnectionState {
    fn fire_state(&self, py: Python<'_>) -> PyResult<()> {
        let states = self.states.bind(py);
        let client = sent(py, CLIENT);
        let server = sent(py, SERVER);
        loop {
            let c_obj = states.get_item(client)?;
            let s_obj = states.get_item(server)?;
            let c0 = sent_index(py, &c_obj);
            let s0 = sent_index(py, &s_obj);
            let (mut c, mut s) = (c0, s0);
            let pending = self.pending_switch_proposals.bind(py).is_truthy()?;
            if pending && c == Some(DONE) {
                c = Some(MIGHT_SWITCH);
            }
            if !pending && c == Some(MIGHT_SWITCH) {
                c = Some(DONE);
            }
            if !self.keep_alive {
                if c == Some(DONE) {
                    c = Some(MUST_CLOSE);
                }
                if s == Some(DONE) {
                    s = Some(MUST_CLOSE);
                }
            }
            let (c, s) = state_transition(c, s);
            if c == c0 && s == s0 {
                return Ok(());
            }
            if c != c0 {
                states.set_item(client, sent(py, c.unwrap()))?;
            }
            if s != s0 {
                states.set_item(server, sent(py, s.unwrap()))?;
            }
        }
    }

    fn fire_event(&self, py: Python<'_>, role: &Bound<'_, PyAny>, event_type: &Bound<'_, PyAny>, pair: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        let states = self.states.bind(py);
        let state = states.get_item(role)?;
        let r = sent_index(py, role);
        let st = sent_index(py, &state);
        let p = pair.and_then(|p| sent_index(py, p));
        let found = match (r, st) {
            (Some(r @ (CLIENT | SERVER)), Some(st)) => {
                let pair_ok = pair.is_none() || p.is_some();
                if pair_ok { event_transition(r, st, ev_kind(py, event_type), p) } else { None }
            }
            _ => None,
        };
        match found {
            Some(new) => states.set_item(role, sent(py, new)),
            None => {
                let key = match pair {
                    None => event_type.clone(),
                    Some(p) => PyTuple::new(py, [event_type.clone(), p.clone()])?.into_any(),
                };
                let name = key.getattr(intern!(py, "__name__"))?;
                let cur = states.get_item(role)?;
                Err(lpe(py, format!("can't handle event type {} when role={} and state={}", name.str()?, role.str()?, cur.str()?)))
            }
        }
    }
}

#[pymethods]
impl ConnectionState {
    #[new]
    fn new(py: Python<'_>) -> PyResult<Self> {
        let states = PyDict::new(py);
        states.set_item(sent(py, CLIENT), sent(py, IDLE))?;
        states.set_item(sent(py, SERVER), sent(py, IDLE))?;
        Ok(ConnectionState {
            keep_alive: true,
            pending_switch_proposals: pyo3::types::PySet::empty(py)?.into_any().unbind(),
            states: states.into_any().unbind(),
        })
    }

    fn process_error(&self, py: Python<'_>, role: &Bound<'_, PyAny>) -> PyResult<()> {
        self.states.bind(py).set_item(role, sent(py, ERROR))?;
        self.fire_state(py)
    }

    fn process_keep_alive_disabled(&mut self, py: Python<'_>) -> PyResult<()> {
        self.keep_alive = false;
        self.fire_state(py)
    }

    fn process_client_switch_proposal(&self, py: Python<'_>, switch_event: &Bound<'_, PyAny>) -> PyResult<()> {
        self.pending_switch_proposals.bind(py).call_method1(intern!(py, "add"), (switch_event,))?;
        self.fire_state(py)
    }

    #[pyo3(signature = (role, event_type, server_switch_event = None))]
    fn process_event(
        &mut self,
        py: Python<'_>,
        role: &Bound<'_, PyAny>,
        event_type: &Bound<'_, PyAny>,
        server_switch_event: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<()> {
        let sse = server_switch_event.filter(|s| !s.is_none());
        if let Some(s) = sse {
            if !role.is(sent(py, SERVER)) {
                return Err(PyAssertionError::new_err(()));
            }
            if !self.pending_switch_proposals.bind(py).contains(s)? {
                return Err(lpe(py, "Received server _SWITCH_UPGRADE event without a pending proposal"));
            }
        }
        if sse.is_none() && event_type.is(get(py, &RESPONSE)) {
            self.pending_switch_proposals = pyo3::types::PySet::empty(py)?.into_any().unbind();
        }
        self.fire_event(py, role, event_type, sse)?;
        if sse.is_none() && event_type.is(get(py, &REQUEST)) {
            if !role.is(sent(py, CLIENT)) {
                return Err(PyAssertionError::new_err(()));
            }
            self.fire_event(py, sent(py, SERVER), event_type, Some(sent(py, CLIENT)))?;
        }
        self.fire_state(py)
    }

    fn _fire_state_triggered_transitions(&self, py: Python<'_>) -> PyResult<()> {
        self.fire_state(py)
    }

    fn start_next_cycle(&mut self, py: Python<'_>) -> PyResult<()> {
        let want = PyDict::new(py);
        want.set_item(sent(py, CLIENT), sent(py, DONE))?;
        want.set_item(sent(py, SERVER), sent(py, DONE))?;
        let states = self.states.bind(py);
        if !states.eq(&want)? {
            return Err(lpe(py, format!("not in a reusable state. self.states={}", states.str()?)));
        }
        if !self.keep_alive || self.pending_switch_proposals.bind(py).is_truthy()? {
            return Err(PyAssertionError::new_err(()));
        }
        let fresh = PyDict::new(py);
        fresh.set_item(sent(py, CLIENT), sent(py, IDLE))?;
        fresh.set_item(sent(py, SERVER), sent(py, IDLE))?;
        self.states = fresh.into_any().unbind();
        Ok(())
    }
}

// ---------------------------------------------------------------- connection internals

static READERS: GILOnceCell<PyObject> = GILOnceCell::new();
static WRITERS: GILOnceCell<PyObject> = GILOnceCell::new();

#[pyfunction]
fn init_io(py: Python<'_>, readers: PyObject, writers: PyObject) {
    let _ = READERS.set(py, readers);
    let _ = WRITERS.set(py, writers);
}

fn cstate_states<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    conn.getattr(intern!(py, "_cstate"))?.getattr(intern!(py, "states"))
}

#[pyfunction]
fn get_io_object<'py>(
    py: Python<'py>,
    conn: &Bound<'py, PyAny>,
    role: &Bound<'py, PyAny>,
    event: &Bound<'py, PyAny>,
    io_dict: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let state = cstate_states(py, conn)?.get_item(role)?;
    if state.is(sent(py, SEND_BODY)) {
        let method = conn.getattr(intern!(py, "_request_method"))?;
        let framing = _body_framing(py, &method, event)?;
        let table = io_dict.get_item(sent(py, SEND_BODY))?;
        let factory = table.get_item(framing.get_item(0)?)?;
        factory.call1(framing.get_item(1)?.downcast_into::<PyTuple>()?)
    } else {
        let key = PyTuple::new(py, [role.clone(), state])?;
        io_dict.call_method1(intern!(py, "get"), (key,))
    }
}

#[pyfunction]
#[pyo3(signature = (conn, old_states, event = None))]
fn respond_to_state_changes<'py>(
    py: Python<'py>,
    conn: &Bound<'py, PyAny>,
    old_states: &Bound<'py, PyAny>,
    event: Option<&Bound<'py, PyAny>>,
) -> PyResult<()> {
    let none = py.None().into_bound(py);
    let event = event.unwrap_or(&none);
    let our_role = conn.getattr(intern!(py, "our_role"))?;
    let old_our = old_states.get_item(&our_role)?;
    respond_our(py, conn, &our_role, &old_our, event)?;
    let their_role = conn.getattr(intern!(py, "their_role"))?;
    let old_their = old_states.get_item(&their_role)?;
    respond_their(py, conn, &their_role, &old_their, event)
}

fn respond_our<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, role: &Bound<'py, PyAny>, old: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<()> {
    if !cstate_states(py, conn)?.get_item(role)?.is(old) {
        let w = get_io_object(py, conn, role, event, get(py, &WRITERS))?;
        conn.setattr(intern!(py, "_writer"), w)?;
    }
    Ok(())
}

fn respond_their<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, role: &Bound<'py, PyAny>, old: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<()> {
    if !cstate_states(py, conn)?.get_item(role)?.is(old) {
        let r = get_io_object(py, conn, role, event, get(py, &READERS))?;
        conn.setattr(intern!(py, "_reader"), r)?;
    }
    Ok(())
}

#[pyfunction]
fn process_event<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, role: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<()> {
    let cstate_any = conn.getattr(intern!(py, "_cstate"))?;
    let cstate = cstate_any.downcast::<ConnectionState>()?;
    // The original copies the whole dict; only the two role entries are read back.
    let our_role = conn.getattr(intern!(py, "our_role"))?;
    let their_role = conn.getattr(intern!(py, "their_role"))?;
    let (old_our, old_their) = {
        let st = cstate.borrow().states.clone_ref(py);
        let st = st.bind(py);
        (st.get_item(&our_role)?, st.get_item(&their_role)?)
    };
    let et = event.get_type().into_any();
    let kind = ev_kind(py, &et);
    let is_client = role.is(sent(py, CLIENT));
    if is_client && kind == Ev::Request {
        if event.getattr(intern!(py, "method"))?.eq(PyBytes::new(py, b"CONNECT"))? {
            cstate.borrow().process_client_switch_proposal(py, sent(py, SW_CONNECT))?;
        }
        let headers = event.getattr(intern!(py, "headers"))?;
        if !comma_values(py, &headers, b"upgrade")?.is_empty() {
            cstate.borrow().process_client_switch_proposal(py, sent(py, SW_UPGRADE))?;
        }
    }
    let mut sse: Option<&Bound<'py, PyAny>> = None;
    if role.is(sent(py, SERVER)) {
        if kind == Ev::Info && event.getattr(intern!(py, "status_code"))?.eq(101)? {
            sse = Some(sent(py, SW_UPGRADE));
        } else if kind == Ev::Response {
            let pending = cstate.borrow().pending_switch_proposals.clone_ref(py);
            if pending.bind(py).contains(sent(py, SW_CONNECT))? {
                let status = event.getattr(intern!(py, "status_code"))?;
                if status.ge(200)? && status.lt(300)? {
                    sse = Some(sent(py, SW_CONNECT));
                }
            }
        }
    }
    cstate.borrow_mut().process_event(py, role, &et, sse)?;
    if kind == Ev::Request {
        conn.setattr(intern!(py, "_request_method"), event.getattr(intern!(py, "method"))?)?;
    }
    if role.is(&their_role) && matches!(kind, Ev::Request | Ev::Response | Ev::Info) {
        conn.setattr(intern!(py, "their_http_version"), event.getattr(intern!(py, "http_version"))?)?;
    }
    if matches!(kind, Ev::Request | Ev::Response) && !_keep_alive(py, event)? {
        cstate.borrow_mut().process_keep_alive_disabled(py)?;
    }
    if kind == Ev::Request && has_expect_100_continue(py, event)? {
        conn.setattr(intern!(py, "client_is_waiting_for_100_continue"), true)?;
    }
    if matches!(kind, Ev::Info | Ev::Response) || (is_client && matches!(kind, Ev::Data | Ev::Eom)) {
        conn.setattr(intern!(py, "client_is_waiting_for_100_continue"), false)?;
    }
    respond_our(py, conn, &our_role, &old_our, event)?;
    respond_their(py, conn, &their_role, &old_their, event)
}

static NEED_DATA: GILOnceCell<PyObject> = GILOnceCell::new();
static PAUSED: GILOnceCell<PyObject> = GILOnceCell::new();

#[pyfunction]
fn init_flow(py: Python<'_>, need_data: PyObject, paused: PyObject) {
    let _ = NEED_DATA.set(py, need_data);
    let _ = PAUSED.set(py, paused);
}

#[pyfunction]
fn process_error(py: Python<'_>, conn: &Bound<'_, PyAny>, role: &Bound<'_, PyAny>) -> PyResult<()> {
    let cstate = conn.getattr(intern!(py, "_cstate"))?;
    let old = cstate.getattr(intern!(py, "states"))?.downcast::<PyDict>()?.copy()?;
    cstate.call_method1(intern!(py, "process_error"), (role,))?;
    respond_to_state_changes(py, conn, old.as_any(), None)
}

fn next_event_inner<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, their_role: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let buf = conn.getattr(intern!(py, "_receive_buffer"))?;
    let state = cstate_states(py, conn)?.get_item(their_role)?;
    let need_data = get(py, &NEED_DATA);
    let paused = get(py, &PAUSED);
    let ev = if (state.is(sent(py, DONE)) && buf.is_truthy()?) || state.is(sent(py, MIGHT_SWITCH)) || state.is(sent(py, SWITCHED)) {
        paused.clone()
    } else {
        let reader = conn.getattr(intern!(py, "_reader"))?;
        if reader.is_none() {
            return Err(PyAssertionError::new_err(()));
        }
        let mut ev = reader.call1((&buf,))?;
        if ev.is_none() && !buf.is_truthy()? && conn.getattr(intern!(py, "_receive_buffer_closed"))?.is_truthy()? {
            ev = if reader.hasattr(intern!(py, "read_eof"))? {
                reader.call_method0(intern!(py, "read_eof"))?
            } else {
                sent(py, CLOSED_EVENT).call0()?
            };
        }
        if ev.is_none() {
            need_data.clone()
        } else {
            ev
        }
    };
    if !ev.is(need_data) && !ev.is(paused) {
        process_event(py, conn, their_role, &ev)?;
    }
    if ev.is(need_data) {
        let max = conn.getattr(intern!(py, "_max_incomplete_event_size"))?;
        if buf.len()?.into_pyobject(py)?.gt(max)? {
            return Err(make_err(py, &RPE, "Receive buffer too long".into(), Some(431)));
        }
        if conn.getattr(intern!(py, "_receive_buffer_closed"))?.is_truthy()? {
            return Err(make_err(py, &RPE, "peer unexpectedly closed connection".into(), None));
        }
    }
    Ok(ev)
}

#[pyfunction]
fn next_event<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let their_role = conn.getattr(intern!(py, "their_role"))?;
    if cstate_states(py, conn)?.get_item(&their_role)?.is(sent(py, ERROR)) {
        return Err(make_err(py, &RPE, "Can't receive data when peer state is ERROR".into(), None));
    }
    match next_event_inner(py, conn, &their_role) {
        Ok(ev) => Ok(ev),
        Err(e) => {
            process_error(py, conn, &their_role)?;
            if e.is_instance(py, get(py, &LPE)) {
                e.value(py).call_method0(intern!(py, "_reraise_as_remote_protocol_error"))?;
            }
            Err(e)
        }
    }
}

fn send_inner<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, our_role: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<Option<Bound<'py, PyList>>> {
    let mut event = event.clone();
    if event.get_type().is(get(py, &RESPONSE)) {
        let method = conn.getattr(intern!(py, "_request_method"))?;
        let thv = conn.getattr(intern!(py, "their_http_version"))?;
        let keep_alive: bool = conn.getattr(intern!(py, "_cstate"))?.getattr(intern!(py, "keep_alive"))?.extract()?;
        event = clean_up_response(py, &event, &method, &thv, keep_alive)?;
    }
    let writer = conn.getattr(intern!(py, "_writer"))?;
    process_event(py, conn, our_role, &event)?;
    if event.get_type().is(sent(py, CLOSED_EVENT)) {
        return Ok(None);
    }
    if writer.is_none() {
        return Err(PyAssertionError::new_err(()));
    }
    let list = PyList::empty(py);
    writer.call1((&event, list.getattr(intern!(py, "append"))?))?;
    Ok(Some(list))
}

#[pyfunction]
fn send_with_data_passthrough<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<Option<Bound<'py, PyList>>> {
    let our_role = conn.getattr(intern!(py, "our_role"))?;
    if cstate_states(py, conn)?.get_item(&our_role)?.is(sent(py, ERROR)) {
        return Err(lpe(py, "Can't send data when our state is ERROR"));
    }
    match send_inner(py, conn, &our_role, event) {
        Ok(v) => Ok(v),
        Err(e) => {
            process_error(py, conn, &our_role)?;
            Err(e)
        }
    }
}

#[pyfunction]
fn send<'py>(py: Python<'py>, conn: &Bound<'py, PyAny>, event: &Bound<'py, PyAny>) -> PyResult<Option<Bound<'py, PyAny>>> {
    match send_with_data_passthrough(py, conn, event)? {
        None => Ok(None),
        Some(list) => Ok(Some(PyBytes::new(py, b"").call_method1(intern!(py, "join"), (list,))?)),
    }
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(init_flow, m)?)?;
    m.add_function(wrap_pyfunction!(process_error, m)?)?;
    m.add_function(wrap_pyfunction!(next_event, m)?)?;
    m.add_function(wrap_pyfunction!(send_with_data_passthrough, m)?)?;
    m.add_function(wrap_pyfunction!(send, m)?)?;
    m.add_function(wrap_pyfunction!(init_io, m)?)?;
    m.add_function(wrap_pyfunction!(get_io_object, m)?)?;
    m.add_function(wrap_pyfunction!(respond_to_state_changes, m)?)?;
    m.add_function(wrap_pyfunction!(process_event, m)?)?;
    m.add_function(wrap_pyfunction!(init_state, m)?)?;
    m.add_class::<ConnectionState>()?;
    m.add_function(wrap_pyfunction!(init_request, m)?)?;
    m.add_function(wrap_pyfunction!(init_response, m)?)?;
    m.add_function(wrap_pyfunction!(init_data, m)?)?;
    m.add_function(wrap_pyfunction!(init_eom, m)?)?;
    m.add_function(wrap_pyfunction!(clean_up_response, m)?)?;
    m.add_function(wrap_pyfunction!(init, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_and_validate, m)?)?;
    m.add_function(wrap_pyfunction!(get_comma_header, m)?)?;
    m.add_function(wrap_pyfunction!(set_comma_header, m)?)?;
    m.add_function(wrap_pyfunction!(has_expect_100_continue, m)?)?;
    m.add_function(wrap_pyfunction!(maybe_read_from_IDLE_client, m)?)?;
    m.add_function(wrap_pyfunction!(maybe_read_from_SEND_RESPONSE_server, m)?)?;
    m.add_function(wrap_pyfunction!(expect_nothing, m)?)?;
    m.add_function(wrap_pyfunction!(obsolete_line_fold, m)?)?;
    m.add_function(wrap_pyfunction!(write_headers, m)?)?;
    m.add_function(wrap_pyfunction!(write_request, m)?)?;
    m.add_function(wrap_pyfunction!(write_any_response, m)?)?;
    m.add_function(wrap_pyfunction!(_keep_alive, m)?)?;
    m.add_function(wrap_pyfunction!(_body_framing, m)?)?;
    m.add_class::<ReceiveBuffer>()?;
    m.add_class::<ContentLengthReader>()?;
    m.add_class::<ChunkedReader>()?;
    m.add_class::<Http10Reader>()?;
    m.add_class::<ChunkedWriter>()?;
    m.add_class::<ContentLengthWriter>()?;
    m.add_class::<Http10Writer>()?;
    Ok(())
}
