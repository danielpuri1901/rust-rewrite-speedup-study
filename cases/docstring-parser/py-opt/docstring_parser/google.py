"""Google-style docstring parsing."""

import inspect
import operator
import re
import typing as T
from collections import OrderedDict, namedtuple
from enum import IntEnum

from .common import (
    EXAMPLES_KEYWORDS,
    PARAM_KEYWORDS,
    RAISES_KEYWORDS,
    RETURNS_KEYWORDS,
    YIELDS_KEYWORDS,
    Docstring,
    DocstringExample,
    DocstringMeta,
    DocstringParam,
    DocstringRaises,
    DocstringReturns,
    DocstringStyle,
    ParseError,
    RenderingStyle,
    _cleandoc,
    _titles_aux,
    _line_matches,
)


class SectionType(IntEnum):
    """Types of sections."""

    SINGULAR = 0
    """For sections like examples."""

    MULTIPLE = 1
    """For sections like params."""

    SINGULAR_OR_MULTIPLE = 2
    """For sections like returns or yields."""


class Section(namedtuple("SectionBase", "title key type")):
    """A docstring section."""


GOOGLE_TYPED_ARG_REGEX = re.compile(r"\s*(.+?)\s*\(\s*(.*[^\s]+)\s*\)")
GOOGLE_ARG_DESC_REGEX = re.compile(r".*\. Defaults to (.+)\.")
MULTIPLE_PATTERN = re.compile(r"(\s*[^:\s]+:)|([^:]*\]:.*)")

DEFAULT_SECTIONS = [
    Section("Arguments", "param", SectionType.MULTIPLE),
    Section("Args", "param", SectionType.MULTIPLE),
    Section("Parameters", "param", SectionType.MULTIPLE),
    Section("Params", "param", SectionType.MULTIPLE),
    Section("Raises", "raises", SectionType.MULTIPLE),
    Section("Exceptions", "raises", SectionType.MULTIPLE),
    Section("Except", "raises", SectionType.MULTIPLE),
    Section("Attributes", "attribute", SectionType.MULTIPLE),
    Section("Example", "examples", SectionType.SINGULAR),
    Section("Examples", "examples", SectionType.SINGULAR),
    Section("Returns", "returns", SectionType.SINGULAR_OR_MULTIPLE),
    Section("Yields", "yields", SectionType.SINGULAR_OR_MULTIPLE),
]


_UNKNOWN_META_RE = re.compile(r"\n\S")
_SINGULAR_TYPES = [SectionType.SINGULAR, SectionType.SINGULAR_OR_MULTIPLE]
_GOOGLE = DocstringStyle.GOOGLE
# Compiled item-split regexes by indent, like the re module's own cache.
_ITEM_RES = {}  # type: T.Dict[str, T.Tuple[T.Any, T.Any]]
_INDENT_RE = re.compile(r"^\s*")


def _typed_arg(before: str) -> T.Optional[T.Tuple[str, str]]:
    """Return the groups of GOOGLE_TYPED_ARG_REGEX.match(before) or None."""
    if "(" not in before:
        return None
    paren = before.find("(")
    if (
        paren > 0
        and before[-1] == ")"
        and "\n" not in before
        and not before[0].isspace()
        and before.count("(") == 1
        and before.count(")") == 1
    ):
        # One pair of parentheses at the end of a single line: the regex
        # takes the stripped text before and inside them.
        type_name = before[paren + 1 : -1].strip()
        if not type_name:
            return None
        return before[:paren].rstrip(), type_name
    match = GOOGLE_TYPED_ARG_REGEX.match(before)
    if match:
        return match.group(1, 2)
    return None


