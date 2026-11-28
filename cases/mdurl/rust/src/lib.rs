#![forbid(unsafe_code)]
//! Rust port of mdurl 0.1.2 (encode, decode, parse, format).
//!
//! Strings cross the boundary as generalized UTF-8: a Python `str` with lone
//! surrogates is read with the "surrogatepass" error handler, so every code
//! point keeps its own byte sequence and the original behavior stays defined.

use std::borrow::Cow;
use std::collections::BTreeSet;
use std::sync::Mutex;

use pyo3::exceptions::{PyAttributeError, PyIndexError, PyRuntimeError, PyTypeError, PyUnicodeEncodeError};
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::sync::GILOnceCell;
use pyo3::types::{PyBool, PyBytes, PyList, PySlice, PyString, PyTuple, PyType};

const DECODE_DEFAULT: &[u8] = b";/?:@&=+$,#";
const ENCODE_DEFAULT: &[u8] = b";/?:@&=+$,-_.!~*'()#";
const HEX: &[u8; 16] = b"0123456789ABCDEF";

const fn table(alnum: bool, extra: &[u8]) -> [bool; 128] {
    let mut t = [false; 128];
    if alnum {
        let mut i = 0;
        while i < 128 {
            t[i] = (i as u8).is_ascii_alphanumeric();
            i += 1;
        }
    }
    let mut j = 0;
    while j < extra.len() {
        t[extra[j] as usize] = true;
        j += 1;
    }
    t
}

/// Encode: `true` means the ASCII character passes unchanged.
const ENCODE_BASE: [bool; 128] = table(true, b"");
const ENCODE_DEFAULT_TABLE: [bool; 128] = table(true, ENCODE_DEFAULT);
/// Decode: `true` means the decoded ASCII character is written back as `%XX`.
const DECODE_BASE: [bool; 128] = table(false, b"");
const DECODE_DEFAULT_TABLE: [bool; 128] = table(false, DECODE_DEFAULT);

/// Exclude strings the original has already put in its cache. Only exclude
/// strings with a non-ASCII character change behavior once cached, so only
/// those are kept.
static ENCODE_SEEN: Mutex<BTreeSet<Vec<u8>>> = Mutex::new(BTreeSet::new());
static DECODE_SEEN: Mutex<BTreeSet<Vec<u8>>> = Mutex::new(BTreeSet::new());

static URL_CLS: GILOnceCell<Py<PyType>> = GILOnceCell::new();
static TUPLE_NEW: GILOnceCell<PyObject> = GILOnceCell::new();

// ---------------------------------------------------------------- strings

fn wtf8<'a>(s: &'a Bound<'_, PyString>) -> PyResult<Cow<'a, [u8]>> {
    match s.to_str() {
        Ok(x) => Ok(Cow::Borrowed(x.as_bytes())),
        Err(_) => {
            let b = s.call_method1(intern!(s.py(), "encode"), ("utf-8", "surrogatepass"))?;
            Ok(Cow::Owned(b.downcast_into::<PyBytes>()?.as_bytes().to_vec()))
        }
    }
}

fn mkstr<'py>(py: Python<'py>, b: &[u8]) -> PyResult<Bound<'py, PyString>> {
    match std::str::from_utf8(b) {
        Ok(s) => Ok(PyString::new(py, s)),
        // PyString::from_object in pyo3 0.23 passes its &str arguments to C without a
        // terminating NUL, so call bytes.decode instead.
        Err(_) => Ok(PyBytes::new(py, b)
            .call_method1(intern!(py, "decode"), ("utf-8", "surrogatepass"))?
            .downcast_into::<PyString>()?),
    }
}

/// `str.isspace()` and the `\s` class of `re`.
#[inline]
fn is_ascii_space(c: u8) -> bool {
    matches!(c, 0x09..=0x0D | 0x1C..=0x20)
}

#[inline]
fn is_space_cp(cp: u32) -> bool {
    if cp < 0x80 {
        return is_ascii_space(cp as u8);
    }
    matches!(cp, 0x85 | 0xA0 | 0x1680 | 0x2000..=0x200A | 0x2028 | 0x2029 | 0x202F | 0x205F | 0x3000)
}

// ---------------------------------------------------------------- caches

