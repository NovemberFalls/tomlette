"""Internal recursive-descent parser for TOML 1.0.0.

Works on a decoded str with an integer cursor.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from datetime import timedelta as _timedelta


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


class _FrozenDict(dict):
    """A dict representing an inline table (frozen by construction).

    Supports the ``_frozen`` attribute so that intermediate tables built
    via dotted keys inside inline tables can be checked for immutability.
    """
    _frozen: bool = True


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
        # Track how each table node was created for redefinition support.
        # Key: FULL dotted path from root (e.g. "a.b.c"), Value:
        # "header" | "dotted" | "implicit" | "inline"
        self._table_owners: dict[str, str] = {}
        # The dict where key-value pairs are currently stored.
        # Initially the root result dict; updated by table headers.
        self._current_target: dict | None = None
        # Full dotted path from root to _current_target (None = root).
        self._current_target_path: str | None = None
        # Nesting depth for arrays and inline tables.
        self._nesting_depth: int = 0

    # Maximum nesting depth for arrays and inline tables.
    _MAX_NESTING: int = 100

    # -- table ownership helpers (for redefinition support) ────────────

    def _get_table_owner(self, path: str) -> str | None:
        """Return the creation kind ('header' | 'dotted' | 'implicit' |
        'inline') or None if not recorded."""
        return self._table_owners.get(path)

    def _set_table_owner(self, path: str, kind: str) -> None:
        """Record that a table at *path* was created by *kind*.

        *kind* is one of: "header", "dotted", "implicit", "inline".
        """
        self._table_owners[path] = kind

    def _full_path(self, parts: list[str]) -> str:
        """Build the full dotted path from root for *parts*,
        given the current table context."""
        prefix = self._current_target_path
        if prefix:
            return f"{prefix}.{'.'.join(parts)}"
        return ".".join(parts)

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

    def _error_at(self, line: int, col: int, msg: str) -> None:
        """Raise TOMLDecodeError at a specific (line, col)."""
        raise TOMLDecodeError(msg, line, col)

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

    def _skip_ws_newlines_comments(self) -> None:
        """Skip whitespace, newlines, and comments in a loop.

        Stops on bare CR, any other non-whitespace character that is not
        a comment starter, or end-of-input.
        """
        while not self._at_end():
            ch = self._peek()
            if ch in " \t":
                self._advance()
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._advance()  # CRLF (consumes both chars)
                else:
                    break  # bare CR – stop
            elif ch == "\n":
                self._advance()
            elif ch == "#":
                self._skip_comment()
                # _skip_comment stops at the newline without consuming it;
                # the loop continues to handle newlines/comments after it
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
        # The "current table" context. Key-value pairs are stored
        # in this dict (or created inside the dotted-key path, which
        # always builds from the root ``result``).
        self._current_target: dict = result
        self._current_target_path: str | None = None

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
                self._parse_key_value(result, self._current_target)
            elif ch in '"\'':
                # Quoted key — parse the quoted string as a key,
                # then parse the key=value pair.
                self._parse_quoted_key_value(result, self._current_target)
            else:
                if ch == "[":
                    self._parse_table_header(result, self._current_target)
                else:
                    self._error("unexpected character")

        return result

    # ── table header parsing (TABLES AREA) ────────────────────────────

    def _parse_table_header(
        self, result: dict, current_target: dict,
    ) -> None:
        """Parse a standard table header ``[name]`` or array-of-tables
        header ``[[name]]``.

        Handles bare keys, quoted keys, and dotted key paths.
        Creates implicit super-tables as needed.
        Only a comment may follow the closing ``]`` or ``]]`` on the same line.
        """
        self._advance()  # consume '['

        # Check for array-of-tables header
        if self._peek() == "[":
            self._advance()  # consume second '['
            self._parse_array_table_header(result)
            return

        # Must have a key part (empty name is invalid)
        if self._peek() == "]":
            self._error("empty table name is not allowed")

        # Record the position of the first key character inside []
        # for R4 (first char of the key, not the bracket).
        self._skip_ws()
        first_key_line = self._line
        first_key_col = self._col

        # Parse the name parts: [a] or [a.b] or ["a"] or [a."b"]
        key_parts: list[str] = []

        while True:
            # Allow whitespace before each key part
            self._skip_ws()
            if self._at_end():
                self._error("missing closing ']' in table header")
            ch = self._peek()
            if ch == '"':
                key_parts.append(self._parse_quoted_key_string())
            elif ch == "'":
                key_parts.append(self._parse_quoted_key_string())
            elif ch in self._BARE_KEY_CHARS:
                key_parts.append(self._parse_key())
            else:
                self._error("expected key part in table header")

            # Skip whitespace after key part
            self._skip_ws()

            if self._at_end():
                self._error("missing closing ']' in table header")

            if self._peek() == "]":
                # End of table name
                self._advance()  # consume ']'
                break

            if self._peek() == ".":
                # Dotted path: must be followed by another key part
                self._advance()  # consume '.'
                # After dot, skip whitespace
                self._skip_ws()
                if self._at_end() or self._peek() == ".":
                    self._error("trailing dot in table header")
                # Loop continues to parse next key part
                continue

            self._error("invalid character in table header")

        # After ']', only whitespace and comment(s) allowed before EOL/EOF
        self._skip_ws()
        if not self._at_end() and self._peek() == "#":
            self._skip_comment()
        # Consume the newline if present
        if not self._at_end():
            ch = self._peek()
            if ch == "\n":
                self._advance()
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._advance()  # advances past \r\n
                else:
                    self._error("bare CR not allowed")
            elif ch in " \t":
                # trailing whitespace without comment/newline — check for more
                self._skip_ws()
                if not self._at_end() and self._peek() == "#":
                    self._skip_comment()
                # After comment, consume newline
                if not self._at_end():
                    ch = self._peek()
                    if ch == "\n":
                        self._advance()
                    elif ch == "\r":
                        if self._peek(1) == "\n":
                            self._advance()
                        else:
                            self._error("bare CR not allowed")
                    else:
                        self._error("expected end of line or comment")
            else:
                self._error("expected end of line or comment after table header")

        # Build nested table structure from key_parts, tracking ownership.
        # Table headers always build from the root ``result`` dict.
        # When an intermediate key points to an array-of-tables,
        # the header resolves against the LAST element of that array.
        current = result
        intermediate_path = ""
        for i, key_part in enumerate(key_parts[:-1]):
            if i == 0:
                intermediate_path = key_part
            else:
                intermediate_path = f"{intermediate_path}.{key_part}"
            if key_part not in current:
                current[key_part] = {}
                if self._get_table_owner(intermediate_path) is None:
                    self._set_table_owner(intermediate_path, "implicit")
                current = current[key_part]
            elif isinstance(current[key_part], dict):
                # Normal dict case — check for frozen inline tables
                if getattr(current[key_part], "_frozen", False):
                    raise TOMLDecodeError(
                        "cannot reopen inline table with table header",
                        first_key_line, first_key_col,
                    )
                if self._get_table_owner(intermediate_path) == "inline":
                    raise TOMLDecodeError(
                        "cannot reopen inline table with table header",
                        first_key_line, first_key_col,
                    )
                # Record implicit ownership for intermediate tables
                if self._get_table_owner(intermediate_path) is None:
                    self._set_table_owner(intermediate_path, "implicit")
                current = current[key_part]
            elif isinstance(current[key_part], list):
                # Array-of-tables: resolve against the last element.
                if not current[key_part]:
                    raise TOMLDecodeError(
                        "cannot create sub-table through empty array of tables",
                        first_key_line, first_key_col,
                    )
                owner = self._get_table_owner(intermediate_path)
                if owner != "array-table":
                    raise TOMLDecodeError(
                        "cannot create sub-table because parent is not a table",
                        first_key_line, first_key_col,
                    )
                # Use the last element of the array as the base for
                # remaining key parts. Do NOT also walk into
                # current[key_part] — we've already entered the element.
                current = current[key_part][-1]
            else:
                raise TOMLDecodeError(
                    "cannot create sub-table because parent is not a table",
                    first_key_line, first_key_col,
                )

        # Final key: must be a table (dict).
        # If the table was created implicitly (by a sub-header or dotted key),
        # reuse the existing dict rather than overwriting it.
        # Reject only if explicitly defined by a previous header or dotted key,
        # or if this header is defining the same table a second time.
        final_key = key_parts[-1]
        # Table headers always build from root, so the path is just the
        # dot-joined key parts (no _current_target_path prefix).
        final_path = ".".join(key_parts)
        if final_key in current:
            existing_owner = self._get_table_owner(final_path)
            # Inline tables are frozen — cannot be re-opened as a regular table.
            if existing_owner == "inline":
                raise TOMLDecodeError(
                    "cannot reopen inline table with table header",
                    first_key_line, first_key_col,
                )
            if existing_owner is not None and existing_owner != "implicit":
                raise TOMLDecodeError(
                    "duplicate key in table header",
                    first_key_line, first_key_col,
                )
            # Allow implicit super-table to be defined explicitly by a header.
            # Update the owner from "implicit" to "header" so that a second
            # header for the same table will be caught as a duplicate.
            if existing_owner == "implicit":
                self._set_table_owner(final_path, "header")
            # Allow implicit super-table: reuse the existing dict
            if not isinstance(current[final_key], dict):
                raise TOMLDecodeError(
                    "cannot create sub-table because parent is not a table",
                    first_key_line, first_key_col,
                )
            # Reuse existing dict (don't overwrite with {})
        else:
            current[final_key] = {}
            self._set_table_owner(final_path, "header")
        # Update the current target and its path so that
        # subsequent key-value pairs are stored here.
        self._current_target = current[final_key]
        self._current_target_path = final_path

    def _parse_array_table_header(self, result: dict) -> None:
        """Parse an array-of-tables header ``[[name]]``.

        Each header appends a new table to the list at that (possibly
        dotted, possibly quoted) key and makes it the current table.
        """
        # Record the position of the first key character inside [[ ]]
        # for R4 error positioning.
        self._skip_ws()
        first_key_line = self._line
        first_key_col = self._col

        # Parse the name parts: [[a]] or [[a.b]] or [["a"]] etc.
        key_parts: list[str] = []

        while True:
            # Allow whitespace before each key part
            self._skip_ws()
            if self._at_end():
                self._error("missing closing ']]' in array of tables header")
            ch = self._peek()
            if ch == '"':
                key_parts.append(self._parse_quoted_key_string())
            elif ch == "'":
                key_parts.append(self._parse_quoted_key_string())
            elif ch in self._BARE_KEY_CHARS:
                key_parts.append(self._parse_key())
            elif ch == ']':
                # Empty array-of-tables header: [[]]
                if not key_parts:
                    self._error("empty array of tables name is not allowed")
                break
            else:
                self._error("expected key part in array of tables header")

            # Skip whitespace after key part
            self._skip_ws()

            if self._at_end():
                self._error("missing closing ']]' in array of tables header")

            if self._peek() == "]":
                # Must be ]] (no whitespace between the two brackets)
                if self._peek(1) == "]":
                    self._advance()  # first ]
                    self._advance()  # second ]
                    break
                else:
                    # Single ] — error; the closing ]] is expected.
                    # Advance past the first ']' so the error position
                    # points where the second ']' was not found (R3).
                    self._advance()  # past first ']'
                    self._error("missing second ']' in array of tables header")

            if self._peek() == ".":
                # Dotted path: must be followed by another key part
                self._advance()  # consume '.'
                # After dot, skip whitespace
                self._skip_ws()
                if self._at_end() or self._peek() == ".":
                    self._error("trailing dot in array of tables header")
                # Loop continues to parse next key part
                continue

            self._error("invalid character in array of tables header")

        # After ']]', only whitespace and comment(s) allowed before EOL/EOF.
        self._skip_ws()
        if not self._at_end() and self._peek() == "#":
            self._skip_comment()
        # Consume the newline if present
        if not self._at_end():
            ch = self._peek()
            if ch == "\n":
                self._advance()
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._advance()  # advances past \r\n
                else:
                    self._error("bare CR not allowed")
            else:
                self._error("expected end of line or comment after array of tables header")

        # Walk from the root ``result`` dict to the parent of the last key,
        # creating implicit tables as needed.  Then get (or create) the array
        # at the last key and append a new empty dict.
        current = result
        for i, key_part in enumerate(key_parts[:-1]):
            full_path = ".".join(key_parts[: i + 1])
            if key_part not in current:
                # Create intermediate implicit table
                if self._get_table_owner(full_path) is None:
                    self._set_table_owner(full_path, "implicit")
                current[key_part] = {}
                current = current[key_part]
            elif isinstance(current[key_part], dict):
                # Check if it was created as an array-of-tables element.
                # If so, this is invalid (passing through an array of tables
                # with a sub-table header that doesn't continue the array).
                owner = self._get_table_owner(full_path)
                if owner == "array-table":
                    raise TOMLDecodeError(
                        f"cannot create sub-table through array of tables: "
                        f"{full_path}",
                        first_key_line, first_key_col,
                    )
                # Otherwise it's a plain table — OK, continue walking
                current = current[key_part]
            elif isinstance(current[key_part], list):
                # Array-of-tables: resolve against the last element.
                if not current[key_part]:
                    raise TOMLDecodeError(
                        "cannot create sub-table through empty array of tables",
                        first_key_line, first_key_col,
                    )
                owner = self._get_table_owner(full_path)
                if owner != "array-table":
                    raise TOMLDecodeError(
                        "cannot create sub-table because parent is not a table",
                        first_key_line, first_key_col,
                    )
                # Use the last element of the array as the base for
                # remaining key parts. Do NOT also walk into
                # current[key_part].
                current = current[key_part][-1]
            else:
                # Parent is not a dict or list — error
                raise TOMLDecodeError(
                    "cannot create sub-table because parent is not a table",
                    first_key_line, first_key_col,
                )

        # The last key: get or create the array-of-tables and append.
        final_key = key_parts[-1]
        final_path = ".".join(key_parts)

        if final_key not in current:
            # Create the array with one empty dict element
            current[final_key] = [{}]
            self._set_table_owner(final_path, "array-table")
            # Set current target to the new element
            self._current_target = current[final_key][0]
            self._current_target_path = final_path
        else:
            existing = current[final_key]
            owner = self._get_table_owner(final_path)
            if owner != "array-table":
                # Trying to use [[ ]] on a key that is not an array-of-tables.
                # This is a redefinition error — handled by the next area.
                # For now, let the redefinition area catch it.
                raise TOMLDecodeError(
                    f"expected array of tables at '{final_key}', "
                    f"got existing value",
                    first_key_line, first_key_col,
                )
            # Append a new empty dict to the existing array
            existing.append({})
            # Set current target to the new last element
            self._current_target = existing[-1]
            self._current_target_path = final_path

    def _parse_quoted_key_value(
        self, result: dict, current_target: dict,
    ) -> None:
        """Parse a quoted-key = value pair and store in the current target.

        Handles single quoted keys and dotted keys starting with a
        quoted key part (e.g. ``"count"."c" = 3``).
        """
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

        # Parse the first key part (always quoted)
        key_line = self._line
        key_col = self._col
        first_key = self._parse_quoted_key_string()
        self._skip_ws()

        # Check for dotted key continuation
        if not self._at_end() and self._peek() == ".":
            self._advance()  # consume the '.'
            self._parse_dotted_key_value(result, current_target, first_key, key_line, key_col)
            return

        if self._at_end() or self._peek() != "=":
            self._error("expected '=' after quoted key")
        self._advance()  # consume '='
        self._skip_ws()
        if self._at_end():
            self._error("missing value")

        full_path = self._full_path([first_key])
        value = self._parse_value(full_path)

        # Duplicate-key check
        if first_key in current_target:
            raise TOMLDecodeError("duplicate key", key_line, key_col)
        current_target[first_key] = value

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
                    self._advance()  # _advance() already handles CRLF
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

    def _parse_key_value(
        self, result: dict, current_target: dict,
    ) -> None:
        """Parse *key = value* and store in current_target.

        Handles dotted keys like ``a.b.c = value`` by creating
        nested tables as needed (always from root ``result``).

        After the value, expects end-of-line (LF or CRLF, bare comment, or
        EOF).
        """
        # Record the key's start line/col for R4 (duplicate-key errors).
        key_line = self._line
        key_col = self._col

        # Parse the first key part (bare key only)
        key = self._parse_key()
        self._skip_ws()

        # Check for dotted key (dot after bare key, with optional whitespace)
        if not self._at_end() and self._peek() == ".":
            self._advance()  # consume the '.'
            self._parse_dotted_key_value(result, current_target, key, key_line, key_col)
            return

        if self._at_end() or self._peek() != "=":
            self._error("expected '='")
        self._advance()  # consume '='
        self._skip_ws()

        if self._at_end():
            self._error("missing value")

        full_path = self._full_path([key])
        value = self._parse_value(full_path)

        # Duplicate-key check (CONTRACT §3: never silently accept; R4).
        if key in current_target:
            raise TOMLDecodeError("duplicate key", key_line, key_col)

        current_target[key] = value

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

    def _parse_dotted_key_value(
        self, result: dict, target: dict,
        first_key: str,
        key_line: int, key_col: int,
    ) -> None:
        """Parse a dotted key like *a.b.c = value*.

        Creates intermediate tables under *target* (which is usually the
        root ``result`` at the top level, or a table dict inside a table
        header).  ``first_key`` is the already-parsed first key part.
        """
        key_parts: list[str] = [first_key]

        while True:
            # We're positioned right after the '.'
            self._skip_ws()  # skip whitespace after dot
            # Parse next key part: quoted or bare
            ch = self._peek()
            if ch == '"':
                key_parts.append(self._parse_quoted_key_string())
            elif ch == "'":
                key_parts.append(self._parse_quoted_key_string())
            elif ch in self._BARE_KEY_CHARS:
                key_parts.append(self._parse_key())
            else:
                self._error("expected key part in dotted key")

            self._skip_ws()
            if self._at_end():
                self._error("missing value for dotted key")

            if self._peek() == "=":
                break
            if self._peek() != ".":
                self._error("expected '=' or '.' in dotted key")

            self._advance()  # consume '.', loop continues

        # '=' is now at current position
        self._advance()  # consume '='
        self._skip_ws()

        if self._at_end():
            self._error("missing value")

        inline_path = self._full_path(key_parts)
        value = self._parse_value(inline_path)

        # Build nested structure, tracking ownership.
        current = target
        for i, part in enumerate(key_parts[:-1]):
            full_path = self._full_path(key_parts[: i + 1])
            # Reject extension of inline-frozen tables
            if part not in current:
                current[part] = {}
            elif not isinstance(current[part], dict):
                raise TOMLDecodeError(
                    "cannot create sub-table because parent is not a table",
                    key_line, key_col,
                )
            elif getattr(current[part], "_frozen", False):
                raise TOMLDecodeError(
                    "cannot extend inline table with dotted key",
                    key_line, key_col,
                )
            elif self._get_table_owner(full_path) == "inline":
                raise TOMLDecodeError(
                    "cannot extend inline table with dotted key",
                    key_line, key_col,
                )
            # A dotted key may not reach into a table explicitly defined
            # by a header elsewhere.  If any intermediate path has owner
            # "header", the dotted key traversal is illegal.
            if self._get_table_owner(full_path) == "header":
                raise TOMLDecodeError(
                    "cannot add to table explicitly defined by header via dotted key",
                    key_line, key_col,
                )
            # Record dotted ownership for intermediate tables using FULL path
            if self._get_table_owner(full_path) is None:
                self._set_table_owner(full_path, "dotted")
            current = current[part]

        final_key = key_parts[-1]
        final_path = self._full_path(key_parts)
        if final_key in current:
            raise TOMLDecodeError("duplicate key", key_line, key_col)
        current[final_key] = value

        # After value: skip trailing whitespace, expect EOL or EOF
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
                else:
                    self._error("bare CR not allowed")
            else:
                self._error("expected end of line or comment")

    # -- value dispatcher --
    # One clearly marked hook per value kind.  Each hook parses a specific
    # value type and raises TOMLDecodeError on invalid input.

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

    def _parse_quoted_key_string(self) -> str:
        """Parse a single-line quoted string (for keys).

        Rejects multi-line strings with a proper TOMLDecodeError.
        """
        ch = self._peek()
        if ch == '"':
            # Reject multi-line basic strings
            if (self.pos + 2 < self._len
                    and self.text[self.pos + 1] == '"'
                    and self.text[self.pos + 2] == '"'):
                self._error("multi-line strings are not allowed as quoted keys")
            return self._parse_basic_string()
        else:
            # ch == "'"
            # Reject multi-line literal strings
            if (self.pos + 2 < self._len
                    and self.text[self.pos + 1] == "'"
                    and self.text[self.pos + 2] == "'"):
                self._error("multi-line strings are not allowed as quoted keys")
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
        # Save position for R2 error reporting (the offending char is '\').
        save_pos = self.pos
        save_line = self._line
        save_col = self._col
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

        # Any other escape is an error in TOML 1.0.0 — restore position
        # so the error points at the backslash (R2: the offending char).
        self.pos = save_pos
        self._line = save_line
        self._col = save_col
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

    # ── inf / nan helpers (IMPLEMENTED) ──────────────────────────────

    def _parse_inf(self) -> float:
        """Parse inf, +inf, or -inf. Returns float('inf') or float('-inf')."""
        start = self.pos
        err_line = self._line
        err_col = self._col
        while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
            self._advance()
        word = self.text[start : self.pos]
        if word == "inf":
            return float('inf')
        if word == "+inf":
            return float('inf')
        if word == "-inf":
            return float('-inf')
        # Check if it might be inf-like but invalid
        if word.startswith("inf") or word.startswith("+inf") or word.startswith("-inf"):
            self.pos = start
            self._line = err_line
            self._col = err_col
            self._error("invalid float value")
        # Could be something else starting with 'i'
        self.pos = start
        self._line = err_line
        self._col = err_col
        self._error("invalid value")

    def _parse_signed_inf(self, sign: str, start_pos, err_line, err_col) -> float:
        """Parse inf or -inf when the sign was already consumed."""
        start = self.pos
        while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
            self._advance()
        word = self.text[start : self.pos]
        if word == "inf":
            if sign == "-":
                return float('-inf')
            return float('inf')
        if word.startswith("inf"):
            self.pos = start
            self._line = err_line
            self._col = err_col
            self._error("invalid float value")
        self.pos = start
        self._line = err_line
        self._col = err_col
        self._error("invalid value")

    def _parse_nan(self) -> float:
        """Parse nan, +nan, or -nan. Returns float('nan')."""
        start = self.pos
        err_line = self._line
        err_col = self._col
        while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
            self._advance()
        word = self.text[start : self.pos]
        if word == "nan" or word == "+nan" or word == "-nan":
            return float('nan')
        if word.startswith("nan") or word.startswith("+nan") or word.startswith("-nan"):
            self.pos = start
            self._line = err_line
            self._col = err_col
            self._error_at(err_line, err_col, "invalid float value")
        self.pos = start
        self._line = err_line
        self._col = err_col
        self._error_at(err_line, err_col, "invalid value")

    def _parse_signed_nan(self, sign: str, start_pos, err_line, err_col) -> float:
        """Parse nan or -nan when the sign was already consumed."""
        start = self.pos
        while not self._at_end() and self._peek() in self._BARE_KEY_CHARS:
            self._advance()
        word = self.text[start : self.pos]
        if word == "nan" or word == "+nan" or word == "-nan":
            return float('nan')
        if word.startswith("nan") or word.startswith("+nan") or word.startswith("-nan"):
            self.pos = start
            self._line = err_line
            self._col = err_col
            self._error_at(err_line, err_col, "invalid float value")
        self.pos = start
        self._line = err_line
        self._col = err_col
        self._error_at(err_line, err_col, "invalid value")

    # ── number parsing helpers ──────────────────────────────────────

    def _parse_number(self):
        """Parse an integer or float value.

        Handles: signed/unsigned decimal int, hex, oct, bin, float
        (with fractional and/or exponent parts), and inf/nan with signs.
        """
        # Record the first character of the value for R1 error positions.
        start_pos = self.pos
        err_line = self._line
        err_col = self._col

        ch = self._peek()

        # ── Signed decimal integer ─────────────────────────────────
        if ch in "+-":
            result = self._parse_signed_decimal(start_pos, err_line, err_col)
            self._check_number_terminator(err_line, err_col)
            return result

        # ── Unsigned: could be 0x, 0o, 0b, decimal int, or float ───
        if ch == "0":
            result = self._parse_unsigned_zero(start_pos, err_line, err_col)
            self._check_number_terminator(err_line, err_col)
            return result

        # ── Decimal int or float ───────────────────────────────────
        if ch in "123456789":
            result = self._parse_decimal_number(start_pos, err_line, err_col)
            self._check_number_terminator(err_line, err_col)
            return result

        # Fallback – shouldn't reach here
        self._error_at(err_line, err_col, "invalid value")

    # ── signed decimal number ────────────────────────────────────────

    def _parse_signed_decimal(self, start_pos, err_line, err_col):
        """Parse +N, -N, +0xN, -0oN, -0bN, +inf, -inf, +nan, -nan."""
        sign = self._advance()  # consume + or -
        if self._at_end():
            self._error_at(err_line, err_col, "expected digit or inf/nan after sign")

        ch = self._peek()

        # Check for inf / nan with sign
        if ch == "i":
            return self._parse_signed_inf(sign, start_pos, err_line, err_col)
        if ch == "n":
            return self._parse_signed_nan(sign, start_pos, err_line, err_col)

        # Check for hex / oct / bin with sign (INVALID – no sign allowed)
        if ch == "0":
            peek1 = self._peek(1)
            if peek1 and peek1 == "x":
                self._error_at(err_line, err_col, "signed hex not allowed")
            if peek1 and peek1 in "oO":
                self._error_at(err_line, err_col, "signed octal not allowed")
            if peek1 and peek1 in "bB":
                self._error_at(err_line, err_col, "signed binary not allowed")
            # Signed float: 0.3, 0e3, +0.0, -0e0
            if peek1 and (peek1 == "." or peek1 in "eE"):
                # Consume 0, then parse as unsigned zero (which handles . and e)
                self._advance()  # consume '0'
                return self._parse_signed_zero_float(sign, start_pos, err_line, err_col)

        # Decimal integer (possibly signed)
        result = self._parse_signed_int(start_pos, err_line, err_col, sign)
        if sign == "-":
            result = -result
        return result

    def _parse_signed_int(self, start_pos, err_line, err_col, sign="+"):
        """Parse a signed decimal integer (+N or -N).

        Returns the UNSIGNED parsed value. The caller handles sign negation
        and range checks.
        """
        # (sign already consumed by _parse_signed_decimal)
        if self._at_end():
            self._error_at(err_line, err_col, "expected digit after sign")

        # Read integer part with optional fractional/exponent
        val, pos = self._read_decimal_digits(err_line, err_col,
                                              with_leading_zero_check=True)

        # Validate underscore placement
        cleaned = self._validate_and_strip_underscores(val, "signed decimal",
                                                         err_line, err_col)

        # Check if followed by float notation
        if not self._at_end():
            if self._peek() == ".":
                result = self._parse_float_after_decimal(cleaned, pos, err_line, err_col)
                return result
            if self._peek() in "eE":
                result = self._parse_float_exp_after_int(cleaned, pos, err_line, err_col)
                return result

        try:
            val_int = int(cleaned)
        except ValueError:
            self._error_at(err_line, err_col, "too many digits in integer")
        # 64-bit signed range check: [-2^63, 2^63-1]
        if val_int > 0x8000000000000000 or (
                val_int == 0x8000000000000000 and sign != "-"):
            self._error_at(err_line, err_col, "integer out of 64-bit signed range")
        return val_int

    # ── unsigned zero prefix ─────────────────────────────────────────

    def _parse_unsigned_zero(self, start_pos, err_line, err_col):
        """Parse 0, 0xN, 0oN, 0bN, 0.3, 0e3."""
        self._advance()  # consume '0'
        if self._at_end():
            return 0  # bare zero

        # Check what comes immediately after the consumed '0'
        peek1 = self._peek()  # character at current position

        # Check for time pattern: 0:32
        if peek1 == ":" and self._pos_is_digit(self.pos + 1):
            self.pos = start_pos
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=False)

        # Hex prefix (must be lowercase 0x)
        if peek1 == "x":
            self._advance()  # consume 'x'
            return self._parse_hex(start_pos, err_line, err_col)

        # Octal prefix (must be lowercase 0o)
        if peek1 == "o":
            self._advance()  # consume 'o'
            return self._parse_octal(start_pos, err_line, err_col)

        # Binary prefix (must be lowercase 0b)
        if peek1 == "b":
            self._advance()  # consume 'b'
            return self._parse_binary(start_pos, err_line, err_col)

        # Potential float (dot or exponent after bare 0)
        if peek1 == ".":
            return self._parse_float_after_zero(start_pos, err_line, err_col)

        if peek1 and peek1 in "eE":
            return self._parse_float_zero_exp(start_pos, err_line, err_col)

        # Potential decimal int: could be 01 (leading zero), 0-05-27 (date),
        # or bare 0 followed by non-number.
        return self._parse_zero_decimal(start_pos, err_line, err_col)

    # ── decimal number starting with non-zero digit ──────────────────

    def _parse_decimal_number(self, start_pos, err_line, err_col):
        """Parse decimal int (1-9 start) or float."""
        start = self.pos

        # Read integer part
        val_start = self.pos
        while not self._at_end() and (
            self._peek().isdigit() or self._peek() == "_"
        ):
            self._advance()
        raw_int = self.text[val_start : self.pos]

        # Validate underscore placement in integer part
        int_part = self._validate_and_strip_underscores(raw_int, "decimal integer",
                                                        err_line, err_col)

        # Valid terminators for an unsigned decimal integer:
        # end of input, whitespace, comment start (#), CR, LF, comma, brackets
        terminator = self._peek() if not self._at_end() else ""
        if self._at_end() or terminator in " \t\n\r#,]}\r":
            # Could be a valid int or date-like (e.g. 1979-05-27)
            if self._looks_like_date(self.pos):
                self.pos = val_start
                self._line = err_line
                self._col = err_col
                return self._parse_datetime(err_line, err_col, expect_date=True)
            # Time pattern: 12:32:00 (digits followed by : and digit)
            if self._looks_like_time(self.pos):
                self.pos = val_start
                self._line = err_line
                self._col = err_col
                return self._parse_datetime(err_line, err_col, expect_date=False)
            try:
                val = int(int_part)
            except ValueError:
                self._error_at(err_line, err_col, "too many digits in integer")
            # 64-bit signed range check (unsigned → max is 2^63 - 1)
            if val > 0x7FFFFFFFFFFFFFFF:
                self._error_at(err_line, err_col, "integer out of 64-bit signed range")
            return val

        # Check for time pattern (colon after digits) — before date check
        if self._looks_like_time(self.pos):
            self.pos = val_start
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=False)

        # Check for date pattern (hyphen after digits)
        if self._looks_like_date(self.pos):
            self.pos = val_start
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=True)

        # Float: fractional and/or exponent part
        if self._peek() == ".":
            return self._parse_float_after_decimal(int_part, val_start, err_line, err_col)

        if self._peek() in "eE":
            return self._parse_float_exp_after_int(int_part, val_start, err_line, err_col)

        # Not a number
        self.pos = start
        self._line = err_line
        self._col = err_col
        self._error_at(err_line, err_col, "invalid value")

    # ── zero followed by decimal digits ──────────────────────────────

    def _parse_zero_decimal(self, start_pos, err_line, err_col):
        """Parse 0N (N is a digit) – always invalid due to leading zero.
        Also handles 0-NN-NN date detection and capital prefixes."""
        if self._at_end():
            return 0

        # Current position is right after the consumed '0'
        peek1 = self._peek()

        # Capital prefixes are invalid (0X, 0O, 0B)
        if peek1 in "XO":
            self._error_at(err_line, err_col, "uppercase hex/oct prefix not allowed")

        # Could be a time: 07:32:00 (digit immediately after 0, then ':' + digit)
        if peek1.isdigit() and self._looks_like_time(self.pos + 1):
            self.pos = start_pos
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=False)

        # Could be a date: 05-27
        if peek1 == "-" and self._pos_is_digit(self.pos + 1):
            self.pos = start_pos
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=True)

        # Could be a 4-digit year: 0001-01-01 (first 0 consumed, next 3 digits then '-')
        if (peek1.isdigit()
                and self.pos + 3 < self._len
                and self.text[self.pos].isdigit()
                and self.text[self.pos + 1].isdigit()
                and self.text[self.pos + 2].isdigit()
                and self.text[self.pos + 3] == '-'):
            self.pos = start_pos
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=True)

        # Leading zero: 01, 00, 0_0, etc.
        if peek1.isdigit() or peek1 == "_":
            self._error_at(err_line, err_col, "leading zero not allowed")

        # Capital b is invalid (0B is not a recognized prefix)
        if peek1 == "B":
            self._error_at(err_line, err_col, "uppercase binary prefix not allowed")

        # Otherwise it's just bare 0 (already consumed)
        return 0

    # ── float after bare zero ────────────────────────────────────────

    def _parse_float_after_zero(self, start_pos, err_line, err_col):
        """Parse 0.xxx or 0eN."""
        if self._peek() == ".":
            return self._parse_float_after_decimal("0", self.pos,
                                                   
                                                    err_line, err_col)
        # exponent after 0: 0e3
        return self._parse_float_exp_after_int("0", self.pos,
                                               
                                                err_line, err_col)

    def _parse_float_zero_exp(self, start_pos, err_line, err_col):
        """Parse 0eN."""
        return self._parse_float_exp_after_int("0", self.pos,
                                               
                                                err_line, err_col)

    def _parse_signed_zero_float(self, sign: str, start_pos, err_line, err_col):
        """Parse +0.xxx or -0.xxx (sign already consumed, 0 already consumed)."""
        if self._peek() == ".":
            result = self._parse_float_after_decimal("0", self.pos,
                                                     err_line, err_col)
        else:
            result = self._parse_float_exp_after_int("0", self.pos,
                                                     err_line, err_col)
        if sign == "-":
            result = -result
        return result

    # ── float after decimal int ──────────────────────────────────────

    def _parse_float_after_decimal(self, int_part, start, err_line, err_col):
        """Parse N.xxx or Nxxx (where N is decimal int string)."""
        # consume the dot
        self._advance()

        # Fractional part: must have at least one digit
        # NOTE: leading zeros ARE allowed in fractional parts (e.g. 0.0123)
        if self._at_end() or not self._peek().isdigit():
            self._error_at(err_line, err_col, "expected digit after decimal point")

        frac_start = self.pos
        while not self._at_end() and (
            self._peek().isdigit() or self._peek() == "_"
        ):
            self._advance()
        frac_part = self.text[frac_start : self.pos]

        # Validate underscores in fractional part
        if frac_part.startswith("_") or frac_part.endswith("_"):
            self._error_at(err_line, err_col, "underscore not surrounded by digits in float")
        if "__" in frac_part:
            self._error_at(err_line, err_col, "consecutive underscores in float")

        # Check for exponent after fractional part
        if not self._at_end() and self._peek() in "eE":
            return self._parse_float_exp_combined(
                int_part, frac_part, start, err_line, err_col)

        # Check for date pattern after value (e.g. 1.05-27)
        if self._looks_like_date(self.pos):
            # Not a date; the value is a complete float
            pass

        return self._compute_float(int_part, frac_part, None,
                                     err_line, err_col)

    def _parse_float_exp_after_int(self, int_part, start, err_line, err_col):
        """Parse NExx where N is the integer part."""
        if self._looks_like_date(self.pos):
            self.pos = start
            self._line = err_line
            self._col = err_col
            return self._parse_datetime(err_line, err_col, expect_date=True)

        exp_start = self.pos
        self._advance()  # consume e/E
        exp = self._read_exp_digits(err_line, err_col)
        return self._compute_float(int_part, None, exp,
                                     err_line, err_col)

    def _parse_float_exp_combined(self, int_part, frac_part, start,
                                  err_line, err_col):
        """Parse N.xxxExx."""
        self._advance()  # consume e/E
        exp = self._read_exp_digits(err_line, err_col)
        return self._compute_float(int_part, frac_part, exp,
                                     err_line, err_col)

    # ── exponent digits ──────────────────────────────────────────────

    def _read_exp_digits(self, err_line, err_col) -> str:
        """Read exponent part: optional sign + digits (with underscores).

        Returns the string like '+2', '-3', '22', etc.
        """
        result = ""
        if not self._at_end() and self._peek() in "+-":
            result += self._advance()
        start = self.pos
        while not self._at_end() and (
            self._peek().isdigit() or self._peek() == "_"
        ):
            self._advance()
        digits = self.text[start : self.pos]
        if not digits or digits == "_":
            self._error_at(err_line, err_col, "expected digits in exponent")
        # Validate underscores
        if digits.startswith("_") or digits.endswith("_"):
            self._error_at(err_line, err_col, "underscore not surrounded by digits in exponent")
        if "__" in digits:
            self._error_at(err_line, err_col, "consecutive underscores in exponent")
        result += digits
        return result

    # ── compute float ────────────────────────────────────────────────

    def _compute_float(self, int_part: str, frac_part: str | None,
                       exp_part: str | None,
                       err_line: int, err_col: int) -> float:
        """Build a float from parts, stripping underscores."""
        try:
            return float(
                int_part.replace("_", "") +
                ("." + frac_part.replace("_", "") if frac_part else "") +
                ("e" + exp_part if exp_part else "")
            )
        except ValueError as exc:
            self._error_at(err_line, err_col, f"invalid float: {exc}")

    # ── hex / oct / binary parsers ───────────────────────────────────

    def _parse_hex(self, start_pos, err_line, err_col):
        """Parse a hex integer (0x prefix already consumed)."""
        return self._parse_prefixed_int("hex", start_pos, err_line, err_col)

    def _parse_octal(self, start_pos, err_line, err_col):
        """Parse an octal integer (0o prefix already consumed)."""
        return self._parse_prefixed_int("octal", start_pos, err_line, err_col)

    def _parse_binary(self, start_pos, err_line, err_col):
        """Parse a binary integer (0b prefix already consumed)."""
        return self._parse_prefixed_int("binary", start_pos, err_line, err_col)

    def _parse_prefixed_int(self, kind: str, start_pos,
                             err_line, err_col) -> int:
        """Parse hex, octal, or binary digits after prefix already consumed."""
        kind_map = {"hex": "0123456789abcdefABCDEF",
                     "octal": "01234567", "binary": "01"}
        prefix_char = {"hex": "x", "octal": "o", "binary": "b"}
        valid_chars = set(kind_map[kind])
        start = self.pos

        while not self._at_end() and (
            self._peek() in valid_chars or self._peek() == "_"
        ):
            self._advance()

        digits = self.text[start : self.pos]
        if not digits:
            self._error_at(err_line, err_col,
                           f"expected {kind} digits after 0{prefix_char[kind]}")

        # Validate underscores
        if digits.startswith("_") or digits.endswith("_"):
            self._error_at(err_line, err_col,
                           f"underscore not surrounded by digits in {kind}")
        if "__" in digits:
            self._error_at(err_line, err_col,
                           "consecutive underscores in integer")

        base_map = {"hex": 16, "octal": 8, "binary": 2}
        try:
            val = int(digits.replace("_", ""), base_map[kind])
        except ValueError:
            self._error(f"invalid {kind} integer")
        # 64-bit signed range check (no sign prefix allowed for these)
        if val > 0x7FFFFFFFFFFFFFFF:
            self._error_at(err_line, err_col, "integer out of 64-bit signed range")
        return val

    # ── decimal digit validation ─────────────────────────────────────

    def _validate_and_strip_underscores(self, digits: str, context: str,
                                         err_line: int, err_col: int) -> str:
        """Validate underscore placement and strip them from digits.

        Raises TOMLDecodeError at (err_line, err_col) if underscores are invalid.
        Returns the digits with underscores removed.
        """
        if not digits:
            self._error_at(err_line, err_col, f"expected digit in {context}")
        if digits.startswith("_") or digits.endswith("_"):
            self._error_at(err_line, err_col,
                           f"underscore not surrounded by digits in {context}")
        if "__" in digits:
            self._error_at(err_line, err_col,
                           f"consecutive underscores in {context}")
        return digits.replace("_", "")

    # ── decimal digits (with optional leading-zero check) ────────────

    def _read_decimal_digits(self, err_line, err_col,
                              *, with_leading_zero_check: bool = True):
        """Read decimal digits into a string.

        Returns (digits_str, end_pos).
        If with_leading_zero_check is True, raises on 0 followed by another
        digit/underscore (leading-zero error).
        """
        if with_leading_zero_check:
            # First digit is already peeked and validated as a digit
            first = self._peek()
            if first == "0":
                # Check for leading zero
                if (self.pos + 1 < self._len
                        and self.text[self.pos + 1] in "0123456789_"):
                    self._error_at(err_line, err_col, "leading zero not allowed")
                # Bare 0 is valid — consume it
                self._advance()
                return ("0", self.pos)

        start = self.pos
        while not self._at_end() and (
            self._peek().isdigit() or self._peek() == "_"
        ):
            self._advance()
        digits = self.text[start : self.pos]
        if not digits:
            self._error_at(err_line, err_col, "expected digit")
        # Validate underscores
        if digits.startswith("_") or digits.endswith("_"):
            self._error_at(err_line, err_col, "underscore not surrounded by digits")
        if "__" in digits:
            self._error_at(err_line, err_col, "consecutive underscores")
        return (digits, self.pos)

    # ── fixed digit count helper ─────────────────────────────────────

    def _read_fixed_digits(self, count: int, err_line: int, err_col: int) -> str:
        """Read exactly `count` digits, raising at (err_line, err_col) on failure."""
        start = self.pos
        for _ in range(count):
            if self._at_end() or not self._peek().isdigit():
                self._error_at(err_line, err_col, "invalid value")
            self._advance()
        return self.text[start: self.pos]

    # ── date/time parsing ────────────────────────────────────────────

    def _parse_datetime(self, err_line: int, err_col: int, expect_date: bool = True):
        """Parse a date or date-time or time value (R1 at err_line/err_col).
        
        expect_date=True: parse YYYY-MM-DD (with optional time suffix)
        expect_date=False: parse HH:MM:SS or HH:MM (time only)
        """
        if not expect_date:
            return self._parse_time_value(err_line, err_col, require_seconds=True)
        # 1. Parse local date (YYYY-MM-DD)
        date_val = self._parse_local_date(err_line, err_col)

        if self._at_end():
            return date_val

        ch = self._peek()

        # 2. Check for date-time separator (T, t, or space)
        if ch in 'Tt':
            self._advance()
            # Must be followed by a time
            if not self._pos_is_digit(self.pos):
                self._error_at(err_line, err_col, "invalid value")
            time_val = self._parse_time_value(err_line, err_col)
            # Check for offset (Z/z/+/-)
            if not self._at_end() and self._peek() in 'Zz':
                tz = timezone.utc
                self._advance()
                try:
                    return datetime.combine(date_val, time_val, tzinfo=tz)
                except ValueError as exc:
                    self._error_at(err_line, err_col, f"invalid value: {exc}")
            elif not self._at_end() and self._peek() in '+-':
                tz = self._parse_offset_value(err_line, err_col)
                try:
                    return datetime.combine(date_val, time_val, tzinfo=tz)
                except ValueError as exc:
                    self._error_at(err_line, err_col, f"invalid value: {exc}")
            else:
                # Local datetime (no offset)
                try:
                    return datetime.combine(date_val, time_val)
                except ValueError as exc:
                    self._error_at(err_line, err_col, f"invalid value: {exc}")

        elif ch == ' ':
            # Don't consume the space unless a time actually follows.
            # Look ahead: only advance if the char after the space is a digit.
            # This ensures 'a = 1979-05-27 x' errors at the 'x' (col 16),
            # not at the start of the date (col 5).
            if self._pos_is_digit(self.pos + 1):
                self._advance()  # consume the space
                time_val = self._parse_time_value(err_line, err_col, require_seconds=True)
                # Check for offset
                if not self._at_end() and self._peek() in 'Zz':
                    tz = timezone.utc
                    self._advance()
                    try:
                        return datetime.combine(date_val, time_val, tzinfo=tz)
                    except ValueError as exc:
                        self._error_at(err_line, err_col, f"invalid value: {exc}")
                elif not self._at_end() and self._peek() in '+-':
                    tz = self._parse_offset_value(err_line, err_col)
                    try:
                        return datetime.combine(date_val, time_val, tzinfo=tz)
                    except ValueError as exc:
                        self._error_at(err_line, err_col, f"invalid value: {exc}")
                else:
                    try:
                        return datetime.combine(date_val, time_val)
                    except ValueError as exc:
                        self._error_at(err_line, err_col, f"invalid value: {exc}")
            else:
                # Space followed by non-digit: just a local date
                return date_val
        else:
            # Not a date-time separator: just a local date
            return date_val

    def _parse_local_date(self, err_line: int, err_col: int) -> date:
        """Parse YYYY-MM-DD from current position (R1 at err_line/err_col)."""
        # Read 4-digit year
        year_s = self._read_fixed_digits(4, err_line, err_col)
        year = int(year_s)
        if self._at_end() or self._peek() != '-':
            self._error_at(err_line, err_col, "invalid value")
        self._advance()  # consume '-'

        # Read 2-digit month
        month_s = self._read_fixed_digits(2, err_line, err_col)
        month = int(month_s)
        if month < 1 or month > 12:
            self._error_at(err_line, err_col, "invalid value")
        if self._at_end() or self._peek() != '-':
            self._error_at(err_line, err_col, "invalid value")
        self._advance()  # consume '-'

        # Read 2-digit day
        day_s = self._read_fixed_digits(2, err_line, err_col)
        day = int(day_s)

        # Validate day against month/year
        is_leap = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
        max_day = {
            1: 31, 2: 29 if is_leap else 28, 3: 31, 4: 30,
            5: 31, 6: 30, 7: 31, 8: 31, 9: 30,
            10: 31, 11: 30, 12: 31
        }
        if day < 1 or day > max_day.get(month, 28):
            self._error_at(err_line, err_col, "invalid value")

        try:
            return date(year, month, day)
        except ValueError as exc:
            self._error_at(err_line, err_col, f"invalid value: {exc}")

    def _parse_time_value(self, err_line: int, err_col: int,
                          require_seconds: bool = True):
        """Parse HH:MM:SS(.frac) or HH:MM (R1 at err_line/err_col)."""
        # Hour (2 digits)
        hour_s = self._read_fixed_digits(2, err_line, err_col)
        hour = int(hour_s)
        if hour < 0 or hour > 23:
            self._error_at(err_line, err_col, "invalid value")
        if self._at_end() or self._peek() != ':':
            self._error_at(err_line, err_col, "invalid value")
        self._advance()  # consume ':'

        # Minute (2 digits)
        minute_s = self._read_fixed_digits(2, err_line, err_col)
        minute = int(minute_s)
        if minute < 0 or minute > 59:
            self._error_at(err_line, err_col, "invalid value")

        # Second (optional, unless require_seconds)
        second = 0
        if not self._at_end() and self._peek() == ':':
            self._advance()  # consume ':'
            sec_s = self._read_fixed_digits(2, err_line, err_col)
            second = int(sec_s)
            if second < 0 or second > 59:
                self._error_at(err_line, err_col, "invalid value")
        elif require_seconds:
            self._error_at(err_line, err_col, "invalid value")

        # Fractional seconds (optional)
        microsecond = 0
        if not self._at_end() and self._peek() == '.':
            self._advance()  # consume '.'
            if self._at_end() or not self._peek().isdigit():
                self._error_at(err_line, err_col, "invalid value")
            frac_digits = []
            while not self._at_end() and self._peek().isdigit():
                frac_digits.append(self._advance())
            frac_str = ''.join(frac_digits)
            # Truncate to 6 digits (microseconds)
            frac_str = frac_str[:6]
            # Pad with zeros to 6 digits
            frac_str = frac_str.ljust(6, '0')
            microsecond = int(frac_str)

        try:
            return time(hour, minute, second, microsecond)
        except ValueError as exc:
            self._error_at(err_line, err_col, f"invalid value: {exc}")

    def _parse_offset_value(self, err_line: int, err_col: int):
        """Parse Z/z or ±HH:MM offset from current position.

        Raises TOMLDecodeError at (err_line, err_col) on any error.
        """
        ch = self._peek()
        if ch in 'Zz':
            self._advance()
            return timezone.utc
        else:
            # ±HH:MM
            sign = self._advance()  # consume + or -
            hours_s = self._read_fixed_digits(2, err_line, err_col)
            hours = int(hours_s)
            if hours > 23:
                self._error_at(err_line, err_col, "invalid value")
            if self._at_end() or self._peek() != ':':
                self._error_at(err_line, err_col, "invalid value")
            self._advance()  # consume ':'
            mins_s = self._read_fixed_digits(2, err_line, err_col)
            mins = int(mins_s)
            if mins > 59:
                self._error_at(err_line, err_col, "invalid value")
            total_secs = hours * 3600 + mins * 60
            if sign == '-':
                total_secs = -total_secs
            try:
                return timezone(_timedelta(seconds=total_secs))
            except ValueError as exc:
                self._error_at(err_line, err_col, f"invalid value: {exc}")

    # ── number terminator check (R1) ─────────────────────────────────

    def _check_number_terminator(self, err_line: int, err_col: int) -> None:
        """Validate that the character after a complete number is a valid
        terminator.  Raises TOMLDecodeError at (err_line, err_col) if not.

        Valid terminators: end-of-input, whitespace (space/tab/newline/CR),
        comment start (#), or separating/closing punctuation (comma, ], }).
        """
        if self._at_end():
            return
        ch = self._peek()
        if ch in " \t\n\r#,]}":
            return
        self._error_at(err_line, err_col, "invalid value")

    # ── date/time detection helper ───────────────────────────────────

    def _looks_like_date(self, pos: int) -> bool:
        """Check if position points to '-' followed by digits (date pattern)."""
        # e.g. 1979-05-27
        if pos + 1 < self._len and self.text[pos] == '-' \
                and pos + 2 < self._len and self.text[pos + 2].isdigit():
            return True
        return False

    def _looks_like_time(self, pos: int) -> bool:
        """Check if position points to ':' followed by a digit (time pattern)."""
        # e.g. 12:32:00
        if pos < self._len and self.text[pos] == ':' \
                and pos + 1 < self._len and self.text[pos + 1].isdigit():
            return True
        return False

    def _pos_is_digit(self, pos: int) -> bool:
        """Check if a given position holds a digit character."""
        if pos < self._len:
            return self.text[pos].isdigit()
        return False

    # ── arrays (IMPLEMENTED) ───────────────────────────────────────────

    def _skip_inline_ws(self):
        """Skip only horizontal whitespace and comments inside inline tables.

        NEWLINES are NOT skipped - if a newline is encountered, a
        TOMLDecodeError is raised because inline tables must be on a
        single line (newlines inside multi-line string values are OK
        because they are consumed by the value parser, not here).
        """
        while not self._at_end():
            ch = self._peek()
            if ch in " \t":
                self._advance()
            elif ch == "#":
                self._skip_comment()
            elif ch == "\r":
                if self._peek(1) == "\n":
                    self._error("newlines are not allowed inside inline tables")
                else:
                    self._error("bare CR not allowed")
            elif ch == "\n":
                self._error("newlines are not allowed inside inline tables")
            else:
                break

    def _parse_inline_table(self, path_prefix: str | None = None) -> dict:
        """Parse an inline table value ``{ key = value, ... }`` -> Python ``dict``.

        Per TOML 1.0.0:
        * All on one line - newlines inside are forbidden except within
          multi-line string values.
        * No trailing comma after the last key-value pair.
        * No leading or doubled commas.
        * Empty ``{}`` is allowed.
        * Keys may be bare, single-quoted, or double-quoted, and dotted
          keys build nested tables *inside* this inline table.
        * Values may be any TOML value type, including nested inline
          tables and arrays of inline tables.
        * Duplicate keys inside one inline table raise ``TOMLDecodeError``.

        *path_prefix* is the full dotted path from root to this inline table.
        When given, the table and all sub-tables built via dotted keys inside
        it are marked as frozen (creation kind ``"inline"``) so that the
        redefinition area can reject any attempt to add keys or sub-tables to
        them from outside.
        """
        # Nesting-depth guard: error is raised at the opening '{'.
        if self._nesting_depth >= self._MAX_NESTING:
            self._error("inline table nesting depth exceeds maximum")
        self._nesting_depth += 1
        try:
            # ``{`` already consumed by caller
            result: _FrozenDict = _FrozenDict()
    
            self._advance()  # consume '{'
    
            self._skip_inline_ws()
    
            if self._at_end():
                self._error("missing closing '}' for inline table")
    
            # Empty inline table: ``}``
            if self._peek() == "}":
                self._advance()  # consume '}'
                if path_prefix is not None:
                    self._set_table_owner(path_prefix, "inline")
                return result
    
            # Parse key-value pairs
            while True:
                self._skip_inline_ws()
    
                if self._at_end():
                    self._error("missing closing '}' for inline table")
    
                ch = self._peek()
    
                # Closing brace -> end of inline table
                if ch == "}":
                    self._advance()
                    if path_prefix is not None:
                        self._set_table_owner(path_prefix, "inline")
                    return result
    
                # Comma without preceding value -> leading or double comma
                if ch == ",":
                    self._error("comma without preceding value")
    
                # Parse the key
                key_line = self._line
                key_col = self._col
                first_key = self._parse_inline_key()
    
                self._skip_inline_ws()
    
                # Check for dotted key continuation inside the inline table
                if not self._at_end() and self._peek() == ".":
                    # Dotted key: build nested tables inside this inline table
                    key_parts: list[str] = [first_key]
                    self._advance()  # consume the first '.' (after first_key)
                    while True:
                        self._skip_inline_ws()
                        if self._at_end():
                            self._error("trailing dot in inline table key")
                        # Parse next key part
                        k = self._parse_inline_key()
                        key_parts.append(k)
                        self._skip_inline_ws()
                        if self._at_end():
                            self._error("missing value for dotted key in inline table")
                        if self._peek() == "=":
                            break
                        if self._peek() != ".":
                            self._error("expected '=' or '.' in dotted inline table key")
                        self._advance()  # consume '.', continue loop
    
                    # '=' is at current position
                    self._advance()  # consume '='
                    self._skip_inline_ws()
                    if self._at_end():
                        self._error("missing value for dotted key in inline table")
    
                    value = self._parse_value()
    
                    # Build nested structure inside result
                    current = result
                    for i, part in enumerate(key_parts[:-1]):
                        if part not in current:
                            current[part] = {}  # Intermediate tables are NOT frozen
                        elif not isinstance(current[part], dict):
                            self._error_at(
                                key_line, key_col,
                                "cannot create sub-table because parent is not a table",
                            )
                        elif getattr(current[part], "_frozen", False):
                            self._error_at(
                                key_line, key_col,
                                "cannot extend inline table with dotted key",
                            )
                        current = current[part]
    
                    final_key = key_parts[-1]
                    if final_key in current:
                        raise TOMLDecodeError("duplicate key", key_line, key_col)
                    current[final_key] = value
                    # If the final value is a nested inline table, mark it inline
                    if isinstance(value, dict) and path_prefix is not None:
                        self._set_table_owner(
                            f"{path_prefix}.{'.'.join(key_parts)}", "inline"
                        )
    
                else:
                    # Simple (non-dotted) key
                    if self._at_end() or self._peek() != "=":
                        self._error("expected '=' after key in inline table")
                    self._advance()  # consume '='
                    self._skip_inline_ws()
                    if self._at_end():
                        self._error("missing value in inline table")
    
                    nested_path = f"{path_prefix}.{first_key}" if path_prefix else None
                    value = self._parse_value(nested_path)
    
                    # Duplicate key check
                    if first_key in result:
                        raise TOMLDecodeError("duplicate key", key_line, key_col)
                    result[first_key] = value
    
                # After value: skip inline whitespace/comments
                self._skip_inline_ws()
    
                if self._at_end():
                    self._error("missing closing '}' for inline table")
    
                ch = self._peek()
    
                if ch == ",":
                    # Consume comma and continue
                    self._advance()
                    self._skip_inline_ws()
    
                    if self._at_end():
                        self._error("missing closing '}' for inline table")
    
                    ch = self._peek()
                    if ch == "}":
                        # Trailing comma before closing brace -> error
                        self._error("trailing comma in inline table")
                    if ch == ",":
                        self._error("comma without preceding value")
                    # Continue to next key-value pair
                    continue
    
                elif ch == "}":
                    self._advance()
                    if path_prefix is not None:
                        self._set_table_owner(path_prefix, "inline")
                    return result
    
                else:
                    self._error("missing separator between key-value pairs in inline table")


        finally:
            self._nesting_depth -= 1
    def _parse_inline_key(self) -> str:
        """Parse a key inside an inline table: bare, double-quoted, or single-quoted."""
        ch = self._peek()
        if ch == '"':
            return self._parse_quoted_key_string()
        elif ch == "'":
            return self._parse_quoted_key_string()
        elif ch in self._BARE_KEY_CHARS:
            return self._parse_key()
        else:
            self._error("expected key in inline table")

    def _parse_array(self):
        """Parse a TOML array value ``[ ... ]`` → Python ``list``.

        Handles whitespace, newlines, comments between elements and
        around commas.  One optional trailing comma is permitted.
        Raises ``TOMLDecodeError`` for leading / double commas,
        missing separators, missing closing bracket, and junk after
        the closing bracket (the last is handled by the caller).
        """
        # Nesting-depth guard: error is raised at the opening '['.
        if self._nesting_depth >= self._MAX_NESTING:
            self._error("array nesting depth exceeds maximum")
        self._nesting_depth += 1
        try:
            assert self._peek() == "["
            self._advance()  # consume '['
            arr: list = []
    
            while True:
                self._skip_ws_newlines_comments()
    
                if self._at_end():
                    self._error("missing closing bracket for array")
    
                ch = self._peek()
    
                # Closing bracket → end of array
                if ch == "]":
                    self._advance()  # consume ']'
                    break
    
                # Comma without preceding value → leading or double comma
                if ch == ",":
                    self._error("comma without preceding value")
    
                # Inline tables are not yet implemented (later area)
                # Inline tables: parse inline table value
                if ch == "{":
                    val = self._parse_inline_table()
                    arr.append(val)
                    # Continue to the normal post-value handling below
                else:
                    # Parse the value element
                    val = self._parse_value()
                    arr.append(val)
    
                # After value: skip whitespace/newlines/comments
                self._skip_ws_newlines_comments()
    
                if self._at_end():
                    self._error("missing closing bracket for array")
    
                ch = self._peek()
    
                if ch == ",":
                    # Consume comma and continue to next element
                    self._advance()
                    self._skip_ws_newlines_comments()
    
                    if self._at_end():
                        self._error("missing closing bracket for array")
    
                    ch = self._peek()
    
                    if ch == "]":
                        # Trailing comma: consume ']' and break
                        self._advance()
                        break
    
                    if ch == ",":
                        # Double comma
                        self._error("comma without preceding value")
    
                    # Otherwise: continue loop to parse next element
                    continue
    
                elif ch == "]":
                    self._advance()
                    break
    
                else:
                    # Not a comma or closing bracket after value
                    self._error(
                        "missing separator between array elements"
                    )
    
            return arr

        finally:
            self._nesting_depth -= 1

    # -- value dispatcher --
    # One clearly marked hook per value kind.  Each hook parses a specific
    # value type and raises TOMLDecodeError on invalid input.

    def _parse_value(self, inline_path: str | None = None):
        """Dispatch to the appropriate value parser.

        Returns the parsed Python value.

        *inline_path* — if the value being parsed is an inline table and the
        caller knows its full dotted path from root, pass it so the inline
        table can be marked frozen.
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

        # ── inf / nan (IMPLEMENTED) ──────────────────────────────────
        if ch == "i":
            err_line = self._line
            err_col = self._col
            result = self._parse_inf()
            self._check_number_terminator(err_line, err_col)
            return result
        if ch == "n":
            err_line = self._line
            err_col = self._col
            result = self._parse_nan()
            self._check_number_terminator(err_line, err_col)
            return result

        # ── strings (IMPLEMENTED) ────────────────────────────────────
        if ch in '"\'':
            return self._parse_string_value()

        # ── numbers (IMPLEMENTED) ────────────────────────────────────
        if ch in "0123456789+-":
            return self._parse_number()

        # ── arrays (IMPLEMENTED) ─────────────────────────────────────
        if ch == "[":
            return self._parse_array()

        # ── inline tables ────────────────────────────────────────────
        if ch == "{":
            return self._parse_inline_table(inline_path)

        # ── unrecognized character (definitely invalid) ──────────────
        self._error("invalid value")
