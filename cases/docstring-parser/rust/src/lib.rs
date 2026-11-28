#![forbid(unsafe_code)]
//! Rust core of docstring_parser: splitting, matching and composing.

use pyo3::exceptions::PyIndexError;
use pyo3::prelude::*;
use pyo3::sync::GILOnceCell;
use pyo3::types::{PyBytes, PyList, PyString};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use regex::Regex;
use std::sync::OnceLock;

struct Cls {
    doc: PyObject,
    meta: PyObject,
    param: PyObject,
    returns: PyObject,
    raises: PyObject,
    deprecated: PyObject,
    example: PyObject,
    perr: PyObject,
    styles: Vec<PyObject>,
}

static CLS: GILOnceCell<Cls> = GILOnceCell::new();

fn cls(py: Python<'_>) -> &Cls {
    CLS.get(py).expect("docstring_parser._core.init was not called")
}

enum E {
    Parse(String),
    Index,
    Py(PyErr),
}

impl From<PyErr> for E {
    fn from(e: PyErr) -> Self {
        E::Py(e)
    }
}

type R<T> = Result<T, E>;

fn to_py(py: Python<'_>, e: E) -> PyErr {
    match e {
        E::Py(e) => e,
        E::Index => PyIndexError::new_err("list index out of range"),
        E::Parse(msg) => match pstr(py, &msg, BASE.load(Ordering::Relaxed)).and_then(|m| cls(py).perr.bind(py).call1((m,))) {
            Ok(v) => PyErr::from_value(v),
            Err(e) => e,
        },
    }
}

// Lone surrogates: Python maps them to a free private-use block at BASE before
// calling in; strings read from objects map the same way, results map back.
static BASE: AtomicU32 = AtomicU32::new(0);
static HIT: AtomicBool = AtomicBool::new(false);

fn in_block(c: u32, base: u32) -> bool {
    base != 0 && c >= base && c < base + 0x800
}

/// Python str of `s` with the private block turned back into surrogates.
fn pstr<'py>(py: Python<'py>, s: &str, base: u32) -> PyResult<Bound<'py, PyAny>> {
    if !s.chars().any(|c| in_block(c as u32, base)) {
        return Ok(PyString::new(py, s).into_any());
    }
    let mut buf = Vec::with_capacity(s.len() * 4);
    for c in s.chars() {
        let mut u = c as u32;
        if in_block(u, base) {
            u = u - base + 0xD800;
        }
        buf.extend_from_slice(&u.to_le_bytes());
    }
    PyBytes::new(py, &buf).call_method1("decode", ("utf-32-le", "surrogatepass"))
}

/// Set the private block base (0 = off); returns whether a read string collided with it.
#[pyfunction]
fn sur(base: u32) -> bool {
    BASE.store(base, Ordering::Relaxed);
    HIT.swap(false, Ordering::Relaxed)
}

/// Turn the private block back into surrogates in a parse or compose result.
#[pyfunction]
fn unsur<'py>(obj: Bound<'py, PyAny>, base: u32) -> PyResult<Bound<'py, PyAny>> {
    let py = obj.py();
    if let Ok(s) = obj.downcast::<PyString>() {
        return pstr(py, &s.to_cow()?, base);
    }
    if let Ok(l) = obj.downcast::<PyList>() {
        for i in 0..l.len() {
            l.set_item(i, unsur(l.get_item(i)?, base)?)?;
        }
        return Ok(obj);
    }
    let names: &[&str] = if obj.is_instance(cls(py).doc.bind(py))? {
        &["short_description", "long_description", "meta"]
    } else {
        &["args", "description", "arg_name", "type_name", "default", "return_name", "version", "snippet"]
    };
    for &name in names {
        if let Ok(v) = obj.getattr(name) {
            if v.is_instance_of::<PyString>() || v.is_instance_of::<PyList>() {
                obj.setattr(name, unsur(v, base)?)?;
            }
        }
    }
    Ok(obj)
}

fn repr(py: Python<'_>, s: &str) -> String {
    pstr(py, s, BASE.load(Ordering::Relaxed))
        .and_then(|p| p.repr())
        .map(|r| r.to_string())
        .unwrap_or_default()
}

// ---------- Python string semantics ----------

fn is_space(c: char) -> bool {
    c.is_whitespace() || ('\x1c'..='\x1f').contains(&c)
}

/// Python's `\\w` (str.isalnum() or "_") with the Unicode 15.1 tables of CPython 3.13.
fn is_word(c: char) -> bool {
    if c.is_ascii() {
        return c.is_ascii_alphanumeric() || c == '_';
    }
    let mut b = [0u8; 4];
    word_class().is_match(c.encode_utf8(&mut b))
}

fn strip(s: &str) -> &str {
    s.trim_matches(is_space)
}

fn clean_str(s: &str) -> Option<String> {
    let t = strip(s);
    if t.is_empty() {
        None
    } else {
        Some(t.to_string())
    }
}

fn expandtabs(s: &str) -> String {
    if !s.contains('\t') {
        return s.to_string();
    }
    let mut out = String::with_capacity(s.len() + 16);
    let mut col = 0usize;
    for c in s.chars() {
        match c {
            '\t' => {
                let n = 8 - (col % 8);
                for _ in 0..n {
                    out.push(' ');
                }
                col += n;
            }
            '\n' | '\r' => {
                out.push(c);
                col = 0;
            }
            _ => {
                out.push(c);
                col += 1;
            }
        }
    }
    out
}

/// inspect.cleandoc of Python 3.13.
fn cleandoc(doc: &str) -> String {
    let owned;
    let exp: &str = if doc.contains('\t') {
        owned = expandtabs(doc);
        &owned
    } else {
        doc
    };
    let mut margin = usize::MAX;
    for line in exp.split('\n').skip(1) {
        let content = line.trim_start_matches(' ').len();
        if content > 0 {
            margin = margin.min(line.len() - content);
        }
    }
    let mut out = String::with_capacity(exp.len());
    let mut blanks = 0usize;
    let mut started = false;
    for (i, line) in exp.split('\n').enumerate() {
        let l = if i == 0 {
            line.trim_start_matches(' ')
        } else if margin < usize::MAX {
            if line.len() >= margin { &line[margin..] } else { "" }
        } else {
            line
        };
        if l.is_empty() {
            if started {
                blanks += 1;
            }
            continue;
        }
        if started {
            for _ in 0..=blanks {
                out.push('\n');
            }
        }
        blanks = 0;
        started = true;
        out.push_str(l);
    }
    out
}

/// Byte offset of the first occurrence of `needle`; cheap for short haystacks.
fn find_sub(h: &str, needle: &str) -> Option<usize> {
    let n = needle.as_bytes();
    if h.len() < n.len() {
        return None;
    }
    h.as_bytes().windows(n.len()).position(|w| w == n)
}

/// str.splitlines() without keepends.
fn splitlines(s: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut start = 0;
    let mut it = s.char_indices().peekable();
    while let Some((i, c)) = it.next() {
        let brk = matches!(
            c,
            '\n' | '\r' | '\x0b' | '\x0c' | '\x1c' | '\x1d' | '\x1e' | '\u{85}' | '\u{2028}' | '\u{2029}'
        );
        if brk {
            out.push(&s[start..i]);
            let mut next = i + c.len_utf8();
            if c == '\r' {
                if let Some(&(_, '\n')) = it.peek() {
                    it.next();
                    next += 1;
                }
            }
            start = next;
        }
    }
    if start < s.len() {
        out.push(&s[start..]);
    }
    out
}

/// Start offsets of every line ("^" in re.M).
fn line_starts(s: &str) -> Vec<usize> {
    let mut v = vec![0];
    for (i, &b) in s.as_bytes().iter().enumerate() {
        if b == b'\n' {
            v.push(i + 1);
        }
    }
    v
}

fn line_end(s: &str, p: usize) -> usize {
    s[p..].find('\n').map(|i| p + i).unwrap_or(s.len())
}

fn first_char(s: &str) -> Option<char> {
    s.chars().next()
}

// ---------- model ----------

enum M {
    Meta(Vec<String>, Option<String>),
    Param {
        args: Vec<String>,
        desc: Option<String>,
        name: String,
        ty: Option<String>,
        opt: Option<bool>,
        def: Option<String>,
    },
    Ret {
        args: Vec<String>,
        desc: Option<String>,
        ty: Option<String>,
        gen: bool,
        name: Option<String>,
    },
    Raise(Vec<String>, Option<String>, Option<String>),
    Dep(Vec<String>, Option<String>, Option<String>),
    Ex(Vec<String>, Option<String>, Option<String>),
    Obj(PyObject),
}