def _multi_meta(key: str, text: str) -> DocstringMeta:
    # Split spec and description
    before, colon, desc = text.partition(":")
    if not colon:
        raise ParseError(f"Expected a colon in {text!r}.")

    if "\n" not in text:
        if desc and desc[0] == " ":
            desc = desc[1:]
    else:
        if before and "\n" in before:
            # If there is a newline in the first line, clean it up
            first_line, rest = before.split("\n", 1)
            before = first_line + _cleandoc(rest)

        if desc:
            if desc[0] == " ":
                desc = desc[1:]
            if "\n" in desc:
                first_line, rest = desc.split("\n", 1)
                desc = first_line + "\n" + _cleandoc(rest)
            desc = desc.strip("\n")

    if key in PARAM_KEYWORDS:
        paren = before.find("(")
        if paren < 0:
            names = None
        elif (
            paren > 0
            and before.find(")") == len(before) - 1
            and before.find("(", paren + 1) < 0
            and "\n" not in before
            and not before[0].isspace()
        ):
            # Same fast path as in _typed_arg.
            type_name = before[paren + 1 : -1].strip()
            names = (before[:paren].rstrip(), type_name) if type_name else None
        else:
            names = _typed_arg(before)
        if names is not None:
            arg_name, type_name = names
            if type_name.endswith(", optional"):
                is_optional = True
                type_name = type_name[:-10]
            elif type_name.endswith("?"):
                is_optional = True
                type_name = type_name[:-1]
            else:
                is_optional = False
        else:
            arg_name, type_name = before, None
            is_optional = None

        match = (
            GOOGLE_ARG_DESC_REGEX.match(desc)
            if ". Defaults to " in desc
            else None
        )

        return DocstringParam(
            [key, before],
            desc,
            arg_name,
            type_name,
            is_optional,
            match.group(1) if match else None,
        )
    if key in RETURNS_KEYWORDS or key in YIELDS_KEYWORDS:
        return DocstringReturns(
            [key, before], desc, before, key in YIELDS_KEYWORDS
        )
    if key in RAISES_KEYWORDS:
        return DocstringRaises([key, before], desc, before)
    return DocstringMeta([key, before], desc)


