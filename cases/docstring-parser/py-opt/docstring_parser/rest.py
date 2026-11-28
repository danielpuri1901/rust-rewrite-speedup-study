"""ReST-style docstring parsing."""

import inspect
import re
import typing as T

from .common import (
    DEPRECATION_KEYWORDS,
    PARAM_KEYWORDS,
    RAISES_KEYWORDS,
    RETURNS_KEYWORDS,
    YIELDS_KEYWORDS,
    Docstring,
    DocstringDeprecated,
    DocstringMeta,
    DocstringParam,
    DocstringRaises,
    DocstringReturns,
    DocstringStyle,
    ParseError,
    RenderingStyle,
    _cleandoc,
)

_REST = DocstringStyle.REST
_CLEAN = RenderingStyle.CLEAN
_EXPANDED = RenderingStyle.EXPANDED
_DEFAULTS_RE = re.compile(r".*defaults to (.+)", flags=re.DOTALL)
_DEPRECATION_RE = re.compile(
    r"^(?P<version>v?((?:\d+)(?:\.[0-9a-z\.]+))) (?P<desc>.+)", flags=re.I
)


def _build_meta(args: T.List[str], desc: str) -> DocstringMeta:
    key = args[0]

    if key in PARAM_KEYWORDS:
        if len(args) == 3:
            key, type_name, arg_name = args
            if type_name.endswith("?"):
                is_optional = True
                type_name = type_name[:-1]
            else:
                is_optional = False
        elif len(args) == 2:
            key, arg_name = args
            type_name = None
            is_optional = None
        else:
            raise ParseError(
                f"Expected one or two arguments for a {key} keyword."
            )

        match = _DEFAULTS_RE.match(desc) if "defaults to " in desc else None
        default = match.group(1).rstrip(".") if match else None

        return DocstringParam(
            args=args,
            description=desc,
            arg_name=arg_name,
            type_name=type_name,
            is_optional=is_optional,
            default=default,
        )

    if key in RETURNS_KEYWORDS or key in YIELDS_KEYWORDS:
        if len(args) == 2:
            type_name = args[1]
        elif len(args) == 1:
            type_name = None
        else:
            raise ParseError(
                f"Expected one or no arguments for a {key} keyword."
            )

        return DocstringReturns(
            args=args,
            description=desc,
            type_name=type_name,
            is_generator=key in YIELDS_KEYWORDS,
        )

    if key in DEPRECATION_KEYWORDS:
        match = _DEPRECATION_RE.search(desc)
        return DocstringDeprecated(
            args=args,
            version=match.group("version") if match else None,
            description=match.group("desc") if match else desc,
        )

    if key in RAISES_KEYWORDS:
        if len(args) == 2:
            type_name = args[1]
        elif len(args) == 1:
            type_name = None
        else:
            raise ParseError(
                f"Expected one or no arguments for a {key} keyword."
            )
        return DocstringRaises(
            args=args, description=desc, type_name=type_name
        )

    return DocstringMeta(args=args, description=desc)


