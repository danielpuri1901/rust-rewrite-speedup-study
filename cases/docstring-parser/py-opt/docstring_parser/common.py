"""Common methods for parsing."""

import enum
import inspect
import re
import typing as T

PARAM_KEYWORDS = {
    "param",
    "parameter",
    "arg",
    "argument",
    "attribute",
    "key",
    "keyword",
}
RAISES_KEYWORDS = {"raises", "raise", "except", "exception"}
DEPRECATION_KEYWORDS = {"deprecation", "deprecated"}
RETURNS_KEYWORDS = {"return", "returns"}
YIELDS_KEYWORDS = {"yield", "yields"}
EXAMPLES_KEYWORDS = {"example", "examples"}


_INDENT_RE = re.compile(r"\n( *)[^ \n]")
_ZERO_INDENT_RE = re.compile(r"\n[^ \n]")


def _fast_cleandoc(doc: str) -> str:
    """Same result as ``inspect.cleandoc`` on Python 3.13+."""
    if "\t" in doc:
        doc = doc.expandtabs()
    newline = doc.find("\n")
    if newline < 0:
        return doc.lstrip(" ")
    if doc.find("\n", newline + 1) < 0:
        # Two lines: the second loses its indent unless it is all spaces.
        first = doc[:newline].lstrip(" ")
        second = doc[newline + 1 :]
        if not second:
            return first
        second = second.lstrip(" ") or second
        return first + "\n" + second if first else second
    if len(doc) > 400 and _ZERO_INDENT_RE.search(doc) is not None:
        # A line after the first has text at column 0: no margin.
        return doc.lstrip(" ").strip("\n")
    indents = _INDENT_RE.findall(doc)
    if indents:
        margin = len(min(indents))
        if margin:
            if " \n" in doc or doc[-1] == " ":
                lines = doc.split("\n")
                doc = "\n".join(
                    [lines[0]] + [line[margin:] for line in lines[1:]]
                )
            else:
                doc = doc.replace("\n" + " " * margin, "\n")
    return doc.lstrip(" ").strip("\n")


# Use the fast version only where it matches this interpreter's cleandoc
# (3.13 strips only spaces; older versions strip all whitespace).
_cleandoc = (
    _fast_cleandoc
    if inspect.cleandoc(" \x0c\n \x0c") == "\x0c\n\x0c"
    else inspect.cleandoc
)


_TITLE = r"(?:\w|[ -])+"
_GOOGLE_ALT = r"\(" + _TITLE + r"\)"
# Patterns built by the Google and Numpydoc parsers from plain titles.
# Their matches start at line starts and never start where one ends.
_SAFE_TITLES_RES = (
    re.compile(
        r"\^\((?:" + _GOOGLE_ALT + r"\|)*" + _GOOGLE_ALT
        + r"\):?\[ \t\r\x0c\x0b\]\*\$"
    ),
    re.compile(
        r"(?:\^\(" + _TITLE + r"\)\\s\*\?\\n-*\\s\*\$"
        + r"|\^\\\.\\\.\\s\*\(" + _TITLE + r"\)\\s\*::)"
        + r"(?:\|(?:\^\(" + _TITLE + r"\)\\s\*\?\\n-*\\s\*\$"
        + r"|\^\\\.\\\.\\s\*\(" + _TITLE + r"\)\\s\*::))*"
    ),
)
_AUX = {}  # type: T.Dict[str, T.Any]


def _titles_aux(regex: T.Any) -> T.Any:
    """Return ``(regex, aux)`` for ``_line_matches``, or None if unsafe."""
    pattern = regex.pattern
    try:
        aux = _AUX[pattern]
    except KeyError:
        aux = None
        if regex.flags == re.M | re.U and any(
            r.fullmatch(pattern) for r in _SAFE_TITLES_RES
        ):
            first = set(re.findall(r"\(([\w -])", pattern))
            if "^\\.\\." in pattern:
                first.add(".")
            first_class = "".join(re.escape(c) for c in sorted(first))
            aux = re.compile(
                "\n(?=[" + first_class + "])(?:" + pattern + ")", re.M
            )
        if len(_AUX) > 200:
            _AUX.clear()
        _AUX[pattern] = aux
    return None if aux is None else (regex, aux)


def _line_matches(regex: T.Any, aux: T.Any, text: str, pos: int = 0) -> list:
    """List ``(start, end, match)`` of ``regex.finditer(text, pos)``.

    Valid only when every match of ``regex`` starts at a line start and no
    match can start where another one ends. ``aux`` is ``regex`` with a
    leading newline, which the regex engine finds quickly.
    """
    out = []
    if pos == 0 or text[pos - 1] == "\n":
        m = regex.match(text, pos)
        if m is not None:
            pos = m.end()
            out.append((m.start(), pos, m))
    out.extend([(a.start() + 1, a.end(), a) for a in aux.finditer(text, pos)])
    return out


