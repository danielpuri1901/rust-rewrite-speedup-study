#![forbid(unsafe_code)]
//! Lexer, Pratt parser, expression cache, tree interpreter and built-in
//! functions of jmespath, with Python bindings.

use pyo3::exceptions::{
    PyAttributeError, PyIndexError, PyKeyError, PyNotImplementedError, PyRecursionError,
    PyValueError,
};
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::pyclass::CompareOp;
use pyo3::sync::GILOnceCell;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};
use std::borrow::Cow;
use std::cell::RefCell;

// ---------------------------------------------------------------------------
// Python objects handed in by the Python layer.

struct G {
    loads: PyObject,
    dumps: PyObject,
    warn: PyObject,
    pending: PyObject,
    number: PyObject,
    slice: PyObject,
    int: PyObject,
    float: PyObject,
    abs: PyObject,
    ceil: PyObject,
    floor: PyObject,
    sorted: PyObject,
    max: PyObject,
    min: PyObject,
    sum: PyObject,
    parse_error: PyObject,
    incomplete: PyObject,
    lexer_error: PyObject,
    empty: PyObject,
    arity: PyObject,
    variadic: PyObject,
    type_error: PyObject,
    unknown: PyObject,
    parsed_result: PyObject,
    expression: PyObject,
    interpreter: PyObject,
    functions: PyObject,
}

static GLOBALS: GILOnceCell<G> = GILOnceCell::new();

fn g(py: Python<'_>) -> &G {
    GLOBALS.get(py).expect("jmespath._core.init was not called")
}

#[pyfunction]
fn init(py: Python<'_>, d: &Bound<'_, PyDict>) -> PyResult<()> {
    let get = |k: &str| -> PyResult<PyObject> {
        Ok(d.get_item(k)?
            .ok_or_else(|| PyKeyError::new_err(k.to_string()))?
            .unbind())
    };
    let gl = G {
        loads: get("loads")?,
        dumps: get("dumps")?,
        warn: get("warn")?,
        pending: get("pending")?,
        number: get("number")?,
        slice: get("slice")?,
        int: get("int")?,
        float: get("float")?,
        abs: get("abs")?,
        ceil: get("ceil")?,
        floor: get("floor")?,
        sorted: get("sorted")?,
        max: get("max")?,
        min: get("min")?,
        sum: get("sum")?,
        parse_error: get("parse_error")?,
        incomplete: get("incomplete")?,
        lexer_error: get("lexer_error")?,
        empty: get("empty")?,
        arity: get("arity")?,
        variadic: get("variadic")?,
        type_error: get("type_error")?,
        unknown: get("unknown")?,
        parsed_result: get("parsed_result")?,
        expression: get("expression")?,
        interpreter: get("interpreter")?,
        functions: get("functions")?,
    };
    let _ = GLOBALS.set(py, gl);
    Ok(())
}

fn err_from(obj: Bound<'_, PyAny>) -> PyErr {
    PyErr::from_value(obj)
}

// ---------------------------------------------------------------------------
// Lexer

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum T {
    Dot,
    Star,
    Rbracket,
    Comma,
    Colon,
    Current,
    Lparen,
    Rparen,
    Lbrace,
    Rbrace,
    UnquotedIdentifier,
    QuotedIdentifier,
    Flatten,
    Filter,
    Lbracket,
    Literal,
    Pipe,
    Or,
    And,
    Expref,
    Number,
    Lt,
    Lte,
    Gt,
    Gte,
    Ne,
    Not,
    Eq,
    Eof,
}

impl T {
    fn name(self) -> &'static str {
        match self {
            T::Dot => "dot",
            T::Star => "star",
            T::Rbracket => "rbracket",
            T::Comma => "comma",
            T::Colon => "colon",
            T::Current => "current",
            T::Lparen => "lparen",
            T::Rparen => "rparen",
            T::Lbrace => "lbrace",
            T::Rbrace => "rbrace",
            T::UnquotedIdentifier => "unquoted_identifier",
            T::QuotedIdentifier => "quoted_identifier",
            T::Flatten => "flatten",
            T::Filter => "filter",
            T::Lbracket => "lbracket",
            T::Literal => "literal",
            T::Pipe => "pipe",
            T::Or => "or",
            T::And => "and",
            T::Expref => "expref",
            T::Number => "number",
            T::Lt => "lt",
            T::Lte => "lte",
            T::Gt => "gt",
            T::Gte => "gte",
            T::Ne => "ne",
            T::Not => "not",
            T::Eq => "eq",
            T::Eof => "eof",
        }
    }
    fn bp(self) -> u32 {
        match self {
            T::Pipe => 1,
            T::Or => 2,
            T::And => 3,
            T::Eq | T::Gt | T::Lt | T::Gte | T::Lte | T::Ne => 5,
            T::Flatten => 9,
            T::Star => 20,
            T::Filter => 21,
            T::Dot => 40,
            T::Not => 45,
            T::Lbrace => 50,
            T::Lbracket => 55,
            T::Lparen => 60,
            _ => 0,
        }
    }
}


fn tname<'py>(py: Python<'py>, t: T) -> &'py Bound<'py, PyString> {
    match t {
        T::Dot => intern!(py, "dot"),
        T::Star => intern!(py, "star"),
        T::Rbracket => intern!(py, "rbracket"),
        T::Comma => intern!(py, "comma"),
        T::Colon => intern!(py, "colon"),
        T::Current => intern!(py, "current"),
        T::Lparen => intern!(py, "lparen"),
        T::Rparen => intern!(py, "rparen"),
        T::Lbrace => intern!(py, "lbrace"),
        T::Rbrace => intern!(py, "rbrace"),
        T::UnquotedIdentifier => intern!(py, "unquoted_identifier"),
        T::QuotedIdentifier => intern!(py, "quoted_identifier"),
        T::Flatten => intern!(py, "flatten"),
        T::Filter => intern!(py, "filter"),
        T::Lbracket => intern!(py, "lbracket"),
        T::Literal => intern!(py, "literal"),
        T::Pipe => intern!(py, "pipe"),
        T::Or => intern!(py, "or"),
        T::And => intern!(py, "and"),
        T::Expref => intern!(py, "expref"),
        T::Number => intern!(py, "number"),
        T::Lt => intern!(py, "lt"),
        T::Lte => intern!(py, "lte"),
        T::Gt => intern!(py, "gt"),
        T::Gte => intern!(py, "gte"),
        T::Ne => intern!(py, "ne"),
        T::Not => intern!(py, "not"),
        T::Eq => intern!(py, "eq"),
        T::Eof => intern!(py, "eof"),
    }
}

/// The value of a token whose text is fixed.
fn tfixed(py: Python<'_>, t: T) -> PyObject {
    match t {
        T::Dot => intern!(py, ".").clone().into_any().unbind(),
        T::Star => intern!(py, "*").clone().into_any().unbind(),
        T::Rbracket => intern!(py, "]").clone().into_any().unbind(),
        T::Comma => intern!(py, ",").clone().into_any().unbind(),
        T::Colon => intern!(py, ":").clone().into_any().unbind(),
        T::Current => intern!(py, "@").clone().into_any().unbind(),
        T::Lparen => intern!(py, "(").clone().into_any().unbind(),
        T::Rparen => intern!(py, ")").clone().into_any().unbind(),
        T::Lbrace => intern!(py, "{").clone().into_any().unbind(),
        T::Rbrace => intern!(py, "}").clone().into_any().unbind(),
        T::Flatten => intern!(py, "[]").clone().into_any().unbind(),
        T::Filter => intern!(py, "[?").clone().into_any().unbind(),
        T::Lbracket => intern!(py, "[").clone().into_any().unbind(),
        T::Pipe => intern!(py, "|").clone().into_any().unbind(),
        T::Or => intern!(py, "||").clone().into_any().unbind(),
        T::And => intern!(py, "&&").clone().into_any().unbind(),
        T::Expref => intern!(py, "&").clone().into_any().unbind(),
        T::Lt => intern!(py, "<").clone().into_any().unbind(),
        T::Lte => intern!(py, "<=").clone().into_any().unbind(),
        T::Gt => intern!(py, ">").clone().into_any().unbind(),
        T::Gte => intern!(py, ">=").clone().into_any().unbind(),
        T::Ne => intern!(py, "!=").clone().into_any().unbind(),
        T::Not => intern!(py, "!").clone().into_any().unbind(),
        T::Eq => intern!(py, "==").clone().into_any().unbind(),
        T::Eof => intern!(py, "").clone().into_any().unbind(),
        _ => py.None(),
    }
}

struct Tok {
    t: T,
    value: PyObject,
    start: usize,
    end: usize,
}

struct Lx<'a, 'py> {
    py: Python<'py>,
    chars: &'a [char],
    pos: usize,
    cur: Option<char>,
    len: usize,
    /// The expression holds lone surrogates, mapped into SUR_BASE.. chars.
    sur: bool,
}

/// Lone surrogates (which Rust strings cannot hold) are carried as
/// private-use characters from this base and mapped back for Python.
const SUR_BASE: u32 = 0xF0000;

fn py_str<'py>(py: Python<'py>, s: &str, sur: bool) -> Bound<'py, PyAny> {
    if !sur {
        return PyString::new(py, s).into_any();
    }
    let mut buf: Vec<u8> = Vec::with_capacity(s.len() * 4);
    for c in s.chars() {
        let mut u = c as u32;
        if (SUR_BASE..SUR_BASE + 0x800).contains(&u) {
            u = u - SUR_BASE + 0xD800;
        }
        buf.extend_from_slice(&u.to_le_bytes());
    }
    match pyo3::types::PyBytes::new(py, &buf).call_method1("decode", ("utf-32-le", "surrogatepass")) {
        Ok(v) => v,
        Err(_) => PyString::new(py, s).into_any(),
    }
}

fn simple_token(c: char) -> Option<T> {
    Some(match c {
        '.' => T::Dot,
        '*' => T::Star,
        ']' => T::Rbracket,
        ',' => T::Comma,
        ':' => T::Colon,
        '@' => T::Current,
        '(' => T::Lparen,
        ')' => T::Rparen,
        '{' => T::Lbrace,
        '}' => T::Rbrace,
        _ => return None,
    })
}

