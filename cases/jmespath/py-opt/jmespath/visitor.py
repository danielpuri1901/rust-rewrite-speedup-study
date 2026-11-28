import operator

from jmespath import functions
from jmespath.compat import string_type
from numbers import Number


def _equals(x, y):
    if _is_special_number_case(x, y):
        return False
    else:
        return x == y


def _is_special_number_case(x, y):
    # We need to special case comparing 0 or 1 to
    # True/False.  While normally comparing any
    # integer other than 0/1 to True/False will always
    # return False.  However 0/1 have this:
    # >>> 0 == True
    # False
    # >>> 0 == False
    # True
    # >>> 1 == True
    # True
    # >>> 1 == False
    # False
    #
    # Also need to consider that:
    # >>> 0 in [True, False]
    # True
    if _is_actual_number(x) and x in (0, 1):
        return isinstance(y, bool)
    elif _is_actual_number(y) and y in (0, 1):
        return isinstance(x, bool)


def _is_comparable(x):
    # The spec doesn't officially support string types yet,
    # but enough people are relying on this behavior that
    # it's been added back.  This should eventually become
    # part of the official spec.
    return _is_actual_number(x) or isinstance(x, string_type)


def _is_actual_number(x):
    # We need to handle python's quirkiness with booleans,
    # specifically:
    #
    # >>> isinstance(False, int)
    # True
    # >>> isinstance(True, int)
    # True
    if isinstance(x, bool):
        return False
    return isinstance(x, Number)


class Options(object):
    """Options to control how a JMESPath function is evaluated."""
    def __init__(self, dict_cls=None, custom_functions=None):
        #: The class to use when creating a dict.  The interpreter
        #  may create dictionaries during the evaluation of a JMESPath
        #  expression.  For example, a multi-select hash will
        #  create a dictionary.  By default we use a dict() type.
        #  You can set this value to change what dict type is used.
        #  The most common reason you would change this is if you
        #  want to set a collections.OrderedDict so that you can
        #  have predictable key ordering.
        self.dict_cls = dict_cls
        self.custom_functions = custom_functions


class _Expression(object):
    def __init__(self, expression, interpreter, _fn=None):
        self.expression = expression
        self.interpreter = interpreter
        self._fn = _fn

    def visit(self, node, *args, **kwargs):
        fn = self._fn
        if fn is not None and node is self.expression and \
                len(args) == 1 and not kwargs:
            return fn(args[0])
        return self.interpreter.visit(node, *args, **kwargs)


class Visitor(object):
    def __init__(self):
        self._method_cache = {}

    def visit(self, node, *args, **kwargs):
        node_type = node['type']
        method = self._method_cache.get(node_type)
        if method is None:
            method = getattr(
                self, 'visit_%s' % node['type'], self.default_visit)
            self._method_cache[node_type] = method
        return method(node, *args, **kwargs)

    def default_visit(self, node, *args, **kwargs):
        raise NotImplementedError("default_visit")