class GoogleParser:
    """Parser for Google-style docstrings."""

    def __init__(
        self, sections: T.Optional[T.List[Section]] = None, title_colon=True
    ):
        """Setup sections.

        :param sections: Recognized sections or None to defaults.
        :param title_colon: require colon after section title.
        """
        if not sections:
            sections = DEFAULT_SECTIONS
        self.sections = {s.title: s for s in sections}
        self.title_colon = title_colon
        self._setup()

    def _setup(self):
        if self.title_colon:
            colon = ":"
        else:
            colon = ""
        self.titles_re = re.compile(
            "^("
            + "|".join([f"({t})" for t in self.sections])
            + ")"
            + colon
            + "[ \t\r\f\v]*$",
            flags=re.M,
        )
        self._titles_aux = _titles_aux(self.titles_re)

    def _build_meta(self, text: str, title: str) -> DocstringMeta:
        """Build docstring element.

        :param text: docstring element text
        :param title: title of section containing element
        :return:
        """

        section = self.sections[title]

        if (
            section.type == SectionType.SINGULAR_OR_MULTIPLE
            and not MULTIPLE_PATTERN.match(text)
        ) or section.type == SectionType.SINGULAR:
            return self._build_single_meta(section, text)

        return _multi_meta(section.key, text)

    @staticmethod
    def _build_single_meta(section: Section, desc: str) -> DocstringMeta:
        if section.key in RETURNS_KEYWORDS or section.key in YIELDS_KEYWORDS:
            return DocstringReturns(
                args=[section.key],
                description=desc,
                type_name=None,
                is_generator=section.key in YIELDS_KEYWORDS,
            )
        if section.key in RAISES_KEYWORDS:
            return DocstringRaises(
                args=[section.key], description=desc, type_name=None
            )
        if section.key in EXAMPLES_KEYWORDS:
            return DocstringExample(
                args=[section.key], snippet=None, description=desc
            )
        if section.key in PARAM_KEYWORDS:
            raise ParseError("Expected paramenter name.")
        return DocstringMeta(args=[section.key], description=desc)

    @staticmethod
    def _build_multi_meta(
        section: Section, before: str, desc: str
    ) -> DocstringMeta:
        if section.key in PARAM_KEYWORDS:
            match = (
                GOOGLE_TYPED_ARG_REGEX.match(before) if "(" in before else None
            )
            if match:
                arg_name, type_name = match.group(1, 2)
                if type_name.endswith(", optional"):
                    is_optional = True
                    type_name = type_name[:-10]
                elif type_name.endswith("?"):
                    is_optional = True
                    type_name = type_name[:-1]
                else:
                    is_optional = False
            else:
                arg_name, type_name = before, None
                is_optional = None

            match = (
                GOOGLE_ARG_DESC_REGEX.match(desc)
                if ". Defaults to " in desc
                else None
            )
            default = match.group(1) if match else None

            return DocstringParam(
                args=[section.key, before],
                description=desc,
                arg_name=arg_name,
                type_name=type_name,
                is_optional=is_optional,
                default=default,
            )
        if section.key in RETURNS_KEYWORDS or section.key in YIELDS_KEYWORDS:
            return DocstringReturns(
                args=[section.key, before],
                description=desc,
                type_name=before,
                is_generator=section.key in YIELDS_KEYWORDS,
            )
        if section.key in RAISES_KEYWORDS:
            return DocstringRaises(
                args=[section.key, before], description=desc, type_name=before
            )
        return DocstringMeta(args=[section.key, before], description=desc)

    def add_section(self, section: Section):
        """Add or replace a section.

        :param section: The new section.
        """

        self.sections[section.title] = section
        self._setup()

    def parse(self, text: T.Optional[str]) -> Docstring:
        """Parse the Google-style docstring into its components.

        :returns: parsed docstring
        """
        ret = Docstring(style=_GOOGLE)
        if not text:
            return ret

        # Clean according to PEP-0257
        text = _cleandoc(text)

        # Find first title and split on its position
        titles_re = self.titles_re
        aux = getattr(self, "_titles_aux", None)
        if aux is not None and aux[0] is titles_re:
            # All matches start at line starts: find them on the whole text.
            matches = _line_matches(titles_re, aux[1], text)
            meta_chunk = text
            if matches:
                desc_chunk = text[: matches[0][0]]
            else:
                desc_chunk = text
        else:
            match = titles_re.search(text)
            if match:
                desc_chunk = text[: match.start()]
                meta_chunk = text[match.start() :]
            else:
                desc_chunk = text
                meta_chunk = ""
            matches = [
                (m.start(), m.end(), m) for m in titles_re.finditer(meta_chunk)
            ]

        # Break description into short and long parts
        parts = desc_chunk.split("\n", 1)
        ret.short_description = parts[0] or None
        if len(parts) > 1:
            long_desc_chunk = parts[1] or ""
            ret.blank_after_short_description = long_desc_chunk.startswith(
                "\n"
            )
            ret.blank_after_long_description = long_desc_chunk.endswith("\n\n")
            ret.long_description = long_desc_chunk.strip() or None

        # Split by sections determined by titles
        if not matches:
            return ret

        sections = self.sections
        chunks = {}
        ends = [m[0] for m in matches[1:]]
        ends.append(len(meta_chunk))
        for (_, m_end, m), end in zip(matches, ends):
            title = m.group(1)
            if title not in sections:
                continue

            # Clear Any Unknown Meta
            # Ref: https://github.com/rr-/docstring_parser/issues/29
            meta_details = meta_chunk[m_end:end]
            unknown_meta = _UNKNOWN_META_RE.search(meta_details)
            if unknown_meta is not None:
                meta_details = meta_details[: unknown_meta.start()]

            chunks[title] = meta_details.strip("\n")
        if not chunks:
            return ret

        # Add elements from each chunk
        meta = ret.meta
        for title, chunk in chunks.items():
            # Determine indent
            indent = _INDENT_RE.search(chunk).group()
            section = sections[title]

            # Check for singular elements
            if section.type in _SINGULAR_TYPES:
                part = _cleandoc(chunk)
                meta.append(self._build_meta(part, title))
                continue

            # Split based on lines which have exactly that indent
            try:
                item_res = _ITEM_RES[indent]
            except KeyError:
                item_res = (
                    re.compile("^" + indent + r"(?=\S)", re.M),
                    re.compile("\n" + indent + r"(?=\S)", re.M),
                )
                if len(_ITEM_RES) > 100:
                    _ITEM_RES.clear()
                _ITEM_RES[indent] = item_res
            key = section.key
            if "\n" not in indent:
                # The chunk starts with the indent; it has an item unless it
                # is all whitespace. Items end at a newline before the indent.
                if len(indent) == len(chunk):
                    raise ParseError(
                        f'No specification for "{title}": "{chunk}"'
                    )
                pieces = item_res[1].split(chunk)
                pieces[0] = pieces[0][len(indent) :]
                meta.extend(
                    [_multi_meta(key, piece.strip("\n")) for piece in pieces]
                )
                continue
            c_matches = _line_matches(item_res[0], item_res[1], chunk)
            if not c_matches:
                raise ParseError(f'No specification for "{title}": "{chunk}"')
            starts = [c[1] for c in c_matches]
            c_ends = [c[0] for c in c_matches[1:]]
            c_ends.append(len(chunk))
            meta.extend(
                [
                    _multi_meta(key, chunk[start:end].strip("\n"))
                    for start, end in zip(starts, c_ends)
                ]
            )

        return ret