fn is_start_ident(c: char) -> bool {
    c.is_ascii_alphabetic() || c == '_'
}
fn is_ident(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_'
}

impl<'a, 'py> Lx<'a, 'py> {
    fn next(&mut self) -> Option<char> {
        if self.pos == self.len - 1 {
            self.cur = None;
        } else {
            self.pos += 1;
            self.cur = Some(self.chars[self.pos]);
        }
        self.cur
    }

    fn s(&self, s: &str) -> PyObject {
        py_str(self.py, s, self.sur).unbind()
    }

    fn rest(&self, start: usize) -> String {
        self.chars[start..].iter().collect()
    }

    fn lexer_error(&self, pos: usize, value: PyObject, message: String) -> PyErr {
        let py = self.py;
        match g(py).lexer_error.bind(py).call1((pos, value, py_str(py, &message, self.sur))) {
            Ok(e) => err_from(e),
            Err(e) => e,
        }
    }

    fn consume_until(&mut self, delim: char) -> PyResult<String> {
        let start = self.pos;
        let mut buff = String::new();
        self.next();
        while self.cur != Some(delim) {
            if self.cur == Some('\\') {
                buff.push('\\');
                self.next();
            }
            match self.cur {
                None => {
                    let v = self.s(&self.rest(start));
                    return Err(self.lexer_error(
                        start,
                        v,
                        format!("Unclosed {} delimiter", delim),
                    ));
                }
                Some(c) => buff.push(c),
            }
            self.next();
        }
        self.next();
        Ok(buff)
    }

    fn consume_number(&mut self) -> String {
        let mut buff = String::new();
        if let Some(c) = self.cur {
            buff.push(c);
        }
        while let Some(c) = self.next() {
            if c.is_ascii_digit() {
                buff.push(c);
            } else {
                break;
            }
        }
        buff
    }

    fn number_value(&self, buff: &str) -> PyResult<PyObject> {
        let py = self.py;
        match buff.parse::<i64>() {
            Ok(v) => Ok(v.into_pyobject(py)?.into_any().unbind()),
            Err(_) => Ok(g(py).int.bind(py).call1((buff,))?.unbind()),
        }
    }

    fn match_or_else(&mut self, expected: char, m: T, e: T) -> Tok {
        let start = self.pos;
        let current = self.cur.unwrap();
        let next_char = self.next();
        if next_char == Some(expected) {
            self.next();
            return Tok { t: m, value: tfixed(self.py, m), start, end: start + 1 };
        }
        let _ = current;
        Tok { t: e, value: tfixed(self.py, e), start, end: start }
    }

    fn consume_literal(&mut self) -> PyResult<Tok> {
        let py = self.py;
        let start = self.pos;
        let lexeme = self.consume_until('`')?.replace("\\`", "`");
        let gl = g(py);
        let parsed = match gl.loads.bind(py).call1((self.s(&lexeme),)) {
            Ok(v) => v,
            Err(e) if e.is_instance_of::<PyValueError>(py) => {
                let stripped = self.s(&lexeme).bind(py).call_method0(intern!(py, "lstrip"))?;
                let quoted = PyString::new(py, "\"").add(stripped)?.add("\"")?;
                match gl.loads.bind(py).call1((quoted,)) {
                    Ok(v) => {
                        gl.warn
                            .bind(py)
                            .call1(("deprecated string literal syntax", gl.pending.bind(py)))?;
                        v
                    }
                    Err(e2) if e2.is_instance_of::<PyValueError>(py) => {
                        let v = self.s(&self.rest(start));
                        return Err(self.lexer_error(start, v, format!("Bad token {}", lexeme)));
                    }
                    Err(e2) => return Err(e2),
                }
            }
            Err(e) => return Err(e),
        };
        let token_len = self.pos - start;
        Ok(Tok { t: T::Literal, value: parsed.unbind(), start, end: token_len })
    }

    fn consume_quoted_identifier(&mut self) -> PyResult<Tok> {
        let py = self.py;
        let start = self.pos;
        let lexeme = format!("\"{}\"", self.consume_until('"')?);
        let token_len = self.pos - start;
        match g(py).loads.bind(py).call1((self.s(&lexeme),)) {
            Ok(v) => Ok(Tok { t: T::QuotedIdentifier, value: v.unbind(), start, end: token_len }),
            Err(e) if e.is_instance_of::<PyValueError>(py) => {
                let first = e.value(py).str()?.call_method1(intern!(py, "split"), (":",))?.get_item(0)?;
                let v = self.s(&lexeme);
                Err(match g(py).lexer_error.bind(py).call1((start, v, first)) {
                    Ok(e) => err_from(e),
                    Err(e) => e,
                })
            }
            Err(e) => Err(e),
        }
    }

    fn consume_raw_string_literal(&mut self) -> PyResult<Tok> {
        let start = self.pos;
        let lexeme = self.consume_until('\'')?.replace("\\'", "'");
        let token_len = self.pos - start;
        Ok(Tok { t: T::Literal, value: self.s(&lexeme), start, end: token_len })
    }

    fn scan(&mut self, out: &mut Vec<Tok>) -> PyResult<()> {
        while let Some(c) = self.cur {
            if let Some(t) = simple_token(c) {
                out.push(Tok { t, value: tfixed(self.py, t), start: self.pos, end: self.pos + 1 });
                self.next();
            } else if is_start_ident(c) {
                let start = self.pos;
                let mut buff = String::new();
                buff.push(c);
                while let Some(n) = self.next() {
                    if is_ident(n) {
                        buff.push(n);
                    } else {
                        break;
                    }
                }
                let n = buff.len();
                out.push(Tok { t: T::UnquotedIdentifier, value: self.s(&buff), start, end: start + n });
            } else if c == ' ' || c == '\t' || c == '\n' || c == '\r' {
                self.next();
            } else if c == '[' {
                let start = self.pos;
                let next_char = self.next();
                if next_char == Some(']') {
                    self.next();
                    out.push(Tok { t: T::Flatten, value: tfixed(self.py, T::Flatten), start, end: start + 2 });
                } else if next_char == Some('?') {
                    self.next();
                    out.push(Tok { t: T::Filter, value: tfixed(self.py, T::Filter), start, end: start + 2 });
                } else {
                    out.push(Tok { t: T::Lbracket, value: tfixed(self.py, T::Lbracket), start, end: start + 1 });
                }
            } else if c == '\'' {
                let t = self.consume_raw_string_literal()?;
                out.push(t);
            } else if c == '|' {
                let t = self.match_or_else('|', T::Or, T::Pipe);
                out.push(t);
            } else if c == '&' {
                let t = self.match_or_else('&', T::And, T::Expref);
                out.push(t);
            } else if c == '`' {
                let t = self.consume_literal()?;
                out.push(t);
            } else if c.is_ascii_digit() {
                let start = self.pos;
                let buff = self.consume_number();
                let v = self.number_value(&buff)?;
                out.push(Tok { t: T::Number, value: v, start, end: start + buff.chars().count() });
            } else if c == '-' {
                let start = self.pos;
                let buff = self.consume_number();
                let n = buff.chars().count();
                if n > 1 {
                    let v = self.number_value(&buff)?;
                    out.push(Tok { t: T::Number, value: v, start, end: start + n });
                } else {
                    let v = self.s(&buff);
                    return Err(self.lexer_error(start, v, format!("Unknown token '{}'", buff)));
                }
            } else if c == '"' {
                let t = self.consume_quoted_identifier()?;
                out.push(t);
            } else if c == '<' {
                let t = self.match_or_else('=', T::Lte, T::Lt);
                out.push(t);
            } else if c == '>' {
                let t = self.match_or_else('=', T::Gte, T::Gt);
                out.push(t);
            } else if c == '!' {
                let t = self.match_or_else('=', T::Ne, T::Not);
                out.push(t);
            } else if c == '=' {
                if self.next() == Some('=') {
                    out.push(Tok { t: T::Eq, value: tfixed(self.py, T::Eq), start: self.pos - 1, end: self.pos });
                    self.next();
                } else {
                    let position = if self.cur.is_none() { self.pos } else { self.pos - 1 };
                    let v = self.s("=");
                    return Err(self.lexer_error(position, v, "Unknown token '='".to_string()));
                }
            } else {
                let v = self.s(&c.to_string());
                return Err(self.lexer_error(self.pos, v, format!("Unknown token {}", c)));
            }
        }
        out.push(Tok { t: T::Eof, value: tfixed(self.py, T::Eof), start: self.len, end: self.len });
        Ok(())
    }
}

fn empty_error(py: Python<'_>) -> PyErr {
    match g(py).empty.bind(py).call0() {
        Ok(e) => err_from(e),
        Err(e) => e,
    }
}

fn expr_chars(expression: &Bound<'_, PyAny>) -> PyResult<(Vec<char>, bool)> {
    let s = expression.downcast::<PyString>()?;
    if let Ok(v) = s.to_str() {
        return Ok((v.chars().collect(), false));
    }
    let raw = s.call_method1("encode", ("utf-32-le", "surrogatepass"))?;
    let bytes: Vec<u8> = raw.extract()?;
    let mut out = Vec::with_capacity(bytes.len() / 4);
    for ch in bytes.chunks_exact(4) {
        let u = u32::from_le_bytes([ch[0], ch[1], ch[2], ch[3]]);
        let c = if (0xD800..0xE000).contains(&u) { u - 0xD800 + SUR_BASE } else { u };
        out.push(char::from_u32(c).unwrap_or('\u{FFFD}'));
    }
    Ok((out, true))
}

/// Tokenize; returns the tokens before an error and the error.
fn lex(py: Python<'_>, expression: &Bound<'_, PyAny>) -> PyResult<(Vec<Tok>, Option<PyErr>)> {
    if !expression.is_truthy()? {
        return Err(empty_error(py));
    }
    let (chars, sur) = expr_chars(expression)?;
    let mut lx = Lx { py, chars: &chars, pos: 0, cur: Some(chars[0]), len: chars.len(), sur };
    let mut out = Vec::with_capacity(chars.len() / 2 + 2);
    let res = lx.scan(&mut out);
    Ok((out, res.err()))
}