class TreeInterpreter(Visitor):
    COMPARATOR_FUNC = {
        'eq': _equals,
        'ne': lambda x, y: not _equals(x, y),
        'lt': operator.lt,
        'gt': operator.gt,
        'lte': operator.le,
        'gte': operator.ge
    }
    _EQUALITY_OPS = ['eq', 'ne']
    MAP_TYPE = dict

    def __init__(self, options=None):
        super(TreeInterpreter, self).__init__()
        self._dict_cls = self.MAP_TYPE
        if options is None:
            options = Options()
        self._options = options
        if options.dict_cls is not None:
            self._dict_cls = self._options.dict_cls
        if options.custom_functions is not None:
            self._functions = self._options.custom_functions
        else:
            self._functions = functions.Functions()

    def default_visit(self, node, *args, **kwargs):
        raise NotImplementedError(node['type'])

    def visit_subexpression(self, node, value):
        result = value
        for node in node['children']:
            result = self.visit(node, result)
        return result

    def visit_field(self, node, value):
        try:
            return value.get(node['value'])
        except AttributeError:
            return None

    def visit_comparator(self, node, value):
        # Common case: comparator is == or !=
        comparator_func = self.COMPARATOR_FUNC[node['value']]
        if node['value'] in self._EQUALITY_OPS:
            return comparator_func(
                self.visit(node['children'][0], value),
                self.visit(node['children'][1], value)
            )
        else:
            # Ordering operators are only valid for numbers.
            # Evaluating any other type with a comparison operator
            # will yield a None value.
            left = self.visit(node['children'][0], value)
            right = self.visit(node['children'][1], value)
            num_types = (int, float)
            if not (_is_comparable(left) and
                    _is_comparable(right)):
                return None
            return comparator_func(left, right)

    def visit_current(self, node, value):
        return value

    def visit_expref(self, node, value):
        return _Expression(node['children'][0], self)

    def visit_function_expression(self, node, value):
        resolved_args = []
        for child in node['children']:
            current = self.visit(child, value)
            resolved_args.append(current)
        return self._functions.call_function(node['value'], resolved_args)

    def visit_filter_projection(self, node, value):
        base = self.visit(node['children'][0], value)
        if not isinstance(base, list):
            return None
        comparator_node = node['children'][2]
        collected = []
        for element in base:
            if self._is_true(self.visit(comparator_node, element)):
                current = self.visit(node['children'][1], element)
                if current is not None:
                    collected.append(current)
        return collected

    def visit_flatten(self, node, value):
        base = self.visit(node['children'][0], value)
        if not isinstance(base, list):
            # Can't flatten the object if it's not a list.
            return None
        merged_list = []
        for element in base:
            if isinstance(element, list):
                merged_list.extend(element)
            else:
                merged_list.append(element)
        return merged_list

    def visit_identity(self, node, value):
        return value

    def visit_index(self, node, value):
        # Even though we can index strings, we don't
        # want to support that.
        if not isinstance(value, list):
            return None
        try:
            return value[node['value']]
        except IndexError:
            return None

    def visit_index_expression(self, node, value):
        result = value
        for node in node['children']:
            result = self.visit(node, result)
        return result

    def visit_slice(self, node, value):
        if not isinstance(value, list):
            return None
        s = slice(*node['children'])
        return value[s]

    def visit_key_val_pair(self, node, value):
        return self.visit(node['children'][0], value)

    def visit_literal(self, node, value):
        return node['value']

    def visit_multi_select_dict(self, node, value):
        if value is None:
            return None
        collected = self._dict_cls()
        for child in node['children']:
            collected[child['value']] = self.visit(child, value)
        return collected

    def visit_multi_select_list(self, node, value):
        if value is None:
            return None
        collected = []
        for child in node['children']:
            collected.append(self.visit(child, value))
        return collected

    def visit_or_expression(self, node, value):
        matched = self.visit(node['children'][0], value)
        if self._is_false(matched):
            matched = self.visit(node['children'][1], value)
        return matched

    def visit_and_expression(self, node, value):
        matched = self.visit(node['children'][0], value)
        if self._is_false(matched):
            return matched
        return self.visit(node['children'][1], value)

    def visit_not_expression(self, node, value):
        original_result = self.visit(node['children'][0], value)
        if _is_actual_number(original_result) and original_result == 0:
            # Special case for 0, !0 should be false, not true.
            # 0 is not a special cased integer in jmespath.
            return False
        return not original_result

    def visit_pipe(self, node, value):
        result = value
        for node in node['children']:
            result = self.visit(node, result)
        return result

    def visit_projection(self, node, value):
        base = self.visit(node['children'][0], value)
        if not isinstance(base, list):
            return None
        collected = []
        for element in base:
            current = self.visit(node['children'][1], element)
            if current is not None:
                collected.append(current)
        return collected

    def visit_value_projection(self, node, value):
        base = self.visit(node['children'][0], value)
        try:
            base = base.values()
        except AttributeError:
            return None
        collected = []
        for element in base:
            current = self.visit(node['children'][1], element)
            if current is not None:
                collected.append(current)
        return collected

    def _is_false(self, value):
        # This looks weird, but we're explicitly using equality checks
        # because the truth/false values are different between
        # python and jmespath.
        return (value == '' or value == [] or value == {} or value is None or
                value is False)

    def _is_true(self, value):
        return not self._is_false(value)


