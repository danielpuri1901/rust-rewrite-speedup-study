from mdurl._core import parse as url_parse
from mdurl._url import URL  # noqa: F401  (importing it registers URL with the extension)

__all__ = ("url_parse",)