# [parser, copy of DEFAULT_SECTIONS] for the module-level parse. Parsing does
# not change a parser, so one built from equal sections gives equal results.
_DEFAULT_PARSER = []  # type: T.List[T.Any]
_INIT = GoogleParser.__init__
_SETUP = GoogleParser._setup


def parse(text: T.Optional[str]) -> Docstring:
    """Parse the Google-style docstring into its components.

    :returns: parsed docstring
    """
    if _DEFAULT_PARSER:
        parser, sections = _DEFAULT_PARSER
        if not (
            type(parser) is GoogleParser
            and GoogleParser.__init__ is _INIT
            and GoogleParser._setup is _SETUP
            and len(DEFAULT_SECTIONS) == len(sections)
            and all(map(operator.is_, DEFAULT_SECTIONS, sections))
        ):
            parser = None
    else:
        parser = None
    if parser is None:
        parser = GoogleParser()
        _DEFAULT_PARSER[:] = [parser, list(DEFAULT_SECTIONS)]
    return parser.parse(text)


def compose(
    docstring: Docstring,
    rendering_style: RenderingStyle = RenderingStyle.COMPACT,
    indent: str = "    ",
) -> str:
    """Render a parsed docstring into docstring text.

    :param docstring: parsed docstring representation
    :param rendering_style: the style to render docstrings
    :param indent: the characters used as indentation in the docstring string
    :returns: docstring text
    """

    def process_one(
        one: T.Union[DocstringParam, DocstringReturns, DocstringRaises],
    ):
        head = ""

        if isinstance(one, DocstringParam):
            head += one.arg_name or ""
        elif isinstance(one, DocstringReturns):
            head += one.return_name or ""

        if isinstance(one, DocstringParam) and one.is_optional:
            optional = (
                "?"
                if rendering_style == RenderingStyle.COMPACT
                else ", optional"
            )
        else:
            optional = ""

        if one.type_name and head:
            head += f" ({one.type_name}{optional}):"
        elif one.type_name:
            head += f"{one.type_name}{optional}:"
        else:
            head += ":"
        head = indent + head

        if one.description and rendering_style == RenderingStyle.EXPANDED:
            body = f"\n{indent}{indent}".join(
                [head] + one.description.splitlines()
            )
            parts.append(body)
        elif one.description:
            (first, *rest) = one.description.splitlines()
            body = f"\n{indent}{indent}".join([head + " " + first] + rest)
            parts.append(body)
        else:
            parts.append(head)

    def process_sect(name: str, args: T.List[T.Any]):
        if args:
            parts.append(name)
            for arg in args:
                process_one(arg)
            parts.append("")

    parts: T.List[str] = []
    if docstring.short_description:
        parts.append(docstring.short_description)
    if docstring.blank_after_short_description:
        parts.append("")

    if docstring.long_description:
        parts.append(docstring.long_description)
    if docstring.blank_after_long_description:
        parts.append("")

    process_sect(
        "Args:", [p for p in docstring.params or [] if p.args[0] == "param"]
    )

    process_sect(
        "Attributes:",
        [p for p in docstring.params or [] if p.args[0] == "attribute"],
    )

    process_sect(
        "Returns:",
        [p for p in docstring.many_returns or [] if not p.is_generator],
    )

    process_sect(
        "Yields:", [p for p in docstring.many_returns or [] if p.is_generator]
    )

    process_sect("Raises:", docstring.raises or [])

    if docstring.returns and not docstring.many_returns:
        ret = docstring.returns
        parts.append("Yields:" if ret else "Returns:")
        parts.append("-" * len(parts[-1]))
        process_one(ret)

    for meta in docstring.meta:
        if isinstance(
            meta, (DocstringParam, DocstringReturns, DocstringRaises)
        ):
            continue  # Already handled
        parts.append(meta.args[0].replace("_", "").title() + ":")
        if meta.description:
            lines = [indent + l for l in meta.description.splitlines()]
            parts.append("\n".join(lines))
        parts.append("")

    while parts and not parts[-1]:
        parts.pop()

    return "\n".join(parts)