class GraphvizVisitor(Visitor):
    def __init__(self):
        super(GraphvizVisitor, self).__init__()
        self._lines = []
        self._count = 1

    def visit(self, node, *args, **kwargs):
        self._lines.append('digraph AST {')
        current = '%s%s' % (node['type'], self._count)
        self._count += 1
        self._visit(node, current)
        self._lines.append('}')
        return '\n'.join(self._lines)

    def _visit(self, node, current):
        self._lines.append('%s [label="%s(%s)"]' % (
            current, node['type'], node.get('value', '')))
        for child in node.get('children', []):
            child_name = '%s%s' % (child['type'], self._count)
            self._count += 1
            self._lines.append('  %s -> %s' % (current, child_name))
            self._visit(child, child_name)


# Fast path: the AST is compiled once per ParsedResult into nested closures
# that behave exactly like TreeInterpreter with default options.
_DEFAULT_INTERPRETER = TreeInterpreter()
_DEFAULT_FUNCTIONS = _DEFAULT_INTERPRETER._functions


def _is_false_fast(value):
    if value is True:
        return False
    if value is None or value is False:
        return True
    t = type(value)
    if t is str or t is list or t is dict:
        return not value
    if t is int or t is float:
        return False
    return (value == '' or value == [] or value == {} or value is None or
            value is False)


def _comparable_fast(x):
    t = type(x)
    if t is int or t is float or t is str:
        return True
    if t is bool:
        return False
    return _is_comparable(x)


def _compile(node):
    return _BUILDERS[node['type']](node)


_MAX_COMPILE_DEPTH = 60


def compile_ast(node):
    # False means: use TreeInterpreter for this AST.  Deep ASTs always use
    # it, so RecursionError is raised exactly where the original raises it
    # (closures use fewer stack frames per level than visit()).
    try:
        stack = [(node, 1)]
        while stack:
            current, depth = stack.pop()
            if depth > _MAX_COMPILE_DEPTH:
                return False
            for child in current['children']:
                if type(child) is dict:
                    stack.append((child, depth + 1))
        return _compile(node)
    except Exception:
        return False


def _c_sequence(node):
    children = node['children']
    if children and all(c['type'] == 'field' for c in children):
        names = tuple(c['value'] for c in children)

        def chain(value):
            for name in names:
                if type(value) is dict:
                    value = value.get(name)
                elif value is None:
                    return None
                else:
                    try:
                        value = value.get(name)
                    except AttributeError:
                        value = None
            return value
        return chain
    fns = [_compile(c) for c in children]
    if len(fns) == 2:
        first, second = fns

        def seq2(value):
            return second(first(value))
        return seq2

    def seq(value):
        for fn in fns:
            value = fn(value)
        return value
    return seq


def _c_field(node):
    name = node['value']

    def field(value):
        if type(value) is dict:
            return value.get(name)
        try:
            return value.get(name)
        except AttributeError:
            return None
    return field