fn exclude_table(ex: &[u8], base: [bool; 128], seen: &Mutex<BTreeSet<Vec<u8>>>) -> PyResult<[bool; 128]> {
    let mut t = base;
    for &c in ex {
        if c >= 0x80 {
            // The original stores the cache list before it fills it, and the fill
            // fails at the first non-ASCII character. A later call finds the
            // partly filled list and uses it without an error.
            let mut set = seen.lock().unwrap_or_else(|e| e.into_inner());
            if set.insert(ex.to_vec()) {
                return Err(PyIndexError::new_err("list assignment index out of range"));
            }
            break;
        }
        t[c as usize] = true;
    }
    Ok(t)
}

// ---------------------------------------------------------------- encode

const fn pct_table() -> [[u8; 3]; 256] {
    let mut t = [[0u8; 3]; 256];
    let mut i = 0;
    while i < 256 {
        t[i] = [b'%', HEX[i >> 4], HEX[i & 15]];
        i += 1;
    }
    t
}
const PCT: [[u8; 3]; 256] = pct_table();

#[inline(always)]
fn pct(out: &mut Vec<u8>, c: u8) {
    out.extend_from_slice(&PCT[c as usize]);
}

fn ascii_str<'py>(py: Python<'py>, out: &[u8]) -> PyResult<Bound<'py, PyString>> {
    match std::str::from_utf8(out) {
        Ok(s) => Ok(PyString::new(py, s)),
        Err(_) => Err(PyRuntimeError::new_err("mdurl: internal encode error")),
    }
}

#[inline]
fn is_hex_cp(c: u32) -> bool {
    c < 128 && (c as u8).is_ascii_hexdigit()
}

/// The encode loop over UTF-32 units. Err(i) means a surrogate pair at unit i.
fn encode_units(u: &[[u8; 4]], t: &[bool; 128], keep: bool, out: &mut Vec<u8>) -> Result<(), usize> {
    let n = u.len();
    let mut i = 0;
    while i < n {
        let c = u32::from_le_bytes(u[i]);
        if c < 0x80 {
            if c == 0x25 && keep && i + 2 < n && is_hex_cp(u32::from_le_bytes(u[i + 1])) && is_hex_cp(u32::from_le_bytes(u[i + 2])) {
                out.extend_from_slice(&[b'%', u[i + 1][0], u[i + 2][0]]);
                i += 3;
                continue;
            }
            if t[c as usize] {
                out.push(c as u8);
            } else {
                pct(out, c as u8);
            }
            i += 1;
            continue;
        }
        if (0xD800..=0xDFFF).contains(&c) {
            if c <= 0xDBFF && i + 1 < n && (0xDC00..=0xDFFF).contains(&u32::from_le_bytes(u[i + 1])) {
                return Err(i);
            }
            out.extend_from_slice(b"%EF%BF%BD");
            i += 1;
            continue;
        }
        if c < 0x800 {
            pct(out, 0xC0 | (c >> 6) as u8);
            pct(out, 0x80 | (c & 0x3F) as u8);
        } else if c < 0x10000 {
            pct(out, 0xE0 | (c >> 12) as u8);
            pct(out, 0x80 | ((c >> 6) & 0x3F) as u8);
            pct(out, 0x80 | (c & 0x3F) as u8);
        } else {
            pct(out, 0xF0 | (c >> 18) as u8);
            pct(out, 0x80 | ((c >> 12) & 0x3F) as u8);
            pct(out, 0x80 | ((c >> 6) & 0x3F) as u8);
            pct(out, 0x80 | (c & 0x3F) as u8);
        }
        i += 1;
    }
    Ok(())
}

