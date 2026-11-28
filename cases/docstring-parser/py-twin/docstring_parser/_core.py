"""Pure-Python twin of the Rust core of docstring_parser.

Each function mirrors the function of the same name in the Rust arm's
``src/lib.rs``: splitting, matching and composing.
"""

import re


class Cls:
    """The Python classes the core builds; set once by ``init``."""

    __slots__ = (
        "doc",
        "meta",
        "param",
        "returns",
        "raises",
        "deprecated",
        "example",
        "perr",
        "styles",
    )


CLS = None

# ---------- lone surrogates ----------
# Rust maps lone surrogates to a private block at the boundary. A Python str
# holds them as they are, so the twin never raises UnicodeEncodeError and
# common._call never reaches these two.


def sur(base):
    return False


def unsur(obj, base):
    return obj

# ---------- Python string semantics ----------


def is_space(c):
    return c.isspace()


def is_word(c):
    # Rust: ASCII test, else the Unicode 15.1 class; CPython 3.13 isalnum is that table.
    if c.isascii():
        return c.isalnum() or c == "_"
    return c.isalnum()


def strip(s):
    return s.strip()


def clean_str(s):
    t = s.strip()
    if not t:
        return None
    return t


def expandtabs(s):
    if "\t" not in s:
        return s
    out = []
    col = 0
    for c in s:
        if c == "\t":
            n = 8 - (col % 8)
            out.append(" " * n)
            col += n
        elif c == "\n" or c == "\r":
            out.append(c)
            col = 0
        else:
            out.append(c)
            col += 1
    return "".join(out)


def cleandoc(doc):
    """inspect.cleandoc of Python 3.13."""
    if "\t" in doc:
        exp = expandtabs(doc)
    else:
        exp = doc
    lines = exp.split("\n")
    margin = None
    first = True
    for line in lines:
        if first:
            first = False
            continue
        content = len(line.lstrip(" "))
        if content > 0:
            ind = len(line) - content
            if margin is None or ind < margin:
                margin = ind
    out = []
    blanks = 0
    started = False
    i = 0
    for line in lines:
        if i == 0:
            l = line.lstrip(" ")
        elif margin is not None:
            l = line[margin:]
        else:
            l = line
        i += 1
        if not l:
            if started:
                blanks += 1
            continue
        if started:
            out.append("\n" * (blanks + 1))
        blanks = 0
        started = True
        out.append(l)
    return "".join(out)


def find_sub(h, needle):
    """Offset of the first occurrence of ``needle``, or None."""
    i = h.find(needle)
    if i < 0:
        return None
    return i


_BREAKS = "\n\r\x0b\x0c\x1c\x1d\x1e\x85  "


def splitlines(s):
    """str.splitlines() without keepends."""
    out = []
    start = 0
    n = len(s)
    i = 0
    while i < n:
        c = s[i]
        if c in _BREAKS:
            out.append(s[start:i])
            nxt = i + 1
            if c == "\r" and nxt < n and s[nxt] == "\n":
                nxt += 1
            start = nxt
            i = nxt
            continue
        i += 1
    if start < n:
        out.append(s[start:])
    return out


def line_starts(s):
    """Start offsets of every line ("^" in re.M)."""
    v = [0]
    i = 0
    for b in s:
        i += 1
        if b == "\n":
            v.append(i)
    return v


def line_end(s, p):
    i = s.find("\n", p)
    if i < 0:
        return len(s)
    return i


def first_char(s, p):
    if p < len(s):
        return s[p]
    return None


# ---------- model ----------
# The Rust enum M is a tagged list: [tag, fields...].

M_META = 0  # [0, args, desc]
M_PARAM = 1  # [1, args, desc, name, ty, opt, def]
M_RET = 2  # [2, args, desc, ty, gen, name]
M_RAISE = 3  # [3, args, desc, ty]
M_DEP = 4  # [4, args, desc, version]
M_EX = 5  # [5, args, snippet, desc]
M_OBJ = 6  # [6, obj]


class Desc:
    __slots__ = ("short", "long", "bas", "bal")

    def __init__(self):
        self.short = None
        self.long = None
        self.bas = False
        self.bal = False


def split_desc(chunk):
    d = Desc()
    i = chunk.find("\n")
    if i < 0:
        d.short = chunk if chunk else None
    else:
        first = chunk[:i]
        d.short = first if first else None
        rest = chunk[i + 1 :]
        d.bas = rest.startswith("\n")
        d.bal = rest.endswith("\n\n")
        d.long = clean_str(rest)
    return d


def meta_obj(m):
    c = CLS
    tag = m[0]
    if tag == M_META:
        cls = c.meta
        obj = cls.__new__(cls)
        obj.args = m[1]
        obj.description = m[2]
        return obj
    if tag == M_PARAM:
        cls = c.param
        obj = cls.__new__(cls)
        obj.args = m[1]
        obj.description = m[2]
        obj.arg_name = m[3]
        obj.type_name = m[4]
        obj.is_optional = m[5]
        obj.default = m[6]
        return obj
    if tag == M_RET:
        cls = c.returns
        obj = cls.__new__(cls)
        obj.args = m[1]
        obj.description = m[2]
        obj.type_name = m[3]
        obj.is_generator = m[4]
        obj.return_name = m[5]
        return obj
    if tag == M_RAISE:
        cls = c.raises
        obj = cls.__new__(cls)
        obj.args = m[1]
        obj.description = m[2]
        obj.type_name = m[3]
        return obj
    if tag == M_DEP:
        return c.deprecated(m[1], m[2], m[3])
    if tag == M_EX:
        return c.example(m[1], m[2], m[3])
    return m[1]


