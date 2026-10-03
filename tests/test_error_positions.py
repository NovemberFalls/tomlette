"""tests/test_error_positions.py — focused tests for error positioning.

Each test verifies that tomlette raises TOMLDecodeError with the correct
(line, col) for a specific error scenario, exercising R1–R4 of the
error-position convention documented in docs/CONTRACT.md.
"""

from __future__ import annotations

import io
from datetime import date

import pytest

import tomlette
from tomlette import TOMLDecodeError


# ── R1: malformed value tokens ───────────────────────────────────────

def test_r1_leading_zero_col():
    """'a = 01' → error at first char of value (col 5)."""
    exc = _capture("a = 01\n")
    assert exc.col == 5, f"R1: expected col 5, got {exc.col}"


def test_r1_trailing_dot_col():
    """'a = 1.' → error at first char of value (col 5)."""
    exc = _capture("a = 1.\n")
    assert exc.col == 5, f"R1: expected col 5, got {exc.col}"


def test_r1_trailing_exp_col():
    """'a = 1e' → error at first char of value (col 5)."""
    exc = _capture("a = 1e\n")
    assert exc.col == 5, f"R1: expected col 5, got {exc.col}"


def test_r1_unknown_underscore_in_int_col():
    """'a = 1__2' → error at first char of value (col 5)."""
    exc = _capture("a = 1__2\n")
    assert exc.col == 5, f"R1: expected col 5, got {exc.col}"


# ── R2: errors inside strings ────────────────────────────────────────

def test_r2_bad_escape_points_at_backslash():
    """'x = "a\\qb"' → error at the backslash (col 7), not at 'q'.

    R2: the offending character is the backslash.
    """
    exc = _capture('x = "a\\qb"\n')
    assert exc.col == 7, f"R2 bad-escape: expected col 7, got {exc.col}"


def test_r2_raw_newline_in_basic_string():
    """'x = "abc\\n' → error at the newline (col 9).

    R2: raw newline is the offending character.
    """
    exc = _capture('x = "abc\n')
    assert exc.col == 9, f"R2 raw-newline: expected col 9, got {exc.col}"


def test_r2_control_char_in_basic_string():
    """'x = "a\\x00b"' → error at the control char (col 7).

    R2: the control character itself is the offending character.
    """
    exc = _capture('x = "a\x00b"\n')
    assert exc.col == 7, f"R2 control: expected col 7, got {exc.col}"


def test_r2_surrogate_escape_points_at_backslash():
    r"""'a = "\uD800"' -> error at the backslash (col 6), R2.

    The surrogate code point error must point at the backslash,
    not at the character after the escape (the closing quote, col 12).
    """
    exc = _capture(r'a = "\ud800"\n')
    assert exc.line == 1
    assert exc.col == 6, f"R2 surrogate: expected col 6, got {exc.col}"


def test_r2_upper_surrogate_escape_points_at_backslash():
    r"""'a = "\UFFFFFFFF"' -> error at the backslash (col 6), R2.

    The above-0x10FFFF code point error must point at the backslash,
    not at the character after the escape (col 16).
    """
    exc = _capture(r'a = "\Uffffffff"\n')
    assert exc.line == 1
    assert exc.col == 6, f"R2 U+FFFF: expected col 6, got {exc.col}"


def test_r2_surrogate_in_multiline_string():
    r'''a = """\ud800""" -> error at col 8, R2.

    Multi-line basic strings use the same escape decoder.
    The """ takes cols 5-7, backslash is at col 8.
    '''
    exc = _capture(r'a = """\ud800"""')
    assert exc.line == 1
    assert exc.col == 8, f"R2 multiline surrogate: expected col 8, got {exc.col}"


def test_r2_escape_in_quoted_key():
    r"""'[ "\uD800" ] = 1' -> error at col 4 (backslash), R2.

    Escapes in quoted keys go through the same _parse_basic_escape path.
    """
    exc = _capture(r'[ "\ud800" ] = 1')
    assert exc.line == 1
    assert exc.col == 4, f"R2 key escape: expected col 4, got {exc.col}"


def test_r2_unknown_escape_regression():
    r"""'a = "test\q"' -> error at the backslash (col 10), R2.

    Regression test: unknown escape sequences must point at the backslash.
    """
    exc = _capture(r'a = "test\q"\n')
    assert exc.col == 10, f"R2 unknown escape: expected col 10, got {exc.col}"


# ── R3: unexpected / missing characters ──────────────────────────────

def test_r3_unterminated_array_eof():
    """'a = [1, 2\\n' → error at col 1 of line 2 (the missing ']')."""
    exc = _capture("a = [1, 2\n")
    assert exc.line == 2
    assert exc.col == 1