#[pyfunction]
#[pyo3(signature = (string, exclude = None, *, keep_escaped = None))]
fn encode<'py>(
    py: Python<'py>,
    string: &Bound<'py, PyString>,
    exclude: Option<&Bound<'py, PyString>>,
    keep_escaped: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyString>> {
    let t = match exclude {
        None => ENCODE_DEFAULT_TABLE,
        Some(e) => exclude_table(&wtf8(e)?, ENCODE_BASE, &ENCODE_SEEN)?,
    };
    let keep = match keep_escaped {
        None => true,
        Some(k) => k.is_truthy()?,
    };
    // A long non-ASCII str is cheaper to read as UTF-32 than as UTF-8.
    let len = string.len()?;
    if len >= 128 && !string.call_method0(intern!(py, "isascii"))?.is_truthy()? {
        let wide = string
            .call_method1(intern!(py, "encode"), ("utf-32-le", "surrogatepass"))?
            .downcast_into::<PyBytes>()?;
        let mut out: Vec<u8> = Vec::with_capacity(len * 12);
        if let Err(i) = encode_units(wide.as_bytes().as_chunks::<4>().0, &t, keep, &mut out) {
            let pair = string.get_item(PySlice::new(py, i as isize, i as isize + 2, 1))?.unbind();
            return Err(PyUnicodeEncodeError::new_err((
                "utf-8".to_string(),
                pair,
                0usize,
                2usize,
                "surrogates not allowed".to_string(),
            )));
        }
        return ascii_str(py, &out);
    }
    let b = wtf8(string)?;
    let b: &[u8] = &b;
    let n = b.len();
    let mut out: Vec<u8> = Vec::with_capacity(n * 3);
    let mut i = 0;
    while i < n {
        let c = b[i];
        if c < 0x80 {
            if c == b'%' && keep && i + 2 < n && b[i + 1].is_ascii_hexdigit() && b[i + 2].is_ascii_hexdigit() {
                out.extend_from_slice(&b[i..i + 3]);
                i += 3;
                continue;
            }
            if t[c as usize] {
                out.push(c);
            } else {
                pct(&mut out, c);
            }
            i += 1;
            continue;
        }
        if c == 0xED && b[i + 1] >= 0xA0 {
            // A surrogate code point. A high one followed by a low one goes to
            // urllib.parse.quote as two code points, which cannot be encoded.
            if b[i + 1] < 0xB0 && i + 3 < n && b[i + 3] == 0xED && b[i + 4] >= 0xB0 {
                let pair = mkstr(py, &b[i..i + 6])?.unbind();
                return Err(PyUnicodeEncodeError::new_err((
                    "utf-8".to_string(),
                    pair,
                    0usize,
                    2usize,
                    "surrogates not allowed".to_string(),
                )));
            }
            out.extend_from_slice(b"%EF%BF%BD");
            i += 3;
            continue;
        }
        let len = if c >= 0xF0 { 4 } else if c >= 0xE0 { 3 } else { 2 };
        for k in 0..len {
            pct(&mut out, b[i + k]);
        }
        i += len;
    }
    ascii_str(py, &out)
}

// ---------------------------------------------------------------- decode

const fn hexval_table() -> [u8; 256] {
    let mut t = [0xFFu8; 256];
    let mut i = 0;
    while i < 10 {
        t[b'0' as usize + i] = i as u8;
        i += 1;
    }
    let mut j = 0;
    while j < 6 {
        t[b'a' as usize + j] = 10 + j as u8;
        t[b'A' as usize + j] = 10 + j as u8;
        j += 1;
    }
    t
}
const HEXVAL: [u8; 256] = hexval_table();

/// The byte of a `%XX` triple at `j` (where `b[j]` is `%`), or None.
#[inline(always)]
fn triple(b: &[u8], j: usize) -> Option<u8> {
    if j + 2 < b.len() {
        let (h, l) = (HEXVAL[b[j + 1] as usize], HEXVAL[b[j + 2] as usize]);
        if (h | l) < 16 {
            return Some((h << 4) | l);
        }
    }
    None
}

/// Where decoded text goes: a String when the input is valid UTF-8, bytes
/// otherwise (the input had lone surrogates).
trait Sink {
    fn copy(&mut self, a: usize, b: usize);
    fn ascii(&mut self, c: u8);
    fn ch(&mut self, c: char);
}

struct StrSink<'a> {
    src: &'a str,
    out: String,
}

impl Sink for StrSink<'_> {
    #[inline]
    fn copy(&mut self, a: usize, b: usize) {
        self.out.push_str(&self.src[a..b]);
    }
    #[inline]
    fn ascii(&mut self, c: u8) {
        self.out.push(c as char);
    }
    #[inline]
    fn ch(&mut self, c: char) {
        self.out.push(c);
    }
}

struct ByteSink<'a> {
    src: &'a [u8],
    out: Vec<u8>,
}