def _c_comparator(node):
    op = node['value']
    func = TreeInterpreter.COMPARATOR_FUNC[op]
    left = _compile(node['children'][0])
    right = _compile(node['children'][1])
    if op == 'eq':
        def eq(value):
            x = left(value)
            y = right(value)
            if type(x) is bool or type(y) is bool:
                return _equals(x, y)
            return x == y
        return eq
    if op == 'ne':
        def ne(value):
            x = left(value)
            y = right(value)
            if type(x) is bool or type(y) is bool:
                return not _equals(x, y)
            return not x == y
        return ne
    if op not in ('lt', 'gt', 'lte', 'gte'):
        raise KeyError(op)
    left_node, right_node = node['children']
    if left_node['type'] == 'field' and right_node['type'] == 'literal':
        name = left_node['value']
        y = right_node['value']
        ty = type(y)
        if ty is int or ty is float or ty is str:
            # The literal is immutable and comparable.
            def order_field_literal(value):
                if type(value) is dict:
                    x = value.get(name)
                else:
                    x = left(value)
                tx = type(x)
                if tx is int or tx is float or tx is str:
                    return func(x, y)
                if tx is bool or not _is_comparable(x):
                    return None
                return func(x, y)
            return order_field_literal

    def order(value):
        x = left(value)
        y = right(value)
        tx = type(x)
        if not (tx is int or tx is float or tx is str):
            if tx is bool or not _is_comparable(x):
                return None
        ty = type(y)
        if not (ty is int or ty is float or ty is str):
            if ty is bool or not _is_comparable(y):
                return None
        return func(x, y)
    return order


def _c_identity(node):
    def identity(value):
        return value
    return identity


def _c_expref(node):
    child = node['children'][0]
    fn = _compile(child)
    interpreter = _DEFAULT_INTERPRETER

    def expref(value):
        return _Expression(child, interpreter, fn)
    return expref


def _make_checker(signature):
    count = len(signature)
    variadic = bool(signature) and signature[-1].get('variadic')
    specs = []
    for i in range(count):
        types = signature[i]['types']
        if types:
            allowed, subtypes = _DEFAULT_FUNCTIONS._get_allowed_pytypes(types)
            specs.append((i, frozenset(allowed),
                          [frozenset(s) for s in subtypes]))
    if not any(s[2] for s in specs):
        simple = [(i, allowed) for i, allowed, _ in specs]
        if not variadic and count == 1 and simple:
            allowed0 = simple[0][1]

            def check_one(args):
                return (len(args) == 1 and
                        type(args[0]).__name__ in allowed0)
            return check_one
        if not variadic and len(simple) == 1:
            index0, allowed0 = simple[0]

            def check_single_typed(args):
                return (len(args) == count and
                        type(args[index0]).__name__ in allowed0)
            return check_single_typed

        def check_simple(args):
            if variadic:
                if len(args) < count:
                    return False
            elif len(args) != count:
                return False
            for i, allowed in simple:
                if type(args[i]).__name__ not in allowed:
                    return False
            return True
        return check_simple

    checkers = [(i, _make_arg_checker(allowed, subtypes))
                for i, allowed, subtypes in specs]
    if not variadic and count == 1 and len(checkers) == 1:
        check0 = checkers[0][1]

        def check_one_sub(args):
            return len(args) == 1 and check0(args[0])
        return check_one_sub

    def check(args):
        if variadic:
            if len(args) < count:
                return False
        elif len(args) != count:
            return False
        for i, arg_check in checkers:
            if not arg_check(args[i]):
                return False
        return True
    return check


_FAST_TYPES = {'int': int, 'float': float, 'str': str, 'bool': bool,
               'list': list, 'dict': dict, 'NoneType': type(None)}


def _fast_types(names):
    return frozenset(_FAST_TYPES[n] for n in names if n in _FAST_TYPES)


def _make_arg_checker(allowed, subtypes):
    # Returns False when the slow type check might fail; the caller then
    # runs the original check, which raises the right error.
    if not subtypes:
        def arg_check(current):
            return type(current).__name__ in allowed
        return arg_check
    subs = [(_fast_types(s), s) for s in subtypes]
    if len(subs) == 1:
        fast, sub = subs[0]

        def arg_check_sub(current):
            if type(current).__name__ not in allowed:
                return False
            try:
                for element in current:
                    t = type(element)
                    if t not in fast and t.__name__ not in sub:
                        return False
            except Exception:
                return False
            return True
        return arg_check_sub

    def arg_check_dynamic(current):
        if type(current).__name__ not in allowed:
            return False
        try:
            if current:
                first = type(current[0]).__name__
                for fast, sub in subs:
                    if first in sub:
                        break
                else:
                    return False
                for element in current:
                    t = type(element)
                    if t not in fast and t.__name__ not in sub:
                        return False
        except Exception:
            return False
        return True
    return arg_check_dynamic


