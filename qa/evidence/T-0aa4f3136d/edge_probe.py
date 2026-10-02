"""Edge-case probes for the approver's feedback items (strings area).

Verifies the four approver feedback items plus surrounding edge cases. Run:
    python3 qa/evidence/T-0aa4f3136d/edge_probe.py
Exit 0 iff all pass.
"""
import os
import sys
_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, _root)
import tomlette

DQ = '"'
SQ = "'"


def ml_basic(content: str) -> str:
    """Build a multi-line basic string with raw content between triple quotes."""
    return 'a = ' + DQ * 3 + content + DQ * 3


def ml_literal(content: str) -> str:
    return "a = " + SQ * 3 + content + SQ * 3


# --- Item 1: newline right after opening triple-quote trimmed in RAW input ---
# (backslash-r/backslash-n are handled in _advance, not by post-decode stripping)
assert tomlette.loads(ml_basic("\nfoo")) == {"a": "foo"}, "basic LF trim"
assert tomlette.loads(ml_basic("\r\nfoo")) == {"a": "foo"}, "basic CRLF trim (was 'oo')"
assert tomlette.loads(ml_literal("\nfoo")) == {"a": "foo"}, "literal LF trim"
assert tomlette.loads(ml_literal("\r\nfoo")) == {"a": "foo"}, "literal CRLF trim (was 'oo')"

# --- Line-ending backslash in multi-line BASIC trims ws + newlines ---
assert tomlette.loads(ml_basic("foo\\\nbar")) == {"a": "foobar"}, "bs + LF"
assert tomlette.loads(ml_basic("foo\\\r\nbar")) == {"a": "foobar"}, "bs + CRLF"
assert tomlette.loads(ml_basic("foo\\\n   \n bar")) == {"a": "foobar"}, "bs + ws + blank"
assert tomlette.loads(ml_basic("foo\\\n\n\n bar")) == {"a": "foobar"}, "bs + multiple blanks"

# --- A \n escape (backslash + letter n) is a DIFFERENT thing from line-end bs ---
assert tomlette.loads(ml_basic("foo\\nbar")) == {"a": "foo\nbar"}, "\\n escape not line-end"

# --- Multi-line LITERAL: LF / CRLF are content, bare CR is not ---
assert tomlette.loads(ml_literal("ab\nc")) == {"a": "ab\nc"}, "literal LF content"
assert tomlette.loads(ml_literal("ab\r\nc")) == {"a": "ab\r\nc"}, "literal CRLF content"
try:
    tomlette.loads(ml_basic("ab\rc"))
    raise AssertionError("expected error for bare CR in basic")
except tomlette.TOMLDecodeError:
    pass
try:
    tomlette.loads(ml_literal("ab\rc"))
    raise AssertionError("expected error for bare CR in literal")
except tomlette.TOMLDecodeError:
    pass

# --- Item 3: quoted keys must be single-line only (reject triple-quoted) ---
for t in ['"""a""" = "x"', "'''a''' = 'x'"]:
    try:
        tomlette.loads(t)
        raise AssertionError("expected error for %r" % t)
    except tomlette.TOMLDecodeError as e:
        assert e.line >= 1 and e.col >= 1, (t, e.line, e.col)
# single-line quoted keys parse fine
assert tomlette.loads('"""key""" = "v"') == {"key": "v"}
assert tomlette.loads("'''key''' = 'v'") == {"key": "v"}
assert tomlette.loads('"\u00e9" = "v"') == {'\u00e9': "v"}, "unicode-escaped key"
assert tomlette.loads('"" = "v"') == {"": "v"}, "empty quoted key"

# --- Item 4: 3-or-more quote run error points at a real position (R2) ---
# 6+ consecutive closing-side quotes => error; 3/4/5 => 0/1/2 content quotes.
for k in (0, 1, 2):
    assert tomlette.loads(ml_basic("x\n" + DQ * (3 + k))) == {"a": "x\n" + DQ * k}, \
        "k=%d content quotes" % k
try:
    tomlette.loads(ml_basic("x\n" + DQ * 6))
    raise AssertionError("expected error for 6 quotes")
except tomlette.TOMLDecodeError as e:
    assert e.line >= 1 and e.col >= 1, ("six quotes", e.line, e.col)
try:
    tomlette.loads(ml_literal("x\n" + SQ * 6))
    raise AssertionError("expected error for 6 apostrophes")
except tomlette.TOMLDecodeError as e:
    assert e.line >= 1 and e.col >= 1, ("six apostrophes", e.line, e.col)

# --- Escapes: the full set, and the errors the task calls out ---
assert tomlette.loads('a = "x\\b\\t\\n\\f\\r"') == {"a": "\b\t\n\f\r"}, "b/t/n/f/r"
assert tomlette.loads('a = "\\\\"') == {"a": "\\"}, "backslash escape"
assert tomlette.loads('a = "\\\""') == {"a": DQ}, "quote escape"
assert tomlette.loads('a = "\\u0041"') == {"a": "A"}, "short uni escape"
assert tomlette.loads('a = "\\U0001F600"') == {"a": "\U0001F600"}, "long uni escape"

# errors: bad escapes, out-of-range / surrogates
def expect_err(t):
    try:
        tomlette.loads(t)
        raise AssertionError("expected error for %r" % t)
    except tomlette.TOMLDecodeError as e:
        assert e.line >= 1 and e.col >= 1

expect_err('a = "\\x41"')        # backslash-x
expect_err('a = "\\e"')          # backslash-e
expect_err('a = "\\ud800"')      # surrogate
expect_err('a = "\\udfff"')      # high surrogate
expect_err('a = "\\U99999999"')  # above 0x10FFFF
expect_err('a = "\"')            # unterminated
expect_err('a = "a\nb"')         # raw LF in basic
expect_err("a = 'a\nb'")         # raw LF in literal
expect_err('a = "\u007f"')       # (raw? no) -- just a control check below
try:
    tomlette.loads('a = "ab\x08c"')  # raw control (backspace) in basic
    raise AssertionError("expected error for raw control in basic")
except tomlette.TOMLDecodeError:
    pass

print("ALL APPROVER EDGE CASES PASS")
