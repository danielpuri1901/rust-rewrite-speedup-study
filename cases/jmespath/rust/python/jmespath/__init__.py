import json
import math
import warnings
from numbers import Number

from jmespath import parser
from jmespath.visitor import Options
from jmespath import _core, exceptions, functions, visitor

__version__ = '1.1.0'


def compile(expression):
    return parser.Parser().parse(expression)


def search(expression, data, options=None):
    return parser.Parser().parse(expression).search(data, options=options)


_core.init(dict(
    loads=json.loads, dumps=json.dumps, warn=warnings.warn,
    pending=PendingDeprecationWarning, number=Number, slice=slice,
    int=int, float=float, abs=abs, ceil=math.ceil, floor=math.floor,
    sorted=sorted, max=max, min=min, sum=sum,
    parse_error=exceptions.ParseError,
    incomplete=exceptions.IncompleteExpressionError,
    lexer_error=exceptions.LexerError,
    empty=exceptions.EmptyExpressionError,
    arity=exceptions.ArityError,
    variadic=exceptions.VariadictArityError,
    type_error=exceptions.JMESPathTypeError,
    unknown=exceptions.UnknownFunctionError,
    parsed_result=parser.ParsedResult,
    expression=visitor._Expression,
    interpreter=visitor.TreeInterpreter,
    functions=functions.Functions,
))