def _c_function_expression(node):
    name = node['value']
    funcs = _DEFAULT_FUNCTIONS
    spec = funcs.FUNCTION_TABLE.get(name)
    children = node['children']
    if spec is not None and name in _BY_FUNCTIONS and \
            len(children) == 2 and children[1]['type'] == 'expref':
        return _c_by_function(name, children, spec['signature'])
    argfns = [_compile(c) for c in children]
    if spec is None:
        def unknown(value):
            args = [fn(value) for fn in argfns]
            return funcs.call_function(name, args)
        return unknown
    function = spec['function']
    signature = spec['signature']
    check = _make_checker(signature)
    if len(argfns) == 1:
        arg0 = argfns[0]
        if children[0]['type'] == 'field':
            arg_name = children[0]['value']

            def call_one_field(value):
                if type(value) is dict:
                    args = [value.get(arg_name)]
                else:
                    args = [arg0(value)]
                if not check(args):
                    funcs._validate_arguments(args, signature, name)
                return function(funcs, *args)
            return call_one_field

        def call_one(value):
            args = [arg0(value)]
            if not check(args):
                funcs._validate_arguments(args, signature, name)
            return function(funcs, *args)
        return call_one
    if len(argfns) == 2:
        arg0, arg1 = argfns
        if children[0]['type'] == 'field':
            arg_name = children[0]['value']

            def call_two_field(value):
                if type(value) is dict:
                    args = [value.get(arg_name), arg1(value)]
                else:
                    args = [arg0(value), arg1(value)]
                if not check(args):
                    funcs._validate_arguments(args, signature, name)
                return function(funcs, *args)
            return call_two_field

        def call_two(value):
            args = [arg0(value), arg1(value)]
            if not check(args):
                funcs._validate_arguments(args, signature, name)
            return function(funcs, *args)
        return call_two

    def call(value):
        args = [fn(value) for fn in argfns]
        if not check(args):
            funcs._validate_arguments(args, signature, name)
        return function(funcs, *args)
    return call


_BY_FUNCTIONS = ('sort_by', 'min_by', 'max_by')
_NUMBER_TYPES = frozenset([int, float])
_STR_TYPES = frozenset([str])
_NUMBER_STR_TYPES = frozenset([int, float, str])


def _c_by_function(name, children, signature):
    # sort_by/min_by/max_by with a literal &expression argument: same steps
    # as the Functions methods, without building the _Expression.
    arg0 = _compile(children[0])
    key_node = children[1]['children'][0]
    keyfn = _compile(key_node)
    key_name = key_node['value'] if key_node['type'] == 'field' else None
    check = _make_checker(signature)
    interpreter = _DEFAULT_INTERPRETER

    def make_expref(value):
        return _Expression(key_node, interpreter, keyfn)
    funcs = _DEFAULT_FUNCTIONS
    function = funcs.FUNCTION_TABLE[name]['function']
    types_map = functions.TYPES_MAP
    type_error = functions.exceptions.JMESPathTypeError

    def slow(array, value):
        args = [array, make_expref(value)]
        if not check(args):
            funcs._validate_arguments(args, signature, name)
        return function(funcs, *args)

    if name == 'sort_by':
        def sort_by(value):
            array = arg0(value)
            if type(array) is not list:
                return slow(array, value)
            if not array:
                return array
            required_type = types_map.get(
                type(keyfn(array[0])).__name__, 'unknown')
            if required_type not in ['number', 'string']:
                raise type_error(
                    'sort_by', array[0], required_type, ['string', 'number'])
            allowed_types = [required_type]
            fast = _NUMBER_TYPES if required_type == 'number' else _STR_TYPES

            def keyfunc(x):
                if key_name is not None and type(x) is dict:
                    result = x.get(key_name)
                else:
                    result = keyfn(x)
                if type(result) in fast:
                    return result
                jmespath_type = types_map.get(type(result).__name__,
                                              'unknown')
                if jmespath_type not in allowed_types:
                    raise type_error(
                        'sort_by', result, jmespath_type, allowed_types)
                return result
            return list(sorted(array, key=keyfunc))
        return sort_by

    pick = min if name == 'min_by' else max

    def by(value):
        array = arg0(value)
        if type(array) is not list:
            return slow(array, value)
        allowed_types = ['number', 'string']

        def keyfunc(x):
            if key_name is not None and type(x) is dict:
                result = x.get(key_name)
            else:
                result = keyfn(x)
            if type(result) in _NUMBER_STR_TYPES:
                return result
            jmespath_type = types_map.get(type(result).__name__, 'unknown')
            if jmespath_type not in allowed_types:
                raise type_error(
                    name, result, jmespath_type, allowed_types)
            return result
        if array:
            return pick(array, key=keyfunc)
        else:
            return None
    return by