def build_doc(style, d, metas):
    c = CLS
    doc = c.doc(c.styles[style])
    if d is not None:
        doc.short_description = d.short
        doc.long_description = d.long
        doc.blank_after_short_description = d.bas
        doc.blank_after_long_description = d.bal
    if metas:
        objs = []
        for m in metas:
            objs.append(meta_obj(m))
        doc.meta = objs
    return doc


PARAM_KW = ("param", "parameter", "arg", "argument", "attribute", "key", "keyword")
RAISES_KW = ("raises", "raise", "except", "exception")
DEPRECATION_KW = ("deprecation", "deprecated")
RETURNS_KW = ("return", "returns")
YIELDS_KW = ("yield", "yields")
EXAMPLES_KW = ("example", "examples")

_google_typed_arg = re.compile(
    r"^[\s\x1c-\x1f]*(.+?)[\s\x1c-\x1f]*\([\s\x1c-\x1f]*(.*[^\s\x1c-\x1f]+)[\s\x1c-\x1f]*\)"
)
_rest_deprecation = re.compile(
    r"^([vV]?((?:\d+)(?:\.[0-9a-zA-Z\.İıſK]+))) (.+)"
)
_epy_param = re.compile(
    r"(param|keyword|type)([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??):"
)
_epy_attr = re.compile(r"(ivar|cvar|var)([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??):")
_epy_raise = re.compile(r"(raise)([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??)?:")
_epy_return = re.compile(r"(return|rtype|yield|ytype):")
_epy_meta = re.compile(
    r"([_A-z][_A-z0-9]+)(([\s\x1c-\x1f]+[_A-z][_A-z0-9]*\??)*):"
)


def defaults_to(desc):
    """re.match(r".*defaults to (.+)", desc, flags=re.DOTALL) then rstrip(".")."""
    i = desc.rfind("d")
    while i >= 0:
        if desc.startswith("defaults to ", i) and i + 12 < len(desc):
            return desc[i + 12 :].rstrip(".")
        i = desc.rfind("d", 0, i)
    return None


# ---------- Google ----------


def multiple_pattern(text):
    # (\s*[^:\s]+:)
    t = text.lstrip()
    run = len(t)
    i = 0
    for c in t:
        if c == ":" or is_space(c):
            run = i
            break
        i += 1
    if run > 0 and t.startswith(":", run):
        return True
    # ([^:]*\]:.*)
    c = text.find(":")
    if c >= 0:
        return text[:c].endswith("]")
    return False


def g_single(key, desc):
    args = [key]
    if key in RETURNS_KW or key in YIELDS_KW:
        return [M_RET, args, desc, None, key in YIELDS_KW, None]
    if key in RAISES_KW:
        return [M_RAISE, args, desc, None]
    if key in EXAMPLES_KW:
        return [M_EX, args, None, desc]
    if key in PARAM_KW:
        raise CLS.perr("Expected paramenter name.")
    return [M_META, args, desc]


def typed_arg(s):
    """GOOGLE_TYPED_ARG_REGEX.match: a fast path for plain one-line specs, the regex otherwise."""
    simple = (
        not s.startswith(" ")
        and s.endswith(")")
        and not any(c != " " and is_space(c) for c in s)
    )
    if simple:
        i = s.find("(")
        if i >= 0 and i < len(s) - 1:
            name = s[:i].rstrip(" ")
            ty = s[i + 1 : len(s) - 1].strip(" ")
            if name and ty:
                return (name, ty)
    c = _google_typed_arg.search(s)
    if c is None:
        return None
    g1 = c.group(1)
    g2 = c.group(2)
    return ("" if g1 is None else g1, "" if g2 is None else g2)


def arg_desc_default(desc):
    """GOOGLE_ARG_DESC_REGEX.match(desc).group(1)."""
    nl = desc.find("\n")
    line = desc if nl < 0 else desc[:nl]
    j = line.rfind(".")
    while j >= 0:
        if line.startswith(". Defaults to ", j):
            rest = line[j + 14 :]
            d = rest.rfind(".")
            if d >= 1:
                return rest[:d]
        j = line.rfind(".", 0, j)
    return None


def g_multi(key, before, desc):
    if key in PARAM_KW:
        ta = typed_arg(before)
        if ta is not None:
            name, ty = ta
            if ty.endswith(", optional"):
                ty = ty[: len(ty) - 10]
                opt = True
            elif ty.endswith("?"):
                ty = ty[: len(ty) - 1]
                opt = True
            else:
                opt = False
        else:
            name, ty, opt = before, None, None
        default = arg_desc_default(desc)
        return [M_PARAM, [key, before], desc, name, ty, opt, default]
    if key in RETURNS_KW or key in YIELDS_KW:
        return [M_RET, [key, before], desc, before, key in YIELDS_KW, None]
    if key in RAISES_KW:
        return [M_RAISE, [key, before], desc, before]
    return [M_META, [key, before], desc]