fn tok_dict<'py>(py: Python<'py>, t: &Tok) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item(intern!(py, "type"), tname(py, t.t))?;
    d.set_item(intern!(py, "value"), t.value.bind(py))?;
    d.set_item(intern!(py, "start"), t.start)?;
    d.set_item(intern!(py, "end"), t.end)?;
    Ok(d)
}

#[pyfunction]
fn tokenize<'py>(py: Python<'py>, expression: &Bound<'py, PyAny>) -> PyResult<(Bound<'py, PyList>, PyObject)> {
    let (toks, err) = lex(py, expression)?;
    let list = PyList::empty(py);
    for t in &toks {
        list.append(tok_dict(py, t)?)?;
    }
    let e = match err {
        Some(e) => e.into_value(py).into_any(),
        None => py.None(),
    };
    Ok((list, e))
}

// ---------------------------------------------------------------------------
// Parser: builds the AST as Python dicts, like jmespath.ast.

#[derive(Clone, Copy, PartialEq, Eq)]
enum K {
    Field,
    Sub,
    IndexExpr,
    Slice,
    Other,
}

struct PN<'py> {
    d: Bound<'py, PyDict>,
    k: K,
}

struct Ps<'py> {
    py: Python<'py>,
    toks: Vec<Tok>,
    i: usize,
    fr: usize,
}

/// Python's default recursion limit; the parser and the interpreter count
/// the Python frames that the original would use, to fail where it fails.
const LIMIT: usize = 1000;
/// Assumed depth of the caller frame (Parser.parse or ParsedResult.search).
const CALLER_DEPTH: usize = 4;

fn recursion_error() -> PyErr {
    PyRecursionError::new_err("maximum recursion depth exceeded")
}

impl<'py> Ps<'py> {
    fn node(&self, ty: &Bound<'py, PyString>, children: Vec<Bound<'py, PyDict>>, value: Option<Bound<'py, PyAny>>, value_first: bool) -> PyResult<Bound<'py, PyDict>> {
        let py = self.py;
        let d = PyDict::new(py);
        d.set_item(intern!(py, "type"), ty)?;
        let ch = PyList::new(py, children)?;
        if value_first {
            if let Some(v) = &value {
                d.set_item(intern!(py, "value"), v)?;
            }
            d.set_item(intern!(py, "children"), ch)?;
        } else {
            d.set_item(intern!(py, "children"), ch)?;
            if let Some(v) = &value {
                d.set_item(intern!(py, "value"), v)?;
            }
        }
        Ok(d)
    }
    fn n(&self, ty: &Bound<'py, PyString>, children: Vec<PN<'py>>) -> PyResult<PN<'py>> {
        Ok(PN { d: self.node(ty, children.into_iter().map(|c| c.d).collect(), None, false)?, k: K::Other })
    }
    fn identity(&self) -> PyResult<PN<'py>> {
        self.n(intern!(self.py, "identity"), vec![])
    }

    fn cur(&self) -> T {
        self.toks[self.i].t
    }
    fn la(&self, n: isize) -> T {
        self.toks[(self.i as isize + n) as usize].t
    }
    fn advance(&mut self) {
        self.i += 1;
    }

    fn mk_err(&self, cls: &PyObject, pos: usize, value: &PyObject, ttype: &str, msg: Option<String>) -> PyErr {
        let py = self.py;
        let r = match msg {
            Some(m) => cls.bind(py).call1((pos, value.bind(py), ttype, m)),
            None => cls.bind(py).call1((pos, value.bind(py), ttype)),
        };
        match r {
            Ok(e) => err_from(e),
            Err(e) => e,
        }
    }
    fn parse_error_tok(&self, idx: usize, reason: String) -> PyErr {
        let t = &self.toks[idx];
        self.mk_err(&g(self.py).parse_error, t.start, &t.value, t.t.name(), Some(reason))
    }
    fn incomplete_tok(&self, idx: usize) -> PyErr {
        let t = &self.toks[idx];
        self.mk_err(&g(self.py).incomplete, t.start, &t.value, t.t.name(), None)
    }
    fn maybe_eof(&self, expected: String) -> PyErr {
        let t = &self.toks[self.i];
        if t.t == T::Eof {
            return self.incomplete_tok(self.i);
        }
        self.parse_error_tok(self.i, format!("Expecting: {}, got: {}", expected, t.t.name()))
    }
    fn do_match(&mut self, t: T) -> PyResult<()> {
        if self.cur() == t {
            self.advance();
            Ok(())
        } else {
            Err(self.maybe_eof(t.name().to_string()))
        }
    }

    fn expression(&mut self, bp: u32) -> PyResult<PN<'py>> {
        self.fr += 1;
        if self.fr + 2 > LIMIT {
            return Err(recursion_error());
        }
        let r = self.expression_inner(bp);
        self.fr -= 1;
        r
    }

    fn framed<F: FnOnce(&mut Self) -> PyResult<PN<'py>>>(&mut self, n: usize, f: F) -> PyResult<PN<'py>> {
        self.fr += n;
        if self.fr > LIMIT {
            return Err(recursion_error());
        }
        let r = f(self);
        self.fr -= n;
        r
    }
    fn nud(&mut self, li: usize) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.nud_body(li))
    }
    fn led(&mut self, t: T, left: PN<'py>) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.led_body(t, left))
    }
    fn index_expression(&mut self) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.index_expression_body())
    }
    fn project_if_slice(&mut self, left: PN<'py>, right: PN<'py>) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.project_if_slice_body(left, right))
    }
    fn multi_select_list(&mut self) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.multi_select_list_body())
    }
    fn multi_select_hash(&mut self) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.multi_select_hash_body())
    }
    fn projection_rhs(&mut self, bp: u32) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.projection_rhs_body(bp))
    }
    fn dot_rhs(&mut self, bp: u32) -> PyResult<PN<'py>> {
        self.framed(1, |s| s.dot_rhs_body(bp))
    }

    fn expression_inner(&mut self, bp: u32) -> PyResult<PN<'py>> {
        let li = self.i;
        self.advance();
        let mut left = self.nud(li)?;
        let mut current = self.cur();
        while bp < current.bp() {
            if !matches!(
                current,
                T::Dot | T::Pipe | T::Or | T::And | T::Lparen | T::Filter | T::Eq | T::Ne | T::Gt | T::Gte | T::Lt | T::Lte | T::Flatten | T::Lbracket
            ) {
                return Err(self.parse_error_tok(self.i, "invalid token".to_string()));
            }
            self.advance();
            left = self.led(current, left)?;
            current = self.cur();
        }
        Ok(left)
    }

    fn nud_body(&mut self, li: usize) -> PyResult<PN<'py>> {
        let py = self.py;
        let t = self.toks[li].t;
        match t {
            T::Literal => {
                let v = self.toks[li].value.bind(py).clone();
                Ok(PN { d: self.node(intern!(self.py, "literal"), vec![], Some(v), true)?, k: K::Other })
            }
            T::UnquotedIdentifier => {
                let v = self.toks[li].value.bind(py).clone();
                Ok(PN { d: self.node(intern!(self.py, "field"), vec![], Some(v), false)?, k: K::Field })
            }
            T::QuotedIdentifier => {
                let v = self.toks[li].value.bind(py).clone();
                let f = PN { d: self.node(intern!(self.py, "field"), vec![], Some(v), false)?, k: K::Field };
                if self.cur() == T::Lparen {
                    let tk = &self.toks[self.i];
                    return Err(self.mk_err(
                        &g(py).parse_error,
                        0,
                        &tk.value,
                        tk.t.name(),
                        Some("Quoted identifier not allowed for function names.".to_string()),
                    ));
                }
                Ok(f)
            }
            T::Star => {
                let left = self.identity()?;
                let right = if self.cur() == T::Rbracket {
                    self.identity()?
                } else {
                    self.projection_rhs(T::Star.bp())?
                };
                self.n(intern!(self.py, "value_projection"), vec![left, right])
            }
            T::Filter => {
                let id = self.identity()?;
                self.framed(1, |s| s.led_filter(id))
            }
            T::Lbrace => self.multi_select_hash(),
            T::Lparen => {
                let e = self.expression(0)?;
                self.do_match(T::Rparen)?;
                Ok(e)
            }
            T::Flatten => {
                let id = self.identity()?;
                let left = self.n(intern!(self.py, "flatten"), vec![id])?;
                let right = self.projection_rhs(T::Flatten.bp())?;
                self.n(intern!(self.py, "projection"), vec![left, right])
            }
            T::Not => {
                let e = self.expression(T::Not.bp())?;
                self.n(intern!(self.py, "not_expression"), vec![e])
            }
            T::Lbracket => {
                let c = self.cur();
                if c == T::Number || c == T::Colon {
                    let right = self.index_expression()?;
                    let id = self.identity()?;
                    self.project_if_slice(id, right)
                } else if c == T::Star && self.la(1) == T::Rbracket {
                    self.advance();
                    self.advance();
                    let right = self.projection_rhs(T::Star.bp())?;
                    let id = self.identity()?;
                    self.n(intern!(self.py, "projection"), vec![id, right])
                } else {
                    self.multi_select_list()
                }
            }
            T::Current => self.n(intern!(self.py, "current"), vec![]),
            T::Expref => {
                let e = self.expression(T::Expref.bp())?;
                self.n(intern!(self.py, "expref"), vec![e])
            }
            T::Eof => Err(self.incomplete_tok(li)),
            _ => Err(self.parse_error_tok(li, "invalid token".to_string())),
        }
    }

    fn led_body(&mut self, t: T, left: PN<'py>) -> PyResult<PN<'py>> {
        let py = self.py;
        match t {
            T::Dot => {
                if self.cur() != T::Star {
                    let right = self.dot_rhs(T::Dot.bp())?;
                    if left.k == K::Sub {
                        let ch = left.d.get_item(intern!(py, "children"))?.unwrap();
                        ch.downcast::<PyList>()?.append(right.d)?;
                        Ok(left)
                    } else {
                        let mut r = self.n(intern!(self.py, "subexpression"), vec![left, right])?;
                        r.k = K::Sub;
                        Ok(r)
                    }
                } else {
                    self.advance();
                    let right = self.projection_rhs(T::Dot.bp())?;
                    self.n(intern!(self.py, "value_projection"), vec![left, right])
                }
            }
            T::Pipe => {
                let right = self.expression(T::Pipe.bp())?;
                self.n(intern!(self.py, "pipe"), vec![left, right])
            }
            T::Or => {
                let right = self.expression(T::Or.bp())?;
                self.n(intern!(self.py, "or_expression"), vec![left, right])
            }
            T::And => {
                let right = self.expression(T::And.bp())?;
                self.n(intern!(self.py, "and_expression"), vec![left, right])
            }
            T::Lparen => {
                if left.k != K::Field {
                    let idx = self.i - 2;
                    let tk = &self.toks[idx];
                    let msg = format!("Invalid function name '{}'", tk.value.bind(py).str()?);
                    return Err(self.parse_error_tok(idx, msg));
                }
                let name = left.d.get_item(intern!(py, "value"))?.unwrap();
                let mut args = vec![];
                while self.cur() != T::Rparen {
                    let e = self.expression(0)?;
                    if self.cur() == T::Comma {
                        self.do_match(T::Comma)?;
                    }
                    args.push(e.d);
                }
                self.do_match(T::Rparen)?;
                Ok(PN { d: self.node(intern!(self.py, "function_expression"), args, Some(name), false)?, k: K::Other })
            }
            T::Filter => self.led_filter(left),
            T::Eq | T::Ne | T::Gt | T::Gte | T::Lt | T::Lte => {
                let right = self.framed(1, |s| s.expression(t.bp()))?;
                let name = tname(py, t).clone().into_any();
                Ok(PN { d: self.node(intern!(self.py, "comparator"), vec![left.d, right.d], Some(name), false)?, k: K::Other })
            }
            T::Flatten => {
                let l = self.n(intern!(self.py, "flatten"), vec![left])?;
                let right = self.projection_rhs(T::Flatten.bp())?;
                self.n(intern!(self.py, "projection"), vec![l, right])
            }
            T::Lbracket => {
                let c = self.cur();
                if c == T::Number || c == T::Colon {
                    let right = self.index_expression()?;
                    if left.k == K::IndexExpr {
                        let ch = left.d.get_item(intern!(py, "children"))?.unwrap();
                        ch.downcast::<PyList>()?.append(right.d)?;
                        Ok(left)
                    } else {
                        self.project_if_slice(left, right)
                    }
                } else {
                    self.do_match(T::Star)?;
                    self.do_match(T::Rbracket)?;
                    let right = self.projection_rhs(T::Star.bp())?;
                    self.n(intern!(self.py, "projection"), vec![left, right])
                }
            }
            _ => Err(self.parse_error_tok(self.i, "invalid token".to_string())),
        }
    }

    fn led_filter(&mut self, left: PN<'py>) -> PyResult<PN<'py>> {
        let condition = self.expression(0)?;
        self.do_match(T::Rbracket)?;
        let right = if self.cur() == T::Flatten {
            self.identity()?
        } else {
            self.projection_rhs(T::Filter.bp())?
        };
        self.n(intern!(self.py, "filter_projection"), vec![left, right, condition])
    }

    fn index_expression_body(&mut self) -> PyResult<PN<'py>> {
        let py = self.py;
        if self.la(0) == T::Colon || self.la(1) == T::Colon {
            self.slice_expression()
        } else {
            let v = self.toks[self.i].value.bind(py).clone();
            let node = self.node(intern!(self.py, "index"), vec![], Some(v), true)?;
            self.advance();
            self.do_match(T::Rbracket)?;
            Ok(PN { d: node, k: K::Other })
        }
    }

    fn slice_expression(&mut self) -> PyResult<PN<'py>> {
        let py = self.py;
        let mut parts: [PyObject; 3] = [py.None(), py.None(), py.None()];
        let mut index = 0usize;
        let mut current = self.cur();
        while current != T::Rbracket && index < 3 {
            if current == T::Colon {
                index += 1;
                if index == 3 {
                    return Err(self.parse_error_tok(self.i, "syntax error".to_string()));
                }
                self.advance();
            } else if current == T::Number {
                parts[index] = self.toks[self.i].value.clone_ref(py);
                self.advance();
            } else {
                return Err(self.parse_error_tok(self.i, "syntax error".to_string()));
            }
            current = self.cur();
        }
        self.do_match(T::Rbracket)?;
        let d = PyDict::new(py);
        d.set_item(intern!(py, "type"), intern!(py, "slice"))?;
        d.set_item(intern!(py, "children"), PyList::new(py, parts.iter().map(|p| p.bind(py)))?)?;
        Ok(PN { d, k: K::Slice })
    }

    fn project_if_slice_body(&mut self, left: PN<'py>, right: PN<'py>) -> PyResult<PN<'py>> {
        let is_slice = right.k == K::Slice;
        let mut ie = self.n(intern!(self.py, "index_expression"), vec![left, right])?;
        ie.k = K::IndexExpr;
        if is_slice {
            let r = self.projection_rhs(T::Star.bp())?;
            self.n(intern!(self.py, "projection"), vec![ie, r])
        } else {
            Ok(ie)
        }
    }

    fn multi_select_list_body(&mut self) -> PyResult<PN<'py>> {
        let mut exprs = vec![];
        loop {
            let e = self.expression(0)?;
            exprs.push(e);
            if self.cur() == T::Rbracket {
                break;
            } else {
                self.do_match(T::Comma)?;
            }
        }
        self.do_match(T::Rbracket)?;
        self.n(intern!(self.py, "multi_select_list"), exprs)
    }

    fn multi_select_hash_body(&mut self) -> PyResult<PN<'py>> {
        let py = self.py;
        let mut pairs = vec![];
        loop {
            let ki = self.i;
            let c = self.cur();
            if c != T::QuotedIdentifier && c != T::UnquotedIdentifier {
                return Err(self.maybe_eof("['quoted_identifier', 'unquoted_identifier']".to_string()));
            }
            self.advance();
            let key = self.toks[ki].value.bind(py).clone();
            self.do_match(T::Colon)?;
            let value = self.expression(0)?;
            pairs.push(self.node(intern!(self.py, "key_val_pair"), vec![value.d], Some(key), false)?);
            if self.cur() == T::Comma {
                self.do_match(T::Comma)?;
            } else if self.cur() == T::Rbrace {
                self.do_match(T::Rbrace)?;
                break;
            }
        }
        Ok(PN { d: self.node(intern!(self.py, "multi_select_dict"), pairs, None, false)?, k: K::Other })
    }

    fn projection_rhs_body(&mut self, bp: u32) -> PyResult<PN<'py>> {
        let c = self.cur();
        if c.bp() < 10 {
            self.identity()
        } else if c == T::Lbracket || c == T::Filter {
            self.expression(bp)
        } else if c == T::Dot {
            self.do_match(T::Dot)?;
            self.dot_rhs(bp)
        } else {
            Err(self.parse_error_tok(self.i, "syntax error".to_string()))
        }
    }

    fn dot_rhs_body(&mut self, bp: u32) -> PyResult<PN<'py>> {
        let la = self.cur();
        if la == T::QuotedIdentifier || la == T::UnquotedIdentifier || la == T::Star {
            self.expression(bp)
        } else if la == T::Lbracket {
            self.do_match(T::Lbracket)?;
            self.multi_select_list()
        } else if la == T::Lbrace {
            self.do_match(T::Lbrace)?;
            self.multi_select_hash()
        } else {
            let msg = format!(
                "Expecting: ['quoted_identifier', 'unquoted_identifier', 'lbracket', 'lbrace'], got: {}",
                la.name()
            );
            Err(self.parse_error_tok(self.i, msg))
        }
    }
}