def _c_filter_field_literal(left, right_node, cond_node):
    # [?field <op> `literal`] with an ordering operator and a number or
    # string literal: the comparison runs inline in the filter loop.
    if cond_node['type'] != 'comparator':
        return None
    op = cond_node['value']
    if op not in ('lt', 'gt', 'lte', 'gte'):
        return None
    field_node, literal_node = cond_node['children']
    if field_node['type'] != 'field' or literal_node['type'] != 'literal':
        return None
    y = literal_node['value']
    if type(y) not in _NUMBER_STR_TYPES:
        return None
    func = TreeInterpreter.COMPARATOR_FUNC[op]
    name = field_node['value']
    field_fn = _compile(field_node)
    right = None
    if right_node['type'] != 'identity':
        right = _compile(right_node)

    def filter_field_literal(value):
        base = left(value)
        if not isinstance(base, list):
            return None
        collected = []
        for element in base:
            if type(element) is dict:
                x = element.get(name)
            else:
                x = field_fn(element)
            tx = type(x)
            if tx is int or tx is float or tx is str:
                r = func(x, y)
            elif tx is bool or not _is_comparable(x):
                continue
            else:
                r = func(x, y)
            if r is True or (r is not False and r is not None and
                             not _is_false_fast(r)):
                if right is None:
                    current = element
                else:
                    current = right(element)
                if current is not None:
                    collected.append(current)
        return collected
    return filter_field_literal


def _c_filter_projection(node):
    left_node, right_node, cond_node = node['children']
    left = _compile(left_node)
    cond = _compile(cond_node)
    fused = _c_filter_field_literal(left, right_node, cond_node)
    if fused is not None:
        return fused
    if right_node['type'] == 'identity':
        def filter_identity(value):
            base = left(value)
            if not isinstance(base, list):
                return None
            collected = []
            for element in base:
                r = cond(element)
                if r is True or (r is not False and r is not None and
                                 not _is_false_fast(r)):
                    if element is not None:
                        collected.append(element)
            return collected
        return filter_identity
    right = _compile(right_node)

    def filter_projection(value):
        base = left(value)
        if not isinstance(base, list):
            return None
        collected = []
        for element in base:
            r = cond(element)
            if r is True or (r is not False and r is not None and
                             not _is_false_fast(r)):
                current = right(element)
                if current is not None:
                    collected.append(current)
        return collected
    return filter_projection


def _c_flatten(node):
    child = _compile(node['children'][0])

    def flatten(value):
        base = child(value)
        if not isinstance(base, list):
            return None
        merged_list = []
        for element in base:
            if isinstance(element, list):
                merged_list.extend(element)
            else:
                merged_list.append(element)
        return merged_list
    return flatten


def _c_index(node):
    i = node['value']

    def index(value):
        if not isinstance(value, list):
            return None
        try:
            return value[i]
        except IndexError:
            return None
    return index


def _c_slice(node):
    s = slice(*node['children'])

    def slice_(value):
        if not isinstance(value, list):
            return None
        return value[s]
    return slice_