def g_build_meta(text, sec):
    ty = sec[2]
    if (ty == 2 and not multiple_pattern(text)) or ty == 0:
        return g_single(sec[1], text)
    ci = text.find(":")
    if ci < 0:
        raise CLS.perr("Expected a colon in " + repr(text) + ".")
    before = text[:ci]
    desc = text[ci + 1 :]
    if before and "\n" in before:
        i = before.find("\n")
        before = before[:i] + cleandoc(before[i + 1 :])
    if desc:
        if desc.startswith(" "):
            desc = desc[1:]
        i = desc.find("\n")
        if i >= 0:
            desc = desc[:i] + "\n" + cleandoc(desc[i + 1 :])
        desc = desc.strip("\n")
    return g_multi(sec[1], before, desc)


def google_impl(text, secs, colon):
    text = cleandoc(text)

    def find(title):
        i = 0
        for s in secs:
            if s[0] == title:
                return i
            i += 1
        return None

    # titles_re matches: (line_start, line_end, section index)
    matches = []
    for p in line_starts(text):
        e = line_end(text, p)
        line = text[p:e].rstrip(" \t\r\x0c\x0b")
        if colon:
            if not line.endswith(":"):
                continue
            core = line[: len(line) - 1]
        else:
            core = line
        i = find(core)
        if i is not None:
            matches.append((p, e, i))
    desc_end = matches[0][0] if matches else len(text)
    d = split_desc(text[:desc_end])
    metas = []
    if not matches:
        return d, metas
    chunks = []
    nm = len(matches)
    for j in range(nm):
        m = matches[j]
        end = matches[j + 1][0] if j + 1 < nm else len(text)
        det = text[m[1] : end]
        cut = None
        i = det.find("\n")
        while i >= 0:
            c = first_char(det, i + 1)
            if c is not None and not is_space(c):
                cut = i
                break
            i = det.find("\n", i + 1)
        if cut is not None:
            det = det[:cut]
        val = det.strip("\n")
        slot = None
        for x in chunks:
            if secs[x[0]][0] == secs[m[2]][0]:
                slot = x
                break
        if slot is not None:
            slot[1] = val
        else:
            chunks.append([m[2], val])
    for si, chunk in chunks:
        g_chunk(secs[si], chunk, metas)
    return d, metas


def g_chunk(sec, chunk, metas):
    ilen = len(chunk)
    k = 0
    for c in chunk:
        if not is_space(c):
            ilen = k
            break
        k += 1
    indent = chunk[:ilen]
    if sec[2] == 0 or sec[2] == 2:
        part = cleandoc(chunk)
        metas.append(g_build_meta(part, sec))
        return
    cm = []
    last = 0
    for p in line_starts(chunk):
        if p < last:
            continue
        if chunk.startswith(indent, p):
            q = p + len(indent)
            c = first_char(chunk, q)
            if c is not None and not is_space(c):
                cm.append((p, q))
                last = q
    if not cm:
        raise CLS.perr('No specification for "' + sec[0] + '": "' + chunk + '"')
    ncm = len(cm)
    for j in range(ncm):
        end = cm[j + 1][0] if j + 1 < ncm else len(chunk)
        part = chunk[cm[j][1] : end].strip("\n")
        metas.append(g_build_meta(part, sec))


def google_finish(desc, chunks):
    d = split_desc(desc)
    metas = []
    for title, key, ty, chunk in chunks:
        g_chunk((title, key, ty), chunk, metas)
    return build_doc(1, d, metas)


def google_parse(text, sections, colon):
    if not text:
        return build_doc(1, None, [])
    secs = sections
    d, metas = google_impl(text, secs, colon)
    return build_doc(1, d, metas)


# ---------- Numpydoc ----------


def np_header(text, p, title, sphinx):
    n = len(text)
    if sphinx:
        if not text.startswith("..", p):
            return None
        k = p + 2
        while k < n and is_space(text[k]):
            k += 1
        if not text.startswith(title, k):
            return None
        k += len(title)
        while k < n and is_space(text[k]):
            k += 1
        if not text.startswith("::", k):
            return None
        return k + 2
    if not text.startswith(title, p):
        return None
    ndash = len(title)
    k = p + len(title)
    while True:
        if k >= n:
            return None
        c = text[k]
        if c == "\n":
            r0 = k + 1
            if n - r0 >= ndash and text.startswith("-" * ndash, r0):
                r = r0 + ndash
                w = r
                while w < n and is_space(text[w]):
                    w += 1
                # greedy \s* then $; positions inside the whitespace run step back by char
                pos = w
                while True:
                    if pos == n or text[pos] == "\n":
                        return pos
                    if pos == r:
                        break
                    pos -= 1
        elif not is_space(c):
            return None
        k += 1


def param_key(key):
    c = key.find(":")
    if c >= 0:
        name = key[:c].rstrip()
        ty = key[c + 1 :].lstrip()
        return name, ty
    return key, None