fn parse_dicts<'py>(py: Python<'py>, expression: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    let (toks, err) = lex(py, expression)?;
    if let Some(e) = err {
        return Err(e);
    }
    let mut p = Ps { py, toks, i: 0, fr: CALLER_DEPTH + 2 };
    let parsed = p.expression(0)?;
    if p.cur() != T::Eof {
        let tk = &p.toks[p.i];
        let msg = format!("Unexpected token: {}", tk.value.bind(py).str()?);
        return Err(p.parse_error_tok(p.i, msg));
    }
    Ok(parsed.d)
}

fn do_parse<'py>(py: Python<'py>, expression: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    match parse_dicts(py, expression) {
        Ok(d) => {
            g(py).parsed_result.bind(py).call1((expression, &d))
        }
        Err(e) => {
            let gl = g(py);
            let v = e.value(py);
            if v.is_instance(gl.lexer_error.bind(py))? {
                v.setattr(intern!(py, "expression"), expression)?;
            } else if v.is_instance(gl.incomplete.bind(py))? {
                v.call_method1(intern!(py, "set_expression"), (expression,))?;
            } else if v.is_instance(gl.parse_error.bind(py))? {
                v.setattr(intern!(py, "expression"), expression)?;
            }
            Err(e)
        }
    }
}

#[pyfunction]
fn parse<'py>(py: Python<'py>, cache: &Bound<'py, PyDict>, max_size: usize, expression: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    if let Some(hit) = cache.get_item(expression)? {
        return Ok(hit);
    }
    let pr = do_parse(py, expression)?;
    if cache.len() >= max_size {
        let first = cache.iter().next().map(|(k, _)| k);
        match first {
            Some(k) => {
                if cache.del_item(k).is_err() {
                    return Ok(pr);
                }
            }
            None => return Ok(pr),
        }
    }
    cache.set_item(expression, &pr)?;
    Ok(pr)
}

// ---------------------------------------------------------------------------
// Interpreter AST

#[derive(Clone, Copy)]
enum Op {
    Eq,
    Ne,
    Lt,
    Gt,
    Lte,
    Gte,
}