impl Sink for ByteSink<'_> {
    #[inline]
    fn copy(&mut self, a: usize, b: usize) {
        self.out.extend_from_slice(&self.src[a..b]);
    }
    #[inline]
    fn ascii(&mut self, c: u8) {
        self.out.push(c);
    }
    #[inline]
    fn ch(&mut self, c: char) {
        let mut buf = [0u8; 4];
        self.out.extend_from_slice(c.encode_utf8(&mut buf).as_bytes());
    }
}

/// Strict UTF-8 decoding of one sequence whose continuation bytes are already
/// checked: overlong forms, surrogates and values above U+10FFFF fail, and each
/// byte then becomes U+FFFD, as in the original.
#[inline]
fn emit<S: Sink>(out: &mut S, cp: u32, min: u32, len: usize) {
    match char::from_u32(cp) {
        Some(c) if cp >= min => out.ch(c),
        _ => {
            for _ in 0..len {
                out.ch('\u{FFFD}');
            }
        }
    }
}

/// One maximal run of `%XX` triples, as `repl_func_with_cache` treats it.
fn decode_run<S: Sink>(v: &[u8], t: &[bool; 128], out: &mut S) {
    let m = v.len();
    let mut k = 0;
    while k < m {
        let b1 = v[k];
        if b1 < 0x80 {
            if t[b1 as usize] {
                out.ascii(b'%');
                out.ascii(HEX[(b1 >> 4) as usize]);
                out.ascii(HEX[(b1 & 15) as usize]);
            } else {
                out.ascii(b1);
            }
            k += 1;
            continue;
        }
        if (b1 & 0xE0) == 0xC0 && k + 1 < m {
            let b2 = v[k + 1];
            if (b2 & 0xC0) == 0x80 {
                emit(out, ((b1 as u32 & 0x1F) << 6) | (b2 as u32 & 0x3F), 0x80, 2);
                k += 2;
                continue;
            }
        }
        if (b1 & 0xF0) == 0xE0 && k + 2 < m {
            let (b2, b3) = (v[k + 1], v[k + 2]);
            if (b2 & 0xC0) == 0x80 && (b3 & 0xC0) == 0x80 {
                emit(out, ((b1 as u32 & 0x0F) << 12) | ((b2 as u32 & 0x3F) << 6) | (b3 as u32 & 0x3F), 0x800, 3);
                k += 3;
                continue;
            }
        }
        if (b1 & 0xF8) == 0xF0 && k + 3 < m {
            let (b2, b3, b4) = (v[k + 1], v[k + 2], v[k + 3]);
            if (b2 & 0xC0) == 0x80 && (b3 & 0xC0) == 0x80 && (b4 & 0xC0) == 0x80 {
                let cp = ((b1 as u32 & 0x07) << 18) | ((b2 as u32 & 0x3F) << 12) | ((b3 as u32 & 0x3F) << 6) | (b4 as u32 & 0x3F);
                emit(out, cp, 0x10000, 4);
                k += 4;
                continue;
            }
        }
        out.ch('\u{FFFD}');
        k += 1;
    }
}

/// `re.sub(r"(%[a-f0-9]{2})+", repl, string, flags=re.IGNORECASE)`. Returns
/// false when there was no match.
fn decode_core<S: Sink>(b: &[u8], t: &[bool; 128], out: &mut S) -> bool {
    let n = b.len();
    let mut vals: Vec<u8> = Vec::new();
    let mut last = 0;
    let mut i = 0;
    while let Some(j) = find(b, i, n, b'%') {
        let Some(first) = triple(b, j) else {
            i = j + 1;
            continue;
        };
        vals.clear();
        vals.push(first);
        let mut end = j + 3;
        while end < n && b[end] == b'%' {
            match triple(b, end) {
                Some(v) => {
                    vals.push(v);
                    end += 3;
                }
                None => break,
            }
        }
        out.copy(last, j);
        decode_run(&vals, t, out);
        last = end;
        i = end;
    }
    if last == 0 {
        return false;
    }
    out.copy(last, n);
    true
}

