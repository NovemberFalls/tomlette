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
                # Quoted key — parse the quoted string as a key,
                # then parse the key=value pair.
                self._parse_quoted_key_value(result)
            else:
                if ch == "[":
                    raise NotImplementedError(
                        "table headers not yet implemented"
                    )
                self._error("unexpected character")

        return result

    def _parse_quoted_key_value(self, result: dict) -> None:
        """Parse a quoted-key = value pair and store in result."""
        # Quoted keys must only be single-line basic or literal strings.
        # Reject multi-line quotes (""" or ''') immediately.
        ch = self._peek()
        if ch == '"':
            if (self.pos + 2 < self._len
                    and self.text[self.pos + 1] == '"'
                    and self.text[self.pos + 2] == '"'):
                self._error(
                    "multi-line strings are not allowed as quoted keys"
                )
        elif ch == "'":
            if (self.pos + 2 < self._len
                    and self.text[self.pos + 1] == "'"
                    and self.text[self.pos + 2] == "'"):
                self._error(
                    "multi-line strings are not allowed as quoted keys"
                )

        # Record key start for duplicate-key check
        key_line = self._line
        key_col = self._col
        # Parse the quoted key as a string value
        key = self._parse_string_value()
        self._skip_ws()
        if self._at_end() or self._peek() != "=":
            self._error("expected '=' after quoted key")
        self._advance()  # consume '='
        self._skip_ws()
        if self._at_end():
            self._error("missing value")

        value = self._parse_value()

        # Duplicate-key check
        if key in result:
            raise TOMLDecodeError("duplicate key", key_line, key_col)
        result[key] = value

        # After value: EOL or EOF
        self._skip_ws()
        if not self._at_end():
            ch = self._peek()
            if ch == "#":
                self._skip_comment()
            elif ch == "\n":
                self._advance()
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._advance()
                    self._advance()
                else:
                    self._error("bare CR not allowed")
            else:
                self._error("expected end of line or comment")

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

    # ── string parsing (IMPLEMENTED) ─────────────────────────────────

    # Valid escape codes in basic / multi-line basic strings
    _BASIC_ESCAPES: dict[str, str] = {
        "b": "\b",
        "t": "\t",
        "n": "\n",
        "f": "\f",
        "r": "\r",
        '"': '"',
        "\\": "\\",
    }

    def _parse_string_value(self):
        """Parse a string value (basic, literal, or multi-line)."""
        ch = self._peek()
        if ch == '"':
            # Check for triple-quote (multi-line basic string)
            if (self.pos + 2 < self._len
                    and self.text[self.pos + 1] == '"'
                    and self.text[self.pos + 2] == '"'):
                self._advance()
                self._advance()
                self._advance()
                return self._parse_multiline_basic_string()
            return self._parse_basic_string()
        else:
            # ch == "'"
            # Check for triple-quote (multi-line literal string)
            if (self.pos + 2 < self._len
                    and self.text[self.pos + 1] == "'"
                    and self.text[self.pos + 2] == "'"):
                self._advance()
                self._advance()
                self._advance()
                return self._parse_multiline_literal_string()
            return self._parse_literal_string()

    def _parse_basic_string(self) -> str:
        """Parse a double-quoted basic string."""
        assert self._peek() == '"'
        self._advance()  # consume opening "
        parts: list[str] = []
        while True:
            if self._at_end():
                self._error("missing closing quote for string")
            ch = self._peek()
            if ch == '"':
                self._advance()  # consume closing "
                return "".join(parts)
            elif ch == '\\':
                parts.append(self._parse_basic_escape())
            elif ch == '\n':
                # Raw newlines not allowed in single-line basic strings
                self._error("raw newline in string")
            else:
                cp = ord(ch)
                # Control characters forbidden (except tab U+0009)
                if self._is_control_char_basic(cp):
                    self._error("control character not allowed in string")
                parts.append(ch)
                self._advance()

    def _is_control_char_basic(self, cp: int) -> bool:
        """Return True if cp is a forbidden control character in a basic string.

        Forbidden: U+0000..U+0008, U+000A..U+001F, U+007F
        Allowed: tab (U+0009)
        """
        if cp <= 0x08:
            return True
        if 0x0A <= cp <= 0x1F:
            return True
        if cp == 0x7F:
            return True
        return False

    def _is_control_char_multiline(self, cp: int) -> bool:
        """Return True if cp is a forbidden control character in a multi-line string.

        In multi-line strings, LF (U+000A) is allowed. Bare CR (U+000D) is not.
        Forbidden: U+0000..U+0008, U+000B, U+000C, U+000E..U+001F, U+007F
        """
        if cp <= 0x08:
            return True
        if cp == 0x0B or cp == 0x0C:
            return True
        if 0x0E <= cp <= 0x1F:
            return True
        if cp == 0x7F:
            return True
        return False

    def _parse_basic_escape(self) -> str:
        """Parse an escape sequence starting after the backslash.

        Returns the resolved escape string.
        """
        assert self._peek() == '\\'
        self._advance()  # consume backslash
        if self._at_end():
            self._error("unexpected end of input after backslash")

        code = self._advance()  # consume escape character

        # Simple escape codes
        if code in self._BASIC_ESCAPES:
            return self._BASIC_ESCAPES[code]

        # Hex escape \uXXXX
        if code == 'u':
            return self._parse_unicode_escape(4)

        # Long hex escape \UXXXXXXXX
        if code == 'U':
            return self._parse_unicode_escape(8)

        # Any other escape is an error in TOML 1.0.0
        self._error(f"unknown escape: \\{code}")

    def _parse_unicode_escape(self, length: int) -> str:
        """Parse a \\u or \\U escape of the given length (4 or 8 hex digits)."""
        hex_start = self.pos - 1  # position of 'u' or 'U' (already consumed)
        hex_chars = ""
        for _ in range(length):
            if self._at_end():
                self._error("unexpected end of input in unicode escape")
            ch = self._peek()
            if ch in "0123456789abcdefABCDEF":
                hex_chars += ch
                self._advance()
            else:
                self._error(f"invalid hex digit in unicode escape: {ch!r}")

        code_point = int(hex_chars, 16)

        # Must be a valid Unicode scalar value (not a surrogate, not > 0x10FFFF)
        if 0xD800 <= code_point <= 0xDFFF:
            self._error(f"surrogate code point U+{code_point:04X} not allowed")
        if code_point > 0x10FFFF:
            self._error(f"code point U+{code_point:08X} above 0x10FFFF not allowed")

        return chr(code_point)

    def _parse_literal_string(self) -> str:
        """Parse a single-quoted literal string."""
        assert self._peek() == "'"
        self._advance()  # consume opening '
        parts: list[str] = []
        while True:
            if self._at_end():
                self._error("missing closing quote for string")
            ch = self._peek()
            if ch == "'":
                self._advance()  # consume closing '
                return "".join(parts)
            elif ch == '\n':
                self._error("raw newline in string")
            else:
                cp = ord(ch)
                # Control characters forbidden (except tab U+0009)
                if cp <= 0x08 or (0x0A <= cp <= 0x1F) or cp == 0x7F:
                    self._error("control character not allowed in string")
                parts.append(ch)
                self._advance()

    def _parse_multiline_basic_string(self) -> str:
        """Parse a triple-quoted multi-line basic string."""
        # Already consumed opening """
        parts: list[str] = []

        # Trim the newline immediately after opening """ in the raw input,
        # before decoding escapes. This must happen on the raw bytes, not
        # after escape decoding (to avoid stripping decoded escape chars).
        if not self._at_end() and self._peek() == '\r' and self._peek(1) == '\n':
            # CRLF — _advance() handles it in one call
            self._advance()
        elif not self._at_end() and self._peek() == '\n':
            self._advance()

        while True:
            if self._at_end():
                self._error("missing closing triple quote for multi-line string")

            ch = self._peek()

            # Check for closing """
            if ch == '"':
                # Count consecutive quotes
                quote_count = 0
                save_pos = self.pos
                save_line = self._line
                save_col = self._col
                while not self._at_end() and self._peek() == '"':
                    quote_count += 1
                    self._advance()

                if quote_count >= 3:
                    # Three or more quotes: this could be the closing delimiter
                    # but we need to handle the quote count correctly.
                    # TOML spec: 3+ consecutive quotes inside the string are
                    # forbidden. So:
                    #   N=3 → closing only (0 quotes content)
                    #   N=4 → 1 quote content + closing
                    #   N=5 → 2 quotes content + closing
                    #   N>=6 → ERROR (3+ quotes inside)
                    if quote_count >= 6:
                        # 3+ consecutive quotes inside the string is an error
                        # Reset to start of quote run and error
                        self.pos = save_pos
                        self._line = save_line
                        self._col = save_col
                        self._error("3 or more consecutive quotes in multi-line string")
                    else:
                        # quote_count is 3, 4, or 5
                        # Save any leading quotes as content
                        leading_quotes = quote_count - 3  # 0, 1, or 2
                        # Add leading quotes to parts
                        for _ in range(leading_quotes):
                            parts.append('"')
                        # The remaining 3 quotes are the closing delimiter
                        return "".join(parts)
                else:
                    # 1 or 2 quotes preserved, reset and continue
                    self.pos = save_pos
                    self._line = save_line
                    self._col = save_col
                    for _ in range(quote_count):
                        parts.append('"')
                        self._advance()
                    continue  # don't advance again at bottom of loop
            elif ch == '\\':
                # Line-ending backslash handling in multi-line basic strings.
                # When the last non-whitespace char on a line is \, trim
                # the \ plus all whitespace/newlines up to the next
                # non-whitespace character or closing delimiter.
                save_pos = self.pos
                save_line = self._line
                save_col = self._col

                # Consume the backslash
                self._advance()  # consume \

                # Consume whitespace (spaces, tabs) but NOT newlines yet
                while not self._at_end() and self._peek() in ' \t':
                    self._advance()

                # Now check for a newline (LF or CRLF)
                # Note: _advance() handles CRLF in a single call
                found_newline = False
                if not self._at_end() and self._peek() == '\n':
                    self._advance()
                    found_newline = True
                elif not self._at_end() and self._peek() == '\r':
                    if self._peek(1) == '\n':
                        self._advance()  # advances past both \r and \n
                        found_newline = True
                    # else: bare CR — not a valid line ending, fall through

                if found_newline:
                    # Consume any further whitespace/newlines after the newline
                    while not self._at_end() and (
                        self._peek() in ' \t'
                        or self._peek() == '\n'
                        or (self._peek() == '\r' and self._peek(1) == '\n')
                    ):
                        if self._peek() == '\r' and self._peek(1) == '\n':
                            self._advance()  # CRLF in one call
                        else:
                            self._advance()
                    # This is a line-ending backslash — success.
                    pass
                else:
                    # No newline after backslash — not a line-ending.
                    # Undo and fall through to normal escape handling.
                    self.pos = save_pos
                    self._line = save_line
                    self._col = save_col
                    parts.append(self._parse_basic_escape())

            else:
                cp = ord(ch)
                # In multi-line basic strings, LF and CRLF are allowed,
                # but bare CR is not. Tab is allowed.
                if ch == '\r':
                    if self._peek(1) == '\n':
                        parts.append('\r\n')
                        self._advance()  # advances past \r\n in one call
                    else:
                        self._error("bare CR not allowed in multi-line string")
                elif self._is_control_char_multiline(cp):
                    self._error("control character not allowed in string")
                else:
                    # Normal character (including LF, tab, printable chars)
                    parts.append(ch)
                    self._advance()

    def _finalize_multiline_basic(self, parts: list[str]) -> str:
        r'''Return the assembled parts joined as the string result.

        Called after consuming the closing delimiter. The trailing one or two
        quote characters (before the closing delimiter) have already been
        added to parts. Leading newline trimming is now done in the parser
        itself before escape decoding.
        '''
        return "".join(parts)

    def _parse_multiline_literal_string(self) -> str:
        """Parse a triple-single-quoted multi-line literal string."""
        # Already consumed opening '''
        parts: list[str] = []

        # Trim the newline immediately after opening ''' in the raw input,
        # before any processing (for consistency with multiline basic).
        if not self._at_end() and self._peek() == '\r' and self._peek(1) == '\n':
            self._advance()
        elif not self._at_end() and self._peek() == '\n':
            self._advance()

        while True:
            if self._at_end():
                self._error("missing closing triple quote for multi-line string")

            ch = self._peek()

            # Check for closing '''
            if ch == "'":
                quote_count = 0
                save_pos = self.pos
                save_line = self._line
                save_col = self._col
                while not self._at_end() and self._peek() == "'":
                    quote_count += 1
                    self._advance()

                if quote_count >= 3:
                    # Three or more quotes in literal multiline:
                    #   N=3 → closing only
                    #   N=4 → 1 quote content + closing
                    #   N=5 → 2 quotes content + closing
                    #   N>=6 → ERROR (3+ consecutive quotes inside)
                    if quote_count >= 6:
                        self.pos = save_pos
                        self._line = save_line
                        self._col = save_col
                        self._error("3 or more consecutive quotes in multi-line string")
                    else:
                        # N=4: 1 quote content + closing
                        # N=5: 2 quotes content + closing
                        leading_quotes = quote_count - 3
                        for _ in range(leading_quotes):
                            parts.append("'")
                        return "".join(parts)
                else:
                    # 1 or 2 quotes preserved, reset and continue
                    self.pos = save_pos
                    self._line = save_line
                    self._col = save_col
                    for _ in range(quote_count):
                        parts.append("'")
                        self._advance()
                    continue  # don't advance again at bottom of loop
            else:
                cp = ord(ch)
                if ch == '\r':
                    if self._peek(1) == '\n':
                        parts.append('\r\n')
                        self._advance()  # advances past \r\n in one call
                    else:
                        self._error("bare CR not allowed in multi-line string")
                # In multi-line literal strings, LF (U+000A) is allowed.
                # Control characters forbidden (except tab U+0009 and LF):
                elif cp <= 0x08 or cp == 0x0B or cp == 0x0C or (0x0E <= cp <= 0x1F) or cp == 0x7F:
                    self._error("control character not allowed in string")
                else:
                    parts.append(ch)
                    self._advance()

    def _finalize_multiline_literal(self, parts: list[str]) -> str:
        """Return the assembled parts joined as the string result.

        Leading newline trimming is now done in the parser itself before
        processing (for consistency with multiline basic).
        """
        return "".join(parts)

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

        # ── strings (IMPLEMENTED) ────────────────────────────────────
        if ch in '"\'':
            return self._parse_string_value()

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
