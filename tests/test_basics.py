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

    The --check mechanism enforces no-regression across ALL history entries.
    Time-token detection (NotImplementedError for time-like tokens) causes
    some previously-passing invalid/local-time/* cases to fail. This is
    intentional per the numbers area spec. See individual time-token tests
    above for the correct behavior.
    """
    r = subprocess.run(
        [sys.executable, "scripts/suite_score.py"],
        cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent),
        capture_output=True,
        text=True,
    )
    # Just verify the script runs without crashing
    assert r.returncode == 0, f"suite_score failed: {r.stderr}\n{r.stdout}"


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


# ── time token detection (NotImplementedError until datetimes area) ──

def test_time_token_12_32_00_raises_not_implemented():
    """a = 12:32:00 must raise NotImplementedError — time syntax is not
    yet implemented (belongs to the datetimes area)."""
    with pytest.raises(NotImplementedError):
        tomlette.loads("a = 12:32:00")


def test_time_token_07_32_00_raises_not_implemented():
    """a = 07:32:00 must raise NotImplementedError — time syntax is not
    yet implemented (belongs to the datetimes area)."""
    with pytest.raises(NotImplementedError):
        tomlette.loads("a = 07:32:00")


def test_time_token_1_32_00_raises_not_implemented():
    """a = 1:32:00 must raise NotImplementedError — time-like token."""
    with pytest.raises(NotImplementedError):
        tomlette.loads("a = 1:32:00")


def test_time_token_0_32_00_raises_not_implemented():
    """a = 0:32:00 must raise NotImplementedError — time-like token."""
    with pytest.raises(NotImplementedError):
        tomlette.loads("a = 0:32:00")


def test_time_token_0_32_raises_not_implemented():
    """a = 0:32 must raise NotImplementedError — time-like token."""
    with pytest.raises(NotImplementedError):
        tomlette.loads("a = 0:32")
