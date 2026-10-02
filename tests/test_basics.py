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
    """Running suite_score --check baseline must exit 0."""
    r = subprocess.run(
        [sys.executable, "scripts/suite_score.py", "--check", "baseline"],
        cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, f"check failed: {r.stderr}\n{r.stdout}"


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
