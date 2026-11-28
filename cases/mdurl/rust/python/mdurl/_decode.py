from mdurl._core import decode

DECODE_DEFAULT_CHARS = ";/?:@&=+$,#"
DECODE_COMPONENT_CHARS = ""

__all__ = ("DECODE_COMPONENT_CHARS", "DECODE_DEFAULT_CHARS", "decode")