#[derive(Default)]
struct Desc {
    short: Option<String>,
    long: Option<String>,
    bas: bool,
    bal: bool,
}

fn split_desc(chunk: &str) -> Desc {
    let mut d = Desc::default();
    match chunk.find('\n') {
        None => {
            d.short = if chunk.is_empty() { None } else { Some(chunk.to_string()) };
        }
        Some(i) => {
            let first = &chunk[..i];
            d.short = if first.is_empty() { None } else { Some(first.to_string()) };
            let rest = &chunk[i + 1..];
            d.bas = rest.starts_with('\n');
            d.bal = rest.ends_with("\n\n");
            d.long = clean_str(rest);
        }
    }
    d
}

fn mk_list<'py>(py: Python<'py>, v: Vec<String>) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, v)
}

/// An instance of `cls` with the attributes its __init__ would set, in the same order.
fn fill(py: Python<'_>, cls: &PyObject, items: Vec<(&Bound<'_, PyString>, PyObject)>) -> PyResult<PyObject> {
    let b = cls.bind(py);
    let obj = b.call_method1(pyo3::intern!(py, "__new__"), (b,))?;
    for (k, v) in items {
        obj.setattr(k, v)?;
    }
    Ok(obj.unbind())
}

fn meta_obj(py: Python<'_>, m: M) -> PyResult<PyObject> {
    let c = cls(py);
    let k_args = pyo3::intern!(py, "args");
    let k_desc = pyo3::intern!(py, "description");
    let k_ty = pyo3::intern!(py, "type_name");
    Ok(match m {
        M::Meta(a, d) => fill(py, &c.meta, vec![(k_args, mk_list(py, a)?.into_any().unbind()), (k_desc, d.into_pyobject(py)?.unbind())])?,
        M::Param { args, desc, name, ty, opt, def } => fill(
            py,
            &c.param,
            vec![
                (k_args, mk_list(py, args)?.into_any().unbind()),
                (k_desc, desc.into_pyobject(py)?.unbind()),
                (pyo3::intern!(py, "arg_name"), name.into_pyobject(py)?.into_any().unbind()),
                (k_ty, ty.into_pyobject(py)?.unbind()),
                (pyo3::intern!(py, "is_optional"), opt.into_pyobject(py)?.unbind()),
                (pyo3::intern!(py, "default"), def.into_pyobject(py)?.unbind()),
            ],
        )?,
        M::Ret { args, desc, ty, gen, name } => fill(
            py,
            &c.returns,
            vec![
                (k_args, mk_list(py, args)?.into_any().unbind()),
                (k_desc, desc.into_pyobject(py)?.unbind()),
                (k_ty, ty.into_pyobject(py)?.unbind()),
                (pyo3::intern!(py, "is_generator"), gen.into_pyobject(py)?.to_owned().into_any().unbind()),
                (pyo3::intern!(py, "return_name"), name.into_pyobject(py)?.unbind()),
            ],
        )?,
        M::Raise(a, d, t) => fill(
            py,
            &c.raises,
            vec![
                (k_args, mk_list(py, a)?.into_any().unbind()),
                (k_desc, d.into_pyobject(py)?.unbind()),
                (k_ty, t.into_pyobject(py)?.unbind()),
            ],
        )?,
        M::Dep(a, d, v) => c.deprecated.call1(py, (mk_list(py, a)?, d, v))?,
        M::Ex(a, s, d) => c.example.call1(py, (mk_list(py, a)?, s, d))?,
        M::Obj(o) => o,
    })
}

fn build_doc(py: Python<'_>, style: usize, d: Option<Desc>, metas: Vec<M>) -> PyResult<PyObject> {
    let c = cls(py);
    let doc = c.doc.call1(py, (c.styles[style].clone_ref(py),))?;
    let b = doc.bind(py);
    if let Some(d) = d {
        b.setattr("short_description", d.short)?;
        b.setattr("long_description", d.long)?;
        b.setattr("blank_after_short_description", d.bas)?;
        b.setattr("blank_after_long_description", d.bal)?;
    }
    if !metas.is_empty() {
        let mut objs = Vec::with_capacity(metas.len());
        for m in metas {
            objs.push(meta_obj(py, m)?);
        }
        b.setattr("meta", PyList::new(py, objs)?)?;
    }
    Ok(doc)
}

const PARAM_KW: [&str; 7] = ["param", "parameter", "arg", "argument", "attribute", "key", "keyword"];
const RAISES_KW: [&str; 4] = ["raises", "raise", "except", "exception"];
const DEPRECATION_KW: [&str; 2] = ["deprecation", "deprecated"];
const RETURNS_KW: [&str; 2] = ["return", "returns"];
const YIELDS_KW: [&str; 2] = ["yield", "yields"];
const EXAMPLES_KW: [&str; 2] = ["example", "examples"];

fn has(set: &[&str], k: &str) -> bool {
    set.contains(&k)
}

macro_rules! re {
    ($name:ident, $pat:expr) => {
        fn $name() -> &'static Regex {
            static CELL: OnceLock<Regex> = OnceLock::new();
            CELL.get_or_init(|| Regex::new($pat).expect("bad pattern"))
        }
    };
}

re!(google_typed_arg, r"^[\s\x1c-\x1f]*(.+?)[\s\x1c-\x1f]*\([\s\x1c-\x1f]*(.*[^\s\x1c-\x1f]+)[\s\x1c-\x1f]*\)");
re!(word_class, r"[[\p{L}\p{N}]&&\p{Age=V15_1}]");
re!(rest_deprecation, r"^([vV]?((?:[\d&&\p{Age=V15_1}]+)(?:\.[0-9a-zA-Z\.\x{130}\x{131}\x{17F}\x{212A}]+))) (.+)");
re!(epy_param, r"(param|keyword|type)([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??):");
re!(epy_attr, r"(ivar|cvar|var)([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??):");
re!(epy_raise, r"(raise)([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??)?:");
re!(epy_return, r"(return|rtype|yield|ytype):");
re!(epy_meta, r"([_A-z][_A-z0-9]+)(([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??)*):");

/// re.match(r".*defaults to (.+)", desc, flags=re.DOTALL) then rstrip(".").
fn defaults_to(desc: &str) -> Option<String> {
    for (i, _) in desc.rmatch_indices('d') {
        if desc[i..].starts_with("defaults to ") && i + 12 < desc.len() {
            return Some(desc[i + 12..].trim_end_matches('.').to_string());
        }
    }
    None
}

// ---------- Google ----------

struct GSection {
    title: String,
    key: String,
    ty: i64,
}

fn multiple_pattern(text: &str) -> bool {
    // (\s*[^:\s]+:)
    let t = text.trim_start_matches(is_space);
    let run: usize = t
        .char_indices()
        .find(|&(_, c)| c == ':' || is_space(c))
        .map(|(i, _)| i)
        .unwrap_or(t.len());
    if run > 0 && t[run..].starts_with(':') {
        return true;
    }
    // ([^:]*\]:.*)
    if let Some(c) = text.find(':') {
        return text[..c].ends_with(']');
    }
    false
}

fn g_single(py: Python<'_>, key: &str, desc: String) -> R<M> {
    let _ = py;
    let args = vec![key.to_string()];
    if has(&RETURNS_KW, key) || has(&YIELDS_KW, key) {
        return Ok(M::Ret { args, desc: Some(desc), ty: None, gen: has(&YIELDS_KW, key), name: None });
    }
    if has(&RAISES_KW, key) {
        return Ok(M::Raise(args, Some(desc), None));
    }
    if has(&EXAMPLES_KW, key) {
        return Ok(M::Ex(args, None, Some(desc)));
    }
    if has(&PARAM_KW, key) {
        return Err(E::Parse("Expected paramenter name.".into()));
    }
    Ok(M::Meta(args, Some(desc)))
}

/// GOOGLE_TYPED_ARG_REGEX.match: a fast path for plain one-line specs, the regex otherwise.
fn typed_arg(s: &str) -> Option<(String, String)> {
    let simple = !s.starts_with(' ') && s.ends_with(')') && !s.chars().any(|c| c != ' ' && is_space(c));
    if simple {
        if let Some(i) = s.find('(') {
            if i < s.len() - 1 {
                let name = s[..i].trim_end_matches(' ');
                let ty = s[i + 1..s.len() - 1].trim_matches(' ');
                if !name.is_empty() && !ty.is_empty() {
                    return Some((name.to_string(), ty.to_string()));
                }
            }
        }
    }
    let c = google_typed_arg().captures(s)?;
    Some((c.get(1).map_or("", |m| m.as_str()).to_string(), c.get(2).map_or("", |m| m.as_str()).to_string()))
}

