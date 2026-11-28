"""Pure Python twin of the Rust extension ``jmespath._core``.

Lexer, Pratt parser, expression cache, tree interpreter and built-in
functions, written in the same shape as the Rust port (``src/lib.rs``).
"""
import math


# ---------------------------------------------------------------------------
# Python objects handed in by the Python layer.

class G(object):
    __slots__ = (
        'loads', 'dumps', 'warn', 'pending', 'number', 'slice', 'int',
        'float', 'abs', 'ceil', 'floor', 'sorted', 'max', 'min', 'sum',
        'parse_error', 'incomplete', 'lexer_error', 'empty', 'arity',
        'variadic', 'type_error', 'unknown', 'parsed_result', 'expression',
        'interpreter', 'functions',
    )


_GLOBALS = None


def init(d):
    global _GLOBALS
    gl = G()
    gl.loads = d['loads']
    gl.dumps = d['dumps']
    gl.warn = d['warn']
    gl.pending = d['pending']
    gl.number = d['number']
    gl.slice = d['slice']
    gl.int = d['int']
    gl.float = d['float']
    gl.abs = d['abs']
    gl.ceil = d['ceil']
    gl.floor = d['floor']
    gl.sorted = d['sorted']
    gl.max = d['max']
    gl.min = d['min']
    gl.sum = d['sum']
    gl.parse_error = d['parse_error']
    gl.incomplete = d['incomplete']
    gl.lexer_error = d['lexer_error']
    gl.empty = d['empty']
    gl.arity = d['arity']
    gl.variadic = d['variadic']
    gl.type_error = d['type_error']
    gl.unknown = d['unknown']
    gl.parsed_result = d['parsed_result']
    gl.expression = d['expression']
    gl.interpreter = d['interpreter']
    gl.functions = d['functions']
    if _GLOBALS is None:
        _GLOBALS = gl


# ---------------------------------------------------------------------------
# Lexer

# Token kinds are their names (the Rust enum T and T::name()).
# T::bp()
BP = {
    'pipe': 1,
    'or': 2,
    'and': 3,
    'eq': 5, 'gt': 5, 'lt': 5, 'gte': 5, 'lte': 5, 'ne': 5,
    'flatten': 9,
    'star': 20,
    'filter': 21,
    'dot': 40,
    'not': 45,
    'lbrace': 50,
    'lbracket': 55,
    'lparen': 60,
    'rbracket': 0, 'comma': 0, 'colon': 0, 'current': 0, 'rparen': 0,
    'rbrace': 0, 'unquoted_identifier': 0, 'quoted_identifier': 0,
    'literal': 0, 'expref': 0, 'number': 0, 'eof': 0,
}

# tfixed(): the value of a token whose text is fixed.
FIXED = {
    'dot': '.', 'star': '*', 'rbracket': ']', 'comma': ',', 'colon': ':',
    'current': '@', 'lparen': '(', 'rparen': ')', 'lbrace': '{',
    'rbrace': '}', 'flatten': '[]', 'filter': '[?', 'lbracket': '[',
    'pipe': '|', 'or': '||', 'and': '&&', 'expref': '&', 'lt': '<',
    'lte': '<=', 'gt': '>', 'gte': '>=', 'ne': '!=', 'not': '!', 'eq': '==',
    'eof': '',
}


def tfixed(t):
    return FIXED.get(t)


class Tok(object):
    __slots__ = ('t', 'value', 'start', 'end')

    def __init__(self, t, value, start, end):
        self.t = t
        self.value = value
        self.start = start
        self.end = end


SIMPLE = {
    '.': 'dot',
    '*': 'star',
    ']': 'rbracket',
    ',': 'comma',
    ':': 'colon',
    '@': 'current',
    '(': 'lparen',
    ')': 'rparen',
    '{': 'lbrace',
    '}': 'rbrace',
}


def simple_token(c):
    return SIMPLE.get(c)