enum Node {
    Field(PyObject),
    Seq(Vec<N>),
    Cmp(Op, Box<N>, Box<N>),
    CmpBad(PyObject),
    Current,
    Expref(Box<N>),
    Func(String, PyObject, Vec<N>),
    FilterProj(Box<N>, Box<N>, Box<N>),
    Flatten(Box<N>),
    Index(PyObject),
    Slice(PyObject, PyObject, PyObject),
    Literal(PyObject),
    MsDict(Vec<(PyObject, N)>),
    MsList(Vec<N>),
    Or(Box<N>, Box<N>),
    And(Box<N>, Box<N>),
    Not(Box<N>),
    Proj(Box<N>, Box<N>),
    ValProj(Box<N>, Box<N>),
    Kvp(Box<N>),
    Unknown(PyObject),
}

/// A node with the Python dict it came from.
struct N {
    k: Node,
    src: PyObject,
}

fn item<'py>(d: &Bound<'py, PyAny>, k: &Bound<'py, PyString>) -> PyResult<Bound<'py, PyAny>> {
    if let Ok(dct) = d.downcast_exact::<PyDict>() {
        return match dct.get_item(k)? {
            Some(v) => Ok(v),
            None => Err(PyKeyError::new_err(k.clone().unbind())),
        };
    }
    d.get_item(k)
}

fn convert(py: Python<'_>, d: &Bound<'_, PyAny>) -> PyResult<N> {
    Ok(N { k: convert_kind(py, d)?, src: d.clone().unbind() })
}

fn convert_kind(py: Python<'_>, d: &Bound<'_, PyAny>) -> PyResult<Node> {
    let ty = item(d, intern!(py, "type"))?;
    let tstr = match ty.downcast::<PyString>() {
        Ok(s) => s.clone(),
        Err(_) => return Ok(Node::Unknown(ty.unbind())),
    };
    let tname = tstr.to_str()?;
    let children = || item(d, intern!(py, "children"));
    let child = |i: usize| -> PyResult<N> { convert(py, &children()?.get_item(i)?) };
    let bchild = |i: usize| -> PyResult<Box<N>> { Ok(Box::new(child(i)?)) };
    let all = || -> PyResult<Vec<N>> {
        let mut v = vec![];
        for c in children()?.try_iter()? {
            v.push(convert(py, &c?)?);
        }
        Ok(v)
    };
    let value = || item(d, intern!(py, "value"));
    Ok(match tname {
        "subexpression" | "index_expression" | "pipe" => Node::Seq(all()?),
        "field" => Node::Field(value()?.unbind()),
        "comparator" => {
            let v = value()?;
            let op = match v.downcast::<PyString>().ok().and_then(|s| s.to_str().ok()) {
                Some("eq") => Some(Op::Eq),
                Some("ne") => Some(Op::Ne),
                Some("lt") => Some(Op::Lt),
                Some("gt") => Some(Op::Gt),
                Some("lte") => Some(Op::Lte),
                Some("gte") => Some(Op::Gte),
                _ => None,
            };
            match op {
                Some(op) => Node::Cmp(op, bchild(0)?, bchild(1)?),
                None => Node::CmpBad(v.unbind()),
            }
        }
        "current" | "identity" => Node::Current,
        "expref" => Node::Expref(bchild(0)?),
        "function_expression" => {
            let v = value()?;
            let name: String = v.str()?.extract()?;
            Node::Func(name, v.unbind(), all()?)
        }
        "filter_projection" => Node::FilterProj(bchild(0)?, bchild(1)?, bchild(2)?),
        "flatten" => Node::Flatten(bchild(0)?),
        "index" => Node::Index(value()?.unbind()),
        "slice" => {
            let c = children()?;
            Node::Slice(c.get_item(0)?.unbind(), c.get_item(1)?.unbind(), c.get_item(2)?.unbind())
        }
        "key_val_pair" => Node::Kvp(bchild(0)?),
        "literal" => Node::Literal(value()?.unbind()),
        "multi_select_dict" => {
            let mut v = vec![];
            for c in children()?.try_iter()? {
                let c = c?;
                let key = item(&c, intern!(py, "value"))?;
                v.push((key.unbind(), convert(py, &c)?));
            }
            Node::MsDict(v)
        }
        "multi_select_list" => Node::MsList(all()?),
        "or_expression" => Node::Or(bchild(0)?, bchild(1)?),
        "and_expression" => Node::And(bchild(0)?, bchild(1)?),
        "not_expression" => Node::Not(bchild(0)?),
        "projection" => Node::Proj(bchild(0)?, bchild(1)?),
        "value_projection" => Node::ValProj(bchild(0)?, bchild(1)?),
        _ => Node::Unknown(ty.unbind()),
    })
}

#[pyclass(frozen)]
struct Compiled {
    node: N,
}

#[pymethods]
impl Compiled {
    #[new]
    fn new(py: Python<'_>, parsed: &Bound<'_, PyAny>) -> PyResult<Self> {
        Ok(Compiled { node: convert(py, parsed)? })
    }

    #[pyo3(signature = (value, options=None))]
    fn search<'py>(&self, py: Python<'py>, value: &Bound<'py, PyAny>, options: Option<Bound<'py, PyAny>>) -> PyResult<Bound<'py, PyAny>> {
        let ctx = Ctx::from_options(py, options)?;
        ctx.fr.set(CALLER_DEPTH + 1);
        ctx.ev(&self.node, value)
    }
}

// ---------------------------------------------------------------------------
// Interpreter

struct Ctx<'py> {
    py: Python<'py>,
    dict_cls: Option<Bound<'py, PyAny>>,
    functions: Option<Bound<'py, PyAny>>,
    options: Option<Bound<'py, PyAny>>,
    interp: RefCell<Option<Bound<'py, PyAny>>>,
    fr: std::cell::Cell<usize>,
    slow: bool,
}

enum Arg<'py, 'n> {
    Py(Bound<'py, PyAny>),
    Ex(&'n N),
}

fn is_dict_type(py: Python<'_>, o: &Bound<'_, PyAny>) -> bool {
    o.is(&py.get_type::<PyDict>())
}

impl<'py> Ctx<'py> {
    fn plain(py: Python<'py>) -> Self {
        Ctx { py, dict_cls: None, functions: None, options: None, interp: RefCell::new(None), fr: std::cell::Cell::new(CALLER_DEPTH), slow: false }
    }

    fn from_options(py: Python<'py>, options: Option<Bound<'py, PyAny>>) -> PyResult<Self> {
        let mut c = Ctx::plain(py);
        if let Some(o) = &options {
            if !o.is_none() {
                let dc = o.getattr(intern!(py, "dict_cls"))?;
                if !dc.is_none() && !is_dict_type(py, &dc) {
                    c.dict_cls = Some(dc);
                }
                let cf = o.getattr(intern!(py, "custom_functions"))?;
                if !cf.is_none() {
                    c.functions = Some(cf);
                }
                c.options = Some(o.clone());
            }
        }
        Ok(c)
    }

    fn from_interp(py: Python<'py>, interp: &Bound<'py, PyAny>) -> PyResult<Self> {
        let mut c = Ctx::plain(py);
        let dc = interp.getattr(intern!(py, "_dict_cls"))?;
        if !is_dict_type(py, &dc) {
            c.dict_cls = Some(dc);
        }
        let f = interp.getattr(intern!(py, "_functions"))?;
        if !f.get_type().is(g(py).functions.bind(py)) {
            c.functions = Some(f);
        }
        *c.interp.borrow_mut() = Some(interp.clone());
        Ok(c)
    }

    fn interpreter(&self) -> PyResult<Bound<'py, PyAny>> {
        if let Some(i) = self.interp.borrow().as_ref() {
            return Ok(i.clone());
        }
        let py = self.py;
        let opts = match &self.options {
            Some(o) => o.clone(),
            None => py.None().into_bound(py),
        };
        let i = g(py).interpreter.bind(py).call1((opts,))?;
        *self.interp.borrow_mut() = Some(i.clone());
        Ok(i)
    }

    fn to_py(&self, a: &Arg<'py, '_>) -> PyResult<Bound<'py, PyAny>> {
        match a {
            Arg::Py(o) => Ok(o.clone()),
            Arg::Ex(n) => {
                let py = self.py;
                g(py).expression.bind(py).call1((n.src.bind(py), self.interpreter()?))
            }
        }
    }