/// GOOGLE_ARG_DESC_REGEX.match(desc).group(1).
fn arg_desc_default(desc: &str) -> Option<String> {
    let line = &desc[..desc.find('\n').unwrap_or(desc.len())];
    for (j, _) in line.rmatch_indices('.') {
        if !line[j..].starts_with(". Defaults to ") {
            continue;
        }
        let rest = &line[j + 14..];
        if let Some(d) = rest.rfind('.') {
            if d >= 1 {
                return Some(rest[..d].to_string());
            }
        }
    }
    None
}

fn g_multi(key: &str, before: String, desc: String) -> M {
    if has(&PARAM_KW, key) {
        let (name, ty, opt) = match typed_arg(&before) {
            Some((name, ty)) => {
                let mut ty = ty;
                let opt = if ty.ends_with(", optional") {
                    ty.truncate(ty.len() - 10);
                    true
                } else if ty.ends_with('?') {
                    ty.truncate(ty.len() - 1);
                    true
                } else {
                    false
                };
                (name, Some(ty), Some(opt))
            }
            None => (before.clone(), None, None),
        };
        let def = arg_desc_default(&desc);
        return M::Param {
            args: vec![key.to_string(), before],
            desc: Some(desc),
            name,
            ty,
            opt,
            def,
        };
    }
    if has(&RETURNS_KW, key) || has(&YIELDS_KW, key) {
        return M::Ret {
            args: vec![key.to_string(), before.clone()],
            desc: Some(desc),
            ty: Some(before),
            gen: has(&YIELDS_KW, key),
            name: None,
        };
    }
    if has(&RAISES_KW, key) {
        return M::Raise(vec![key.to_string(), before.clone()], Some(desc), Some(before));
    }
    M::Meta(vec![key.to_string(), before], Some(desc))
}

fn g_build_meta(py: Python<'_>, text: &str, sec: &GSection) -> R<M> {
    if (sec.ty == 2 && !multiple_pattern(text)) || sec.ty == 0 {
        return g_single(py, &sec.key, text.to_string());
    }
    let Some(ci) = text.find(':') else {
        return Err(E::Parse(format!("Expected a colon in {}.", repr(py, text))));
    };
    let mut before = text[..ci].to_string();
    let mut desc = text[ci + 1..].to_string();
    if !before.is_empty() && before.contains('\n') {
        let i = before.find('\n').unwrap_or(0);
        before = format!("{}{}", &before[..i], cleandoc(&before[i + 1..]));
    }
    if !desc.is_empty() {
        if desc.starts_with(' ') {
            desc.remove(0);
        }
        if let Some(i) = desc.find('\n') {
            desc = format!("{}\n{}", &desc[..i], cleandoc(&desc[i + 1..]));
        }
        desc = desc.trim_matches('\n').to_string();
    }
    Ok(g_multi(&sec.key, before, desc))
}

fn google_impl(py: Python<'_>, text: &str, secs: &[GSection], colon: bool) -> R<(Desc, Vec<M>)> {
    let text = cleandoc(text);
    let find = |title: &str| secs.iter().position(|s| s.title == title);
    // titles_re matches: (line_start, line_end, section index)
    let mut matches: Vec<(usize, usize, usize)> = Vec::new();
    for p in line_starts(&text) {
        let e = line_end(&text, p);
        let line = text[p..e].trim_end_matches([' ', '\t', '\r', '\x0c', '\x0b']);
        let core = if colon {
            match line.strip_suffix(':') {
                Some(c) => c,
                None => continue,
            }
        } else {
            line
        };
        if let Some(i) = find(core) {
            matches.push((p, e, i));
        }
    }
    let desc_end = matches.first().map_or(text.len(), |m| m.0);
    let d = split_desc(&text[..desc_end]);
    let mut metas = Vec::new();
    if matches.is_empty() {
        return Ok((d, metas));
    }
    let mut chunks: Vec<(usize, &str)> = Vec::new();
    for (j, m) in matches.iter().enumerate() {
        let end = matches.get(j + 1).map_or(text.len(), |n| n.0);
        let mut det = &text[m.1..end];
        let cut = det
            .match_indices('\n')
            .map(|(i, _)| i)
            .find(|&i| first_char(&det[i + 1..]).is_some_and(|c| !is_space(c)));
        if let Some(i) = cut {
            det = &det[..i];
        }
        let val = det.trim_matches('\n');
        if let Some(slot) = chunks.iter_mut().find(|(i, _)| secs[*i].title == secs[m.2].title) {
            slot.1 = val;
        } else {
            chunks.push((m.2, val));
        }
    }
    for (si, chunk) in chunks {
        g_chunk(py, &secs[si], chunk, &mut metas)?;
    }
    Ok((d, metas))
}

fn g_chunk(py: Python<'_>, sec: &GSection, chunk: &str, metas: &mut Vec<M>) -> R<()> {
        let ilen: usize = chunk
            .char_indices()
            .find(|&(_, c)| !is_space(c))
            .map(|(i, _)| i)
            .unwrap_or(chunk.len());
        let indent = &chunk[..ilen];
        if sec.ty == 0 || sec.ty == 2 {
            let part = cleandoc(chunk);
            metas.push(g_build_meta(py, &part, sec)?);
            return Ok(());
        }
        let mut cm: Vec<(usize, usize)> = Vec::new();
        let mut last = 0usize;
        for p in line_starts(chunk) {
            if p < last {
                continue;
            }
            if chunk[p..].starts_with(indent) {
                let q = p + indent.len();
                if let Some(c) = first_char(&chunk[q..]) {
                    if !is_space(c) {
                        cm.push((p, q));
                        last = q;
                    }
                }
            }
        }
        if cm.is_empty() {
            return Err(E::Parse(format!("No specification for \"{}\": \"{}\"", sec.title, chunk)));
        }
        for j in 0..cm.len() {
            let end = cm.get(j + 1).map_or(chunk.len(), |n| n.0);
            let part = chunk[cm[j].1..end].trim_matches('\n');
            metas.push(g_build_meta(py, part, sec)?);
        }
    Ok(())
}

#[pyfunction]
fn google_finish(py: Python<'_>, desc: &str, chunks: Vec<(String, String, i64, String)>) -> PyResult<PyObject> {
    let d = split_desc(desc);
    let mut metas = Vec::new();
    for (title, key, ty, chunk) in chunks {
        g_chunk(py, &GSection { title, key, ty }, &chunk, &mut metas).map_err(|e| to_py(py, e))?;
    }
    build_doc(py, 1, Some(d), metas)
}

#[pyfunction]
#[pyo3(signature = (text, sections, colon))]
fn google_parse(py: Python<'_>, text: Option<&str>, sections: Vec<(String, String, i64)>, colon: bool) -> PyResult<PyObject> {
    let text = match text {
        Some(t) if !t.is_empty() => t,
        _ => return build_doc(py, 1, None, vec![]),
    };
    let secs: Vec<GSection> = sections.into_iter().map(|(title, key, ty)| GSection { title, key, ty }).collect();
    let (d, metas) = google_impl(py, text, &secs, colon).map_err(|e| to_py(py, e))?;
    build_doc(py, 1, Some(d), metas)
}

// ---------- Numpydoc ----------

fn np_header(text: &str, p: usize, title: &str, sphinx: bool) -> Option<usize> {
    let s = &text[p..];
    if sphinx {
        let t = s.strip_prefix("..")?;
        let t = t.trim_start_matches(is_space);
        let t = t.strip_prefix(title)?;
        let t = t.trim_start_matches(is_space);
        let t = t.strip_prefix("::")?;
        return Some(text.len() - t.len());
    }
    if !s.starts_with(title) {
        return None;
    }
    let ndash = title.chars().count();
    let mut k = p + title.len();
    let bytes = text.as_bytes();
    loop {
        let c = first_char(&text[k..])?;
        if c == '\n' {
            let r0 = k + 1;
            let rest = &text[r0..];
            if rest.len() >= ndash && rest.as_bytes()[..ndash].iter().all(|&b| b == b'-') {
                let r = r0 + ndash;
                let w = r + (text[r..].len() - text[r..].trim_start_matches(is_space).len());
                // greedy \s* then $; positions inside the whitespace run step back by char
                let mut pos = w;
                loop {
                    if pos == text.len() || bytes[pos] == b'\n' {
                        return Some(pos);
                    }
                    if pos == r {
                        break;
                    }
                    pos -= 1;
                    while !text.is_char_boundary(pos) {
                        pos -= 1;
                    }
                }
            }
        } else if !is_space(c) {
            return None;
        }
        k += c.len_utf8();
    }
}

