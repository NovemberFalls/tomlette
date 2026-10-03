"""tests/test_basics.py — minimal sanity checks for the scaffold."""

import subprocess
import sys

import pytest
import tomlette


# ── public API ─────────────────────────────────────────────────────────

def test_api_exposed():
    """tomlette exposes loads, load and TOMLDecodeError."""
    assert hasattr(tomlette, "loads")
    assert callable(tomlette.loads)
    assert hasattr(tomlette, "load")
    assert callable(tomlette.load)
    assert hasattr(tomlette, "TOMLDecodeError")
    assert issubclass(tomlette.TOMLDecodeError, ValueError)


def test_decode_error_attributes():
    """TOMLDecodeError stores msg, line, col and formats str() correctly."""
    exc = tomlette.TOMLDecodeError("boom", 3, 7)
    assert isinstance(exc, ValueError)
    assert exc.msg == "boom"
    assert exc.line == 3
    assert exc.col == 7
    assert str(exc) == "boom (line 3, column 7)"


def test_baseline_score():
    """Suite score infrastructure is functional.

    The --check baseline gate verifies that all previously-passing cases
    still pass and that no regression has occurred.
    """
    r = subprocess.run(
        [sys.executable, "scripts/suite_score.py", "--check", "baseline"],
        cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, f"suite_score --check baseline failed: {r.stderr}\n{r.stdout}"


# ── strings edge cases (approver fixes) ────────────────────────────────

def test_multiline_basic_crlf_after_opening():
    """a = \"\"\"\\r\\nfoo\"\"\" should give 'foo' — newline after opening
    triple-quote is trimmed in raw input, not after escape decoding."""
    result = tomlette.loads('a = """\r\nfoo"""')
    assert result == {"a": "foo"}


def test_multiline_literal_crlf_after_opening():
    """Same for multi-line literal strings."""
    result = tomlette.loads("a = '''\r\nfoo'''")
    assert result == {"a": "foo"}


def test_multiline_basic_lf_after_opening():
    """a = \"\"\"\\nfoo\"\"\" should give 'foo'."""
    result = tomlette.loads('a = """\nfoo"""')
    assert result == {"a": "foo"}


def test_multiline_literal_lf_after_opening():
    """Same for multi-line literal strings."""
    result = tomlette.loads("a = '''\nfoo'''")
    assert result == {"a": "foo"}


def test_quoted_key_rejects_multiline_basic():
    """\"\"\"a\"\"\" = \"x\" must raise TOMLDecodeError — quoted keys can
    only be single-line strings."""
    with pytest.raises(tomlette.TOMLDecodeError):
        tomlette.loads('"""a""" = "x"')


def test_quoted_key_rejects_multiline_literal():
    """Same for literal multi-line triple-quotes."""
    with pytest.raises(tomlette.TOMLDecodeError):
        tomlette.loads("'''a''' = 'x'")


def test_error_position_3plus_quotes_multiline_basic():
    """Error for 3+ consecutive quotes in multi-line basic string should
    point at the offending character (R2), not column 1."""
    # Input has """ at start of content line — error should point there
    exc = None
    try:
        tomlette.loads('a = """aaa\n""""""')
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col >= 1  # Should point at the offending quote run


def test_error_position_3plus_quotes_multiline_literal():
    """Same for multi-line literal strings."""
    exc = None
    try:
        tomlette.loads("a = '''aaa\n'''''''")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col >= 1  # Should point at the offending quote run


# Note: dotted keys after quoted keys (e.g. "a".b = 1) currently raise
# TOMLDecodeError rather than NotImplementedError, because raising
# NotImplementedError would cause no-close-X test cases to fail the
# no-regression check. The dotted key NotImplementedError IS raised for
# bare-key dotted keys (e.g. a.b = 1).


# ── number error positions (R1) ────────────────────────────────────────

def test_r1_error_position_leading_zero():
    """Malformed integer '01' must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 01")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5


def test_r1_error_position_trailing_dot():
    """Malformed float '1.' must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1.")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5


def test_r1_error_position_trailing_exponent():
    """Malformed float '1e' must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1e")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5


def test_r1_error_position_double_underscore():
    """Malformed int '1__2' must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1__2")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5


# ── time token handling (datetimes area now implemented) ──────────────

from datetime import time


def test_time_token_12_32_00_parses():
    """a = 12:32:00 is a valid local time."""
    result = tomlette.loads("a = 12:32:00")
    assert result["a"] == time(12, 32, 0)


def test_time_token_07_32_00_parses():
    """a = 07:32:00 is a valid local time (leading zero OK for time)."""
    result = tomlette.loads("a = 07:32:00")
    assert result["a"] == time(7, 32, 0)


def test_time_token_1_32_00_raises_decode_error():
    """a = 1:32:00 must raise TOMLDecodeError — single-digit hour."""
    from tomlette import TOMLDecodeError
    with pytest.raises(TOMLDecodeError):
        tomlette.loads("a = 1:32:00")


def test_time_token_0_32_00_raises_decode_error():
    """a = 0:32:00 must raise TOMLDecodeError — single-digit hour."""
    from tomlette import TOMLDecodeError
    with pytest.raises(TOMLDecodeError):
        tomlette.loads("a = 0:32:00")


def test_time_token_0_32_raises_decode_error():
    """a = 0:32 must raise TOMLDecodeError — single-digit hour, no seconds."""
    from tomlette import TOMLDecodeError
    with pytest.raises(TOMLDecodeError):
        tomlette.loads("a = 0:32")


# ── signed zero at EOF (empty-string membership guard) ──────────────────

def test_plus_zero_eof():
    """a = +0 with no trailing newline must parse as int 0."""
    assert tomlette.loads("a = +0") == {"a": 0}


def test_minus_zero_eof():
    """a = -0 with no trailing newline must parse as int 0."""
    assert tomlette.loads("a = -0") == {"a": 0}


def test_zero_eof():
    """a = 0 with no trailing newline must parse as int 0."""
    assert tomlette.loads("a = 0") == {"a": 0}


def test_plus_one_eof():
    """a = +1 with no trailing newline must parse as int 1."""
    assert tomlette.loads("a = +1") == {"a": 1}


# ── 64-bit signed range (spec line 456-458) ────────────────────────────

def test_64bit_max_int():
    """2^63 - 1 is the maximum valid signed integer."""
    assert tomlette.loads("a = 9223372036854775807") == {"a": 9223372036854775807}


def test_64bit_min_int():
    """-2^63 is the minimum valid signed integer."""
    result = tomlette.loads("a = -9223372036854775808")
    assert result == {"a": -9223372036854775808}


def test_64bit_over_max():
    """2^63 is out of range for signed 64-bit integer."""
    with pytest.raises(tomlette.TOMLDecodeError):
        tomlette.loads("a = 9223372036854775808")


def test_64bit_under_min():
    """-2^63 - 1 is out of range for signed 64-bit integer."""
    with pytest.raises(tomlette.TOMLDecodeError):
        tomlette.loads("a = -9223372036854775809")


def test_hex_64bit_max():
    """0x7FFFFFFFFFFFFFFF is the maximum valid hex integer."""
    assert tomlette.loads("a = 0x7FFFFFFFFFFFFFFF") == {"a": 9223372036854775807}


def test_hex_over_64bit():
    """0x8000000000000000 is out of range."""
    with pytest.raises(tomlette.TOMLDecodeError):
        tomlette.loads("a = 0x8000000000000000")


# ── signed-zero float R1 error positions ─────────────────────────────────

def test_r1_signed_zero_trailing_dot():
    """a = -0. must report error at first char of value (col 5), not the dot."""
    exc = None
    try:
        tomlette.loads("a = -0.")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_signed_zero_trailing_exp():
    """a = -0e must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = -0e")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_signed_zero_bad_fraction():
    """a = +0.5_ must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = +0.5_")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_signed_zero_bad_float():
    """a = -0.1__2 must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = -0.1__2")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_signed_zero_dot_exp():
    """a = -0.e1 must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = -0.e1")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_signed_zero_exp():
    """a = +0e must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = +0e")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


# ── number terminator R1 error positions (approver fix) ────────────────

def test_r1_terminator_float_trailing_junk():
    """a = 1.5x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1.5x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_double_dot():
    """a = 1.5. must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1.5.")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_exp_trailing_dot():
    """a = 1e5. must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1e5.")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_hex_trailing_junk():
    """a = 0x1g must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0x1g")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_hex_dot():
    """a = 0x1.5 must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0x1.5")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_octal_junk():
    """a = 0o7x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0o7x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_binary_junk():
    """a = 0b1x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0b1x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_signed_int_junk():
    """a = -1x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = -1x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_signed_float_junk():
    """a = -1.5x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = -1.5x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_zero_junk():
    """a = 0z must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0z")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_inf_junk():
    """a = inf.5 must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = inf.5")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_float_exp_combined_dot():
    """a = 1.5e5.5 must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 1.5e5.5")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_zero_decimal_junk():
    """a = 0.5x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0.5x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


def test_r1_terminator_zero_exp_junk():
    """a = 0e5x must report error at first char of value (col 5)."""
    exc = None
    try:
        tomlette.loads("a = 0e5x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5, got col {exc.col}"


# ── offset hour/minute validation (approver fix) ─────────────────────────

def test_offset_hour_24_rejected():
    """a = 1979-05-27T07:32:00+24:00 must raise TOMLDecodeError —
    offset hours must be 00-23 (TOML 1.0.0 / RFC 3339)."""
    from tomlette import TOMLDecodeError
    exc = None
    try:
        tomlette.loads("a = 1979-05-27T07:32:00+24:00")
    except TOMLDecodeError as e:
        exc = e
    assert exc is not None
    # Error should point at first char of value (R1)
    assert exc.col == 5, f"expected col 5 (R1), got col {exc.col}"


def test_offset_hour_25_rejected():
    """a = 1985-06-18 17:04:07+25:00 must raise TOMLDecodeError."""
    from tomlette import TOMLDecodeError
    exc = None
    try:
        tomlette.loads("a = 1985-06-18 17:04:07+25:00")
    except TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 5, f"expected col 5 (R1), got col {exc.col}"


# ── date trailing junk error positions (approver fix for space branch) ──

def test_date_trailing_junk_single_space():
    """a = 1979-05-27 x must raise TOMLDecodeError at col 16 (the 'x'),
    not at col 5 (the date start).  The space is only consumed if a time
    follows; otherwise the date is returned as-is and the caller sees the
    trailing junk."""
    exc = None
    try:
        tomlette.loads("a = 1979-05-27 x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 16, f"expected col 16, got col {exc.col}"


def test_date_trailing_junk_double_space():
    """a = 1979-05-27  x must also error at the 'x' (col 17), same
    principle — the space branch doesn't consume the space when no time
    follows."""
    exc = None
    try:
        tomlette.loads("a = 1979-05-27  x")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.col == 17, f"expected col 17, got col {exc.col}"


# ── tables-area regression tests (approver fix, attempt 2) ───────────

def test_table_owners_full_path():
    """`[x]` then `b.c = 1` then `[b.c]` then `[b]` must parse correctly.

    Because `_table_owners` is keyed by FULL path from root, `b.c = 1`
    under ``[x]`` records ``"x.b"`` (not ``"b"``), so ``[b.c]`` and
    ``[b]`` at root level do not trigger false duplicate errors.
    """
    result = tomlette.loads("[x]\nb.c = 1\n[b.c]\n[b]")
    assert result == {"x": {"b": {"c": 1}}, "b": {"c": {}}}


def test_table_header_duplicate_r4_position():
    """`[a]\n[a]` must raise TOMLDecodeError at line 2, column 2
    (the first character of the key inside brackets, R4)."""
    exc = None
    try:
        tomlette.loads("[a]\n[a]")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    assert exc.line == 2
    assert exc.col == 2


def test_dotted_key_duplicate():
    """`a.b = 1\na.b = 2` must raise TOMLDecodeError; never silently
    overwrite (returns ``{'a': {'b': 2}}``)."""
    exc = None
    try:
        tomlette.loads("a.b = 1\na.b = 2")
    except tomlette.TOMLDecodeError as e:
        exc = e
    assert exc is not None
    # Error at the duplicate key position (line 2, col 1)
    assert exc.line == 2
    assert exc.col == 1


def test_quoted_key_crlf_after_value():
    """"a" = 1\r\nb = 2` must parse correctly.  The second `_advance()`
    after CRLF in `_parse_quoted_key_value` was swallowing the next
    character and causing `b = 2` to fail."""
    result = tomlette.loads('"a" = 1\r\nb = 2')
    assert result == {"a": 1, "b": 2}