#[pyfunction]
#[pyo3(signature = (string, exclude = None))]
fn decode<'py>(
    py: Python<'py>,
    string: &Bound<'py, PyString>,
    exclude: Option<&Bound<'py, PyString>>,
) -> PyResult<Bound<'py, PyString>> {
    let t = match exclude {
        None => DECODE_DEFAULT_TABLE,
        Some(e) => exclude_table(&wtf8(e)?, DECODE_BASE, &DECODE_SEEN)?,
    };
    if let Ok(src) = string.to_str() {
        let mut sink = StrSink { src, out: String::with_capacity(src.len()) };
        if !decode_core(src.as_bytes(), &t, &mut sink) {
            sink.out.push_str(src);
        }
        return Ok(PyString::new(py, &sink.out));
    }
    let b = wtf8(string)?;
    let mut sink = ByteSink { src: &b, out: Vec::with_capacity(b.len()) };
    if !decode_core(&b, &t, &mut sink) {
        sink.out.extend_from_slice(&b);
    }
    mkstr(py, &sink.out)
}

// ---------------------------------------------------------------- parse
//
// The parser works on code points: the bytes of an ASCII str, or the UTF-32
// units of any other str. All positions are code point indices, so the result
// fields are slices of the input str and need no transcoding.

trait Unit: Copy {
    fn cp(self) -> u32;
}

impl Unit for u8 {
    #[inline]
    fn cp(self) -> u32 {
        self as u32
    }
}

impl Unit for [u8; 4] {
    #[inline]
    fn cp(self) -> u32 {
        u32::from_le_bytes(self)
    }
}

type Span = (usize, usize);

#[derive(Default)]
struct Parsed {
    protocol: Option<Span>,
    slashes: bool,
    auth: Option<Span>,
    port: Option<Span>,
    hostname: Option<Span>,
    hash: Option<Span>,
    search: Option<Span>,
    pathname: Option<Span>,
    /// When set, `rest` was rebuilt as `url[a] + url[b]`, and hash, search and
    /// pathname index into that new string.
    rebuilt: Option<(Span, Span)>,
}

#[inline]
fn is_ascii_cp(c: u32, b: u8) -> bool {
    c == b as u32
}

#[inline]
fn is_non_host(c: u32) -> bool {
    c < 128
        && matches!(
            c as u8,
            b'%' | b'/' | b'?' | b';' | b'#' | b'\'' | b'{' | b'}' | b'|' | b'\\' | b'^' | b'`' | b'<' | b'>' | b'"' | b' ' | b'\r' | b'\n' | b'\t'
        )
}

#[inline]
fn is_host_char(c: u32) -> bool {
    c < 128 && {
        let c = c as u8;
        c.is_ascii_alphanumeric() || c == b'+' || c == b'_' || c == b'-'
    }
}

/// `[a-z0-9.+-]` with re.IGNORECASE. Under Unicode case folding the class also
/// holds U+0130, U+0131, U+017F and U+212A.
#[inline]
fn is_proto_char(c: u32) -> bool {
    if c < 128 {
        let c = c as u8;
        c.is_ascii_alphanumeric() || c == b'.' || c == b'+' || c == b'-'
    } else {
        matches!(c, 0x130 | 0x131 | 0x17F | 0x212A)
    }
}

const SLASHED: [&[u8]; 5] = [b"http:", b"https:", b"ftp:", b"gopher:", b"file:"];

fn is_slashed<T: Unit>(proto: &[T], lower: bool) -> bool {
    // str.lower() maps a non-ASCII character to ASCII only for U+212A (to "k"),
    // and no key holds a "k", so only an ASCII protocol can match.
    SLASHED.iter().any(|key| {
        key.len() == proto.len()
            && key.iter().zip(proto).all(|(&k, &c)| {
                let c = c.cp();
                c < 128 && (if lower { (c as u8).to_ascii_lowercase() } else { c as u8 }) == k
            })
    })
}

/// First `ch` in `u[a..b]`. Blocks of 64 units are tested without an early
/// exit so that the compiler can vectorize the test.
#[inline(always)]
fn find<T: Unit>(u: &[T], a: usize, b: usize, ch: u8) -> Option<usize> {
    let s = &u[a..b];
    let ch = ch as u32;
    // A short scalar look first: matches are often close.
    let head = s.len().min(16);
    if let Some(i) = s[..head].iter().position(|&x| x.cp() == ch) {
        return Some(a + i);
    }
    let mut base = head;
    for chunk in s[head..].chunks_exact(64) {
        if chunk.iter().fold(false, |acc, &x| acc | (x.cp() == ch)) {
            break;
        }
        base += 64;
    }
    s[base..].iter().position(|&x| x.cp() == ch).map(|i| a + base + i)
}

