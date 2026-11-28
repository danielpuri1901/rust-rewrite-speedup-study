"""Google-style docstring parsing."""

import inspect
import re
import typing as T
from collections import namedtuple
from enum import IntEnum

from . import _core
from .common import (
    Docstring,
    DocstringParam,
    DocstringRaises,
    DocstringReturns,
    RenderingStyle,
    _RS,
    _call,
    _snap,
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
            + "|".join(f"({t})" for t in self.sections)
            + ")"
            + colon
            + "[ \t\r\f\v]*$",
            flags=re.M,
        )
        self._colon = bool(colon)
        self._fast = _snap(self.sections, self.sections)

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
        if not text or self._fast == self.sections:
            return _call(
                _core.google_parse, text or None, _spec(self.sections), self._colon
            )
        text = inspect.cleandoc(text)
        match = self.titles_re.search(text)
        start = match.start() if match else len(text)
        meta = text[start:]
        found = list(self.titles_re.finditer(meta))
        chunks = {}
        for match, nxt in zip(found, found[1:] + [None]):
            title = match.group(1)
            if title in self.sections:
                det = meta[match.end() : nxt.start() if nxt else None]
                unknown = re.search(r"\n\S", det)
                chunks[title] = det[: unknown.start() if unknown else None]
        return _call(
            _core.google_finish,
            text[:start],
            [
                (t, self.sections[t].key, int(self.sections[t].type), c.strip("\n"))
                for t, c in chunks.items()
            ],
        )


def _spec(sections):
    return [(t, s.key, int(s.type)) for t, s in sections.items()]


def parse(text: T.Optional[str]) -> Docstring:
    """Parse the Google-style docstring into its components.

    :returns: parsed docstring
    """
    if DEFAULT_SECTIONS != _DEFAULT[0]:
        return GoogleParser().parse(text)
    return _call(_core.google_parse, text or None, _DEFAULT[1], True)


_DEFAULT = (
    list(DEFAULT_SECTIONS),
    _spec({s.title: s for s in DEFAULT_SECTIONS}),
)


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
    return _call(_core.google_compose, docstring, _RS.get(rendering_style, 0), indent)