def default_in_desc(v):
    if find_sub(v, "efault") is None:
        return None
    n = len(v)

    def value(k):
        q = v[k] if k < n else None
        if q == "'" or q == '"':
            j = k + 1
            while j < n and v[j] != "\n":
                if v[j] == "'" or v[j] == '"':
                    return v[k : j + 1]
                j += 1
        j = k
        last = None
        while j < n:
            c = v[j]
            if is_word(c):
                last = j
            elif c != "-" and c != ".":
                break
            j += 1
        if last is None:
            return None
        return v[k : last + 1]

    for i in range(n):
        c = v[i]
        if c != "D" and c != "d":
            continue
        if i > 0 and not is_space(v[i - 1]):
            continue
        if not v.startswith("efault", i + 1):
            continue
        j = i + 7
        # s to
        if v.startswith("s to ", j):
            r = value(j + 5)
            if r is not None:
                return r
        # \s*(?:is|[=:])\s*
        k = j
        while k < n and is_space(v[k]):
            k += 1
        k2 = None
        if v.startswith("is", k):
            k2 = k + 2
        elif k < n and (v[k] == "=" or v[k] == ":"):
            k2 = k + 1
        if k2 is not None:
            k = k2
            while k < n and is_space(v[k]):
                k += 1
            r = value(k)
            if r is not None:
                return r
        # \s+
        k = j
        while k < n and is_space(v[k]):
            k += 1
        if k > j:
            r = value(k)
            if r is not None:
                return r
    return None


def np_param(skey, key, value):
    name, ty = param_key(key)
    opt = None
    default = None
    if ty is not None:
        if ty.endswith(", optional") or ty.endswith("(optional)"):
            ty = ty[: len(ty) - 10]
            opt = True
        else:
            opt = False
        a = find_sub(ty, ", default")
        b = find_sub(ty, "(default)")
        if a is not None and b is not None:
            pos = a if a < b else b
        else:
            pos = a if a is not None else b
        if pos is not None:
            rest = ty[pos + 9 :]
            while True:
                if rest.startswith(" ") or rest.startswith("="):
                    rest = rest[1:]
                elif rest.startswith(": "):
                    rest = rest[2:]
                else:
                    break
            default = rest
            opt = True
            ty = ty[:pos]
    if value and default is None:
        default = default_in_desc(value)
    return [M_PARAM, [skey, name], clean_str(value), name, ty, opt, default]


def dedent(text):
    lines = []
    for l in text.split("\n"):
        if l and all(c == " " or c == "\t" for c in l):
            lines.append("")
        else:
            lines.append(l)
    margin = None
    for l in lines:
        k = 0
        for c in l:
            if c != " " and c != "\t":
                break
            k += 1
        ind = l[:k]
        if len(ind) == len(l):
            continue
        if margin is None:
            margin = ind
        elif ind.startswith(margin):
            pass
        elif margin.startswith(ind):
            margin = ind
        else:
            common = 0
            for x, y in zip(margin, ind):
                if x != y:
                    break
                common += 1
            margin = margin[:common]
    if margin:
        lm = len(margin)
        return "\n".join(l[lm:] if l.startswith(margin) else l for l in lines)
    return "\n".join(lines)


def np_section(kind, key, text):
    out = []
    if 1 <= kind <= 4:
        ms = []
        for p in line_starts(text):
            c = first_char(text, p)
            if c is not None and not is_space(c):
                ms.append((p, line_end(text, p)))
        nms = len(ms)
        for j in range(nms):
            end = ms[j + 1][0] if j + 1 < nms else len(text)
            k = text[ms[j][0] : ms[j][1]]
            value = cleandoc(text[ms[j][1] : end])
            if kind == 1:
                out.append(np_param(key, k, value))
            elif kind == 2:
                out.append(
                    [M_RAISE, [key, k], clean_str(value), k if k else None]
                )
            else:
                c = k.find(":")
                if c >= 0:
                    name = k[:c].rstrip()
                    ty = k[c + 1 :].lstrip()
                else:
                    name = None
                    ty = k
                out.append(
                    [M_RET, [key], clean_str(value), ty, kind == 4, name]
                )
    elif kind == 5:
        i = text.find("\n")
        if i >= 0:
            ver = text[:i]
            desc = text[i + 1 :]
        else:
            ver = text
            desc = None
        out.append(
            [
                M_DEP,
                [key],
                clean_str(cleandoc(desc)) if desc is not None else None,
                clean_str(ver),
            ]
        )
    elif kind == 6:
        ded = dedent(text)
        lines = splitlines(ded.strip())
        i = 0
        nl = len(lines)
        while i < nl:
            sn = []
            de = []
            while i < nl and lines[i].startswith(">>>"):
                sn.append(lines[i])
                i += 1
            while i < nl and not lines[i].startswith(">>>"):
                de.append(lines[i])
                i += 1
            out.append(
                [M_EX, [key], "\n".join(sn) if sn else None, "\n".join(de)]
            )
    else:
        out.append([M_META, [key], clean_str(text)])
    return out


def numpy_section(kind, key, text):
    return [meta_obj(m) for m in np_section(kind, key, text)]