    fn none(&self) -> Bound<'py, PyAny> {
        self.py.None().into_bound(self.py)
    }

    fn ev(&self, node: &N, value: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
        if self.slow {
            // A TreeInterpreter subclass: children go through its visit().
            let py = self.py;
            let i = self.interpreter()?;
            return i.call_method1(intern!(py, "visit"), (node.src.bind(py), value));
        }
        let d = self.fr.get() + 2;
        if d > LIMIT {
            return Err(recursion_error());
        }
        self.fr.set(d);
        let r = self.eval_inner(&node.k, value);
        self.fr.set(d - 2);
        r
    }

    fn need(&self, extra: usize) -> PyResult<()> {
        if self.fr.get() + extra > LIMIT {
            return Err(recursion_error());
        }
        Ok(())
    }

    fn ev_extra(&self, extra: usize, node: &N, value: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
        self.fr.set(self.fr.get() + extra);
        let r = self.ev(node, value);
        self.fr.set(self.fr.get() - extra);
        r
    }

    fn eval_inner(&self, node: &Node, value: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        match node {
            Node::Field(name) => {
                if let Ok(dct) = value.downcast_exact::<PyDict>() {
                    return Ok(dct.get_item(name.bind(py))?.unwrap_or_else(|| self.none()));
                }
                match value.getattr(intern!(py, "get")) {
                    Ok(m) => match m.call1((name.bind(py),)) {
                        Ok(v) => Ok(v),
                        Err(e) if e.is_instance_of::<PyAttributeError>(py) => Ok(self.none()),
                        Err(e) => Err(e),
                    },
                    Err(e) if e.is_instance_of::<PyAttributeError>(py) => Ok(self.none()),
                    Err(e) => Err(e),
                }
            }
            Node::Seq(children) => {
                let mut result = value.clone();
                for c in children {
                    result = self.ev(c, &result)?;
                }
                Ok(result)
            }
            Node::Cmp(op, l, r) => {
                let left = self.ev(l, value)?;
                let right = self.ev(r, value)?;
                self.need(match op { Op::Eq | Op::Ne => 3, _ => 2 })?;
                match op {
                    Op::Eq => Ok(PyBool::new(py, self.equals(&left, &right)?).to_owned().into_any()),
                    Op::Ne => Ok(PyBool::new(py, !self.equals(&left, &right)?).to_owned().into_any()),
                    _ => {
                        if !(self.comparable(&left)? && self.comparable(&right)?) {
                            return Ok(self.none());
                        }
                        let cop = match op {
                            Op::Lt => CompareOp::Lt,
                            Op::Gt => CompareOp::Gt,
                            Op::Lte => CompareOp::Le,
                            _ => CompareOp::Ge,
                        };
                        left.rich_compare(&right, cop)
                    }
                }
            }
            Node::CmpBad(name) => Err(PyKeyError::new_err(name.clone_ref(py))),
            Node::Current => Ok(value.clone()),
            Node::Expref(c) => g(py).expression.bind(py).call1((c.src.bind(py), self.interpreter()?)),
            Node::Func(name, name_obj, children) => {
                let mut args: Vec<Arg> = Vec::with_capacity(children.len());
                for c in children {
                    if let (Node::Expref(inner), false) = (&c.k, self.slow) {
                        self.need(2)?;
                        args.push(Arg::Ex(inner));
                    } else {
                        args.push(Arg::Py(self.ev(c, value)?));
                    }
                }
                self.need(5)?;
                match &self.functions {
                    None => self.call_checked(name, name_obj.bind(py), &args),
                    Some(f) => {
                        let list = PyList::empty(py);
                        for a in &args {
                            list.append(self.to_py(a)?)?;
                        }
                        f.call_method1(intern!(py, "call_function"), (name_obj.bind(py), list))
                    }
                }
            }
            Node::FilterProj(l, r, c) => {
                let base = self.ev(l, value)?;
                let base = match base.downcast::<PyList>() {
                    Ok(b) => b.clone(),
                    Err(_) => return Ok(self.none()),
                };
                let out = PyList::empty(py);
                for el in base.iter() {
                    let t = self.ev(c, &el)?;
                    self.need(2)?;
                    if self.is_true(&t)? {
                        let cur = self.ev(r, &el)?;
                        if !cur.is_none() {
                            out.append(cur)?;
                        }
                    }
                }
                Ok(out.into_any())
            }
            Node::Flatten(c) => {
                let base = self.ev(c, value)?;
                let base = match base.downcast::<PyList>() {
                    Ok(b) => b.clone(),
                    Err(_) => return Ok(self.none()),
                };
                let out = PyList::empty(py);
                for el in base.iter() {
                    if let Ok(l) = el.downcast::<PyList>() {
                        for x in l.iter() {
                            out.append(x)?;
                        }
                    } else {
                        out.append(el)?;
                    }
                }
                Ok(out.into_any())
            }
            Node::Index(i) => {
                if !value.is_instance_of::<PyList>() {
                    return Ok(self.none());
                }
                match value.get_item(i.bind(py)) {
                    Ok(v) => Ok(v),
                    Err(e) if e.is_instance_of::<PyIndexError>(py) => Ok(self.none()),
                    Err(e) => Err(e),
                }
            }
            Node::Slice(a, b, c) => {
                if !value.is_instance_of::<PyList>() {
                    return Ok(self.none());
                }
                let s = g(py).slice.bind(py).call1((a.bind(py), b.bind(py), c.bind(py)))?;
                value.get_item(s)
            }
            Node::Literal(v) => Ok(v.bind(py).clone()),
            Node::MsDict(children) => {
                if value.is_none() {
                    return Ok(self.none());
                }
                match &self.dict_cls {
                    None => {
                        let out = PyDict::new(py);
                        for (k, c) in children {
                            let v = self.ev(c, value)?;
                            out.set_item(k.bind(py), v)?;
                        }
                        Ok(out.into_any())
                    }
                    Some(cls) => {
                        let out = cls.call0()?;
                        for (k, c) in children {
                            let v = self.ev(c, value)?;
                            out.set_item(k.bind(py), v)?;
                        }
                        Ok(out)
                    }
                }
            }
            Node::MsList(children) => {
                if value.is_none() {
                    return Ok(self.none());
                }
                let out = PyList::empty(py);
                for c in children {
                    out.append(self.ev(c, value)?)?;
                }
                Ok(out.into_any())
            }
            Node::Or(l, r) => {
                let m = self.ev(l, value)?;
                self.need(1)?;
                if self.is_false(&m)? {
                    return self.ev(r, value);
                }
                Ok(m)
            }
            Node::And(l, r) => {
                let m = self.ev(l, value)?;
                self.need(1)?;
                if self.is_false(&m)? {
                    return Ok(m);
                }
                self.ev(r, value)
            }
            Node::Not(c) => {
                let r = self.ev(c, value)?;
                self.need(1)?;
                if self.actual_number(&r)? && r.eq(0)? {
                    return Ok(PyBool::new(py, false).to_owned().into_any());
                }
                Ok(PyBool::new(py, !r.is_truthy()?).to_owned().into_any())
            }
            Node::Proj(l, r) => {
                let base = self.ev(l, value)?;
                let base = match base.downcast::<PyList>() {
                    Ok(b) => b.clone(),
                    Err(_) => return Ok(self.none()),
                };
                let out = PyList::empty(py);
                for el in base.iter() {
                    let cur = self.ev(r, &el)?;
                    if !cur.is_none() {
                        out.append(cur)?;
                    }
                }
                Ok(out.into_any())
            }
            Node::ValProj(l, r) => {
                let base = self.ev(l, value)?;
                let out = PyList::empty(py);
                if let Ok(dct) = base.downcast_exact::<PyDict>() {
                    for el in dct.values().iter() {
                        let cur = self.ev(r, &el)?;
                        if !cur.is_none() {
                            out.append(cur)?;
                        }
                    }
                    return Ok(out.into_any());
                }
                let vals = match base.getattr(intern!(py, "values")).and_then(|m| m.call0()) {
                    Ok(v) => v,
                    Err(e) if e.is_instance_of::<PyAttributeError>(py) => return Ok(self.none()),
                    Err(e) => return Err(e),
                };
                for el in vals.try_iter()? {
                    let el = el?;
                    let cur = self.ev(r, &el)?;
                    if !cur.is_none() {
                        out.append(cur)?;
                    }
                }
                Ok(out.into_any())
            }
            Node::Kvp(c) => self.ev(c, value),
            Node::Unknown(t) => Err(PyNotImplementedError::new_err(t.clone_ref(py))),
        }
    }

    fn actual_number(&self, x: &Bound<'py, PyAny>) -> PyResult<bool> {
        if x.is_instance_of::<PyBool>() {
            return Ok(false);
        }
        if x.is_instance_of::<PyInt>() || x.is_instance_of::<PyFloat>() {
            return Ok(true);
        }
        if x.is_instance_of::<PyString>() || x.is_none() || x.is_instance_of::<PyList>() || x.is_instance_of::<PyDict>() {
            return Ok(false);
        }
        x.is_instance(g(self.py).number.bind(self.py))
    }

    fn comparable(&self, x: &Bound<'py, PyAny>) -> PyResult<bool> {
        Ok(self.actual_number(x)? || x.is_instance_of::<PyString>())
    }

    fn zero_or_one(&self, x: &Bound<'py, PyAny>) -> PyResult<bool> {
        Ok(x.eq(0)? || x.eq(1)?)
    }

    fn equals(&self, x: &Bound<'py, PyAny>, y: &Bound<'py, PyAny>) -> PyResult<bool> {
        if self.actual_number(x)? && self.zero_or_one(x)? {
            if y.is_instance_of::<PyBool>() {
                return Ok(false);
            }
        } else if self.actual_number(y)? && self.zero_or_one(y)? && x.is_instance_of::<PyBool>() {
            return Ok(false);
        }
        x.eq(y)
    }

    fn is_false(&self, v: &Bound<'py, PyAny>) -> PyResult<bool> {
        if v.is_none() {
            return Ok(true);
        }
        if let Ok(s) = v.downcast::<PyString>() {
            return Ok(s.len()? == 0);
        }
        if let Ok(l) = v.downcast::<PyList>() {
            return Ok(l.len() == 0);
        }
        if let Ok(d) = v.downcast::<PyDict>() {
            return Ok(d.len() == 0);
        }
        if v.is_instance_of::<PyBool>() {
            return Ok(!v.is_truthy()?);
        }
        if v.is_instance_of::<PyInt>() || v.is_instance_of::<PyFloat>() {
            return Ok(false);
        }
        let py = self.py;
        Ok(v.eq(PyString::new(py, ""))? || v.eq(PyList::empty(py))? || v.eq(PyDict::new(py))?)
    }

    fn is_true(&self, v: &Bound<'py, PyAny>) -> PyResult<bool> {
        Ok(!self.is_false(v)?)
    }

    fn eval_expref(&self, a: &Arg<'py, '_>, x: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
        match a {
            Arg::Ex(n) => self.ev_extra(4, n, x),
            Arg::Py(o) => {
                let py = self.py;
                o.call_method1(intern!(py, "visit"), (o.getattr(intern!(py, "expression"))?, x))
            }
        }
    }

    fn call_checked(&self, name: &str, name_obj: &Bound<'py, PyAny>, args: &[Arg<'py, '_>]) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let sig = match builtin_sig(name) {
            Some(s) => s,
            None => {
                let msg = format!("Unknown function: {}()", name_obj.str()?);
                return Err(err_from(g(py).unknown.bind(py).call1((msg,))?));
            }
        };
        let specs: Vec<SpecRef> = sig.iter().map(|s| SpecRef { types: s.0, obj: None, variadic: s.1 }).collect();
        self.validate(args, &specs, name_obj)?;
        self.call_builtin(name, args)
    }
}

