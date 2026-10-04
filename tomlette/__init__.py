"""tomlette — a TOML 1.0.0 parser written from scratch using only the Python standard library."""

from __future__ import annotations

from ._parser import TOMLDecodeError, _Parser, _index_to_line_col

# _index_to_line_col is part of the internal API used for error positions
from ._json import to_jsonable  # noqa: E402, F401

__all__ = ["loads", "load", "TOMLDecodeError", "to_jsonable"]


def load(fp) -> dict:
    """Parse TOML from a binary file object and return a dict.

    Reads all bytes, decodes strict UTF-8 (rejecting bad UTF-8 and surrogate
    code points with a real (line, col)), and delegates to the internal
    parser.  A single leading UTF-8 BOM (``\xef\xbb\xbf``) is stripped;
    U+FEFF appearing later in the text is allowed (e.g. inside comments).

    Raises:
        TOMLDecodeError: When the input is invalid UTF-8 or contains a
            surrogate code point.
    """
    data = fp.read()

    # Strip UTF-8 BOM if present at start only
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]

    # Strict UTF-8 decode
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        byte_pos = exc.start
        # Decode the valid prefix to get character position
        try:
            prefix = data[:byte_pos].decode("utf-8")
        except UnicodeDecodeError:
            prefix = ""
        line, col = _index_to_line_col(prefix, len(prefix))
        raise TOMLDecodeError("invalid UTF-8 encoding", line, col)

    # Check for surrogate code points
    for i, ch in enumerate(text):
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            line, col = _index_to_line_col(text, i)
            raise TOMLDecodeError(
                "surrogate code point not allowed", line, col
            )

    return _Parser(text).parse()


def loads(s: str) -> dict:
    """Parse a TOML string and return a dict.

    Raises:
        TOMLDecodeError: When the input is invalid TOML.
    """
    return _Parser(s).parse()
