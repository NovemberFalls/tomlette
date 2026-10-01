"""Internal recursive-descent parser for TOML 1.0.0.

Works on a decoded str with an integer cursor.
"""

from __future__ import annotations


class TOMLDecodeError(ValueError):
    """Exception raised when TOML parsing fails.

    Attributes:
        msg: Human-readable error message.
        line: 1-based line number of the error.
        col: 1-based column number (counting Unicode code points) of the error.
    """

    def __init__(self, msg: str, line: int, col: int) -> None:
        super().__init__(f"{msg} (line {line}, column {col})")
        self.msg = msg
        self.line = line
        self.col = col

    def __str__(self) -> str:
        return f"{self.msg} (line {self.line}, column {self.col})"


def _index_to_line_col(text: str, idx: int) -> tuple[int, int]:
    """Convert a 0-based character index to 1-based (line, col).

    Lines are broken by LF (U+000A) or CRLF (U+000D U+000A).
    Bare CR does NOT start a new line.
    Column counts Unicode code points.
    """
    line = 1
    col = 1
    i = 0
    while i < idx:
        ch = text[i]
        if ch == '\r' and i + 1 < len(text) and text[i + 1] == '\n':
            i += 2
            line += 1
            col = 1
        elif ch == '\n':
            i += 1
            line += 1
            col = 1
        else:
            i += 1
            col += 1
    return line, col