fn param_key(key: &str) -> (String, Option<String>) {
    match key.find(':') {
        Some(c) => {
            let name = key[..c].trim_end_matches(is_space);
            let ty = key[c + 1..].trim_start_matches(is_space);
            (name.to_string(), Some(ty.to_string()))
        }
        None => (key.to_string(), None),
    }
}

fn default_in_desc(v: &str) -> Option<String> {
    if find_sub(v, "efault").is_none() {
        return None;
    }
    let chars: Vec<(usize, char)> = v.char_indices().collect();
    let n = chars.len();
    let at = |i: usize| chars.get(i).map(|x| x.1);
    let off = |i: usize| chars.get(i).map_or(v.len(), |x| x.0);
    let value = |k: usize| -> Option<String> {
        if let Some(q) = at(k) {
            if q == '\'' || q == '"' {
                let mut j = k + 1;
                while j < n && chars[j].1 != '\n' {
                    if chars[j].1 == '\'' || chars[j].1 == '"' {
                        return Some(v[off(k)..off(j + 1)].to_string());
                    }
                    j += 1;
                }
            }
        }
        let mut j = k;
        let mut last = None;
        while j < n {
            let c = chars[j].1;
            if is_word(c) {
                last = Some(j);
            } else if c != '-' && c != '.' {
                break;
            }
            j += 1;
        }
        last.map(|l| v[off(k)..off(l + 1)].to_string())
    };
    for i in 0..n {
        let c = chars[i].1;
        if c != 'D' && c != 'd' {
            continue;
        }
        if i > 0 && !is_space(chars[i - 1].1) {
            continue;
        }
        if !v[off(i) + 1..].starts_with("efault") {
            continue;
        }
        let j = i + 7;
        // s to
        if v[off(j)..].starts_with("s to ") {
            if let Some(r) = value(j + 5) {
                return Some(r);
            }
        }
        // \s*(?:is|[=:])\s*
        let mut k = j;
        while k < n && is_space(chars[k].1) {
            k += 1;
        }
        let mut k2 = None;
        if v[off(k)..].starts_with("is") {
            k2 = Some(k + 2);
        } else if matches!(at(k), Some('=') | Some(':')) {
            k2 = Some(k + 1);
        }
        if let Some(mut k) = k2 {
            while k < n && is_space(chars[k].1) {
                k += 1;
            }
            if let Some(r) = value(k) {
                return Some(r);
            }
        }
        // \s+
        let mut k = j;
        while k < n && is_space(chars[k].1) {
            k += 1;
        }
        if k > j {
            if let Some(r) = value(k) {
                return Some(r);
            }
        }
    }
    None
}

fn np_param(skey: &str, key: &str, value: String) -> M {
    let (name, mut ty) = param_key(key);
    let mut opt = None;
    let mut def = None;
    if let Some(t) = ty.as_mut() {
        if t.ends_with(", optional") || t.ends_with("(optional)") {
            t.truncate(t.len() - 10);
            opt = Some(true);
        } else {
            opt = Some(false);
        }
        let a = find_sub(t, ", default");
        let b = find_sub(t, "(default)");
        let pos = match (a, b) {
            (Some(x), Some(y)) => Some(x.min(y)),
            (x, y) => x.or(y),
        };
        if let Some(i) = pos {
            let mut rest = &t[i + 9..];
            loop {
                if let Some(r) = rest.strip_prefix(' ').or_else(|| rest.strip_prefix('=')).or_else(|| rest.strip_prefix(": ")) {
                    rest = r;
                } else {
                    break;
                }
            }
            def = Some(rest.to_string());
            opt = Some(true);
            t.truncate(i);
        }
    }
    if !value.is_empty() && def.is_none() {
        def = default_in_desc(&value);
    }
    M::Param {
        args: vec![skey.to_string(), name.clone()],
        desc: clean_str(&value),
        name,
        ty,
        opt,
        def,
    }
}

fn dedent(text: &str) -> String {
    let lines: Vec<String> = text
        .split('\n')
        .map(|l| {
            if !l.is_empty() && l.chars().all(|c| c == ' ' || c == '\t') {
                String::new()
            } else {
                l.to_string()
            }
        })
        .collect();
    let mut margin: Option<String> = None;
    for l in &lines {
        let ind: String = l.chars().take_while(|&c| c == ' ' || c == '\t').collect();
        if ind.len() == l.len() {
            continue;
        }
        margin = Some(match margin {
            None => ind,
            Some(m) => {
                if ind.starts_with(&m) {
                    m
                } else if m.starts_with(&ind) {
                    ind
                } else {
                    let common = m.bytes().zip(ind.bytes()).take_while(|(x, y)| x == y).count();
                    m[..common].to_string()
                }
            }
        });
    }
    match margin {
        Some(m) if !m.is_empty() => lines
            .iter()
            .map(|l| l.strip_prefix(m.as_str()).unwrap_or(l))
            .collect::<Vec<_>>()
            .join("\n"),
        _ => lines.join("\n"),
    }
}

fn np_section(kind: i64, key: &str, text: &str) -> Vec<M> {
    let mut out = Vec::new();
    match kind {
        1..=4 => {
            let mut ms: Vec<(usize, usize)> = Vec::new();
            for p in line_starts(text) {
                if let Some(c) = first_char(&text[p..]) {
                    if !is_space(c) {
                        ms.push((p, line_end(text, p)));
                    }
                }
            }
            for j in 0..ms.len() {
                let end = ms.get(j + 1).map_or(text.len(), |n| n.0);
                let k = &text[ms[j].0..ms[j].1];
                let value = cleandoc(&text[ms[j].1..end]);
                out.push(match kind {
                    1 => np_param(key, k, value),
                    2 => M::Raise(
                        vec![key.to_string(), k.to_string()],
                        clean_str(&value),
                        if k.is_empty() { None } else { Some(k.to_string()) },
                    ),
                    _ => {
                        let (name, ty) = match k.find(':') {
                            Some(c) => (
                                Some(k[..c].trim_end_matches(is_space).to_string()),
                                k[c + 1..].trim_start_matches(is_space).to_string(),
                            ),
                            None => (None, k.to_string()),
                        };
                        M::Ret { args: vec![key.to_string()], desc: clean_str(&value), ty: Some(ty), gen: kind == 4, name }
                    }
                });
            }
        }
        5 => {
            let (ver, desc) = match text.find('\n') {
                Some(i) => (&text[..i], Some(&text[i + 1..])),
                None => (text, None),
            };
            out.push(M::Dep(vec![key.to_string()], desc.and_then(|d| clean_str(&cleandoc(d))), clean_str(ver)));
        }
        6 => {
            let ded = dedent(text);
            let lines = splitlines(strip(&ded));
            let mut i = 0;
            while i < lines.len() {
                let mut sn = Vec::new();
                let mut de = Vec::new();
                while i < lines.len() && lines[i].starts_with(">>>") {
                    sn.push(lines[i]);
                    i += 1;
                }
                while i < lines.len() && !lines[i].starts_with(">>>") {
                    de.push(lines[i]);
                    i += 1;
                }
                out.push(M::Ex(
                    vec![key.to_string()],
                    if sn.is_empty() { None } else { Some(sn.join("\n")) },
                    Some(de.join("\n")),
                ));
            }
        }
        _ => out.push(M::Meta(vec![key.to_string()], clean_str(text))),
    }
    out
}

#[pyfunction]
fn numpy_section(py: Python<'_>, kind: i64, key: &str, text: &str) -> PyResult<Vec<PyObject>> {
    np_section(kind, key, text).into_iter().map(|m| meta_obj(py, m)).collect()
}