def test_r3_missing_closing_bracket_table_header():
    """'[a\\n' → error at col 3 (the first char missing after '[')."""
    exc = _capture("[a\n")
    assert exc.line == 1
    assert exc.col == 3


def test_r3_text_after_key_value():
    """'a = 1 b = 2\\n' → error at col 7 (the 'b' after the number).

    R3: the unexpected character is reported at its actual position.
    """
    exc = _capture("a = 1 b = 2\n")
    assert exc.line == 1
    assert exc.col == 7


# ── R4: redefinition errors ──────────────────────────────────────────

def test_r4_duplicate_key_first_char():
    """'a = 1\\na = 2\\n' → error at col 1 of line 2 (the 'a')."""
    exc = _capture("a = 1\na = 2\n")
    assert exc.line == 2
    assert exc.col == 1


def test_r4_duplicate_table_header():
    """'[a]\\n[a]\\n' → error at col 2 of line 4 (the 'a' inside brackets).

    R4: first character of the offending key, i.e. inside the brackets.
    """
    exc = _capture("[a]\nb = 1\n\n[a]\n")
    assert exc.line == 4
    assert exc.col == 2


def test_r4_dotted_redefinition():
    """'a.b = 1\\na.b.c = 2\\n' → error at col 1 of line 2 (the 'a')."""
    exc = _capture("a.b = 1\na.b.c = 2\n")
    assert exc.line == 2
    assert exc.col == 1


# ── Unicode / CRLF / tab edge cases ──────────────────────────────────

def test_error_position_crlf_line_3():
    """CRLF line endings: 'a = 1\\r\\nb = 2\\r\\nc = $\\r\\n' → line 3, col 5."""
    exc = _capture("a = 1\r\nb = 2\r\nc = $\r\n")
    assert exc.line == 3
    assert exc.col == 5


def test_error_position_non_ascii_columns():
    """Unicode chars count as 1 column each: 'a = "h\\u00e9\\u00e9" x\\n'
    → col 11 (past the two é chars)."""
    exc = _capture('a = "h\u00e9\u00e9" x\n')
    assert exc.col == 11


def test_error_position_tab_column():
    """A tab counts as 1 column: '\\tx = ?\\n' → col 6 (tab=1, x=2, =3,
    space=4, ?=5, col 6 is after)."""
    exc = _capture("\tx = ?\n")
    assert exc.col == 6


# ── Error message format ─────────────────────────────────────────────

def test_error_str_format():
    """str(exc) must be '<msg> (line L, column C)."""
    exc = _capture("a = 01\n")
    expected = f"leading zero not allowed (line 1, column 5)"
    assert str(exc) == expected, f"str format: {str(exc)!r} != {expected!r}"


def test_error_is_value_error():
    """TOMLDecodeError must be a ValueError subclass."""
    assert issubclass(TOMLDecodeError, ValueError)
    exc = _capture("a = 01\n")
    assert isinstance(exc, ValueError)


# ── Invalid UTF-8 ────────────────────────────────────────────────────

def test_load_invalid_utf8_raises_toml_decode_error():
    """Invalid bytes in a file must raise TOMLDecodeError, not ValueError."""
    # 0x80 is an invalid UTF-8 continuation byte
    with pytest.raises(TOMLDecodeError) as exc_info:
        tomlette.load(io.BytesIO(b"\x80"))
    exc = exc_info.value
    assert exc.line >= 1
    assert exc.col >= 1
    assert "invalid UTF-8" in exc.msg


def test_load_invalid_utf8_sensible_line_col():
    """The (line, col) for invalid UTF-8 should point near the bad byte."""
    data = b"hello world \xff more text\nnext line\n"
    with pytest.raises(TOMLDecodeError) as exc_info:
        tomlette.load(io.BytesIO(data))
    exc = exc_info.value
    # The bad byte is at position 12 (0-based) in the text, which is col 13 (1-based)
    assert exc.line == 1
    assert exc.col == 13


# ── No leaked exceptions ─────────────────────────────────────────────

def test_no_index_error_on_bad_input():
    """A large variety of garbage inputs must never raise IndexError."""
    garbage_inputs = [
        "]", "{", "}", "[[", "]]",
        "1]", "1}", "a]", "a}",
        "===\n", "!!!\n",
        "\x00\n", "\x01\x02\x03\n",
        '"\x01\n', "'\x01\n",
        "[\n", "{\n",
        "[]]\n", "{{}}\n",
        ",\n", ".\n", "::\n",
    ]
    for inp in garbage_inputs:
        with pytest.raises(TOMLDecodeError):
            tomlette.loads(inp)


def test_no_overflow_error_on_large_integer():
    """Extremely long integer must raise TOMLDecodeError, not OverflowError."""
    big = "a = " + "9" * 1000 + "\n"
    with pytest.raises(TOMLDecodeError):
        tomlette.loads(big)