def numpy_parse(text, sections):
    if not text:
        return build_doc(2, None, [])
    text = cleandoc(text)
    n = len(text)
    matches = []
    last = 0
    fb = []
    for s in sections:
        if s[3]:
            fb.append(".")
        else:
            fb.append(s[0][0] if s[0] else None)
    for p in line_starts(text):
        if p < last:
            continue
        b0 = text[p] if p < n else None
        i = 0
        for s in sections:
            f = fb[i]
            if f is not None and b0 != f:
                i += 1
                continue
            e = np_header(text, p, s[0], s[3])
            if e is not None:
                matches.append((p, e, i))
                last = e
                break
            i += 1
    desc_end = matches[0][0] if matches else n
    items = []
    nm = len(matches)
    for j in range(nm):
        start = matches[j][1]
        si = matches[j][2]
        end = matches[j + 1][0] if j + 1 < nm else n
        s = sections[si]
        items.append((s[2], s[1], s[4], text[start:end]))
    return np_finish(text[:desc_end], items)


def np_finish(desc, items):
    d = split_desc(desc)
    metas = []
    for kind, key, obj, body in items:
        if kind < 0:
            for item in obj.parse(body):
                metas.append([M_OBJ, item])
        else:
            metas.extend(np_section(kind, key, body))
    return build_doc(2, d, metas)


def numpy_finish(desc, items):
    return np_finish(desc, items)


# ---------- ReST ----------


def rest_build(args, desc):
    key = args[0]
    if key in PARAM_KW:
        na = len(args)
        if na == 3:
            t = args[1]
            if t.endswith("?"):
                t = t[: len(t) - 1]
                o = True
            else:
                o = False
            name, ty, opt = args[2], t, o
        elif na == 2:
            name, ty, opt = args[1], None, None
        else:
            raise CLS.perr(
                "Expected one or two arguments for a " + key + " keyword."
            )
        default = defaults_to(desc)
        return [M_PARAM, args, desc, name, ty, opt, default]
    if key in RETURNS_KW or key in YIELDS_KW:
        na = len(args)
        if na == 2:
            ty = args[1]
        elif na == 1:
            ty = None
        else:
            raise CLS.perr(
                "Expected one or no arguments for a " + key + " keyword."
            )
        return [M_RET, args, desc, ty, key in YIELDS_KW, None]
    if key in DEPRECATION_KW:
        c = _rest_deprecation.search(desc)
        if c is not None:
            return [M_DEP, args, c.group(3), c.group(1)]
        return [M_DEP, args, desc, None]
    if key in RAISES_KW:
        na = len(args)
        if na == 2:
            ty = args[1]
        elif na == 1:
            ty = None
        else:
            raise CLS.perr(
                "Expected one or no arguments for a " + key + " keyword."
            )
        return [M_RAISE, args, desc, ty]
    return [M_META, args, desc]


def lead_chunks(text, lead):
    """Chunks that start at a line beginning with ``lead`` and run to the next one."""
    n = len(text)
    starts = [p for p in line_starts(text) if p < n and text[p] == lead]
    ns = len(starts)
    return [
        (starts[j], starts[j + 1] if j + 1 < ns else n) for j in range(ns)
    ]


def desc_fix(desc):
    desc = desc.strip()
    i = desc.find("\n")
    if i >= 0:
        return desc[:i] + "\n" + cleandoc(desc[i + 1 :])
    return desc


def rest_impl(text):
    text = cleandoc(text)
    chunks = lead_chunks(text, ":")
    desc_end = chunks[0][0] if chunks else len(text)
    d = split_desc(text[:desc_end])
    types = {}
    rtypes = []
    metas = []
    for a, b in chunks:
        chunk = text[a:b]
        t = chunk.lstrip(":")
        ci = t.find(":")
        if ci < 0:
            raise CLS.perr(
                'Error parsing meta information near "' + chunk + '".'
            )
        args = t[:ci].split()
        desc = desc_fix(t[ci + 1 :])
        na = len(args)
        if na == 2 and args[0] == "type":
            types[args[1]] = desc
        elif (na == 1 or na == 2) and args[0] == "rtype":
            k = args[1] if na > 1 else None
            slot = None
            for x in rtypes:
                if x[0] == k:
                    slot = x
                    break
            if slot is not None:
                slot[1] = desc
            else:
                rtypes.append([k, desc])
        else:
            metas.append(rest_build(args, desc))
    any_ret = False
    for m in metas:
        tag = m[0]
        if tag == M_PARAM:
            if not m[4]:
                m[4] = types.get(m[3])
        elif tag == M_RET:
            any_ret = True
            if not m[3]:
                ty = None
                for x in rtypes:
                    if x[0] == m[5]:
                        ty = x[1]
                        break
                m[3] = ty
    if not any_ret:
        for name, ty in rtypes:
            metas.append([M_RET, [], None, ty, False, name])
    return d, metas


def rest_parse(text):
    if not text:
        return build_doc(0, None, [])
    d, metas = rest_impl(text)
    return build_doc(0, d, metas)


# ---------- Epydoc ----------

_EPY_RESERVED = (
    "param",
    "ivar",
    "cvar",
    "var",
    "keyword",
    "type",
    "return",
    "rtype",
    "yield",
    "ytype",
)