def _c_key_val_pair(node):
    return _compile(node['children'][0])


def _c_literal(node):
    literal_value = node['value']

    def literal(value):
        return literal_value
    return literal


def _c_multi_select_dict(node):
    pairs = [(c['value'], _compile(c)) for c in node['children']]
    # For dict input, a plain field value is read with dict.get directly.
    entries = []
    for c, (key, fn) in zip(node['children'], pairs):
        child = c['children'][0]
        if child['type'] == 'field':
            entries.append((key, child['value'], None))
        else:
            entries.append((key, None, fn))

    def multi_select_dict(value):
        if value is None:
            return None
        collected = {}
        if type(value) is dict:
            get = value.get
            for key, name, fn in entries:
                if fn is None:
                    collected[key] = get(name)
                else:
                    collected[key] = fn(value)
            return collected
        for key, fn in pairs:
            collected[key] = fn(value)
        return collected
    return multi_select_dict


def _c_multi_select_list(node):
    fns = [_compile(c) for c in node['children']]

    def multi_select_list(value):
        if value is None:
            return None
        return [fn(value) for fn in fns]
    return multi_select_list


def _c_or_expression(node):
    left = _compile(node['children'][0])
    right = _compile(node['children'][1])

    def or_expression(value):
        matched = left(value)
        if _is_false_fast(matched):
            matched = right(value)
        return matched
    return or_expression


def _c_and_expression(node):
    left = _compile(node['children'][0])
    right = _compile(node['children'][1])

    def and_expression(value):
        matched = left(value)
        if _is_false_fast(matched):
            return matched
        return right(value)
    return and_expression


def _c_not_expression(node):
    child = _compile(node['children'][0])

    def not_expression(value):
        original_result = child(value)
        if type(original_result) is bool:
            return not original_result
        if _is_actual_number(original_result) and original_result == 0:
            return False
        return not original_result
    return not_expression


def _c_projection(node):
    left = _compile(node['children'][0])
    right_node = node['children'][1]
    if right_node['type'] == 'identity':
        def projection_identity(value):
            base = left(value)
            if not isinstance(base, list):
                return None
            return [element for element in base if element is not None]
        return projection_identity
    right = _compile(right_node)
    if right_node['type'] == 'field':
        name = right_node['value']

        def projection_field(value):
            base = left(value)
            if not isinstance(base, list):
                return None
            collected = []
            for element in base:
                if type(element) is dict:
                    current = element.get(name)
                else:
                    current = right(element)
                if current is not None:
                    collected.append(current)
            return collected
        return projection_field

    def projection(value):
        base = left(value)
        if not isinstance(base, list):
            return None
        collected = []
        for element in base:
            current = right(element)
            if current is not None:
                collected.append(current)
        return collected
    return projection


def _c_value_projection(node):
    left = _compile(node['children'][0])
    right = _compile(node['children'][1])

    def value_projection(value):
        base = left(value)
        try:
            base = base.values()
        except AttributeError:
            return None
        collected = []
        for element in base:
            current = right(element)
            if current is not None:
                collected.append(current)
        return collected
    return value_projection


_BUILDERS = {
    'subexpression': _c_sequence,
    'index_expression': _c_sequence,
    'pipe': _c_sequence,
    'field': _c_field,
    'comparator': _c_comparator,
    'current': _c_identity,
    'identity': _c_identity,
    'expref': _c_expref,
    'function_expression': _c_function_expression,
    'filter_projection': _c_filter_projection,
    'flatten': _c_flatten,
    'index': _c_index,
    'slice': _c_slice,
    'key_val_pair': _c_key_val_pair,
    'literal': _c_literal,
    'multi_select_dict': _c_multi_select_dict,
    'multi_select_list': _c_multi_select_list,
    'or_expression': _c_or_expression,
    'and_expression': _c_and_expression,
    'not_expression': _c_not_expression,
    'projection': _c_projection,
    'value_projection': _c_value_projection,
}