#[pyfunction]
#[pyo3(signature = (text, sections))]
fn numpy_parse(py: Python<'_>, text: Option<&str>, sections: Vec<(String, String, i64, bool, PyObject)>) -> PyResult<PyObject> {
    let text = match text {
        Some(t) if !t.is_empty() => t,
        _ => return build_doc(py, 2, None, vec![]),
    };
    let text = cleandoc(text);
    let mut matches: Vec<(usize, usize, usize)> = Vec::new();
    let mut last = 0usize;
    let fb: Vec<Option<u8>> = sections
        .iter()
        .map(|s| if s.3 { Some(b'.') } else { s.0.as_bytes().first().copied() })
        .collect();
    for p in line_starts(&text) {
        if p < last {
            continue;
        }
        let b0 = text.as_bytes().get(p).copied();
        for (i, s) in sections.iter().enumerate() {
            if let Some(f) = fb[i] {
                if b0 != Some(f) {
                    continue;
                }
            }
            if let Some(e) = np_header(&text, p, &s.0, s.3) {
                matches.push((p, e, i));
                last = e;
                break;
            }
        }
    }
    let desc_end = matches.first().map_or(text.len(), |m| m.0);
    let mut items = Vec::new();
    for j in 0..matches.len() {
        let (_, start, si) = matches[j];
        let end = matches.get(j + 1).map_or(text.len(), |n| n.0);
        let s = &sections[si];
        items.push((s.2, s.1.as_str(), &s.4, &text[start..end]));
    }
    np_finish(py, &text[..desc_end], items)
}

fn np_finish(py: Python<'_>, desc: &str, items: Vec<(i64, &str, &PyObject, &str)>) -> PyResult<PyObject> {
    let d = split_desc(desc);
    let mut metas = Vec::new();
    for (kind, key, obj, body) in items {
        if kind < 0 {
            for item in obj.bind(py).call_method1("parse", (body,))?.try_iter()? {
                metas.push(M::Obj(item?.unbind()));
            }
        } else {
            metas.extend(np_section(kind, key, body));
        }
    }
    build_doc(py, 2, Some(d), metas)
}

#[pyfunction]
fn numpy_finish(py: Python<'_>, desc: &str, items: Vec<(i64, String, PyObject, String)>) -> PyResult<PyObject> {
    np_finish(py, desc, items.iter().map(|(k, key, o, b)| (*k, key.as_str(), o, b.as_str())).collect())
}

// ---------- ReST ----------

fn rest_build(args: Vec<String>, desc: String) -> R<M> {
    let key = args.first().ok_or(E::Index)?.clone();
    if has(&PARAM_KW, &key) {
        let (name, ty, opt) = match args.len() {
            3 => {
                let mut t = args[1].clone();
                let o = if t.ends_with('?') {
                    t.pop();
                    true
                } else {
                    false
                };
                (args[2].clone(), Some(t), Some(o))
            }
            2 => (args[1].clone(), None, None),
            _ => return Err(E::Parse(format!("Expected one or two arguments for a {} keyword.", key))),
        };
        let def = defaults_to(&desc);
        return Ok(M::Param { args, desc: Some(desc), name, ty, opt, def });
    }
    if has(&RETURNS_KW, &key) || has(&YIELDS_KW, &key) {
        let ty = match args.len() {
            2 => Some(args[1].clone()),
            1 => None,
            _ => return Err(E::Parse(format!("Expected one or no arguments for a {} keyword.", key))),
        };
        return Ok(M::Ret { args, desc: Some(desc), ty, gen: has(&YIELDS_KW, &key), name: None });
    }
    if has(&DEPRECATION_KW, &key) {
        return Ok(match rest_deprecation().captures(&desc) {
            Some(c) => M::Dep(args, Some(c[3].to_string()), Some(c[1].to_string())),
            None => M::Dep(args, Some(desc), None),
        });
    }
    if has(&RAISES_KW, &key) {
        let ty = match args.len() {
            2 => Some(args[1].clone()),
            1 => None,
            _ => return Err(E::Parse(format!("Expected one or no arguments for a {} keyword.", key))),
        };
        return Ok(M::Raise(args, Some(desc), ty));
    }
    Ok(M::Meta(args, Some(desc)))
}

/// Chunks that start at a line beginning with `lead` and run to the next one.
fn lead_chunks(text: &str, lead: u8) -> Vec<(usize, usize)> {
    let starts: Vec<usize> = line_starts(text)
        .into_iter()
        .filter(|&p| text.as_bytes().get(p) == Some(&lead))
        .collect();
    (0..starts.len())
        .map(|j| (starts[j], starts.get(j + 1).copied().unwrap_or(text.len())))
        .collect()
}

fn desc_fix(desc: &str) -> String {
    let desc = strip(desc);
    match desc.find('\n') {
        Some(i) => format!("{}\n{}", &desc[..i], cleandoc(&desc[i + 1..])),
        None => desc.to_string(),
    }
}

fn rest_impl(py: Python<'_>, text: &str) -> R<(Desc, Vec<M>)> {
    let text = cleandoc(text);
    let chunks = lead_chunks(&text, b':');
    let desc_end = chunks.first().map_or(text.len(), |c| c.0);
    let d = split_desc(&text[..desc_end]);
    let mut types: std::collections::HashMap<String, String> = std::collections::HashMap::new();
    let mut rtypes: Vec<(Option<String>, String)> = Vec::new();
    let mut metas = Vec::new();
    for (a, b) in chunks {
        let chunk = &text[a..b];
        let t = chunk.trim_start_matches(':');
        let Some(ci) = t.find(':') else {
            return Err(E::Parse(format!("Error parsing meta information near \"{}\".", chunk)));
        };
        let args: Vec<String> = t[..ci].split(is_space).filter(|x| !x.is_empty()).map(String::from).collect();
        let desc = desc_fix(&t[ci + 1..]);
        if args.len() == 2 && args[0] == "type" {
            let k = args[1].clone();
            types.insert(k, desc);
        } else if (args.len() == 1 || args.len() == 2) && args[0] == "rtype" {
            let k = args.get(1).cloned();
            match rtypes.iter_mut().find(|x| x.0 == k) {
                Some(slot) => slot.1 = desc,
                None => rtypes.push((k, desc)),
            }
        } else {
            metas.push(rest_build(args, desc)?);
        }
    }
    let _ = py;
    let mut any_ret = false;
    for m in metas.iter_mut() {
        match m {
            M::Param { name, ty, .. } => {
                if ty.as_deref().map_or(true, |t| t.is_empty()) {
                    *ty = types.get(name.as_str()).cloned();
                }
            }
            M::Ret { ty, name, .. } => {
                any_ret = true;
                if ty.as_deref().map_or(true, |t| t.is_empty()) {
                    *ty = rtypes.iter().find(|x| x.0 == *name).map(|x| x.1.clone());
                }
            }
            _ => {}
        }
    }
    if !any_ret {
        for (name, ty) in rtypes {
            metas.push(M::Ret { args: vec![], desc: None, ty: Some(ty), gen: false, name });
        }
    }
    Ok((d, metas))
}

#[pyfunction]
#[pyo3(signature = (text))]
fn rest_parse(py: Python<'_>, text: Option<&str>) -> PyResult<PyObject> {
    let text = match text {
        Some(t) if !t.is_empty() => t,
        _ => return build_doc(py, 0, None, vec![]),
    };
    let (d, metas) = rest_impl(py, text).map_err(|e| to_py(py, e))?;
    build_doc(py, 0, Some(d), metas)
}

// ---------- Epydoc ----------