def epy_impl(text):
    text = cleandoc(text)
    chunks = lead_chunks(text, "@")
    desc_end = chunks[0][0] if chunks else len(text)
    d = split_desc(text[:desc_end])
    stream = []
    for a, b in chunks:
        chunk = text[a:b]
        caps = _epy_param.search(chunk)
        base = "param"
        if caps is None:
            caps = _epy_attr.search(chunk)
            base = "attribute"
        if caps is None:
            caps = _epy_raise.search(chunk)
            base = "raise"
        if caps is None:
            caps = _epy_return.search(chunk)
            base = "return"
        if caps is None:
            caps = _epy_meta.search(chunk)
            base = "meta"
        if caps is None:
            raise CLS.perr(
                'Error parsing meta information near "' + chunk + '".'
            )
        end = caps.end()
        key = caps.group(1)
        groups = caps.groups()
        g2 = None
        if len(groups) > 1 and groups[1] is not None:
            g2 = groups[1].strip()
        if base == "param" or base == "attribute":
            args = [g2 if g2 is not None else ""]
        elif base == "raise":
            args = [g2] if g2 is not None else []
        elif base == "return":
            args = []
        else:
            t = clean_str(g2) if g2 is not None else None
            toks = [] if t is None else t.split()
            if key in _EPY_RESERVED:
                raise CLS.perr(
                    'Error parsing meta information near "' + chunk + '".'
                )
            args = toks
        stream.append((base, key, args, desc_fix(chunk[end:])))
    # Info: [ty, desc, gen]
    params = []

    def slot(k):
        for x in params:
            if x[0] == k:
                return x[1]
        info = [None, None, None]
        params.append((k, info))
        return info

    for base, key, args, desc in stream:
        if base != "param" and base != "attribute" and base != "return":
            continue
        arg_name = args[0] if args else "return"
        info = slot(arg_name)
        if "type" in key:
            info[0] = desc
        else:
            info[1] = desc
        if base == "return":
            g = key == "ytype" or key == "yield"
            if info[2] is None:
                info[2] = g
            cur = info[2]
            if cur != g:
                raise CLS.perr(
                    'Error parsing meta information for "' + arg_name + '".'
                )
    done = []
    metas = []
    for base, key, args, desc in stream:
        if (base == "param" or base == "attribute") and args[0] not in done:
            arg_name = args[0]
            info = None
            for x in params:
                if x[0] == arg_name:
                    info = x[1]
                    break
            if info is None:
                info = [None, None, None]
            ty = info[0]
            if ty is not None and ty.endswith("?"):
                ty = ty[: len(ty) - 1]
                opt = True
            else:
                opt = False
            metas.append(
                [
                    M_PARAM,
                    [key, arg_name],
                    info[1],
                    arg_name,
                    ty,
                    opt,
                    defaults_to(desc),
                ]
            )
            done.append(arg_name)
        elif base == "return" and "return" not in done:
            info = None
            for x in params:
                if x[0] == "return":
                    info = x[1]
                    break
            if info is None:
                info = [None, None, None]
            metas.append(
                [
                    M_RET,
                    [key],
                    info[1],
                    info[0],
                    info[2] if info[2] is not None else False,
                    None,
                ]
            )
            done.append("return")
        elif base == "raise":
            ty = args[0] if args else None
            metas.append([M_RAISE, [key] + args, desc, ty])
        elif base == "meta":
            metas.append([M_META, [key] + args, desc])
    return d, metas


def epydoc_parse(text):
    if not text:
        return build_doc(3, None, [])
    d, metas = epy_impl(text)
    return build_doc(3, d, metas)


# ---------- composing ----------


def ostr(o):
    if isinstance(o, str):
        return o
    return str(o)


def truthy(o):
    return bool(o)


def text_of(v):
    """attr_text on a fetched value: its text, None when the value is falsy."""
    if truthy(v):
        return ostr(v)
    return None


def head_parts(doc, parts):
    s = text_of(doc.short_description)
    if s is not None:
        parts.append(s)
    if truthy(doc.blank_after_short_description):
        parts.append("")
    s = text_of(doc.long_description)
    if s is not None:
        parts.append(s)
    if truthy(doc.blank_after_long_description):
        parts.append("")


def rest_compose(doc, style, indent):
    c = CLS

    def process_desc(d):
        if d is None:
            return ""
        if style == 2 or style == 3:
            lines = splitlines(d)
            first = lines[0] if lines else ""
            if style == 2:
                out = " " + first
            else:
                out = "\n" + indent + first
            for l in lines[1:]:
                out += "\n" + indent + l
            return out
        return " " + d

    parts = []
    head_parts(doc, parts)
    param = c.param
    returns = c.returns
    raises = c.raises
    for meta in doc.meta:
        if isinstance(meta, param):
            ty = text_of(meta.type_name)
            if ty is not None and truthy(meta.is_optional):
                type_text = " " + ty + "? "
            elif ty is not None:
                type_text = " " + ty + " "
            else:
                type_text = " "
            name = ostr(meta.arg_name)
            desc = process_desc(text_of(meta.description))
            if style == 3:
                parts.append(":param " + name + ":" + desc)
                tt = type_text[: len(type_text) - 1]
                if tt:
                    parts.append(":type " + name + ":" + tt)
            else:
                parts.append(":param" + type_text + name + ":" + desc)
        elif isinstance(meta, returns):
            t = text_of(meta.type_name)
            type_text = "" if t is None else " " + t
            key = "yields" if truthy(meta.is_generator) else "returns"
            desc = text_of(meta.description)
            if style == 3:
                if desc is not None:
                    parts.append(":" + key + ":" + process_desc(desc))
                if type_text:
                    parts.append(":rtype:" + type_text)
            else:
                parts.append(":" + key + type_text + ":" + process_desc(desc))
        elif isinstance(meta, raises):
            t = text_of(meta.type_name)
            type_text = "" if t is None else " " + t + " "
            parts.append(
                ":raises"
                + type_text
                + ":"
                + process_desc(text_of(meta.description))
            )
        else:
            args = " ".join(meta.args)
            parts.append(
                ":"
                + ostr(args)
                + ":"
                + process_desc(text_of(meta.description))
            )
    return "\n".join(parts)