/// hash, search and pathname from `rest`, as spans relative to `base`.
fn tail<T: Unit>(u: &[T], a: usize, b: usize, p: &mut Parsed) {
    let mut end = b;
    if let Some(h) = find(u, a, end, b'#') {
        p.hash = Some((h, end));
        end = h;
    }
    if let Some(q) = find(u, a, end, b'?') {
        p.search = Some((q, end));
        end = q;
    }
    if end > a {
        p.pathname = Some((a, end));
    }
}

fn parse_impl<T: Unit>(u: &[T], slashes_denote_host: bool) -> Parsed {
    let mut p = Parsed::default();
    let c = |i: usize| u[i].cp();

    // rest.strip()
    let mut rs = 0;
    let mut re = u.len();
    while rs < re && is_space_cp(c(rs)) {
        rs += 1;
    }
    while re > rs && is_space_cp(c(re - 1)) {
        re -= 1;
    }

    if !slashes_denote_host && find(u, 0, u.len(), b'#').is_none() {
        // ^(//?(?!/)[^?\s]*)(\?[^\s]*)?$
        if rs < re && is_ascii_cp(c(rs), b'/') {
            let mut ok = true;
            let mut s = rs + 1;
            if s < re && is_ascii_cp(c(s), b'/') {
                s += 1;
                if s < re && is_ascii_cp(c(s), b'/') {
                    ok = false;
                }
            }
            if ok && !(s..re).any(|i| is_space_cp(c(i))) {
                let e = find(u, s, re, b'?').unwrap_or(re);
                p.pathname = Some((rs, e));
                if e < re {
                    p.search = Some((e, re));
                }
                return p;
            }
        }
    }

    // ^([a-z0-9.+-]+:) with re.IGNORECASE
    let mut k = rs;
    while k < re && is_proto_char(c(k)) {
        k += 1;
    }
    let mut proto: &[T] = &[];
    if k > rs && k < re && is_ascii_cp(c(k), b':') {
        proto = &u[rs..k + 1];
        p.protocol = Some((rs, k + 1));
        rs = k + 1;
    }
    let has_proto = !proto.is_empty();
    let lower_slashed = is_slashed(proto, true);
    let hostless = proto.len() == 11 && proto.iter().zip(b"javascript:").all(|(&x, &y)| is_ascii_cp(x.cp(), y));

    let starts_slashes = re - rs >= 2 && is_ascii_cp(c(rs), b'/') && is_ascii_cp(c(rs + 1), b'/');
    // ^//[^@/]+@[^@/]+
    let user_at_host = || {
        if !starts_slashes {
            return false;
        }
        let s = rs + 2;
        match (s..re).find(|&i| is_ascii_cp(c(i), b'@') || is_ascii_cp(c(i), b'/')) {
            Some(j) => {
                is_ascii_cp(c(j), b'@') && j > s && j + 1 < re && !is_ascii_cp(c(j + 1), b'@') && !is_ascii_cp(c(j + 1), b'/')
            }
            None => false,
        }
    };

    let mut slashes = false;
    if slashes_denote_host || has_proto || user_at_host() {
        slashes = starts_slashes;
        if slashes && !(has_proto && hostless) {
            rs += 2;
            p.slashes = true;
        }
    }

    if !hostless && (slashes || (has_proto && !is_slashed(proto, false))) {
        let lim = (rs..re)
            .find(|&i| is_ascii_cp(c(i), b'/') || is_ascii_cp(c(i), b'?') || is_ascii_cp(c(i), b'#'))
            .unwrap_or(re);
        if let Some(a) = (rs..lim).rev().find(|&i| is_ascii_cp(c(i), b'@')) {
            p.auth = Some((rs, a));
            rs = a + 1;
        }

        let mut he = (rs..re).find(|&i| is_non_host(c(i))).unwrap_or(re);
        if he > rs && is_ascii_cp(c(he - 1), b':') {
            he -= 1;
        }
        let (hs, mut he2) = (rs, he);
        rs = he;

        // parse_host: `:[0-9]*$`
        if let Some(q) = (hs..he2).rev().find(|&i| is_ascii_cp(c(i), b':')) {
            if (q + 1..he2).all(|i| c(i) < 128 && (c(i) as u8).is_ascii_digit()) {
                if he2 - q > 1 {
                    p.port = Some((q + 1, he2));
                }
                he2 = q;
            }
        }
        let (mut ns, mut ne) = (hs, he2);
        let ipv6 = ne > ns && is_ascii_cp(c(ns), b'[') && is_ascii_cp(c(ne - 1), b']');

        if !ipv6 {
            let mut start = ns;
            while start <= ne {
                let end = find(u, start, ne, b'.').unwrap_or(ne);
                let len = end - start;
                if len > 0
                    && !(len <= 63 && (start..end).all(|i| is_host_char(c(i))))
                    && !(len <= 63 && (start..end).all(|i| c(i) >= 0x80 || is_host_char(c(i))))
                {
                    let g1 = (start..end.min(start + 63)).take_while(|&i| is_host_char(c(i))).count();
                    p.rebuilt = Some(((start + g1, ne), (rs, re)));
                    ne = start + g1;
                    break;
                }
                start = end + 1;
            }
        }
        if ne - ns > 255 {
            ne = ns;
        }
        if ipv6 && ne > ns {
            ns += 1;
            ne -= 1;
        }
        p.hostname = Some((ns, ne));
    }

    match p.rebuilt {
        Some(((a1, b1), (a2, b2))) => {
            let joined: Vec<T> = u[a1..b1].iter().chain(&u[a2..b2]).copied().collect();
            tail(&joined, 0, joined.len(), &mut p);
        }
        None => tail(u, rs, re, &mut p),
    }
    if lower_slashed && p.hostname.is_some_and(|(a, b)| b > a) && p.pathname.is_none() {
        p.pathname = Some((0, 0));
    }
    p
}

