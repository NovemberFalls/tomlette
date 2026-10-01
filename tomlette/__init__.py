"""tomlette — a TOML 1.0.0 parser (stdlib only, no tomllib/tomli)."""

from __future__ import annotations

from ._parser import TOMLDecodeError, _Parser, _index_to_line_col

# _index_to_line_col is part of the internal API used for error positions
__all__ = ["loads", "load", "TOMLDecodeError"]


def load(fp) -> dict:
    """Parse TOML from a binary file object and return a dict.

    Reads all bytes, decodes strict UTF-8, and delegates to the internal
    parser.  Invalid UTF-8, surrogate code points, and BOM in non-start
    position all raise :class:`TOMLDecodeError` with a real (line, col).

    Raises:
        TOMLDecodeError: When the input is invalid UTF-8 or contains a
            forbidden BOM / surrogate.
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

        # Check for BOM anywhere in the text (after stripping initial BOM)
        if cp == 0xFEFF:
            line, col = _index_to_line_col(text, i)
            raise TOMLDecodeError("BOM not allowed", line, col)

    return _Parser(text).parse()


def loads(s: str) -> dict:
    """Parse a TOML string and return a dict.

    Raises:
        TOMLDecodeError: When the input is invalid TOML.
    """
    return _Parser(s).parse()