fn epy_impl(py: Python<'_>, text: &str) -> R<(Desc, Vec<M>)> {
    let _ = py;
    let text = cleandoc(text);
    let chunks = lead_chunks(&text, b'@');
    let desc_end = chunks.first().map_or(text.len(), |c| c.0);
    let d = split_desc(&text[..desc_end]);
    struct Tok {
        base: &'static str,
        key: String,
        args: Vec<String>,
        desc: String,
    }
    let mut stream: Vec<Tok> = Vec::new();
    for (a, b) in chunks {
        let chunk = &text[a..b];
        let err = || E::Parse(format!("Error parsing meta information near \"{}\".", chunk));
        let (base, caps) = if let Some(c) = epy_param().captures(chunk) {
            ("param", c)
        } else if let Some(c) = epy_attr().captures(chunk) {
            ("attribute", c)
        } else if let Some(c) = epy_raise().captures(chunk) {
            ("raise", c)
        } else if let Some(c) = epy_return().captures(chunk) {
            ("return", c)
        } else if let Some(c) = epy_meta().captures(chunk) {
            ("meta", c)
        } else {
            return Err(err());
        };
        let end = caps.get(0).map_or(0, |m| m.end());
        let key = caps[1].to_string();
        let g2 = caps.get(2).map(|m| strip(m.as_str()).to_string());
        let args = match base {
            "param" | "attribute" => vec![g2.unwrap_or_default()],
            "raise" => g2.into_iter().collect(),
            "return" => vec![],
            _ => {
                let toks: Vec<String> = match g2.as_deref().and_then(clean_str) {
                    None => vec![],
                    Some(t) => t.split(is_space).filter(|x| !x.is_empty()).map(String::from).collect(),
                };
                if ["param", "ivar", "cvar", "var", "keyword", "type", "return", "rtype", "yield", "ytype"]
                    .contains(&key.as_str())
                {
                    return Err(err());
                }
                toks
            }
        };
        stream.push(Tok { base, key, args, desc: desc_fix(&chunk[end..]) });
    }
    #[derive(Default, Clone)]
    struct Info {
        ty: Option<String>,
        desc: Option<String>,
        gen: Option<bool>,
    }
    let mut params: Vec<(String, Info)> = Vec::new();
    fn slot<'a>(params: &'a mut Vec<(String, Info)>, k: &str) -> &'a mut Info {
        let i = match params.iter().position(|x| x.0 == k) {
            Some(i) => i,
            None => {
                params.push((k.to_string(), Info::default()));
                params.len() - 1
            }
        };
        &mut params[i].1
    }
    for t in &stream {
        if !matches!(t.base, "param" | "attribute" | "return") {
            continue;
        }
        let arg_name = t.args.first().cloned().unwrap_or_else(|| "return".to_string());
        let info = slot(&mut params, &arg_name);
        if t.key.contains("type") {
            info.ty = Some(t.desc.clone());
        } else {
            info.desc = Some(t.desc.clone());
        }
        if t.base == "return" {
            let g = t.key == "ytype" || t.key == "yield";
            let cur = *info.gen.get_or_insert(g);
            if cur != g {
                return Err(E::Parse(format!("Error parsing meta information for \"{}\".", arg_name)));
            }
        }
    }
    let mut done: Vec<String> = Vec::new();
    let mut metas = Vec::new();
    for t in stream {
        let is_done = |k: &str, done: &Vec<String>| done.iter().any(|x| x == k);
        if matches!(t.base, "param" | "attribute") && !is_done(&t.args[0], &done) {
            let arg_name = t.args[0].clone();
            let info = params.iter().find(|x| x.0 == arg_name).map(|x| x.1.clone()).unwrap_or_default();
            let mut ty = info.ty;
            let opt = match ty.as_mut() {
                Some(s) if s.ends_with('?') => {
                    s.pop();
                    true
                }
                _ => false,
            };
            metas.push(M::Param {
                args: vec![t.key, arg_name.clone()],
                desc: info.desc,
                name: arg_name.clone(),
                ty,
                opt: Some(opt),
                def: defaults_to(&t.desc),
            });
            done.push(arg_name);
        } else if t.base == "return" && !is_done("return", &done) {
            let info = params.iter().find(|x| x.0 == "return").map(|x| x.1.clone()).unwrap_or_default();
            metas.push(M::Ret { args: vec![t.key], desc: info.desc, ty: info.ty, gen: info.gen.unwrap_or(false), name: None });
            done.push("return".into());
        } else if t.base == "raise" {
            let ty = t.args.first().cloned();
            let mut args = vec![t.key];
            args.extend(t.args);
            metas.push(M::Raise(args, Some(t.desc), ty));
        } else if t.base == "meta" {
            let mut args = vec![t.key];
            args.extend(t.args);
            metas.push(M::Meta(args, Some(t.desc)));
        }
    }
    Ok((d, metas))
}

#[pyfunction]
#[pyo3(signature = (text))]
fn epydoc_parse(py: Python<'_>, text: Option<&str>) -> PyResult<PyObject> {
    let text = match text {
        Some(t) if !t.is_empty() => t,
        _ => return build_doc(py, 3, None, vec![]),
    };
    let (d, metas) = epy_impl(py, text).map_err(|e| to_py(py, e))?;
    build_doc(py, 3, Some(d), metas)
}

// ---------- composing ----------

fn ostr(o: &Bound<'_, PyAny>) -> PyResult<String> {
    let s = match o.downcast::<PyString>() {
        Ok(s) => s.clone(),
        Err(_) => o.str()?,
    };
    let base = BASE.load(Ordering::Relaxed);
    if base == 0 {
        return Ok(s.to_cow()?.into_owned());
    }
    let raw = s.call_method1("encode", ("utf-32-le", "surrogatepass"))?;
    let mut out = String::new();
    for q in raw.downcast::<PyBytes>()?.as_bytes().chunks_exact(4) {
        let mut u = u32::from_le_bytes([q[0], q[1], q[2], q[3]]);
        if in_block(u, base) {
            HIT.store(true, Ordering::Relaxed);
        }
        if (0xD800..0xE000).contains(&u) {
            u = u - 0xD800 + base;
        }
        out.push(char::from_u32(u).unwrap_or('\u{FFFD}'));
    }
    Ok(out)
}

fn truthy(o: &Bound<'_, PyAny>) -> PyResult<bool> {
    o.is_truthy()
}

/// The text of a str-or-None attribute; None when the value is falsy.
fn attr_text(o: &Bound<'_, PyAny>, name: &Bound<'_, PyString>) -> PyResult<Option<String>> {
    let v = o.getattr(name)?;
    if truthy(&v)? {
        Ok(Some(ostr(&v)?))
    } else {
        Ok(None)
    }
}

fn head_parts<'py>(doc: &Bound<'py, PyAny>, parts: &mut Vec<String>) -> PyResult<()> {
    let py = doc.py();
    if let Some(s) = attr_text(doc, pyo3::intern!(py, "short_description"))? {
        parts.push(s);
    }
    if truthy(&doc.getattr(pyo3::intern!(py, "blank_after_short_description"))?)? {
        parts.push(String::new());
    }
    if let Some(s) = attr_text(doc, pyo3::intern!(py, "long_description"))? {
        parts.push(s);
    }
    if truthy(&doc.getattr(pyo3::intern!(py, "blank_after_long_description"))?)? {
        parts.push(String::new());
    }
    Ok(())
}

#[pyfunction]
fn rest_compose(py: Python<'_>, doc: &Bound<'_, PyAny>, style: i64, indent: &str) -> PyResult<String> {
    let c = cls(py);
    let process_desc = |d: Option<String>| -> String {
        let Some(d) = d else { return String::new() };
        if style == 2 || style == 3 {
            let lines = splitlines(&d);
            let first = lines.first().copied().unwrap_or("");
            let mut out = if style == 2 { format!(" {}", first) } else { format!("\n{}{}", indent, first) };
            for l in lines.iter().skip(1) {
                out.push('\n');
                out.push_str(indent);
                out.push_str(l);
            }
            return out;
        }
        format!(" {}", d)
    };
    let mut parts: Vec<String> = Vec::new();
    head_parts(doc, &mut parts)?;
    let param = c.param.bind(py);
    let returns = c.returns.bind(py);
    let raises = c.raises.bind(py);
    for meta in doc.getattr(pyo3::intern!(py, "meta"))?.try_iter()? {
        let meta = meta?;
        if meta.is_instance(param)? {
            let ty = attr_text(&meta, pyo3::intern!(py, "type_name"))?;
            let type_text = match &ty {
                Some(t) if truthy(&meta.getattr(pyo3::intern!(py, "is_optional"))?)? => format!(" {}? ", t),
                Some(t) => format!(" {} ", t),
                None => " ".to_string(),
            };
            let name = ostr(&meta.getattr(pyo3::intern!(py, "arg_name"))?)?;
            let desc = process_desc(attr_text(&meta, pyo3::intern!(py, "description"))?);
            if style == 3 {
                parts.push(format!(":param {}:{}", name, desc));
                let tt = &type_text[..type_text.len() - 1];
                if !tt.is_empty() {
                    parts.push(format!(":type {}:{}", name, tt));
                }
            } else {
                parts.push(format!(":param{}{}:{}", type_text, name, desc));
            }
        } else if meta.is_instance(returns)? {
            let type_text = attr_text(&meta, pyo3::intern!(py, "type_name"))?.map_or(String::new(), |t| format!(" {}", t));
            let key = if truthy(&meta.getattr(pyo3::intern!(py, "is_generator"))?)? { "yields" } else { "returns" };
            let desc = attr_text(&meta, pyo3::intern!(py, "description"))?;
            if style == 3 {
                if desc.is_some() {
                    parts.push(format!(":{}:{}", key, process_desc(desc)));
                }
                if !type_text.is_empty() {
                    parts.push(format!(":rtype:{}", type_text));
                }
            } else {
                parts.push(format!(":{}{}:{}", key, type_text, process_desc(desc)));
            }
        } else if meta.is_instance(raises)? {
            let type_text = attr_text(&meta, pyo3::intern!(py, "type_name"))?.map_or(String::new(), |t| format!(" {} ", t));
            parts.push(format!(":raises{}:{}", type_text, process_desc(attr_text(&meta, pyo3::intern!(py, "description"))?)));
        } else {
            let args = PyString::new(py, " ").call_method1("join", (meta.getattr(pyo3::intern!(py, "args"))?,))?;
            parts.push(format!(":{}:{}", ostr(&args)?, process_desc(attr_text(&meta, pyo3::intern!(py, "description"))?)));
        }
    }
    Ok(parts.join("\n"))
}