class ParseError(RuntimeError):
    """Base class for all parsing related errors."""


class DocstringStyle(enum.Enum):
    """Docstring style."""

    REST = 1
    GOOGLE = 2
    NUMPYDOC = 3
    EPYDOC = 4
    AUTO = 255


class RenderingStyle(enum.Enum):
    """Rendering style when unparsing parsed docstrings."""

    COMPACT = 1
    CLEAN = 2
    EXPANDED = 3


class DocstringMeta:
    """Docstring meta information.

    Symbolizes lines in form of

        :param arg: description
        :raises ValueError: if something happens
    """

    def __init__(
        self, args: T.List[str], description: T.Optional[str]
    ) -> None:
        """Initialize self.

        :param args: list of arguments. The exact content of this variable is
            dependent on the kind of docstring; it's used to distinguish
            between custom docstring meta information items.
        :param description: associated docstring description.
        """
        self.args = args
        self.description = description


class DocstringParam(DocstringMeta):
    """DocstringMeta symbolizing :param metadata."""

    def __init__(
        self,
        args: T.List[str],
        description: T.Optional[str],
        arg_name: str,
        type_name: T.Optional[str],
        is_optional: T.Optional[bool],
        default: T.Optional[str],
    ) -> None:
        """Initialize self."""
        self.args = args
        self.description = description
        self.arg_name = arg_name
        self.type_name = type_name
        self.is_optional = is_optional
        self.default = default


class DocstringReturns(DocstringMeta):
    """DocstringMeta symbolizing :returns or :yields metadata."""

    def __init__(
        self,
        args: T.List[str],
        description: T.Optional[str],
        type_name: T.Optional[str],
        is_generator: bool,
        return_name: T.Optional[str] = None,
    ) -> None:
        """Initialize self."""
        self.args = args
        self.description = description
        self.type_name = type_name
        self.is_generator = is_generator
        self.return_name = return_name


class DocstringRaises(DocstringMeta):
    """DocstringMeta symbolizing :raises metadata."""

    def __init__(
        self,
        args: T.List[str],
        description: T.Optional[str],
        type_name: T.Optional[str],
    ) -> None:
        """Initialize self."""
        self.args = args
        self.description = description
        self.type_name = type_name


class DocstringDeprecated(DocstringMeta):
    """DocstringMeta symbolizing deprecation metadata."""

    def __init__(
        self,
        args: T.List[str],
        description: T.Optional[str],
        version: T.Optional[str],
    ) -> None:
        """Initialize self."""
        self.args = args
        self.description = description
        self.version = version


class DocstringExample(DocstringMeta):
    """DocstringMeta symbolizing example metadata."""

    def __init__(
        self,
        args: T.List[str],
        snippet: T.Optional[str],
        description: T.Optional[str],
    ) -> None:
        """Initialize self."""
        self.args = args
        self.description = description
        self.snippet = snippet


class Docstring:
    """Docstring object representation."""

    def __init__(
        self,
        style=None,  # type: T.Optional[DocstringStyle]
    ) -> None:
        """Initialize self."""
        self.short_description = None  # type: T.Optional[str]
        self.long_description = None  # type: T.Optional[str]
        self.blank_after_short_description = False
        self.blank_after_long_description = False
        self.meta = []  # type: T.List[DocstringMeta]
        self.style = style  # type: T.Optional[DocstringStyle]

    @property
    def description(self) -> T.Optional[str]:
        """Return the full description of the function

        Returns None if the docstring did not include any description
        """
        ret = []
        if self.short_description:
            ret.append(self.short_description)
            if self.blank_after_short_description:
                ret.append("")
        if self.long_description:
            ret.append(self.long_description)

        if not ret:
            return None

        return "\n".join(ret)

    @property
    def params(self) -> T.List[DocstringParam]:
        """Return a list of information on function params."""
        return [item for item in self.meta if isinstance(item, DocstringParam)]

    @property
    def raises(self) -> T.List[DocstringRaises]:
        """Return a list of information on the exceptions that the function
        may raise.
        """
        return [
            item for item in self.meta if isinstance(item, DocstringRaises)
        ]

    @property
    def returns(self) -> T.Optional[DocstringReturns]:
        """Return a single information on function return.

        Takes the first return information.
        """
        for item in self.meta:
            if isinstance(item, DocstringReturns):
                return item
        return None

    @property
    def many_returns(self) -> T.List[DocstringReturns]:
        """Return a list of information on function return."""
        return [
            item for item in self.meta if isinstance(item, DocstringReturns)
        ]

    @property
    def deprecation(self) -> T.Optional[DocstringDeprecated]:
        """Return a single information on function deprecation notes."""
        for item in self.meta:
            if isinstance(item, DocstringDeprecated):
                return item
        return None

    @property
    def examples(self) -> T.List[DocstringExample]:
        """Return a list of information on function examples."""
        return [
            item for item in self.meta if isinstance(item, DocstringExample)
        ]