def is_start_ident(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'


def is_ident(c):
    return (('a' <= c <= 'z') or ('A' <= c <= 'Z') or ('0' <= c <= '9')
            or c == '_')


def is_digit(c):
    return '0' <= c <= '9'


class Lx(object):
    __slots__ = ('chars', 'pos', 'cur', 'len')

    def __init__(self, chars):
        self.chars = chars
        self.pos = 0
        self.cur = chars[0]
        self.len = len(chars)

    def next(self):
        if self.pos == self.len - 1:
            self.cur = None
        else:
            self.pos += 1
            self.cur = self.chars[self.pos]
        return self.cur

    def rest(self, start):
        return self.chars[start:]

    def lexer_error(self, pos, value, message):
        return _GLOBALS.lexer_error(pos, value, message)

    def consume_until(self, delim):
        start = self.pos
        buff = []
        self.next()
        while self.cur != delim:
            if self.cur == '\\':
                buff.append('\\')
                self.next()
            c = self.cur
            if c is None:
                raise self.lexer_error(
                    start, self.rest(start), 'Unclosed %s delimiter' % delim)
            buff.append(c)
            self.next()
        self.next()
        return ''.join(buff)

    def consume_number(self):
        buff = []
        c = self.cur
        if c is not None:
            buff.append(c)
        while True:
            c = self.next()
            if c is not None and is_digit(c):
                buff.append(c)
            else:
                break
        return ''.join(buff)

    def number_value(self, buff):
        return _GLOBALS.int(buff)

    def match_or_else(self, expected, m, e):
        start = self.pos
        next_char = self.next()
        if next_char == expected:
            self.next()
            return Tok(m, tfixed(m), start, start + 1)
        return Tok(e, tfixed(e), start, start)

    def consume_literal(self):
        start = self.pos
        lexeme = self.consume_until('`').replace('\\`', '`')
        gl = _GLOBALS
        try:
            parsed = gl.loads(lexeme)
        except ValueError:
            quoted = '"' + lexeme.lstrip() + '"'
            try:
                v = gl.loads(quoted)
            except ValueError:
                raise self.lexer_error(
                    start, self.rest(start), 'Bad token %s' % lexeme)
            gl.warn('deprecated string literal syntax', gl.pending)
            parsed = v
        token_len = self.pos - start
        return Tok('literal', parsed, start, token_len)

    def consume_quoted_identifier(self):
        start = self.pos
        lexeme = '"' + self.consume_until('"') + '"'
        token_len = self.pos - start
        gl = _GLOBALS
        try:
            v = gl.loads(lexeme)
        except ValueError as e:
            first = str(e).split(':')[0]
            raise gl.lexer_error(start, lexeme, first)
        return Tok('quoted_identifier', v, start, token_len)

    def consume_raw_string_literal(self):
        start = self.pos
        lexeme = self.consume_until("'").replace("\\'", "'")
        token_len = self.pos - start
        return Tok('literal', lexeme, start, token_len)

    def scan(self, out):
        while self.cur is not None:
            c = self.cur
            t = simple_token(c)
            if t is not None:
                out.append(Tok(t, tfixed(t), self.pos, self.pos + 1))
                self.next()
            elif is_start_ident(c):
                start = self.pos
                buff = [c]
                while True:
                    n = self.next()
                    if n is not None and is_ident(n):
                        buff.append(n)
                    else:
                        break
                s = ''.join(buff)
                out.append(
                    Tok('unquoted_identifier', s, start, start + len(s)))
            elif c == ' ' or c == '\t' or c == '\n' or c == '\r':
                self.next()
            elif c == '[':
                start = self.pos
                next_char = self.next()
                if next_char == ']':
                    self.next()
                    out.append(Tok('flatten', tfixed('flatten'),
                                   start, start + 2))
                elif next_char == '?':
                    self.next()
                    out.append(Tok('filter', tfixed('filter'),
                                   start, start + 2))
                else:
                    out.append(Tok('lbracket', tfixed('lbracket'),
                                   start, start + 1))
            elif c == "'":
                out.append(self.consume_raw_string_literal())
            elif c == '|':
                out.append(self.match_or_else('|', 'or', 'pipe'))
            elif c == '&':
                out.append(self.match_or_else('&', 'and', 'expref'))
            elif c == '`':
                out.append(self.consume_literal())
            elif is_digit(c):
                start = self.pos
                buff = self.consume_number()
                v = self.number_value(buff)
                out.append(Tok('number', v, start, start + len(buff)))
            elif c == '-':
                start = self.pos
                buff = self.consume_number()
                n = len(buff)
                if n > 1:
                    v = self.number_value(buff)
                    out.append(Tok('number', v, start, start + n))
                else:
                    raise self.lexer_error(
                        start, buff, "Unknown token '%s'" % buff)
            elif c == '"':
                out.append(self.consume_quoted_identifier())
            elif c == '<':
                out.append(self.match_or_else('=', 'lte', 'lt'))
            elif c == '>':
                out.append(self.match_or_else('=', 'gte', 'gt'))
            elif c == '!':
                out.append(self.match_or_else('=', 'ne', 'not'))
            elif c == '=':
                if self.next() == '=':
                    out.append(Tok('eq', tfixed('eq'),
                                   self.pos - 1, self.pos))
                    self.next()
                else:
                    if self.cur is None:
                        position = self.pos
                    else:
                        position = self.pos - 1
                    raise self.lexer_error(position, '=', "Unknown token '='")
            else:
                raise self.lexer_error(self.pos, c, 'Unknown token %s' % c)
        out.append(Tok('eof', tfixed('eof'), self.len, self.len))


def empty_error():
    return _GLOBALS.empty()


def expr_chars(expression):
    if not isinstance(expression, str):
        raise TypeError("'%s' object cannot be converted to 'PyString'"
                        % type(expression).__name__)
    return expression


def lex(expression):
    """Tokenize; returns the tokens before an error and the error."""
    if not expression:
        raise empty_error()
    chars = expr_chars(expression)
    lx = Lx(chars)
    out = []
    try:
        lx.scan(out)
    except BaseException as e:
        return out, e
    return out, None


def tok_dict(t):
    return {'type': t.t, 'value': t.value, 'start': t.start, 'end': t.end}


def tokenize(expression):
    toks, err = lex(expression)
    lst = []
    for t in toks:
        lst.append(tok_dict(t))
    return lst, err


# ---------------------------------------------------------------------------
# Parser: builds the AST as Python dicts, like jmespath.ast.

K_FIELD = 0
K_SUB = 1
K_INDEX_EXPR = 2
K_SLICE = 3
K_OTHER = 4

_NOVAL = object()


class PN(object):
    __slots__ = ('d', 'k')

    def __init__(self, d, k):
        self.d = d
        self.k = k


# Python's default recursion limit; the parser and the interpreter count
# the Python frames that the original would use, to fail where it fails.
LIMIT = 1000
# Assumed depth of the caller frame (Parser.parse or ParsedResult.search).
CALLER_DEPTH = 4

LED_TOKENS = frozenset([
    'dot', 'pipe', 'or', 'and', 'lparen', 'filter', 'eq', 'ne', 'gt', 'gte',
    'lt', 'lte', 'flatten', 'lbracket',
])
COMPARATORS = frozenset(['eq', 'ne', 'gt', 'gte', 'lt', 'lte'])


def recursion_error():
    return RecursionError('maximum recursion depth exceeded')


class Ps(object):
    __slots__ = ('toks', 'i', 'fr')

    def __init__(self, toks, i, fr):
        self.toks = toks
        self.i = i
        self.fr = fr

    def node(self, ty, children, value, value_first):
        d = {'type': ty}
        if value_first:
            if value is not _NOVAL:
                d['value'] = value
            d['children'] = children
        else:
            d['children'] = children
            if value is not _NOVAL:
                d['value'] = value
        return d

    def n(self, ty, children):
        return PN(self.node(ty, [c.d for c in children], _NOVAL, False),
                  K_OTHER)

    def identity(self):
        return self.n('identity', [])

    def cur(self):
        return self.toks[self.i].t

    def la(self, n):
        return self.toks[self.i + n].t

    def advance(self):
        self.i += 1

    def mk_err(self, cls, pos, value, ttype, msg):
        if msg is not None:
            return cls(pos, value, ttype, msg)
        return cls(pos, value, ttype)

    def parse_error_tok(self, idx, reason):
        t = self.toks[idx]
        return self.mk_err(_GLOBALS.parse_error, t.start, t.value, t.t,
                           reason)

    def incomplete_tok(self, idx):
        t = self.toks[idx]
        return self.mk_err(_GLOBALS.incomplete, t.start, t.value, t.t, None)

    def maybe_eof(self, expected):
        t = self.toks[self.i]
        if t.t == 'eof':
            return self.incomplete_tok(self.i)
        return self.parse_error_tok(
            self.i, 'Expecting: %s, got: %s' % (expected, t.t))

    def do_match(self, t):
        if self.cur() == t:
            self.advance()
        else:
            raise self.maybe_eof(t)

    def expression(self, bp):
        # expression + expression_inner + nud + led of the Rust port in one
        # function; the frame counter moves exactly as in the Rust port.
        self.fr += 1
        if self.fr + 2 > LIMIT:
            raise recursion_error()
        li = self.i
        self.advance()
        # nud
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        t = self.toks[li].t
        if t == 'literal':
            left = PN(self.node('literal', [], self.toks[li].value, True),
                      K_OTHER)
        elif t == 'unquoted_identifier':
            left = PN(self.node('field', [], self.toks[li].value, False),
                      K_FIELD)
        elif t == 'quoted_identifier':
            f = PN(self.node('field', [], self.toks[li].value, False),
                   K_FIELD)
            if self.cur() == 'lparen':
                tk = self.toks[self.i]
                raise self.mk_err(
                    _GLOBALS.parse_error, 0, tk.value, tk.t,
                    'Quoted identifier not allowed for function names.')
            left = f
        elif t == 'star':
            lft = self.identity()
            if self.cur() == 'rbracket':
                right = self.identity()
            else:
                right = self.projection_rhs(BP['star'])
            left = self.n('value_projection', [lft, right])
        elif t == 'filter':
            idn = self.identity()
            self.fr += 1
            if self.fr > LIMIT:
                raise recursion_error()
            # led_filter
            condition = self.expression(0)
            self.do_match('rbracket')
            if self.cur() == 'flatten':
                right = self.identity()
            else:
                right = self.projection_rhs(BP['filter'])
            left = self.n('filter_projection', [idn, right, condition])
            self.fr -= 1
        elif t == 'lbrace':
            left = self.multi_select_hash()
        elif t == 'lparen':
            e = self.expression(0)
            self.do_match('rparen')
            left = e
        elif t == 'flatten':
            idn = self.identity()
            lft = self.n('flatten', [idn])
            right = self.projection_rhs(BP['flatten'])
            left = self.n('projection', [lft, right])
        elif t == 'not':
            e = self.expression(BP['not'])
            left = self.n('not_expression', [e])
        elif t == 'lbracket':
            c = self.cur()
            if c == 'number' or c == 'colon':
                right = self.index_expression()
                idn = self.identity()
                left = self.project_if_slice(idn, right)
            elif c == 'star' and self.la(1) == 'rbracket':
                self.advance()
                self.advance()
                right = self.projection_rhs(BP['star'])
                idn = self.identity()
                left = self.n('projection', [idn, right])
            else:
                left = self.multi_select_list()
        elif t == 'current':
            left = self.n('current', [])
        elif t == 'expref':
            e = self.expression(BP['expref'])
            left = self.n('expref', [e])
        elif t == 'eof':
            raise self.incomplete_tok(li)
        else:
            raise self.parse_error_tok(li, 'invalid token')
        self.fr -= 1

        current = self.cur()
        while bp < BP[current]:
            if current not in LED_TOKENS:
                raise self.parse_error_tok(self.i, 'invalid token')
            self.advance()
            # led
            self.fr += 1
            if self.fr > LIMIT:
                raise recursion_error()
            if current == 'dot':
                if self.cur() != 'star':
                    right = self.dot_rhs(BP['dot'])
                    if left.k == K_SUB:
                        left.d['children'].append(right.d)
                    else:
                        left = self.n('subexpression', [left, right])
                        left.k = K_SUB
                else:
                    self.advance()
                    right = self.projection_rhs(BP['dot'])
                    left = self.n('value_projection', [left, right])
            elif current == 'pipe':
                right = self.expression(BP['pipe'])
                left = self.n('pipe', [left, right])
            elif current == 'or':
                right = self.expression(BP['or'])
                left = self.n('or_expression', [left, right])
            elif current == 'and':
                right = self.expression(BP['and'])
                left = self.n('and_expression', [left, right])
            elif current == 'lparen':
                if left.k != K_FIELD:
                    idx = self.i - 2
                    tk = self.toks[idx]
                    raise self.parse_error_tok(
                        idx, "Invalid function name '%s'" % str(tk.value))
                name = left.d['value']
                args = []
                while self.cur() != 'rparen':
                    e = self.expression(0)
                    if self.cur() == 'comma':
                        self.do_match('comma')
                    args.append(e.d)
                self.do_match('rparen')
                left = PN(self.node('function_expression', args, name,
                                    False), K_OTHER)
            elif current == 'filter':
                # led_filter
                condition = self.expression(0)
                self.do_match('rbracket')
                if self.cur() == 'flatten':
                    right = self.identity()
                else:
                    right = self.projection_rhs(BP['filter'])
                left = self.n('filter_projection', [left, right, condition])
            elif current in COMPARATORS:
                self.fr += 1
                if self.fr > LIMIT:
                    raise recursion_error()
                right = self.expression(BP[current])
                self.fr -= 1
                left = PN(self.node('comparator', [left.d, right.d],
                                    current, False), K_OTHER)
            elif current == 'flatten':
                lft = self.n('flatten', [left])
                right = self.projection_rhs(BP['flatten'])
                left = self.n('projection', [lft, right])
            elif current == 'lbracket':
                c = self.cur()
                if c == 'number' or c == 'colon':
                    right = self.index_expression()
                    if left.k == K_INDEX_EXPR:
                        left.d['children'].append(right.d)
                    else:
                        left = self.project_if_slice(left, right)
                else:
                    self.do_match('star')
                    self.do_match('rbracket')
                    right = self.projection_rhs(BP['star'])
                    left = self.n('projection', [left, right])
            else:
                raise self.parse_error_tok(self.i, 'invalid token')
            self.fr -= 1
            current = self.cur()
        self.fr -= 1
        return left

    def index_expression(self):
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        if self.la(0) == 'colon' or self.la(1) == 'colon':
            r = self.slice_expression()
        else:
            v = self.toks[self.i].value
            node = self.node('index', [], v, True)
            self.advance()
            self.do_match('rbracket')
            r = PN(node, K_OTHER)
        self.fr -= 1
        return r

    def slice_expression(self):
        parts = [None, None, None]
        index = 0
        current = self.cur()
        while current != 'rbracket' and index < 3:
            if current == 'colon':
                index += 1
                if index == 3:
                    raise self.parse_error_tok(self.i, 'syntax error')
                self.advance()
            elif current == 'number':
                parts[index] = self.toks[self.i].value
                self.advance()
            else:
                raise self.parse_error_tok(self.i, 'syntax error')
            current = self.cur()
        self.do_match('rbracket')
        return PN({'type': 'slice', 'children': parts}, K_SLICE)

    def project_if_slice(self, left, right):
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        is_slice = right.k == K_SLICE
        ie = self.n('index_expression', [left, right])
        ie.k = K_INDEX_EXPR
        if is_slice:
            rhs = self.projection_rhs(BP['star'])
            r = self.n('projection', [ie, rhs])
        else:
            r = ie
        self.fr -= 1
        return r

    def multi_select_list(self):
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        exprs = []
        while True:
            e = self.expression(0)
            exprs.append(e)
            if self.cur() == 'rbracket':
                break
            else:
                self.do_match('comma')
        self.do_match('rbracket')
        r = self.n('multi_select_list', exprs)
        self.fr -= 1
        return r

    def multi_select_hash(self):
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        pairs = []
        while True:
            ki = self.i
            c = self.cur()
            if c != 'quoted_identifier' and c != 'unquoted_identifier':
                raise self.maybe_eof(
                    "['quoted_identifier', 'unquoted_identifier']")
            self.advance()
            key = self.toks[ki].value
            self.do_match('colon')
            value = self.expression(0)
            pairs.append(self.node('key_val_pair', [value.d], key, False))
            if self.cur() == 'comma':
                self.do_match('comma')
            elif self.cur() == 'rbrace':
                self.do_match('rbrace')
                break
        r = PN(self.node('multi_select_dict', pairs, _NOVAL, False), K_OTHER)
        self.fr -= 1
        return r

    def projection_rhs(self, bp):
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        c = self.cur()
        if BP[c] < 10:
            r = self.identity()
        elif c == 'lbracket' or c == 'filter':
            r = self.expression(bp)
        elif c == 'dot':
            self.do_match('dot')
            r = self.dot_rhs(bp)
        else:
            raise self.parse_error_tok(self.i, 'syntax error')
        self.fr -= 1
        return r

    def dot_rhs(self, bp):
        self.fr += 1
        if self.fr > LIMIT:
            raise recursion_error()
        la = self.cur()
        if (la == 'quoted_identifier' or la == 'unquoted_identifier'
                or la == 'star'):
            r = self.expression(bp)
        elif la == 'lbracket':
            self.do_match('lbracket')
            r = self.multi_select_list()
        elif la == 'lbrace':
            self.do_match('lbrace')
            r = self.multi_select_hash()
        else:
            raise self.parse_error_tok(
                self.i,
                "Expecting: ['quoted_identifier', 'unquoted_identifier', "
                "'lbracket', 'lbrace'], got: %s" % la)
        self.fr -= 1
        return r


def parse_dicts(expression):
    toks, err = lex(expression)
    if err is not None:
        raise err
    p = Ps(toks, 0, CALLER_DEPTH + 2)
    parsed = p.expression(0)
    if p.cur() != 'eof':
        tk = p.toks[p.i]
        raise p.parse_error_tok(p.i, 'Unexpected token: %s' % str(tk.value))
    return parsed.d


def do_parse(expression):
    try:
        d = parse_dicts(expression)
    except BaseException as e:
        gl = _GLOBALS
        if isinstance(e, gl.lexer_error):
            e.expression = expression
        elif isinstance(e, gl.incomplete):
            e.set_expression(expression)
        elif isinstance(e, gl.parse_error):
            e.expression = expression
        raise
    return _GLOBALS.parsed_result(expression, d)


def parse(cache, max_size, expression):
    hit = cache.get(expression)
    if hit is not None:
        return hit
    pr = do_parse(expression)
    if len(cache) >= max_size:
        first = next(iter(cache), _NOVAL)
        if first is _NOVAL:
            return pr
        try:
            del cache[first]
        except BaseException:
            return pr
    cache[expression] = pr
    return pr


# ---------------------------------------------------------------------------
# Interpreter AST

OP_EQ = 0
OP_NE = 1
OP_LT = 2
OP_GT = 3
OP_LTE = 4
OP_GTE = 5

OPS = {'eq': OP_EQ, 'ne': OP_NE, 'lt': OP_LT, 'gt': OP_GT, 'lte': OP_LTE,
       'gte': OP_GTE}

# Node kinds (the variants of the Rust enum Node).
FIELD = 0
SEQ = 1
CMP = 2
CMP_BAD = 3
CURRENT = 4
EXPREF = 5
FUNC = 6
FILTER_PROJ = 7
FLATTEN = 8
INDEX = 9
SLICE = 10
LITERAL = 11
MS_DICT = 12
MS_LIST = 13
OR = 14
AND = 15
NOT = 16
PROJ = 17
VAL_PROJ = 18
KVP = 19
UNKNOWN = 20


class N(object):
    """A node with the Python dict it came from; x, y, z hold the payload
    of the Rust Node variant."""
    __slots__ = ('k', 'x', 'y', 'z', 'src')

    def __init__(self, k, x, y, z, src):
        self.k = k
        self.x = x
        self.y = y
        self.z = z
        self.src = src


def convert(d):
    # convert + convert_kind of the Rust port in one function.
    ty = d['type']
    if not isinstance(ty, str):
        return N(UNKNOWN, ty, None, None, d)
    if ty == 'subexpression' or ty == 'index_expression' or ty == 'pipe':
        return N(SEQ, [convert(c) for c in d['children']], None, None, d)
    elif ty == 'field':
        return N(FIELD, d['value'], None, None, d)
    elif ty == 'comparator':
        v = d['value']
        op = OPS.get(v) if isinstance(v, str) else None
        if op is not None:
            ch = d['children']
            a = convert(ch[0])
            b = convert(d['children'][1])
            return N(CMP, op, a, b, d)
        return N(CMP_BAD, v, None, None, d)
    elif ty == 'current' or ty == 'identity':
        return N(CURRENT, None, None, None, d)
    elif ty == 'expref':
        return N(EXPREF, convert(d['children'][0]), None, None, d)
    elif ty == 'function_expression':
        v = d['value']
        name = str(v)
        return N(FUNC, name, v, [convert(c) for c in d['children']], d)
    elif ty == 'filter_projection':
        a = convert(d['children'][0])
        b = convert(d['children'][1])
        c = convert(d['children'][2])
        return N(FILTER_PROJ, a, b, c, d)
    elif ty == 'flatten':
        return N(FLATTEN, convert(d['children'][0]), None, None, d)
    elif ty == 'index':
        return N(INDEX, d['value'], None, None, d)
    elif ty == 'slice':
        c = d['children']
        return N(SLICE, c[0], c[1], c[2], d)
    elif ty == 'key_val_pair':
        return N(KVP, convert(d['children'][0]), None, None, d)
    elif ty == 'literal':
        return N(LITERAL, d['value'], None, None, d)
    elif ty == 'multi_select_dict':
        v = []
        for c in d['children']:
            key = c['value']
            v.append((key, convert(c)))
        return N(MS_DICT, v, None, None, d)
    elif ty == 'multi_select_list':
        return N(MS_LIST, [convert(c) for c in d['children']], None, None, d)
    elif ty == 'or_expression':
        a = convert(d['children'][0])
        b = convert(d['children'][1])
        return N(OR, a, b, None, d)
    elif ty == 'and_expression':
        a = convert(d['children'][0])
        b = convert(d['children'][1])
        return N(AND, a, b, None, d)
    elif ty == 'not_expression':
        return N(NOT, convert(d['children'][0]), None, None, d)
    elif ty == 'projection':
        a = convert(d['children'][0])
        b = convert(d['children'][1])
        return N(PROJ, a, b, None, d)
    elif ty == 'value_projection':
        a = convert(d['children'][0])
        b = convert(d['children'][1])
        return N(VAL_PROJ, a, b, None, d)
    return N(UNKNOWN, ty, None, None, d)


class Compiled(object):
    __slots__ = ('node',)

    def __init__(self, parsed):
        self.node = convert(parsed)

    def search(self, value, options=None):
        ctx = Ctx.from_options(options)
        ctx.fr = CALLER_DEPTH + 1
        return ctx.ev(self.node, value)


# ---------------------------------------------------------------------------
# Interpreter

# An argument (the Rust enum Arg) is either a Python value (Arg::Py) or an
# unevaluated expref node, an N instance (Arg::Ex).


def is_dict_type(o):
    return o is dict


class Ctx(object):
    __slots__ = ('dict_cls', 'functions', 'options', 'interp', 'fr', 'slow',
                 'top')

    def __init__(self):
        self.dict_cls = None
        self.functions = None
        self.options = None
        self.interp = None
        self.fr = CALLER_DEPTH
        self.slow = False
        self.top = False

    @staticmethod
    def plain():
        return Ctx()

    @staticmethod
    def from_options(options):
        c = Ctx.plain()
        if options is not None:
            dc = options.dict_cls
            if dc is not None and not is_dict_type(dc):
                c.dict_cls = dc
            cf = options.custom_functions
            if cf is not None:
                c.functions = cf
            c.options = options
        return c

    @staticmethod
    def from_interp(interp):
        c = Ctx.plain()
        dc = interp._dict_cls
        if not is_dict_type(dc):
            c.dict_cls = dc
        f = interp._functions
        if type(f) is not _GLOBALS.functions:
            c.functions = f
        c.interp = interp
        return c

    def interpreter(self):
        i = self.interp
        if i is not None:
            return i
        i = _GLOBALS.interpreter(self.options)
        self.interp = i
        return i

    def to_py(self, a):
        if type(a) is N:
            return _GLOBALS.expression(a.src, self.interpreter())
        return a

    def ev(self, node, value):
        # ev + eval_inner of the Rust port in one function.
        if self.slow:
            if not self.top:
                # A TreeInterpreter subclass: children go through its visit().
                return self.interpreter().visit(node.src, value)
            self.top = False
            d = self.fr + 2
        else:
            d = self.fr + 2
            if d > LIMIT:
                raise recursion_error()
        self.fr = d
        try:
            k = node.k
            if k == FIELD:
                if type(value) is dict:
                    return value.get(node.x)
                try:
                    m = value.get
                except AttributeError:
                    return None
                try:
                    return m(node.x)
                except AttributeError:
                    return None
            elif k == SEQ:
                result = value
                for c in node.x:
                    result = self.ev(c, result)
                return result
            elif k == CMP:
                op = node.x
                left = self.ev(node.y, value)
                right = self.ev(node.z, value)
                self.need(3 if (op == OP_EQ or op == OP_NE) else 2)
                if op == OP_EQ:
                    return self.equals(left, right)
                elif op == OP_NE:
                    return not self.equals(left, right)
                if not (self.comparable(left) and self.comparable(right)):
                    return None
                if op == OP_LT:
                    return left < right
                elif op == OP_GT:
                    return left > right
                elif op == OP_LTE:
                    return left <= right
                return left >= right
            elif k == CMP_BAD:
                raise KeyError(node.x)
            elif k == CURRENT:
                return value
            elif k == EXPREF:
                return _GLOBALS.expression(node.x.src, self.interpreter())
            elif k == FUNC:
                args = []
                for c in node.z:
                    if c.k == EXPREF and not self.slow:
                        self.need(2)
                        args.append(c.x)
                    else:
                        args.append(self.ev(c, value))
                self.need(5)
                f = self.functions
                if f is None:
                    return self.call_checked(node.x, node.y, args)
                lst = []
                for a in args:
                    lst.append(self.to_py(a))
                return f.call_function(node.y, lst)
            elif k == FILTER_PROJ:
                base = self.ev(node.x, value)
                if not isinstance(base, list):
                    return None
                out = []
                r = node.y
                c = node.z
                for el in base:
                    t = self.ev(c, el)
                    self.need(2)
                    if self.is_true(t):
                        cur = self.ev(r, el)
                        if cur is not None:
                            out.append(cur)
                return out
            elif k == FLATTEN:
                base = self.ev(node.x, value)
                if not isinstance(base, list):
                    return None
                out = []
                for el in base:
                    if isinstance(el, list):
                        out.extend(el)
                    else:
                        out.append(el)
                return out
            elif k == INDEX:
                if not isinstance(value, list):
                    return None
                try:
                    return value[node.x]
                except IndexError:
                    return None
            elif k == SLICE:
                if not isinstance(value, list):
                    return None
                s = _GLOBALS.slice(node.x, node.y, node.z)
                return value[s]
            elif k == LITERAL:
                return node.x
            elif k == MS_DICT:
                if value is None:
                    return None
                cls = self.dict_cls
                if cls is None:
                    out = {}
                    for key, c in node.x:
                        v = self.ev(c, value)
                        out[key] = v
                    return out
                out = cls()
                for key, c in node.x:
                    v = self.ev(c, value)
                    out[key] = v
                return out
            elif k == MS_LIST:
                if value is None:
                    return None
                out = []
                for c in node.x:
                    out.append(self.ev(c, value))
                return out
            elif k == OR:
                m = self.ev(node.x, value)
                self.need(1)
                if self.is_false(m):
                    return self.ev(node.y, value)
                return m
            elif k == AND:
                m = self.ev(node.x, value)
                self.need(1)
                if self.is_false(m):
                    return m
                return self.ev(node.y, value)
            elif k == NOT:
                r = self.ev(node.x, value)
                self.need(1)
                if self.actual_number(r) and r == 0:
                    return False
                return not r
            elif k == PROJ:
                base = self.ev(node.x, value)
                if not isinstance(base, list):
                    return None
                out = []
                r = node.y
                for el in base:
                    cur = self.ev(r, el)
                    if cur is not None:
                        out.append(cur)
                return out
            elif k == VAL_PROJ:
                base = self.ev(node.x, value)
                out = []
                r = node.y
                if type(base) is dict:
                    for el in base.values():
                        cur = self.ev(r, el)
                        if cur is not None:
                            out.append(cur)
                    return out
                try:
                    vals = base.values()
                except AttributeError:
                    return None
                for el in vals:
                    cur = self.ev(r, el)
                    if cur is not None:
                        out.append(cur)
                return out
            elif k == KVP:
                return self.ev(node.x, value)
            raise NotImplementedError(node.x)
        finally:
            self.fr = d - 2

    def need(self, extra):
        if self.fr + extra > LIMIT:
            raise recursion_error()

    def ev_extra(self, extra, node, value):
        self.fr += extra
        try:
            return self.ev(node, value)
        finally:
            self.fr -= extra

    def actual_number(self, x):
        if isinstance(x, bool):
            return False
        if isinstance(x, int) or isinstance(x, float):
            return True
        if (isinstance(x, str) or x is None or isinstance(x, list)
                or isinstance(x, dict)):
            return False
        return isinstance(x, _GLOBALS.number)

    def comparable(self, x):
        return self.actual_number(x) or isinstance(x, str)

    def zero_or_one(self, x):
        if x == 0:
            return True
        if x == 1:
            return True
        return False

    def equals(self, x, y):
        if self.actual_number(x) and self.zero_or_one(x):
            if isinstance(y, bool):
                return False
        elif (self.actual_number(y) and self.zero_or_one(y)
                and isinstance(x, bool)):
            return False
        if x == y:
            return True
        return False

    def is_false(self, v):
        if v is None:
            return True
        if isinstance(v, str):
            return len(v) == 0
        if isinstance(v, list):
            return len(v) == 0
        if isinstance(v, dict):
            return len(v) == 0
        if isinstance(v, bool):
            return not v
        if isinstance(v, int) or isinstance(v, float):
            return False
        if v == '' or v == [] or v == {}:
            return True
        return False

    def is_true(self, v):
        return not self.is_false(v)

    def eval_expref(self, a, x):
        if type(a) is N:
            return self.ev_extra(4, a, x)
        return a.visit(a.expression, x)

    def call_checked(self, name, name_obj, args):
        sig = builtin_sig(name)
        if sig is None:
            msg = 'Unknown function: %s()' % str(name_obj)
            raise _GLOBALS.unknown(msg)
        specs = [(s[0], None, s[1]) for s in sig]
        self.validate(args, specs, name_obj)
        return self.call_builtin(name, args)


# ---------------------------------------------------------------------------
# Type checks

# A signature entry (the Rust struct SpecRef) is a tuple
# (types, obj, variadic).

_NUM = ('number',)
_ANY = ()
_OBJ = ('object',)
_STR = ('string',)
_ARR = ('array',)
_EXPREF = ('expref',)

SIGS = {
    'abs': ((_NUM, False),),
    'ceil': ((_NUM, False),),
    'floor': ((_NUM, False),),
    'avg': ((('array-number',), False),),
    'sum': ((('array-number',), False),),
    'not_null': ((_ANY, True),),
    'to_array': ((_ANY, False),),
    'to_string': ((_ANY, False),),
    'to_number': ((_ANY, False),),
    'type': ((_ANY, False),),
    'contains': ((('array', 'string'), False), (_ANY, False)),
    'length': ((('string', 'array', 'object'), False),),
    'ends_with': ((_STR, False), (_STR, False)),
    'starts_with': ((_STR, False), (_STR, False)),
    'reverse': ((('array', 'string'), False),),
    'join': ((_STR, False), (('array-string',), False)),
    'map': ((_EXPREF, False), (_ARR, False)),
    'max': ((('array-number', 'array-string'), False),),
    'min': ((('array-number', 'array-string'), False),),
    'merge': ((_OBJ, True),),
    'sort': ((('array-string', 'array-number'), False),),
    'keys': ((_OBJ, False),),
    'values': ((_OBJ, False),),
    'sort_by': ((_ARR, False), (_EXPREF, False)),
    'min_by': ((_ARR, False), (_EXPREF, False)),
    'max_by': ((_ARR, False), (_EXPREF, False)),
}


def builtin_sig(name):
    return SIGS.get(name)


REVERSE_TYPES = {
    'boolean': ('bool',),
    'array': ('list', '_Projection'),
    'object': ('dict', 'OrderedDict'),
    'null': ('NoneType',),
    'string': ('unicode', 'str'),
    'number': ('float', 'int', 'long'),
    'expref': ('_Expression',),
}


def reverse_types(t):
    return REVERSE_TYPES.get(t)


JMESPATH_TYPES = {
    'bool': 'boolean',
    'list': 'array',
    '_Projection': 'array',
    'dict': 'object',
    'OrderedDict': 'object',
    'NoneType': 'null',
    'unicode': 'string',
    'str': 'string',
    'float': 'number',
    'int': 'number',
    'long': 'number',
    '_Expression': 'expref',
}


def to_jmespath_type(t):
    return JMESPATH_TYPES.get(t, 'unknown')


def pytype_name(o):
    t = type(o)
    if t is dict:
        return 'dict'
    elif t is list:
        return 'list'
    elif t is str:
        return 'str'
    elif t is bool:
        return 'bool'
    elif t is int:
        return 'int'
    elif t is float:
        return 'float'
    elif o is None:
        return 'NoneType'
    return t.__name__


def arg_type_name(a):
    if type(a) is N:
        return '_Expression'
    return pytype_name(a)


_I64_MIN = -(1 << 63)
_I64_MAX = (1 << 63) - 1


def rust_order(keys):
    """Sort order of sort_by keys when the keys allow an exact total order;
    None means "let Python's sorted() decide"."""
    idx = list(range(len(keys)))
    all_str = True
    for k in keys:
        if type(k) is not str:
            all_str = False
            break
    if all_str:
        idx.sort(key=keys.__getitem__)
        return idx
    ints = []
    floats = []
    all_int = True
    for k in keys:
        t = type(k)
        if t is int:
            if k < _I64_MIN or k > _I64_MAX:
                return None
            if abs(k) > (1 << 53):
                all_int = False
                ints.append(k)
                floats.append(math.nan)
                continue
            ints.append(k)
            floats.append(float(k))
        elif t is float:
            if k != k:
                return None
            all_int = False
            floats.append(k)
        else:
            return None
    if all_int and len(ints) == len(keys):
        idx.sort(key=ints.__getitem__)
        return idx
    for f in floats:
        if f != f:
            return None
    idx.sort(key=floats.__getitem__)
    return idx


def _ctx_types_obj(self, s):
    if s[1] is not None:
        return s[1]
    return list(s[0])


def _ctx_type_error(self, name, value, actual, types):
    return _GLOBALS.type_error(name, value, actual, types)


def _ctx_validate(self, args, sig, name):
    if sig and sig[-1][2]:
        if len(args) < len(sig):
            raise _GLOBALS.variadic(len(sig), len(args), name)
    elif len(args) != len(sig):
        raise _GLOBALS.arity(len(sig), len(args), name)
    i = 0
    for s in sig:
        if s[0]:
            self.type_check_single(args[i], s, name)
        i += 1


def _ctx_type_check_single(self, current, s, name):
    allowed = []
    subtypes = []
    for t in s[0]:
        ty, sep, sub = t.partition('-')
        if sep:
            r = reverse_types(sub)
            if r is None:
                raise KeyError(sub)
            subtypes.append(r)
        r = reverse_types(ty)
        if r is None:
            raise KeyError(ty)
        allowed.extend(r)
    actual = arg_type_name(current)
    if actual not in allowed:
        raise self.type_error(name, self.to_py(current),
                              to_jmespath_type(actual), self.types_obj(s))
    if not subtypes:
        return
    cur = self.to_py(current)
    if len(subtypes) == 1:
        for el in cur:
            n = pytype_name(el)
            if n not in subtypes[0]:
                raise self.type_error(name, el, n, self.types_obj(s))
    elif cur:
        first_el = cur[0]
        first = pytype_name(first_el)
        allowed_sub = None
        for st in subtypes:
            if first in st:
                allowed_sub = st
                break
        if allowed_sub is None:
            raise self.type_error(name, first_el, first, self.types_obj(s))
        for el in cur:
            n = pytype_name(el)
            if n not in allowed_sub:
                raise self.type_error(name, el, n, self.types_obj(s))


Ctx.types_obj = _ctx_types_obj
Ctx.type_error = _ctx_type_error
Ctx.validate = _ctx_validate
Ctx.type_check_single = _ctx_type_check_single


def _extract_str(t):
    if not isinstance(t, str):
        raise TypeError("'%s' object cannot be converted to 'PyString'"
                        % type(t).__name__)
    return t


def validate(args, signature, function_name):
    ctx = Ctx.plain()
    a = list(args)
    owned = []
    n = len(signature)
    for i in range(n):
        s = signature[i]
        if i == n - 1:
            variadic = bool(s.get('variadic'))
        else:
            variadic = False
        tobj = s['types']
        types = []
        if tobj:
            for t in tobj:
                types.append(_extract_str(t))
        owned.append((types, tobj, variadic))
    return ctx.validate(a, owned, function_name)


# ---------------------------------------------------------------------------
# Built-in functions

def _ctx_key_type_error(self, fname, value, actual, allowed):
    types = list(allowed)
    return self.type_error(fname, value, actual, types)


def _ctx_by_key(self, fname, a, x, allowed):
    r = self.eval_expref(a, x)
    jt = to_jmespath_type(pytype_name(r))
    if jt not in allowed:
        raise self.key_type_error(fname, r, jt, allowed)
    return r


def _ctx_call_builtin(self, name, args):
    gl = _GLOBALS
    if name == 'abs':
        return gl.abs(self.to_py(args[0]))
    elif name == 'avg':
        a = self.to_py(args[0])
        if a:
            s = gl.sum(a)
            return s / len(a)
        return None
    elif name == 'not_null':
        for a in args:
            v = self.to_py(a)
            if v is not None:
                return v
        return None
    elif name == 'to_array':
        a = self.to_py(args[0])
        if isinstance(a, list):
            return a
        return [a]
    elif name == 'to_string':
        a = self.to_py(args[0])
        if isinstance(a, str):
            return a
        return gl.dumps(a, separators=(',', ':'), default=str)
    elif name == 'to_number':
        a = self.to_py(args[0])
        if (isinstance(a, list) or isinstance(a, dict)
                or isinstance(a, bool) or a is None):
            return None
        if isinstance(a, int) or isinstance(a, float):
            return a
        try:
            return gl.int(a)
        except ValueError:
            try:
                return gl.float(a)
            except ValueError:
                return None
    elif name == 'contains':
        subject = self.to_py(args[0])
        search = self.to_py(args[1])
        return search in subject
    elif name == 'length':
        return len(self.to_py(args[0]))
    elif name == 'ends_with':
        return self.to_py(args[0]).endswith(self.to_py(args[1]))
    elif name == 'starts_with':
        return self.to_py(args[0]).startswith(self.to_py(args[1]))
    elif name == 'reverse':
        a = self.to_py(args[0])
        if isinstance(a, str):
            s = gl.slice(None, None, -1)
            return a[s]
        items = list(a)
        items.reverse()
        return items
    elif name == 'ceil':
        return gl.ceil(self.to_py(args[0]))
    elif name == 'floor':
        return gl.floor(self.to_py(args[0]))
    elif name == 'join':
        return self.to_py(args[0]).join(self.to_py(args[1]))
    elif name == 'map':
        arr = self.to_py(args[1])
        out = []
        for el in arr:
            out.append(self.eval_expref(args[0], el))
        return out
    elif name == 'max' or name == 'min':
        a = self.to_py(args[0])
        if a:
            if name == 'max':
                return gl.max(a)
            return gl.min(a)
        return None
    elif name == 'merge':
        out = {}
        for a in args:
            out.update(self.to_py(a))
        return out
    elif name == 'sort':
        return gl.sorted(self.to_py(args[0]))
    elif name == 'sum':
        return gl.sum(self.to_py(args[0]))
    elif name == 'keys':
        a = self.to_py(args[0])
        return list(a.keys())
    elif name == 'values':
        a = self.to_py(args[0])
        return list(a.values())
    elif name == 'type':
        a = self.to_py(args[0])
        if isinstance(a, str):
            t = 'string'
        elif isinstance(a, bool):
            t = 'boolean'
        elif isinstance(a, list):
            t = 'array'
        elif isinstance(a, dict):
            t = 'object'
        elif isinstance(a, float) or isinstance(a, int):
            t = 'number'
        elif a is None:
            t = 'null'
        else:
            return None
        return t
    elif name == 'sort_by':
        array = self.to_py(args[0])
        if not array:
            return array
        first = array[0]
        k0 = self.eval_expref(args[1], first)
        required = to_jmespath_type(pytype_name(k0))
        if required != 'number' and required != 'string':
            raise self.key_type_error('sort_by', first, required,
                                      ('string', 'number'))
        items = list(array)
        kv = []
        for el in items:
            kv.append(self.by_key('sort_by', args[1], el, (required,)))
        order = rust_order(kv)
        if order is not None:
            return [items[i] for i in order]
        keys = list(kv)
        n = len(items)
        idx = list(range(n))
        order = gl.sorted(idx, key=keys.__getitem__)
        out = []
        for i in order:
            out.append(items[i])
        return out
    elif name == 'min_by' or name == 'max_by':
        array = self.to_py(args[0])
        if not array:
            return None
        allowed = ('number', 'string')
        is_min = name == 'min_by'
        best = None
        for el in array:
            k = self.by_key(name, args[1], el, allowed)
            if best is None:
                best = (el, k)
            else:
                bk = best[1]
                if (k < bk) if is_min else (k > bk):
                    best = (el, k)
        if best is None:
            return None
        return best[0]
    msg = 'Unknown function: %s()' % name
    raise gl.unknown(msg)


Ctx.key_type_error = _ctx_key_type_error
Ctx.by_key = _ctx_by_key
Ctx.call_builtin = _ctx_call_builtin


def call_builtin(name, args):
    ctx = Ctx.plain()
    a = list(args)
    return ctx.call_builtin(name, a)


def visit(interp, node, value):
    n = convert(node)
    ctx = Ctx.from_interp(interp)
    ctx.fr = CALLER_DEPTH
    return ctx.ev(n, value)


def visit_one(interp, node, value):
    """Visit one node for a TreeInterpreter subclass; its children are
    visited through the subclass's visit(), like the original does."""
    n = convert(node)
    ctx = Ctx.from_interp(interp)
    ctx.slow = True
    ctx.top = True
    return ctx.ev(n, value)