/// First line with `pre`, later lines with `indent`, joined by newlines.
fn pd(d: &str, pre: &str, indent: &str) -> String {
    let lines = splitlines(d);
    let mut out = String::from(pre);
    out.push_str(lines.first().copied().unwrap_or(""));
    for l in lines.iter().skip(1) {
        out.push('\n');
        out.push_str(indent);
        out.push_str(l);
    }
    out
}

fn arg0(meta: &Bound<'_, PyAny>) -> PyResult<String> {
    ostr(&meta.getattr(pyo3::intern!(meta.py(), "args"))?.get_item(0)?)
}

fn meta_title(py: Python<'_>, a0: &str) -> PyResult<String> {
    PyString::new(py, &a0.replace('_', "")).call_method0("title")?.extract()
}

#[pyfunction]
fn google_compose(py: Python<'_>, doc: &Bound<'_, PyAny>, style: i64, indent: &str) -> PyResult<String> {
    let c = cls(py);
    let (param, returns, raises) = (c.param.bind(py), c.returns.bind(py), c.raises.bind(py));
    let mut parts: Vec<String> = Vec::new();
    head_parts(doc, &mut parts)?;
    let metas: Vec<Bound<'_, PyAny>> = doc.getattr(pyo3::intern!(py, "meta"))?.try_iter()?.collect::<PyResult<_>>()?;
    let mut kinds = Vec::with_capacity(metas.len());
    for m in &metas {
        kinds.push(if m.is_instance(param)? {
            1
        } else if m.is_instance(returns)? {
            2
        } else if m.is_instance(raises)? {
            3
        } else {
            0
        });
    }
    let one = |m: &Bound<'_, PyAny>, kind: i32, parts: &mut Vec<String>| -> PyResult<()> {
        let mut head = match kind {
            1 => attr_text(m, pyo3::intern!(py, "arg_name"))?.unwrap_or_default(),
            2 => attr_text(m, pyo3::intern!(py, "return_name"))?.unwrap_or_default(),
            _ => String::new(),
        };
        let optional = if kind == 1 && truthy(&m.getattr(pyo3::intern!(py, "is_optional"))?)? {
            if style == 1 { "?" } else { ", optional" }
        } else {
            ""
        };
        match attr_text(m, pyo3::intern!(py, "type_name"))? {
            Some(t) if !head.is_empty() => head.push_str(&format!(" ({}{}):", t, optional)),
            Some(t) => head.push_str(&format!("{}{}:", t, optional)),
            None => head.push(':'),
        }
        let head = format!("{}{}", indent, head);
        let sep = format!("\n{}{}", indent, indent);
        match attr_text(m, pyo3::intern!(py, "description"))? {
            Some(d) if style == 3 => {
                let mut v = vec![head];
                v.extend(splitlines(&d).into_iter().map(String::from));
                parts.push(v.join(&sep));
            }
            Some(d) => {
                let lines = splitlines(&d);
                let mut v = vec![format!("{} {}", head, lines.first().copied().unwrap_or(""))];
                v.extend(lines.iter().skip(1).map(|s| s.to_string()));
                parts.push(v.join(&sep));
            }
            None => parts.push(head),
        }
        Ok(())
    };
    let mut a0s: Vec<Option<String>> = vec![None; metas.len()];
    for (i, m) in metas.iter().enumerate() {
        if kinds[i] == 1 {
            a0s[i] = Some(arg0(m)?);
        }
    }
    let sect = |name: &str, sel: &dyn Fn(usize) -> PyResult<bool>, parts: &mut Vec<String>| -> PyResult<()> {
        let mut first = true;
        for i in 0..metas.len() {
            if sel(i)? {
                if first {
                    parts.push(name.to_string());
                    first = false;
                }
                one(&metas[i], kinds[i], parts)?;
            }
        }
        if !first {
            parts.push(String::new());
        }
        Ok(())
    };
    sect("Args:", &|i| Ok(kinds[i] == 1 && a0s[i].as_deref() == Some("param")), &mut parts)?;
    sect("Attributes:", &|i| Ok(kinds[i] == 1 && a0s[i].as_deref() == Some("attribute")), &mut parts)?;
    sect("Returns:", &|i| Ok(kinds[i] == 2 && !truthy(&metas[i].getattr(pyo3::intern!(py, "is_generator"))?)?), &mut parts)?;
    sect("Yields:", &|i| Ok(kinds[i] == 2 && truthy(&metas[i].getattr(pyo3::intern!(py, "is_generator"))?)?), &mut parts)?;
    sect("Raises:", &|i| Ok(kinds[i] == 3), &mut parts)?;
    for (i, m) in metas.iter().enumerate() {
        if kinds[i] != 0 {
            continue;
        }
        parts.push(format!("{}:", meta_title(py, &arg0(m)?)?));
        if let Some(d) = attr_text(m, pyo3::intern!(py, "description"))? {
            parts.push(splitlines(&d).iter().map(|l| format!("{}{}", indent, l)).collect::<Vec<_>>().join("\n"));
        }
        parts.push(String::new());
    }
    while parts.last().is_some_and(|p| p.is_empty()) {
        parts.pop();
    }
    Ok(parts.join("\n"))
}