fn url_cls(py: Python<'_>) -> PyResult<&Bound<'_, PyType>> {
    URL_CLS
        .get(py)
        .map(|c| c.bind(py))
        .ok_or_else(|| PyRuntimeError::new_err("mdurl._url is not loaded"))
}

/// A str to cut fields from: the bytes of an ASCII str, or the str itself.
enum Src<'a, 'py> {
    Ascii(&'a str),
    Str(Bound<'py, PyString>),
}

impl Src<'_, '_> {
    fn cut(&self, py: Python<'_>, span: Option<Span>) -> PyResult<PyObject> {
        let Some((a, b)) = span else { return Ok(py.None()) };
        Ok(match self {
            Src::Ascii(text) => PyString::new(py, &text[a..b]).into_any().unbind(),
            Src::Str(s) => s.get_item(PySlice::new(py, a as isize, b as isize, 1))?.unbind(),
        })
    }
}

#[pyfunction]
#[pyo3(signature = (url, *, slashes_denote_host = None))]
fn parse<'py>(
    py: Python<'py>,
    url: &Bound<'py, PyAny>,
    slashes_denote_host: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let cls = url_cls(py)?;
    let s = match url.downcast::<PyString>() {
        Ok(s) => s,
        Err(_) => {
            if url.is_instance(cls)? {
                return Ok(url.clone());
            }
            return Err(PyAttributeError::new_err("object has no attribute 'strip'"));
        }
    };
    let sdh = match slashes_denote_host {
        None => false,
        Some(o) => o.is_truthy()?,
    };

    let ascii = s.call_method0(intern!(py, "isascii"))?.is_truthy()?;
    let wide: Bound<'py, PyBytes>;
    let text: &str;
    let p = if ascii {
        text = s.to_str()?;
        parse_impl(text.as_bytes(), sdh)
    } else {
        text = "";
        wide = s.call_method1(intern!(py, "encode"), ("utf-32-le", "surrogatepass"))?.downcast_into::<PyBytes>()?;
        parse_impl(wide.as_bytes().as_chunks::<4>().0, sdh)
    };

    let head = if ascii { Src::Ascii(text) } else { Src::Str(s.clone()) };
    let rebuilt_text: String;
    let tail_src = match p.rebuilt {
        None => None,
        Some(((a1, b1), (a2, b2))) => Some(if ascii {
            rebuilt_text = [&text[a1..b1], &text[a2..b2]].concat();
            Src::Ascii(&rebuilt_text)
        } else {
            let one = head.cut(py, Some((a1, b1)))?;
            let two = head.cut(py, Some((a2, b2)))?;
            Src::Str(one.bind(py).add(two.bind(py))?.downcast_into::<PyString>()?)
        }),
    };
    let tsrc = tail_src.as_ref().unwrap_or(&head);
    let pathname = if p.pathname == Some((0, 0)) {
        Some(PyString::new(py, "").into_any().unbind())
    } else {
        None
    };

    let fields = PyTuple::new(
        py,
        [
            head.cut(py, p.protocol)?,
            PyBool::new(py, p.slashes).to_owned().into_any().unbind(),
            head.cut(py, p.auth)?,
            head.cut(py, p.port)?,
            head.cut(py, p.hostname)?,
            tsrc.cut(py, p.hash)?,
            tsrc.cut(py, p.search)?,
            match pathname {
                Some(x) => x,
                None => tsrc.cut(py, p.pathname)?,
            },
        ],
    )?;
    let new = TUPLE_NEW
        .get(py)
        .ok_or_else(|| PyRuntimeError::new_err("mdurl._url is not loaded"))?;
    new.bind(py).call1((cls, fields))
}

// ---------------------------------------------------------------- format

/// Adds `value or ""` to the parts: nothing for a false value, the str for a
/// non-empty str, TypeError for any other true value.
fn add_text<'py>(parts: &mut Vec<Bound<'py, PyAny>>, v: Bound<'py, PyAny>) -> PyResult<bool> {
    if v.is_none() {
        return Ok(false);
    }
    let is_str = v.downcast::<PyString>().is_ok();
    if !v.is_truthy()? {
        return Ok(false);
    }
    if !is_str {
        return Err(PyTypeError::new_err("can only concatenate str to str"));
    }
    parts.push(v);
    Ok(true)
}

#[pyfunction]
#[pyo3(name = "format", signature = (url))]
fn format_url<'py>(py: Python<'py>, url: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let fast = match URL_CLS.get(py) {
        Some(c) if url.get_type().is(c.bind(py)) => url.downcast::<PyTuple>().ok(),
        _ => None,
    };
    let field = |i: usize, name: &Bound<'py, PyString>| -> PyResult<Bound<'py, PyAny>> {
        match fast {
            Some(t) => t.get_item(i),
            None => url.getattr(name),
        }
    };
    let mut parts: Vec<Bound<'py, PyAny>> = Vec::with_capacity(12);
    add_text(&mut parts, field(0, intern!(py, "protocol"))?)?;
    if field(1, intern!(py, "slashes"))?.is_truthy()? {
        parts.push(intern!(py, "//").clone().into_any());
    }
    if add_text(&mut parts, field(2, intern!(py, "auth"))?)? {
        parts.push(intern!(py, "@").clone().into_any());
    }
    let host = field(4, intern!(py, "hostname"))?;
    if host.is_truthy()? && host.downcast::<PyString>().is_ok() && host.contains(intern!(py, ":"))? {
        parts.push(intern!(py, "[").clone().into_any());
        parts.push(host);
        parts.push(intern!(py, "]").clone().into_any());
    } else {
        add_text(&mut parts, host)?;
    }
    let port = field(3, intern!(py, "port"))?;
    if port.is_truthy()? {
        parts.push(intern!(py, ":").clone().into_any());
        add_text(&mut parts, port)?;
    }
    add_text(&mut parts, field(7, intern!(py, "pathname"))?)?;
    add_text(&mut parts, field(6, intern!(py, "search"))?)?;
    add_text(&mut parts, field(5, intern!(py, "hash"))?)?;
    intern!(py, "").call_method1(intern!(py, "join"), (PyList::new(py, parts)?,))
}

// ---------------------------------------------------------------- module

#[pyfunction]
fn _setup(py: Python<'_>, url: Bound<'_, PyType>, tuple_new: Bound<'_, PyAny>) -> PyResult<()> {
    let _ = URL_CLS.set(py, url.unbind());
    let _ = TUPLE_NEW.set(py, tuple_new.unbind());
    Ok(())
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(encode, m)?)?;
    m.add_function(wrap_pyfunction!(decode, m)?)?;
    m.add_function(wrap_pyfunction!(parse, m)?)?;
    m.add_function(wrap_pyfunction!(format_url, m)?)?;
    m.add_function(wrap_pyfunction!(_setup, m)?)?;
    Ok(())
}