def parse(text: T.Optional[str]) -> Docstring:
    """Parse the ReST-style docstring into its components.

    :returns: parsed docstring
    """
    ret = Docstring(style=_REST)
    if not text:
        return ret

    text = _cleandoc(text)
    if text[:1] == ":":
        pos = 0
    else:
        pos = text.find("\n:")
        if pos >= 0:
            pos += 1
    if pos >= 0:
        desc_chunk = text[:pos]
        meta_chunk = text[pos:]
    else:
        desc_chunk = text
        meta_chunk = ""

    parts = desc_chunk.split("\n", 1)
    ret.short_description = parts[0] or None
    if len(parts) > 1:
        long_desc_chunk = parts[1] or ""
        ret.blank_after_short_description = long_desc_chunk.startswith("\n")
        ret.blank_after_long_description = long_desc_chunk.endswith("\n\n")
        ret.long_description = long_desc_chunk.strip() or None

    types = {}
    rtypes = {}
    meta_list = ret.meta
    # Params and returns without a type, filled from :type: and :rtype:.
    untyped = []
    has_returns = False
    if meta_chunk:
        # Chunks start at every line that starts with a colon.
        pieces = meta_chunk[1:].split("\n:")
        last = len(pieces) - 1
        for i, piece in enumerate(pieces):
            args_chunk, colon, desc_chunk = piece.lstrip(":").partition(":")
            if not colon:
                try:
                    args_chunk, desc_chunk = piece.lstrip(":").split(":", 1)
                except ValueError as ex:
                    chunk = ":" + piece + "\n" if i < last else ":" + piece
                    raise ParseError(
                        f'Error parsing meta information near "{chunk}".'
                    ) from ex
            args = args_chunk.split()
            desc = desc_chunk.strip()

            if "\n" in desc:
                first_line, rest = desc.split("\n", 1)
                desc = first_line + "\n" + _cleandoc(rest)

            # Add special handling for :type a: typename
            nargs = len(args)
            if nargs == 2:
                key = args[0]
                if key == "type":
                    types[args[1]] = desc
                    continue
                if key == "rtype":
                    rtypes[args[1]] = desc
                    continue
                if key in PARAM_KEYWORDS:
                    match = (
                        _DEFAULTS_RE.match(desc)
                        if "defaults to " in desc
                        else None
                    )
                    meta = DocstringParam(
                        args,
                        desc,
                        args[1],
                        None,
                        None,
                        match.group(1).rstrip(".") if match else None,
                    )
                    meta_list.append(meta)
                    untyped.append(meta)
                    continue
            elif nargs == 3:
                key, type_name, arg_name = args
                if key in PARAM_KEYWORDS:
                    if type_name.endswith("?"):
                        is_optional = True
                        type_name = type_name[:-1]
                    else:
                        is_optional = False
                    match = (
                        _DEFAULTS_RE.match(desc)
                        if "defaults to " in desc
                        else None
                    )
                    meta = DocstringParam(
                        args,
                        desc,
                        arg_name,
                        type_name,
                        is_optional,
                        match.group(1).rstrip(".") if match else None,
                    )
                    meta_list.append(meta)
                    if not type_name:
                        untyped.append(meta)
                    continue
            elif nargs == 1 and args[0] == "rtype":
                rtypes[None] = desc
                continue
            meta = _build_meta(args, desc)
            meta_list.append(meta)
            if isinstance(meta, DocstringReturns):
                has_returns = True
                if not meta.type_name:
                    untyped.append(meta)
            elif isinstance(meta, DocstringParam) and not meta.type_name:
                untyped.append(meta)

    for meta in untyped:
        if isinstance(meta, DocstringParam):
            meta.type_name = types.get(meta.arg_name)
        else:
            meta.type_name = rtypes.get(meta.return_name)

    if rtypes and not has_returns:
        for return_name, type_name in rtypes.items():
            ret.meta.append(
                DocstringReturns(
                    args=[],
                    type_name=type_name,
                    description=None,
                    is_generator=False,
                    return_name=return_name,
                )
            )

    return ret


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

    clean = rendering_style == _CLEAN
    expanded = rendering_style == _EXPANDED
    one_line = not expanded
    compact = not clean and not expanded
    # A printable text has no line break, so CLEAN renders it like COMPACT.

    def process_desc(desc: T.Optional[str]) -> str:
        if not desc:
            return ""

        if clean:
            (first, *rest) = desc.splitlines()
            if not rest:
                return " " + first
            return "\n".join([" " + first] + [indent + line for line in rest])

        if expanded:
            (first, *rest) = desc.splitlines()
            return "\n".join(
                ["\n" + indent + first] + [indent + line for line in rest]
            )

        return " " + desc

    parts: T.List[str] = []
    append = parts.append
    if docstring.short_description:
        append(docstring.short_description)
    if docstring.blank_after_short_description:
        append("")
    if docstring.long_description:
        append(docstring.long_description)
    if docstring.blank_after_long_description:
        append("")

    for meta in docstring.meta:
        if isinstance(meta, DocstringParam):
            if meta.type_name:
                type_text = (
                    f" {meta.type_name}? "
                    if meta.is_optional
                    else f" {meta.type_name} "
                )
            else:
                type_text = " "
            if expanded:
                text = f":param {meta.arg_name}:"
                text += process_desc(meta.description)
                append(text)
                if type_text[:-1]:
                    append(f":type {meta.arg_name}:{type_text[:-1]}")
            else:
                desc = meta.description
                append(
                    f":param{type_text}{meta.arg_name}:"
                    + (
                        " " + desc
                        if desc
                        and one_line
                        and (compact or desc.isprintable())
                        else process_desc(desc)
                    )
                )
        elif isinstance(meta, DocstringReturns):
            type_text = f" {meta.type_name}" if meta.type_name else ""
            key = "yields" if meta.is_generator else "returns"

            if expanded:
                if meta.description:
                    text = f":{key}:"
                    text += process_desc(meta.description)
                    append(text)
                if type_text:
                    append(f":rtype:{type_text}")
            else:
                desc = meta.description
                append(
                    f":{key}{type_text}:"
                    + (
                        " " + desc
                        if desc
                        and one_line
                        and (compact or desc.isprintable())
                        else process_desc(desc)
                    )
                )
        elif isinstance(meta, DocstringRaises):
            type_text = f" {meta.type_name} " if meta.type_name else ""
            desc = meta.description
            append(
                f":raises{type_text}:"
                + (
                        " " + desc
                        if desc
                        and one_line
                        and (compact or desc.isprintable())
                        else process_desc(desc)
                    )
            )
        else:
            desc = meta.description
            append(
                f':{" ".join(meta.args)}:'
                + (
                        " " + desc
                        if desc
                        and one_line
                        and (compact or desc.isprintable())
                        else process_desc(desc)
                    )
            )
    return "\n".join(parts)
