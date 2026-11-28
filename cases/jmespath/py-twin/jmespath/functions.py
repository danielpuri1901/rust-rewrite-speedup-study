import math
import json

from jmespath import exceptions
from jmespath.compat import string_type as STRING_TYPE
from jmespath.compat import get_methods
from jmespath import _core


# python types -> jmespath types
TYPES_MAP = {
    'bool': 'boolean',
    'list': 'array',
    'dict': 'object',
    'NoneType': 'null',
    'unicode': 'string',
    'str': 'string',
    'float': 'number',
    'int': 'number',
    'long': 'number',
    'OrderedDict': 'object',
    '_Projection': 'array',
    '_Expression': 'expref',
}


# jmespath types -> python types
REVERSE_TYPES_MAP = {
    'boolean': ('bool',),
    'array': ('list', '_Projection'),
    'object': ('dict', 'OrderedDict',),
    'null': ('NoneType',),
    'string': ('unicode', 'str'),
    'number': ('float', 'int', 'long'),
    'expref': ('_Expression',),
}


def signature(*arguments):
    def _record_signature(func):
        func.signature = arguments
        return func
    return _record_signature


def _builtin(name, *arguments):
    # The body of every built-in function runs in the extension.
    @signature(*arguments)
    def _function(self, *args):
        return _core.call_builtin(name, args)
    return _function


class FunctionRegistry(type):
    def __init__(cls, name, bases, attrs):
        cls._populate_function_table()
        super(FunctionRegistry, cls).__init__(name, bases, attrs)

    def _populate_function_table(cls):
        function_table = {}
        # Any method with a @signature decorator that also
        # starts with "_func_" is registered as a function.
        # _func_max_by -> max_by function.
        for name, method in get_methods(cls):
            if not name.startswith('_func_'):
                continue
            signature = getattr(method, 'signature', None)
            if signature is not None:
                function_table[name[6:]] = {
                    'function': method,
                    'signature': signature,
                }
        cls.FUNCTION_TABLE = function_table


class Functions(metaclass=FunctionRegistry):

    FUNCTION_TABLE = {
    }

    def call_function(self, function_name, resolved_args):
        try:
            spec = self.FUNCTION_TABLE[function_name]
        except KeyError:
            raise exceptions.UnknownFunctionError(
                "Unknown function: %s()" % function_name)
        function = spec['function']
        signature = spec['signature']
        self._validate_arguments(resolved_args, signature, function_name)
        return function(self, *resolved_args)

    def _validate_arguments(self, args, signature, function_name):
        return _core.validate(args, signature, function_name)

    def _convert_to_jmespath_type(self, pyobject):
        return TYPES_MAP.get(pyobject, 'unknown')

    _func_abs = _builtin('abs', {'types': ['number']})
    _func_avg = _builtin('avg', {'types': ['array-number']})
    _func_not_null = _builtin('not_null', {'types': [], 'variadic': True})
    _func_to_array = _builtin('to_array', {'types': []})
    _func_to_string = _builtin('to_string', {'types': []})
    _func_to_number = _builtin('to_number', {'types': []})
    _func_contains = _builtin(
        'contains', {'types': ['array', 'string']}, {'types': []})
    _func_length = _builtin(
        'length', {'types': ['string', 'array', 'object']})
    _func_ends_with = _builtin(
        'ends_with', {'types': ['string']}, {'types': ['string']})
    _func_starts_with = _builtin(
        'starts_with', {'types': ['string']}, {'types': ['string']})
    _func_reverse = _builtin('reverse', {'types': ['array', 'string']})
    _func_ceil = _builtin('ceil', {"types": ['number']})
    _func_floor = _builtin('floor', {"types": ['number']})
    _func_join = _builtin(
        'join', {"types": ['string']}, {"types": ['array-string']})
    _func_map = _builtin('map', {'types': ['expref']}, {'types': ['array']})
    _func_max = _builtin('max', {"types": ['array-number', 'array-string']})
    _func_merge = _builtin('merge', {"types": ["object"], "variadic": True})
    _func_min = _builtin('min', {"types": ['array-number', 'array-string']})
    _func_sort = _builtin('sort', {"types": ['array-string', 'array-number']})
    _func_sum = _builtin('sum', {"types": ['array-number']})
    _func_keys = _builtin('keys', {"types": ['object']})
    _func_values = _builtin('values', {"types": ['object']})
    _func_type = _builtin('type', {'types': []})
    _func_sort_by = _builtin(
        'sort_by', {'types': ['array']}, {'types': ['expref']})
    _func_min_by = _builtin(
        'min_by', {'types': ['array']}, {'types': ['expref']})
    _func_max_by = _builtin(
        'max_by', {'types': ['array']}, {'types': ['expref']})