class _Parser:
    """Cursor-based recursive-descent parser for a decoded TOML string."""

    # Characters that can start a bare key
    _BARE_KEY_CHARS: frozenset[str] = frozenset(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
    )

    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self._line = 1
        self._col = 1
        self._len = len(text)

    # -- cursor accessors --

    def _at_end(self) -> bool:
        return self.pos >= self._len

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        if idx >= self._len:
            return ""
        return self.text[idx]

    def _advance(self) -> str:
        """Consume and return the current character, advancing the cursor."""
        if self._at_end():
            return ""
        ch = self.text[self.pos]
        self.pos += 1
        if ch == "\n":
            self._line += 1
            self._col = 1
        elif ch == "\r" and self._peek() == "\n":
            # CRLF: advance past the newline as well
            self.pos += 1
            self._line += 1
            self._col = 1
        else:
            self._col += 1
        return ch

    # -- helpers --

    def _error(self, msg: str) -> None:
        """Raise TOMLDecodeError at the current position."""
        raise TOMLDecodeError(msg, self._line, self._col)

    def _skip_ws(self) -> None:
        """Skip space and tab characters."""
        while not self._at_end() and self._peek() in " \t":
            self._advance()

    def _skip_ws_and_newlines(self) -> None:
        """Skip spaces, tabs, and valid newlines (LF, CRLF).

        Stops on bare CR (not consumed) or any other non-whitespace char.
        """
        while not self._at_end():
            ch = self._peek()
            if ch in " \t":
                self._advance()
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._advance()  # CRLF
                else:
                    break  # bare CR – stop (will be an error)
            elif ch == "\n":
                self._advance()
            else:
                break

    def _skip_comment(self) -> None:
        """Skip from '#' to end of line (does NOT consume the line-ending).

        Stops at LF, or at CR when followed by LF (CRLF).
        A bare CR (CR not followed by LF) inside comment content raises
        TOMLDecodeError.  Any other control character (except tab U+0009)
        also raises.
        """
        assert self._peek() == "#"
        self._advance()  # consume '#'
        while not self._at_end():
            ch = self._peek()
            if ch == "\n":
                break
            elif ch == "\r":
                # CRLF: stop at the CR (the line ending; caller consumes it)
                if self._peek(1) == "\n":
                    break
                # Bare CR inside comment content is an error
                raise TOMLDecodeError(
                    "control character not allowed in comment", self._line, self._col
                )
            cp = ord(ch)
            # Control characters forbidden except tab (U+0009)
            if cp <= 0x08 or (0x0B <= cp <= 0x0C) or (0x0E <= cp <= 0x1F) or cp == 0x7F:
                raise TOMLDecodeError(
                    "control character not allowed in comment", self._line, self._col
                )
            self._advance()

    # -- top-level parse --

    def parse(self) -> dict:
        """Parse the document and return a flat dict of key -> value."""
        result: dict = {}
        while not self._at_end():
            self._skip_ws_and_newlines()
            if self._at_end():
                break

            ch = self._peek()
            if ch == "#":
                self._skip_comment()
            elif ch == "\r":
                self._error("bare CR not allowed as line ending")
            elif ch in self._BARE_KEY_CHARS:
                self._parse_key_value(result)
            elif ch in '"\'':
                raise NotImplementedError(
                    "quoted keys not yet implemented"
                )
            else:
                if ch == "[":
                    raise NotImplementedError(
                        "table headers not yet implemented"
                    )
                self._error("unexpected character")

        return result

    # -- key / value --

    def _parse_key(self) -> str:
        """Parse a bare key (no quotes, no dots)."""
        start = self.pos
        while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
            self._advance()
        return self.text[start : self.pos]

    def _parse_key_value(self, result: dict) -> None:
        """Parse *key = value* and store in result.

        After the value, expects end-of-line (LF or CRLF, bare comment, or
        EOF).
        """
        # Record the key's start line/col for R4 (duplicate-key errors).
        key_line = self._line
        key_col = self._col
        key = self._parse_key()
        self._skip_ws()

        # Dotted keys (a '.' after a bare key, with or without whitespace)
        # are unsupported syntax.
        if not self._at_end() and self._peek() == ".":
            raise NotImplementedError(
                "dotted keys not yet implemented"
            )

        if self._at_end() or self._peek() != "=":
            self._error("expected '='")
        self._advance()  # consume '='
        self._skip_ws()

        if self._at_end():
            self._error("missing value")

        value = self._parse_value()

        # Duplicate-key check (CONTRACT §3: never silently accept; R4).
        if key in result:
            raise TOMLDecodeError("duplicate key", key_line, key_col)

        result[key] = value

        # After value: skip trailing whitespace, expect EOL or EOF
        self._skip_ws()
        if not self._at_end():
            ch = self._peek()
            if ch == "#":
                self._skip_comment()
            elif ch == "\n":
                self._advance()  # LF — consume
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._advance()  # CRLF — consume both
                else:
                    self._error("bare CR not allowed")
            else:
                self._error("expected end of line or comment")
        # If at end, we're good (EOF after value is OK)

    # -- value dispatcher --
    # One clearly marked hook per value kind.  Areas are implemented
    # incrementally; each hook raises NotImplementedError until the
    # corresponding area is ready.

    def _parse_value(self):
        """Dispatch to the appropriate value parser.

        Returns the parsed Python value.
        """
        if self._at_end():
            self._error("expected value")

        ch = self._peek()

        # ── booleans (implemented) ───────────────────────────────────
        # Read the full bare word and require an exact match so that
        # inputs like "falsey" or "truer" report the error at the first
        # character of the value (R1), not at the trailing junk.
        if ch == "t":
            word_start = self.pos
            err_line = self._line
            err_col = self._col
            while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
                self._advance()
            word = self.text[word_start : self.pos]
            if word == "true":
                return True
            raise TOMLDecodeError("expected boolean", err_line, err_col)

        if ch == "f":
            word_start = self.pos
            err_line = self._line
            err_col = self._col
            while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
                self._advance()
            word = self.text[word_start : self.pos]
            if word == "false":
                return False
            raise TOMLDecodeError("expected boolean", err_line, err_col)

        # ── inf / nan (NOT YET IMPLEMENTED) ──────────────────────────
        if ch in "in":
            raise NotImplementedError("inf / -inf / nan not yet implemented")

        # ── strings (NOT YET IMPLEMENTED) ────────────────────────────
        if ch in '"\'':
            raise NotImplementedError("strings not yet implemented")

        # ── numbers (NOT YET IMPLEMENTED) ────────────────────────────
        if ch in "0123456789+-":
            raise NotImplementedError("numbers not yet implemented")

        # ── arrays (NOT YET IMPLEMENTED) ─────────────────────────────
        if ch == "[":
            raise NotImplementedError("arrays not yet implemented")

        # ── inline tables (NOT YET IMPLEMENTED) ──────────────────────
        if ch == "{":
            raise NotImplementedError("inline tables not yet implemented")

        # ── unrecognized character (definitely invalid) ──────────────
        self._error("invalid value")
