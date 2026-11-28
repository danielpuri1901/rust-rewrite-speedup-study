"""ReST-style docstring parsing."""

import typing as T

from . import _core
from .common import _RS, _call, Docstring, RenderingStyle



def parse(text: T.Optional[str]) -> Docstring:
    """Parse the ReST-style docstring into its components.

    :returns: parsed docstring
    """
    return _call(_core.rest_parse, text or None)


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
    return _call(_core.rest_compose, docstring, _RS.get(rendering_style, 0), indent)