def pd(d, pre, indent):
    """First line with ``pre``, later lines with ``indent``, joined by newlines."""
    lines = splitlines(d)
    out = pre + (lines[0] if lines else "")
    for l in lines[1:]:
        out += "\n" + indent + l
    return out


def arg0(meta):
    return ostr(meta.args[0])


def meta_title(a0):
    return ostr(a0.replace("_", "").title())


def google_compose(doc, style, indent):
    c = CLS
    param, returns, raises = c.param, c.returns, c.raises
    parts = []
    head_parts(doc, parts)
    metas = list(doc.meta)
    kinds = []
    for m in metas:
        if isinstance(m, param):
            kinds.append(1)
        elif isinstance(m, returns):
            kinds.append(2)
        elif isinstance(m, raises):
            kinds.append(3)
        else:
            kinds.append(0)

    def one(m, kind, parts):
        if kind == 1:
            head = text_of(m.arg_name)
        elif kind == 2:
            head = text_of(m.return_name)
        else:
            head = None
        if head is None:
            head = ""
        if kind == 1 and truthy(m.is_optional):
            optional = "?" if style == 1 else ", optional"
        else:
            optional = ""
        t = text_of(m.type_name)
        if t is not None and head:
            head += " (" + t + optional + "):"
        elif t is not None:
            head += t + optional + ":"
        else:
            head += ":"
        head = indent + head
        sep = "\n" + indent + indent
        d = text_of(m.description)
        if d is not None and style == 3:
            v = [head]
            v.extend(splitlines(d))
            parts.append(sep.join(v))
        elif d is not None:
            lines = splitlines(d)
            v = [head + " " + (lines[0] if lines else "")]
            v.extend(lines[1:])
            parts.append(sep.join(v))
        else:
            parts.append(head)

    nmeta = len(metas)
    a0s = [None] * nmeta
    for i in range(nmeta):
        if kinds[i] == 1:
            a0s[i] = arg0(metas[i])

    def sect(name, sel, parts):
        first = True
        for i in range(nmeta):
            if sel(i):
                if first:
                    parts.append(name)
                    first = False
                one(metas[i], kinds[i], parts)
        if not first:
            parts.append("")

    sect("Args:", lambda i: kinds[i] == 1 and a0s[i] == "param", parts)
    sect("Attributes:", lambda i: kinds[i] == 1 and a0s[i] == "attribute", parts)
    sect(
        "Returns:",
        lambda i: kinds[i] == 2 and not truthy(metas[i].is_generator),
        parts,
    )
    sect(
        "Yields:",
        lambda i: kinds[i] == 2 and truthy(metas[i].is_generator),
        parts,
    )
    sect("Raises:", lambda i: kinds[i] == 3, parts)
    for i in range(nmeta):
        if kinds[i] != 0:
            continue
        m = metas[i]
        parts.append(meta_title(arg0(m)) + ":")
        d = text_of(m.description)
        if d is not None:
            parts.append("\n".join(indent + l for l in splitlines(d)))
        parts.append("")
    while parts and not parts[-1]:
        parts.pop()
    return "\n".join(parts)