// ---------------------------------------------------------------------------
// Type checks

struct SpecRef<'py, 'a> {
    types: &'a [&'a str],
    obj: Option<Bound<'py, PyAny>>,
    variadic: bool,
}

type Sig = &'static [(&'static [&'static str], bool)];

fn builtin_sig(name: &str) -> Option<Sig> {
    const NUM: &[&str] = &["number"];
    const ANY: &[&str] = &[];
    const OBJ: &[&str] = &["object"];
    const STR: &[&str] = &["string"];
    const ARR: &[&str] = &["array"];
    const EXPREF: &[&str] = &["expref"];
    Some(match name {
        "abs" | "ceil" | "floor" => &[(NUM, false)],
        "avg" | "sum" => &[(&["array-number"], false)],
        "not_null" => &[(ANY, true)],
        "to_array" | "to_string" | "to_number" | "type" => &[(ANY, false)],
        "contains" => &[(&["array", "string"], false), (ANY, false)],
        "length" => &[(&["string", "array", "object"], false)],
        "ends_with" | "starts_with" => &[(STR, false), (STR, false)],
        "reverse" => &[(&["array", "string"], false)],
        "join" => &[(STR, false), (&["array-string"], false)],
        "map" => &[(EXPREF, false), (ARR, false)],
        "max" | "min" => &[(&["array-number", "array-string"], false)],
        "merge" => &[(OBJ, true)],
        "sort" => &[(&["array-string", "array-number"], false)],
        "keys" | "values" => &[(OBJ, false)],
        "sort_by" | "min_by" | "max_by" => &[(ARR, false), (EXPREF, false)],
        _ => return None,
    })
}

fn reverse_types(t: &str) -> Option<&'static [&'static str]> {
    Some(match t {
        "boolean" => &["bool"],
        "array" => &["list", "_Projection"],
        "object" => &["dict", "OrderedDict"],
        "null" => &["NoneType"],
        "string" => &["unicode", "str"],
        "number" => &["float", "int", "long"],
        "expref" => &["_Expression"],
        _ => return None,
    })
}

fn to_jmespath_type(t: &str) -> &'static str {
    match t {
        "bool" => "boolean",
        "list" | "_Projection" => "array",
        "dict" | "OrderedDict" => "object",
        "NoneType" => "null",
        "unicode" | "str" => "string",
        "float" | "int" | "long" => "number",
        "_Expression" => "expref",
        _ => "unknown",
    }
}

fn pytype_name(o: &Bound<'_, PyAny>) -> PyResult<Cow<'static, str>> {
    let n: &'static str = if o.is_exact_instance_of::<PyDict>() {
        "dict"
    } else if o.is_exact_instance_of::<PyList>() {
        "list"
    } else if o.is_exact_instance_of::<PyString>() {
        "str"
    } else if o.is_exact_instance_of::<PyBool>() {
        "bool"
    } else if o.is_exact_instance_of::<PyInt>() {
        "int"
    } else if o.is_exact_instance_of::<PyFloat>() {
        "float"
    } else if o.is_none() {
        "NoneType"
    } else {
        return Ok(Cow::Owned(o.get_type().name()?.extract()?));
    };
    Ok(Cow::Borrowed(n))
}

fn arg_type_name(a: &Arg<'_, '_>) -> PyResult<Cow<'static, str>> {
    match a {
        Arg::Py(o) => pytype_name(o),
        Arg::Ex(..) => Ok(Cow::Borrowed("_Expression")),
    }
}

/// Sort order of sort_by keys computed in Rust when the keys allow an
/// exact total order; None means "let Python's sorted() decide".
fn rust_order(keys: &[Bound<'_, PyAny>]) -> Option<Vec<usize>> {
    let mut idx: Vec<usize> = (0..keys.len()).collect();
    if keys.iter().all(|k| k.is_exact_instance_of::<PyString>()) {
        let mut strs = Vec::with_capacity(keys.len());
        for k in keys {
            strs.push(k.downcast::<PyString>().ok()?.to_str().ok()?);
        }
        idx.sort_by(|a, b| strs[*a].cmp(strs[*b]));
        return Some(idx);
    }
    let mut ints = Vec::with_capacity(keys.len());
    let mut floats = Vec::with_capacity(keys.len());
    let mut all_int = true;
    for k in keys {
        if k.is_exact_instance_of::<PyInt>() {
            let v: i64 = k.extract().ok()?;
            if v.unsigned_abs() > (1u64 << 53) {
                all_int = false;
                ints.push(v);
                floats.push(f64::NAN);
                continue;
            }
            ints.push(v);
            floats.push(v as f64);
        } else if k.is_exact_instance_of::<PyFloat>() {
            let v: f64 = k.extract().ok()?;
            if v.is_nan() {
                return None;
            }
            all_int = false;
            floats.push(v);
        } else {
            return None;
        }
    }
    if all_int && ints.len() == keys.len() {
        idx.sort_by_key(|i| ints[*i]);
        return Some(idx);
    }
    if floats.iter().any(|f| f.is_nan()) {
        return None;
    }
    idx.sort_by(|a, b| floats[*a].partial_cmp(&floats[*b]).unwrap_or(std::cmp::Ordering::Equal));
    Some(idx)
}

impl<'py> Ctx<'py> {
    fn types_obj(&self, s: &SpecRef<'py, '_>) -> PyResult<Bound<'py, PyAny>> {
        match &s.obj {
            Some(o) => Ok(o.clone()),
            None => Ok(PyList::new(self.py, s.types)?.into_any()),
        }
    }

    fn type_error(&self, name: &Bound<'py, PyAny>, value: Bound<'py, PyAny>, actual: &str, types: Bound<'py, PyAny>) -> PyErr {
        let py = self.py;
        match g(py).type_error.bind(py).call1((name, value, actual, types)) {
            Ok(e) => err_from(e),
            Err(e) => e,
        }
    }

    fn validate(&self, args: &[Arg<'py, '_>], sig: &[SpecRef<'py, '_>], name: &Bound<'py, PyAny>) -> PyResult<()> {
        let py = self.py;
        if !sig.is_empty() && sig[sig.len() - 1].variadic {
            if args.len() < sig.len() {
                return Err(err_from(g(py).variadic.bind(py).call1((sig.len(), args.len(), name))?));
            }
        } else if args.len() != sig.len() {
            return Err(err_from(g(py).arity.bind(py).call1((sig.len(), args.len(), name))?));
        }
        for (i, s) in sig.iter().enumerate() {
            if !s.types.is_empty() {
                self.type_check_single(&args[i], s, name)?;
            }
        }
        Ok(())
    }

    fn type_check_single(&self, current: &Arg<'py, '_>, s: &SpecRef<'py, '_>, name: &Bound<'py, PyAny>) -> PyResult<()> {
        let mut allowed: Vec<&'static str> = vec![];
        let mut subtypes: Vec<&'static [&'static str]> = vec![];
        for t in s.types {
            let (ty, sub) = match t.split_once('-') {
                Some((a, b)) => (a, Some(b)),
                None => (*t, None),
            };
            if let Some(sub) = sub {
                subtypes.push(reverse_types(sub).ok_or_else(|| PyKeyError::new_err(sub.to_string()))?);
            }
            allowed.extend_from_slice(reverse_types(ty).ok_or_else(|| PyKeyError::new_err(ty.to_string()))?);
        }
        let actual = arg_type_name(current)?;
        if !allowed.contains(&actual.as_ref()) {
            return Err(self.type_error(name, self.to_py(current)?, to_jmespath_type(&actual), self.types_obj(s)?));
        }
        if subtypes.is_empty() {
            return Ok(());
        }
        let cur = self.to_py(current)?;
        if subtypes.len() == 1 {
            for el in cur.try_iter()? {
                let el = el?;
                let n = pytype_name(&el)?;
                if !subtypes[0].contains(&n.as_ref()) {
                    return Err(self.type_error(name, el, &n, self.types_obj(s)?));
                }
            }
        } else if cur.is_truthy()? {
            let first_el = cur.get_item(0)?;
            let first = pytype_name(&first_el)?;
            let allowed_sub = match subtypes.iter().find(|st| st.contains(&first.as_ref())) {
                Some(a) => *a,
                None => return Err(self.type_error(name, first_el, &first, self.types_obj(s)?)),
            };
            for el in cur.try_iter()? {
                let el = el?;
                let n = pytype_name(&el)?;
                if !allowed_sub.contains(&n.as_ref()) {
                    return Err(self.type_error(name, el, &n, self.types_obj(s)?));
                }
            }
        }
        Ok(())
    }
}

