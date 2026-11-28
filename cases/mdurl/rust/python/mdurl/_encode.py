from mdurl._core import encode

ENCODE_DEFAULT_CHARS = ";/?:@&=+$,-_.!~*'()#"
ENCODE_COMPONENT_CHARS = "-_.!~*'()"

__all__ = ("ENCODE_COMPONENT_CHARS", "ENCODE_DEFAULT_CHARS", "encode")