#[pyfunction]
fn numpy_compose(py: Python<'_>, doc: &Bound<'_, PyAny>, indent: &str) -> PyResult<String> {
    let c = cls(py);
    let (param, returns, raises) = (c.param.bind(py), c.returns.bind(py), c.raises.bind(py));
    let (dep, example) = (c.deprecated.bind(py), c.example.bind(py));
    let metas: Vec<Bound<'_, PyAny>> = doc.getattr(pyo3::intern!(py, "meta"))?.try_iter()?.collect::<PyResult<_>>()?;
    let mut kinds = Vec::with_capacity(metas.len());
    for m in &metas {
        kinds.push(if m.is_instance(dep)? {
            4
        } else if m.is_instance(param)? {
            1
        } else if m.is_instance(returns)? {
            2
        } else if m.is_instance(raises)? {
            3
        } else if m.is_instance(example)? {
            5
        } else {
            0
        });
    }
    // Param and DocstringDeprecated: isinstance order matters only for the skip list below.
    let is_param = |i: usize, m: &Bound<'_, PyAny>| -> PyResult<bool> { Ok(kinds[i] == 1 || m.is_instance(param)?) };
    let is_ret = |i: usize, m: &Bound<'_, PyAny>| -> PyResult<bool> { Ok(kinds[i] == 2 || m.is_instance(returns)?) };
    let is_raise = |i: usize, m: &Bound<'_, PyAny>| -> PyResult<bool> { Ok(kinds[i] == 3 || m.is_instance(raises)?) };
    let mut parts: Vec<String> = Vec::new();
    if let Some(s) = attr_text(doc, pyo3::intern!(py, "short_description"))? {
        parts.push(s);
    }
    if truthy(&doc.getattr(pyo3::intern!(py, "blank_after_short_description"))?)? {
        parts.push(String::new());
    }
    if let Some(m) = metas.iter().find(|m| m.is_instance(dep).unwrap_or(false)) {
        let mut first = ".. deprecated::".to_string();
        if let Some(v) = attr_text(m, pyo3::intern!(py, "version"))? {
            first.push(' ');
            first.push_str(&v);
        }
        let mut v = vec![first];
        if let Some(d) = attr_text(m, pyo3::intern!(py, "description"))? {
            v.extend(splitlines(&d).into_iter().map(String::from));
        }
        parts.push(v.join(&format!("\n{}", indent)));
    }
    if let Some(s) = attr_text(doc, pyo3::intern!(py, "long_description"))? {
        parts.push(s);
    }
    if truthy(&doc.getattr(pyo3::intern!(py, "blank_after_long_description"))?)? {
        parts.push(String::new());
    }
    let one = |m: &Bound<'_, PyAny>, isp: bool, isr: bool, parts: &mut Vec<String>| -> PyResult<()> {
        let head_obj = if isp {
            Some(m.getattr(pyo3::intern!(py, "arg_name"))?)
        } else if isr {
            Some(m.getattr(pyo3::intern!(py, "return_name"))?)
        } else {
            None
        };
        let head_truthy = match &head_obj {
            Some(h) => truthy(h)?,
            None => false,
        };
        let ty = attr_text(m, pyo3::intern!(py, "type_name"))?;
        let mut head = match (&ty, head_truthy) {
            (Some(t), true) => format!("{} : {}", ostr(head_obj.as_ref().expect("head"))?, t),
            (Some(t), false) => t.clone(),
            (None, true) => ostr(head_obj.as_ref().expect("head"))?,
            (None, false) => String::new(),
        };
        if isp {
            let def = m.getattr(pyo3::intern!(py, "default"))?;
            let is_none_str = def.extract::<String>().map(|s| s == "None").unwrap_or(false);
            if !def.is_none() && !is_none_str {
                head.push_str(&format!(", default={}", ostr(&def)?));
            } else if truthy(&m.getattr(pyo3::intern!(py, "is_optional"))?)? || is_none_str {
                head.push_str(", optional");
            }
        }
        match attr_text(m, pyo3::intern!(py, "description"))? {
            Some(d) => {
                let mut v = vec![head];
                v.extend(splitlines(&d).into_iter().map(String::from));
                parts.push(v.join(&format!("\n{}", indent)));
            }
            None => parts.push(head),
        }
        Ok(())
    };
    let mut a0p: Vec<Option<String>> = vec![None; metas.len()];
    for (i, m) in metas.iter().enumerate() {
        if is_param(i, m)? {
            a0p[i] = Some(arg0(m)?);
        }
    }
    let mut a0r: Vec<Option<String>> = vec![None; metas.len()];
    for (i, m) in metas.iter().enumerate() {
        if is_raise(i, m)? {
            a0r[i] = Some(arg0(m)?);
        }
    }
    let mut gens: Vec<bool> = vec![false; metas.len()];
    for (i, m) in metas.iter().enumerate() {
        if is_ret(i, m)? {
            gens[i] = truthy(&m.getattr(pyo3::intern!(py, "is_generator"))?)?;
        }
    }
    let sect = |name: &str, sel: &dyn Fn(usize) -> bool, parts: &mut Vec<String>| -> PyResult<()> {
        let mut first = true;
        for i in 0..metas.len() {
            if sel(i) {
                if first {
                    parts.push(String::new());
                    parts.push(name.to_string());
                    parts.push("-".repeat(name.chars().count()));
                    first = false;
                }
                let isp = is_param(i, &metas[i])?;
                let isr = !isp && is_ret(i, &metas[i])?;
                one(&metas[i], isp, isr, parts)?;
            }
        }
        Ok(())
    };
    sect("Parameters", &|i| a0p[i].as_deref() == Some("param"), &mut parts)?;
    sect("Attributes", &|i| a0p[i].as_deref() == Some("attribute"), &mut parts)?;
    let isret: Vec<bool> = metas.iter().enumerate().map(|(i, m)| is_ret(i, m).unwrap_or(false)).collect();
    sect("Returns", &|i| isret[i] && !gens[i], &mut parts)?;
    sect("Yields", &|i| isret[i] && gens[i], &mut parts)?;
    sect("Receives", &|i| a0p[i].as_deref() == Some("receives"), &mut parts)?;
    sect("Other Parameters", &|i| a0p[i].as_deref() == Some("other_param"), &mut parts)?;
    sect("Raises", &|i| a0r[i].as_deref() == Some("raises"), &mut parts)?;
    sect("Warns", &|i| a0r[i].as_deref() == Some("warns"), &mut parts)?;
    let exs: Vec<&Bound<'_, PyAny>> = metas.iter().filter(|m| m.is_instance(example).unwrap_or(false)).collect();
    if !exs.is_empty() {
        parts.push(String::new());
        parts.push("Examples".into());
        parts.push("--------".into());
        for e in exs {
            if let Some(s) = attr_text(e, pyo3::intern!(py, "snippet"))? {
                parts.push(s);
            }
            if let Some(s) = attr_text(e, pyo3::intern!(py, "description"))? {
                parts.push(s);
            }
        }
    }
    for (i, m) in metas.iter().enumerate() {
        if kinds[i] != 0 {
            continue;
        }
        let a0 = arg0(m)?;
        parts.push(String::new());
        parts.push(meta_title(py, &a0)?);
        parts.push("-".repeat(a0.chars().count()));
        if let Some(d) = attr_text(m, pyo3::intern!(py, "description"))? {
            parts.push(d);
        }
    }
    Ok(parts.join("\n"))
}

#[pyfunction]
fn epydoc_compose(py: Python<'_>, doc: &Bound<'_, PyAny>, style: i64, indent: &str) -> PyResult<String> {
    let c = cls(py);
    let (param, returns, raises) = (c.param.bind(py), c.returns.bind(py), c.raises.bind(py));
    let nl = format!("\n{}", indent);
    let pdesc = |d: Option<String>, is_type: bool| -> String {
        match d {
            None => String::new(),
            Some(d) if style == 3 || (style == 2 && !is_type) => pd(&d, &nl, indent),
            Some(d) => pd(&d, " ", indent),
        }
    };
    let mut parts: Vec<String> = Vec::new();
    head_parts(doc, &mut parts)?;
    for meta in doc.getattr(pyo3::intern!(py, "meta"))?.try_iter()? {
        let meta = meta?;
        if meta.is_instance(param)? {
            let name = ostr(&meta.getattr(pyo3::intern!(py, "arg_name"))?)?;
            if let Some(t) = attr_text(&meta, pyo3::intern!(py, "type_name"))? {
                let t = if truthy(&meta.getattr(pyo3::intern!(py, "is_optional"))?)? { format!("{}?", t) } else { t };
                parts.push(format!("@type {}:{}", name, pdesc(Some(t), true)));
            }
            parts.push(format!("@param {}:{}", name, pdesc(attr_text(&meta, pyo3::intern!(py, "description"))?, false)));
        } else if meta.is_instance(returns)? {
            let (ak, tk) = if truthy(&meta.getattr(pyo3::intern!(py, "is_generator"))?)? { ("yield", "ytype") } else { ("return", "rtype") };
            if let Some(t) = attr_text(&meta, pyo3::intern!(py, "type_name"))? {
                parts.push(format!("@{}:{}", tk, pdesc(Some(t), true)));
            }
            if let Some(d) = attr_text(&meta, pyo3::intern!(py, "description"))? {
                parts.push(format!("@{}:{}", ak, pdesc(Some(d), false)));
            }
        } else if meta.is_instance(raises)? {
            let head = match attr_text(&meta, pyo3::intern!(py, "type_name"))? {
                Some(t) => format!("@raise {}:", t),
                None => "@raise:".to_string(),
            };
            parts.push(format!("{}{}", head, pdesc(attr_text(&meta, pyo3::intern!(py, "description"))?, false)));
        } else {
            let args = PyString::new(py, " ").call_method1("join", (meta.getattr(pyo3::intern!(py, "args"))?,))?;
            parts.push(format!("@{}:{}", ostr(&args)?, pdesc(attr_text(&meta, pyo3::intern!(py, "description"))?, false)));
        }
    }
    Ok(parts.join("\n"))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn init(
    doc: PyObject,
    meta: PyObject,
    param: PyObject,
    returns: PyObject,
    raises: PyObject,
    deprecated: PyObject,
    example: PyObject,
    perr: PyObject,
    styles: Vec<PyObject>,
    py: Python<'_>,
) -> PyResult<()> {
    let _ = CLS.set(py, Cls { doc, meta, param, returns, raises, deprecated, example, perr, styles });
    Ok(())
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(init, m)?)?;
    m.add_function(wrap_pyfunction!(sur, m)?)?;
    m.add_function(wrap_pyfunction!(unsur, m)?)?;
    m.add_function(wrap_pyfunction!(google_parse, m)?)?;
    m.add_function(wrap_pyfunction!(numpy_parse, m)?)?;
    m.add_function(wrap_pyfunction!(numpy_section, m)?)?;
    m.add_function(wrap_pyfunction!(numpy_finish, m)?)?;
    m.add_function(wrap_pyfunction!(google_finish, m)?)?;
    m.add_function(wrap_pyfunction!(rest_parse, m)?)?;
    m.add_function(wrap_pyfunction!(rest_compose, m)?)?;
    m.add_function(wrap_pyfunction!(epydoc_parse, m)?)?;
    m.add_function(wrap_pyfunction!(google_compose, m)?)?;
    m.add_function(wrap_pyfunction!(numpy_compose, m)?)?;
    m.add_function(wrap_pyfunction!(epydoc_compose, m)?)?;
    Ok(())
}