def test_no_recursion_error_on_deeply_nested_array():
    """Deeply nested arrays must raise TOMLDecodeError, not RecursionError."""
    deeply = "[" * 200 + "]" * 200 + "\n"
    with pytest.raises(TOMLDecodeError):
        tomlette.loads(deeply)


# ── Date-time error position ────────────────────────────────────────

def test_r1_bad_month_error():
    """'d = 1979-13-01\\n' (month 13 invalid) → error at first char of
    value (col 5) per R1.  Note: this is preceded by a comment on line 1
    so the date starts on line 3."""
    exc = _capture("# c\n\nd = 1979-13-01\n")
    assert exc.line == 3
    assert exc.col == 5


# ── End-of-input errors ─────────────────────────────────────────────

def test_error_at_eof_missing_value():
    """'a = ' (no value at EOF) → TOMLDecodeError with some (line, col)."""
    exc = _capture("a = ")
    assert exc.line == 1
    assert exc.col >= 1


def test_error_on_last_line_no_trailing_newline():
    """'a = 01' (no trailing newline) → col 5 still correct."""
    exc = _capture("a = 01")
    assert exc.line == 1
    assert exc.col == 5


# ── R3: half-closed array-of-tables header ──────────────────────────

def test_r3_half_closed_aot_newline():
    """'[[a]\\n' → error at (1, 5): the newline on line 1 is where the
    second ']' was not found (R3)."""
    exc = _capture("[[a]\n")
    assert exc.line == 1
    assert exc.col == 5


def test_r3_half_closed_aot_eof():
    """'[[a]' at EOF → error at (1, 5): just past the last character (R3)."""
    exc = _capture("[[a]")
    assert exc.line == 1
    assert exc.col == 5


def test_r3_half_closed_aot_unexpected_char():
    """'[[a]x]' → error at (1, 5): the 'x' is where the second ']' was
    not found (R3)."""
    exc = _capture("[[a]x]")
    assert exc.line == 1
    assert exc.col == 5


def test_r3_half_closed_aot_space():
    """'[[a] ]' → error at (1, 5): the space is where the second ']' was
    not found (R3)."""
    exc = _capture("[[a] ]")
    assert exc.line == 1
    assert exc.col == 5


# ── R4: inline-table dotted-key redefinition ─────────────────────────

def test_r4_inline_table_duplicate_dotted_key():
    """'a = {x = 1, x.y = 2}' → error at col 13 (the 'x' in 'x.y').

    R4: first character of the offending dotted key.
    The key 'x.y' starts at position 13 (0-based: 12, 1-based: 13).
    """
    exc = _capture("a = {x = 1, x.y = 2}")
    assert exc.line == 1
    assert exc.col == 13


def test_r4_inline_table_duplicate_nested_dotted_key():
    """'a = {x.y = 1, x.y.z = 2}' → error at col 15 (the 'x' in 'x.y.z').

    R4: first character of the offending dotted key.
    """
    exc = _capture("a = {x.y = 1, x.y.z = 2}")
    assert exc.line == 1
    assert exc.col == 15


def test_r4_inline_table_dotted_into_header_table():
    """'a = { b = {c=1}, b.d = 2 }' → error at col 18 (the 'b' in 'b.d').

    R4: the 'cannot create sub-table because parent is not a table'
    error for a dotted key in an inline table must point at the start
    of the dotted key, not at the current cursor position after the value.
    """
    exc = _capture("a = { b = {c=1}, b.d = 2 }")
    assert exc.line == 1
    assert exc.col == 18


def test_r4_inline_table_in_array_dotted_redefinition():
    """'t = [1, {x = 1, x.y = 2}, 3]' → error at col 17 (the 'x' in 'x.y').

    R4: first character of the offending dotted key inside an inline
    table that is itself inside an array.
    """
    exc = _capture("t = [1, {x = 1, x.y = 2}, 3]")
    assert exc.line == 1
    assert exc.col == 17


def test_r4_inline_table_frozen_by_dotted_key():
    """'a = {x.y = 1}\na.x = 2' → error at col 1 (the 'a' in 'a.x').

    When a dotted key creates an intermediate sub-table inside an inline
    table, that intermediate table is NOT frozen. But the parent inline
    table (path 'a') IS frozen, so a later dotted key trying to add to 'a'
    via 'a.x' must raise at the first character of the dotted key 'a.x',
    which is 'a' at col 1.
    """
    exc = _capture("a = {x.y = 1}\na.x = 2")
    assert exc.line == 2
    assert exc.col == 1


# ── Helper ───────────────────────────────────────────────────────────

def _capture(toml_text: str) -> TOMLDecodeError:
    """Run loads(toml_text) and return the raised TOMLDecodeError."""
    with pytest.raises(TOMLDecodeError) as exc_info:
        tomlette.loads(toml_text)
    return exc_info.value