def numpy_compose(doc, indent):
    c = CLS
    param, returns, raises = c.param, c.returns, c.raises
    dep, example = c.deprecated, c.example
    metas = list(doc.meta)
    kinds = []
    for m in metas:
        if isinstance(m, dep):
            kinds.append(4)
        elif isinstance(m, param):
            kinds.append(1)
        elif isinstance(m, returns):
            kinds.append(2)
        elif isinstance(m, raises):
            kinds.append(3)
        elif isinstance(m, example):
            kinds.append(5)
        else:
            kinds.append(0)

    # Param and DocstringDeprecated: isinstance order matters only for the skip list below.
    def is_param(i, m):
        return kinds[i] == 1 or isinstance(m, param)

    def is_ret(i, m):
        return kinds[i] == 2 or isinstance(m, returns)

    def is_raise(i, m):
        return kinds[i] == 3 or isinstance(m, raises)

    parts = []
    s = text_of(doc.short_description)
    if s is not None:
        parts.append(s)
    if truthy(doc.blank_after_short_description):
        parts.append("")
    dm = None
    for m in metas:
        if isinstance(m, dep):
            dm = m
            break
    if dm is not None:
        first = ".. deprecated::"
        v_ = text_of(dm.version)
        if v_ is not None:
            first += " " + v_
        v = [first]
        d = text_of(dm.description)
        if d is not None:
            v.extend(splitlines(d))
        parts.append(("\n" + indent).join(v))
    s = text_of(doc.long_description)
    if s is not None:
        parts.append(s)
    if truthy(doc.blank_after_long_description):
        parts.append("")

    def one(m, isp, isr, parts):
        if isp:
            head_obj = m.arg_name
            head_truthy = truthy(head_obj)
        elif isr:
            head_obj = m.return_name
            head_truthy = truthy(head_obj)
        else:
            head_obj = None
            head_truthy = False
        ty = text_of(m.type_name)
        if ty is not None and head_truthy:
            head = ostr(head_obj) + " : " + ty
        elif ty is not None:
            head = ty
        elif head_truthy:
            head = ostr(head_obj)
        else:
            head = ""
        if isp:
            default = m.default
            is_none_str = isinstance(default, str) and default == "None"
            if default is not None and not is_none_str:
                head += ", default=" + ostr(default)
            elif truthy(m.is_optional) or is_none_str:
                head += ", optional"
        d = text_of(m.description)
        if d is not None:
            v = [head]
            v.extend(splitlines(d))
            parts.append(("\n" + indent).join(v))
        else:
            parts.append(head)

    nmeta = len(metas)
    a0p = [None] * nmeta
    for i in range(nmeta):
        if is_param(i, metas[i]):
            a0p[i] = arg0(metas[i])
    a0r = [None] * nmeta
    for i in range(nmeta):
        if is_raise(i, metas[i]):
            a0r[i] = arg0(metas[i])
    gens = [False] * nmeta
    for i in range(nmeta):
        if is_ret(i, metas[i]):
            gens[i] = truthy(metas[i].is_generator)

    def sect(name, sel, parts):
        first = True
        for i in range(nmeta):
            if sel(i):
                if first:
                    parts.append("")
                    parts.append(name)
                    parts.append("-" * len(name))
                    first = False
                isp = is_param(i, metas[i])
                isr = (not isp) and is_ret(i, metas[i])
                one(metas[i], isp, isr, parts)

    sect("Parameters", lambda i: a0p[i] == "param", parts)
    sect("Attributes", lambda i: a0p[i] == "attribute", parts)
    isret = [is_ret(i, metas[i]) for i in range(nmeta)]
    sect("Returns", lambda i: isret[i] and not gens[i], parts)
    sect("Yields", lambda i: isret[i] and gens[i], parts)
    sect("Receives", lambda i: a0p[i] == "receives", parts)
    sect("Other Parameters", lambda i: a0p[i] == "other_param", parts)
    sect("Raises", lambda i: a0r[i] == "raises", parts)
    sect("Warns", lambda i: a0r[i] == "warns", parts)
    exs = [m for m in metas if isinstance(m, example)]
    if exs:
        parts.append("")
        parts.append("Examples")
        parts.append("--------")
        for e in exs:
            s = text_of(e.snippet)
            if s is not None:
                parts.append(s)
            s = text_of(e.description)
            if s is not None:
                parts.append(s)
    for i in range(nmeta):
        if kinds[i] != 0:
            continue
        m = metas[i]
        a0 = arg0(m)
        parts.append("")
        parts.append(meta_title(a0))
        parts.append("-" * len(a0))
        d = text_of(m.description)
        if d is not None:
            parts.append(d)
    return "\n".join(parts)


def epydoc_compose(doc, style, indent):
    c = CLS
    param, returns, raises = c.param, c.returns, c.raises
    nl = "\n" + indent

    def pdesc(d, is_type):
        if d is None:
            return ""
        if style == 3 or (style == 2 and not is_type):
            return pd(d, nl, indent)
        return pd(d, " ", indent)

    parts = []
    head_parts(doc, parts)
    for meta in doc.meta:
        if isinstance(meta, param):
            name = ostr(meta.arg_name)
            t = text_of(meta.type_name)
            if t is not None:
                if truthy(meta.is_optional):
                    t = t + "?"
                parts.append("@type " + name + ":" + pdesc(t, True))
            parts.append(
                "@param "
                + name
                + ":"
                + pdesc(text_of(meta.description), False)
            )
        elif isinstance(meta, returns):
            if truthy(meta.is_generator):
                ak, tk = "yield", "ytype"
            else:
                ak, tk = "return", "rtype"
            t = text_of(meta.type_name)
            if t is not None:
                parts.append("@" + tk + ":" + pdesc(t, True))
            d = text_of(meta.description)
            if d is not None:
                parts.append("@" + ak + ":" + pdesc(d, False))
        elif isinstance(meta, raises):
            t = text_of(meta.type_name)
            head = "@raise " + t + ":" if t is not None else "@raise:"
            parts.append(head + pdesc(text_of(meta.description), False))
        else:
            args = " ".join(meta.args)
            parts.append(
                "@"
                + ostr(args)
                + ":"
                + pdesc(text_of(meta.description), False)
            )
    return "\n".join(parts)


def init(doc, meta, param, returns, raises, deprecated, example, perr, styles):
    global CLS
    if CLS is not None:
        return
    c = Cls()
    c.doc = doc
    c.meta = meta
    c.param = param
    c.returns = returns
    c.raises = raises
    c.deprecated = deprecated
    c.example = example
    c.perr = perr
    c.styles = list(styles)
    CLS = c