#[pyfunction]
fn validate(py: Python<'_>, args: &Bound<'_, PyAny>, signature: &Bound<'_, PyAny>, function_name: &Bound<'_, PyAny>) -> PyResult<()> {
    let ctx = Ctx::plain(py);
    let a: Vec<Arg> = args.try_iter()?.map(|x| x.map(Arg::Py)).collect::<PyResult<_>>()?;
    let mut owned: Vec<(Vec<String>, Bound<'_, PyAny>, bool)> = vec![];
    let n = signature.len()?;
    for i in 0..n {
        let s = signature.get_item(i)?;
        let variadic = if i == n - 1 {
            s.call_method1(intern!(py, "get"), ("variadic",))?.is_truthy()?
        } else {
            false
        };
        let tobj = s.get_item("types")?;
        let mut types = vec![];
        if tobj.is_truthy()? {
            for t in tobj.try_iter()? {
                types.push(t?.extract::<String>()?);
            }
        }
        owned.push((types, tobj, variadic));
    }
    let names: Vec<Vec<&str>> = owned.iter().map(|(types, _, _)| types.iter().map(|t| t.as_str()).collect()).collect();
    let specs: Vec<SpecRef> = owned
        .iter()
        .zip(names.iter())
        .map(|((_, tobj, variadic), types)| SpecRef { types: types.as_slice(), obj: Some(tobj.clone()), variadic: *variadic })
        .collect();
    ctx.validate(&a, &specs, function_name)
}

// ---------------------------------------------------------------------------
// Built-in functions

impl<'py> Ctx<'py> {
    fn key_type_error(&self, fname: &str, value: Bound<'py, PyAny>, actual: &str, allowed: &[&str]) -> PyErr {
        let py = self.py;
        let types = match PyList::new(py, allowed) {
            Ok(t) => t,
            Err(e) => return e,
        };
        self.type_error(PyString::new(py, fname).as_any(), value, actual, types.into_any())
    }

    fn by_key(&self, fname: &str, a: &Arg<'py, '_>, x: &Bound<'py, PyAny>, allowed: &[&str]) -> PyResult<Bound<'py, PyAny>> {
        let r = self.eval_expref(a, x)?;
        let jt = to_jmespath_type(&pytype_name(&r)?);
        if !allowed.contains(&jt) {
            return Err(self.key_type_error(fname, r, jt, allowed));
        }
        Ok(r)
    }

    fn call_builtin(&self, name: &str, args: &[Arg<'py, '_>]) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let gl = g(py);
        let p = |i: usize| self.to_py(&args[i]);
        match name {
            "abs" => gl.abs.bind(py).call1((p(0)?,)),
            "avg" => {
                let a = p(0)?;
                if a.is_truthy()? {
                    let s = gl.sum.bind(py).call1((&a,))?;
                    s.div(a.len()?)
                } else {
                    Ok(self.none())
                }
            }
            "not_null" => {
                for a in args {
                    let v = self.to_py(a)?;
                    if !v.is_none() {
                        return Ok(v);
                    }
                }
                Ok(self.none())
            }
            "to_array" => {
                let a = p(0)?;
                if a.is_instance_of::<PyList>() {
                    Ok(a)
                } else {
                    Ok(PyList::new(py, [a])?.into_any())
                }
            }
            "to_string" => {
                let a = p(0)?;
                if a.is_instance_of::<PyString>() {
                    return Ok(a);
                }
                let kw = PyDict::new(py);
                kw.set_item("separators", (",", ":"))?;
                kw.set_item("default", py.get_type::<PyString>())?;
                gl.dumps.bind(py).call((a,), Some(&kw))
            }
            "to_number" => {
                let a = p(0)?;
                if a.is_instance_of::<PyList>() || a.is_instance_of::<PyDict>() || a.is_instance_of::<PyBool>() || a.is_none() {
                    return Ok(self.none());
                }
                if a.is_instance_of::<PyInt>() || a.is_instance_of::<PyFloat>() {
                    return Ok(a);
                }
                match gl.int.bind(py).call1((&a,)) {
                    Ok(v) => Ok(v),
                    Err(e) if e.is_instance_of::<PyValueError>(py) => match gl.float.bind(py).call1((&a,)) {
                        Ok(v) => Ok(v),
                        Err(e) if e.is_instance_of::<PyValueError>(py) => Ok(self.none()),
                        Err(e) => Err(e),
                    },
                    Err(e) => Err(e),
                }
            }
            "contains" => {
                let subject = p(0)?;
                let search = p(1)?;
                Ok(PyBool::new(py, subject.contains(search)?).to_owned().into_any())
            }
            "length" => Ok(p(0)?.len()?.into_pyobject(py)?.into_any()),
            "ends_with" => p(0)?.call_method1(intern!(py, "endswith"), (p(1)?,)),
            "starts_with" => p(0)?.call_method1(intern!(py, "startswith"), (p(1)?,)),
            "reverse" => {
                let a = p(0)?;
                if a.is_instance_of::<PyString>() {
                    let s = gl.slice.bind(py).call1((py.None(), py.None(), -1))?;
                    a.get_item(s)
                } else {
                    let items: Vec<Bound<'py, PyAny>> = a.try_iter()?.collect::<PyResult<_>>()?;
                    Ok(PyList::new(py, items.into_iter().rev())?.into_any())
                }
            }
            "ceil" => gl.ceil.bind(py).call1((p(0)?,)),
            "floor" => gl.floor.bind(py).call1((p(0)?,)),
            "join" => p(0)?.call_method1(intern!(py, "join"), (p(1)?,)),
            "map" => {
                let arr = p(1)?;
                let out = PyList::empty(py);
                for el in arr.try_iter()? {
                    out.append(self.eval_expref(&args[0], &el?)?)?;
                }
                Ok(out.into_any())
            }
            "max" | "min" => {
                let a = p(0)?;
                if a.is_truthy()? {
                    if name == "max" { gl.max.bind(py).call1((a,)) } else { gl.min.bind(py).call1((a,)) }
                } else {
                    Ok(self.none())
                }
            }
            "merge" => {
                let out = PyDict::new(py);
                for a in args {
                    out.call_method1(intern!(py, "update"), (self.to_py(a)?,))?;
                }
                Ok(out.into_any())
            }
            "sort" => gl.sorted.bind(py).call1((p(0)?,)),
            "sum" => gl.sum.bind(py).call1((p(0)?,)),
            "keys" => {
                let a = p(0)?;
                let k = a.call_method0(intern!(py, "keys"))?;
                let items: Vec<Bound<'py, PyAny>> = k.try_iter()?.collect::<PyResult<_>>()?;
                Ok(PyList::new(py, items)?.into_any())
            }
            "values" => {
                let a = p(0)?;
                let k = a.call_method0(intern!(py, "values"))?;
                let items: Vec<Bound<'py, PyAny>> = k.try_iter()?.collect::<PyResult<_>>()?;
                Ok(PyList::new(py, items)?.into_any())
            }
            "type" => {
                let a = p(0)?;
                let t = if a.is_instance_of::<PyString>() {
                    "string"
                } else if a.is_instance_of::<PyBool>() {
                    "boolean"
                } else if a.is_instance_of::<PyList>() {
                    "array"
                } else if a.is_instance_of::<PyDict>() {
                    "object"
                } else if a.is_instance_of::<PyFloat>() || a.is_instance_of::<PyInt>() {
                    "number"
                } else if a.is_none() {
                    "null"
                } else {
                    return Ok(self.none());
                };
                Ok(PyString::new(py, t).into_any())
            }
            "sort_by" => {
                let array = p(0)?;
                if !array.is_truthy()? {
                    return Ok(array);
                }
                let first = array.get_item(0)?;
                let k0 = self.eval_expref(&args[1], &first)?;
                let required = to_jmespath_type(&pytype_name(&k0)?);
                if required != "number" && required != "string" {
                    return Err(self.key_type_error("sort_by", first, required, &["string", "number"]));
                }
                let items: Vec<Bound<'py, PyAny>> = array.try_iter()?.collect::<PyResult<_>>()?;
                let mut kv = Vec::with_capacity(items.len());
                for el in &items {
                    kv.push(self.by_key("sort_by", &args[1], el, &[required])?);
                }
                if let Some(order) = rust_order(&kv) {
                    return Ok(PyList::new(py, order.into_iter().map(|i| &items[i]))?.into_any());
                }
                let keys = PyList::new(py, kv)?;
                let n = items.len();
                let idx = PyList::new(py, 0..n)?;
                let kw = PyDict::new(py);
                kw.set_item("key", keys.getattr(intern!(py, "__getitem__"))?)?;
                let order = gl.sorted.bind(py).call((idx,), Some(&kw))?;
                let out = PyList::empty(py);
                for i in order.try_iter()? {
                    let i: usize = i?.extract()?;
                    out.append(&items[i])?;
                }
                Ok(out.into_any())
            }
            "min_by" | "max_by" => {
                let array = p(0)?;
                if !array.is_truthy()? {
                    return Ok(self.none());
                }
                let allowed = ["number", "string"];
                let op = if name == "min_by" { CompareOp::Lt } else { CompareOp::Gt };
                let mut best: Option<(Bound<'py, PyAny>, Bound<'py, PyAny>)> = None;
                for el in array.try_iter()? {
                    let el = el?;
                    let k = self.by_key(name, &args[1], &el, &allowed)?;
                    best = match best {
                        None => Some((el, k)),
                        Some((bel, bk)) => {
                            if k.rich_compare(&bk, op)?.is_truthy()? {
                                Some((el, k))
                            } else {
                                Some((bel, bk))
                            }
                        }
                    };
                }
                Ok(best.map(|b| b.0).unwrap_or_else(|| self.none()))
            }
            _ => {
                let msg = format!("Unknown function: {}()", name);
                Err(err_from(gl.unknown.bind(py).call1((msg,))?))
            }
        }
    }
}

#[pyfunction]
fn call_builtin<'py>(py: Python<'py>, name: &str, args: &Bound<'py, PyTuple>) -> PyResult<Bound<'py, PyAny>> {
    let ctx = Ctx::plain(py);
    let a: Vec<Arg> = args.iter().map(Arg::Py).collect();
    ctx.call_builtin(name, &a)
}

#[pyfunction]
fn visit<'py>(py: Python<'py>, interp: &Bound<'py, PyAny>, node: &Bound<'py, PyAny>, value: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let n = convert(py, node)?;
    let ctx = Ctx::from_interp(py, interp)?;
    ctx.fr.set(CALLER_DEPTH);
    ctx.ev(&n, value)
}

/// Visit one node for a TreeInterpreter subclass; its children are
/// visited through the subclass's visit(), like the original does.
#[pyfunction]
fn visit_one<'py>(py: Python<'py>, interp: &Bound<'py, PyAny>, node: &Bound<'py, PyAny>, value: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let n = convert(py, node)?;
    let mut ctx = Ctx::from_interp(py, interp)?;
    ctx.slow = true;
    ctx.eval_inner(&n.k, value)
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(init, m)?)?;
    m.add_function(wrap_pyfunction!(tokenize, m)?)?;
    m.add_function(wrap_pyfunction!(parse, m)?)?;
    m.add_function(wrap_pyfunction!(validate, m)?)?;
    m.add_function(wrap_pyfunction!(call_builtin, m)?)?;
    m.add_function(wrap_pyfunction!(visit, m)?)?;
    m.add_function(wrap_pyfunction!(visit_one, m)?)?;
    m.add_class::<Compiled>()?;
    Ok(())
}
