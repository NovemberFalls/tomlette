#!/usr/bin/env python3
"""Independent verifier for the LEXER area (attempt 5).

Reproduces the scorer's exact pass/fail logic on each of the 43 lexer-area
cases with explicit exception-type capture, then runs targeted probes for the
defects the two prior approver rejections flagged:
  * CRLF comment terminator must be allowed (loads('# c\\r\\na=true\\r\\n')=={'a':True})
  * bare CR in invalid/control/bare-cr must be reported at line 2 col 1
  * control chars in comments (strings-area) rejected, not silently parsed
  * quoted / dotted keys raise NotImplementedError (never TDE, never silent-parse)
  * R1: boolean errors point at the FIRST char of the value
  * strict UTF-8 / BOM / UTF-16 / surrogate -> TDE with real (line,col)
Exit 0 iff every check is green.
"""

import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.abspath("C:/Code/Personal/tomlette"))
sys.path.insert(0, os.path.abspath("."))

BASE = "tests/toml-test"
from tomlette import loads, load, TOMLDecodeError
import scripts.suite_score as scorer
import tomlette

FAIL = []

def note(name, ok, detail):
    tag = "OK " if ok else "FAIL"
    print(f"  [{tag}] {name}: {detail}")
    if not ok:
        FAIL.append((name, detail))
    return ok

# ---------------------------------------------------------------------------
# 1. Reproduce the scorer's exact per-case logic for all 43 lexer cases
# ---------------------------------------------------------------------------
def run_case(case_id):
    """Return (passed, reason, excinfo) mirroring scorer._run_suite_case."""
    is_valid = case_id.startswith("valid/")
    toml_path = os.path.join(BASE, case_id + ".toml")
    json_path = os.path.join(BASE, case_id + ".json")
    excinfo = None
    try:
        data = open(toml_path, "rb").read()
    except FileNotFoundError:
        return False, f"missing .toml: {toml_path}", None
    try:
        result = tomlette.load(io.BytesIO(data))
    except TOMLDecodeError as exc:
        if is_valid:
            return False, f"TOMLDecodeError: {exc}", (exc, "TDE")
        return True, "", (None, "TDE")
    except NotImplementedError:
        if is_valid:
            return False, "NotImplementedError (valid should parse)", (None, "NIE")
        return False, "NIE (invalid should be TDE)", (None, "NIE")
    except Exception as exc:
        if is_valid:
            return False, f"exception {type(exc).__name__}: {exc}", (None, type(exc).__name__)
        return False, f"unexpected {type(exc).__name__}: {exc}", (None, "other")

    if is_valid:
        try:
            expected = json.loads(open(json_path, "r", encoding="utf-8").read())
        except FileNotFoundError:
            return False, f"missing .json", None
        tagged = scorer._value_to_tagged(result)
        m, r = scorer._compare_tagged(expected, tagged)
        return m, ("" if m else r), (None, "parse")
    else:
        return False, "invalid should raise TDE but did not", (None, "noexc")

# lexer case ids via the scorer's own _area_for
lexer_ids = []
for cid in scorer._all_case_ids():
    if cid.startswith("error-positions/"):
        continue
    try:
        area = scorer._area_for(cid)
    except ValueError:
        continue
    if area == "lexer":
        lexer_ids.append(cid)

lexer_ids = sorted(lexer_ids)
print(f"\n=== 1. All {len(lexer_ids)} lexer-area cases (scorer logic, explicit exception type) ===")
valid_n = bad_n = silent_n = nie_n = other_n = 0
for cid in lexer_ids:
    ok, reason, (exc, kind) = run_case(cid)
    if kind == "TDE":
        if cid.startswith("valid/"):
            bad_n += 1  # valid case wrongly TDE
        else:
            bad_n = bad_n  # invalid -> TDE (correct)
    # count
    if cid.startswith("valid/"):
        if kind == "parse":
            valid_n += 1
            note(f"valid  {cid}", ok, f"parsed -> exact-value-match={ok}" + (f" ({reason})" if not ok else ""))
        else:
            silent_n += 1 if ok else 0
            note(f"valid  {cid}", False, f"raised {kind} {reason!r} (should parse)")
    else:
        if kind == "TDE":
            bad_n += 1
            note(f"invalid {cid}", True, f"-> TDE (correct reason)")
        elif kind == "NIE":
            nie_n += 1
            note(f"invalid {cid}", False, f"-> NIE (wrong reason, should be TDE)")
        else:
            other_n += 1
            note(f"invalid {cid}", False, f"-> {kind} {reason!r} (wrong)")

print(f"\n    summary: valid-parsed={valid_n}, invalid-TDE={bad_n}, "
      f"valid-raised={silent_n}, invalid-NIE={nie_n}, invalid-other={other_n}")
expected_valid = len([c for c in lexer_ids if c.startswith("valid/")])
expected_invalid = len([c for c in lexer_ids if c.startswith("invalid/")])
if valid_n != expected_valid:
    note(f"count check: valid cases", False, f"parsed {valid_n}/{expected_valid}")
# (invalid-TDE should equal expected_invalid)

# ---------------------------------------------------------------------------
# 2. R1: boolean errors point at FIRST char of the value
# ---------------------------------------------------------------------------
print("\n=== 2. R1 boolean first-char position (real test files + synthetics) ===")

def first_char_col_of_value(toml, key):
    # locate the value start: after 'key = ' (spaces). We'll just report the
    # TDE col for real files.
    return None

# Real test files (space-padded so value is at col 27)
for cid, exp_col in [
    ("invalid/bool/starting-same-false", 27),
    ("invalid/bool/starting-same-true", 27),
]:
    toml = open(os.path.join(BASE, cid + ".toml"), "rb").read()
    try:
        load(io.BytesIO(toml))
        note(f"R1 real {cid}", False, "did not raise")
        continue
    except TOMLDecodeError as exc:
        ok = (exc.line == 1 and exc.col == exp_col)
        note(f"R1 real {cid}", ok,
             f"-> TDE line={exc.line} col={exc.col} (first value char expected col={exp_col}); msg={exc.msg!r}")
    except NotImplementedError:
        note(f"R1 real {cid}", False, "raised NIE (wrong)")

# Synthetic 'a = <bad>' probes -> col 5
for bad in ["falsey","truer","tru","fals","falsify","falsE","trUe","t","f",
           "almost-true","almost-false","almost-true-with-extra",
           "almost-false-with-extra","True","FALSE","t","f"]:
    try:
        loads(f"a = {bad}")
        note(f"R1 synth a={bad}", False, "did not raise (SILENT PARSE?)")
        continue
    except TOMLDecodeError as exc:
        ok = (exc.line == 1 and exc.col == 5)
        note(f"R1 synth a={bad}", ok, f"-> TDE line={exc.line} col={exc.col} (expect col=5)")
    except NotImplementedError:
        note(f"R1 synth a={bad}", False, "NIE (wrong reason)")

# good booleans parse (bool is not the string)
for good, want in [("true", True), ("false", False)]:
    try:
        r = loads(f"a = {good}")
        note(f"R1 good a={good}", (r == {"a": want}), f"-> {r!r} (expect {want!r})")
    except Exception as e:
        note(f"R1 good a={good}", False, f"raised {type(e).__name__}: {e}")

# R3 trailing junk -> expected end of line
try:
    loads("a = true b")
    note("R3 trailing junk 'a = true b'", False, "did not raise")
except TOMLDecodeError as exc:
    note("R3 trailing junk 'a = true b'", (exc.line, exc.col) == (1, 10),
         f"-> TDE line={exc.line} col={exc.col} (expect 1,10) msg={exc.msg!r}")

# ---------------------------------------------------------------------------
# 3. CRLF comment + bare-CR position (prior hop-5 approver demands)
# ---------------------------------------------------------------------------
print("\n=== 3. CRLF-terminated comments & bare-CR position ===")
for src, want in [
    ("# c\r\na = true\r\n", {"a": True}),
    ("a = true # c\r\n", {"a": True}),
    ("# c\r\n", {}),
    ("# leading comment\r\na = true\r\n", {"a": True}),
]:
    try:
        r = loads(src)
        note(f"CRLF comment {src!r}", (r == want), f"-> {r!r} (expect {want})")
    except TOMLDecodeError as exc:
        note(f"CRLF comment {src!r}", False, f"raised TDE line={exc.line} col={exc.col} (should parse)")
    except Exception as e:
        note(f"CRLF comment {src!r}", False, f"raised {type(e).__name__}: {e}")

# bare-cr real file -> line 2 col 1
try:
    with open(os.path.join(BASE, "invalid/control/bare-cr.toml"), "rb") as fh:
        b = fh.read()
    print(f"    bare-cr.toml bytes: {b!r}")
    load(io.BytesIO(b))
    note("bare-cr real file", False, "did not raise")
except TOMLDecodeError as exc:
    ok = (exc.line == 2 and exc.col == 1)
    note("bare-cr real file", ok,
         f"-> TDE line={exc.line} col={exc.col} msg={exc.msg!r} (hop-5 approver wanted line=2 col=1)")
except Exception as e:
    note("bare-cr real file", False, f"raised {type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# 4. Control chars in comments (strings-area) rejected, not silently parsed
# ---------------------------------------------------------------------------
print("\n=== 4. Control chars in comments (should raise TDE) ===")

def comment_forbidden(src):
    """True if the comment body contains a forbidden control char.

    Tab (0x09), LF, and a CR that is part of a CRLF line terminator are
    allowed.  A bare CR (CR not followed by LF) and all other C0/C1
    controls and DEL (0x7F) are forbidden.
    """
    after = src.split("#", 1)[1] if "#" in src else ""
    i, n = 0, len(after)
    while i < n:
        ch = after[i]
        if ch == "\n":
            return False          # line terminator: comment ends (allowed)
        if ch == "\r":
            if i + 1 < n and after[i + 1] == "\n":
                return False      # CRLF terminator (allowed)
            return True           # bare CR -> forbidden
        cp = ord(ch)
        if cp == 0x09:
            i += 1                # tab allowed
            continue
        if (cp <= 0x08) or (0x0B <= cp <= 0x0C) or \
           (0x0E <= cp <= 0x1F) or cp == 0x7F:
            return True           # forbidden control char
        i += 1
    return False

for src in ["#\x00\n", "#\x1b\n", "#a\rb", "#a\x01c\n", "#\x7f\n",
            "# a \t b\n"]:
    want_err = comment_forbidden(src)
    try:
        r = loads(src)
        if want_err:
            note(f"comment {src!r}", False,
                 f"did not raise (SILENT parse!) -> {r!r} (forbidden ctrl present)")
        else:
            note(f"comment {src!r}", (r == {}), f"-> {r!r} (no forbidden ctrl, OK)")
    except TOMLDecodeError as exc:
        if want_err:
            note(f"comment {src!r}", True,
                 f"-> TDE line={exc.line} col={exc.col} (forbidden ctrl, correct)")
        else:
            note(f"comment {src!r}", False,
                 f"raised TDE but no forbidden ctrl: {exc.msg!r}")
    except NotImplementedError:
        note(f"comment {src!r}", False, "NIE (comments in-scope, should be TDE)")
    except Exception as e:
        note(f"comment {src!r}", False, f"raised {type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# 5. Quoted / dotted keys & table headers -> NIE (never TDE, never silent)
# ---------------------------------------------------------------------------
print("\n=== 5. Unsupported keys/headers -> NIE (rule 3) ===")
for src, label in [
    ('"quoted" = true', "quoted key"),
    ("'quoted' = true", "quoted key (single)"),
    ("a.b = true", "dotted key"),
    ("a . b = true", "dotted key (ws)"),
    ("[foo]", "table header [foo]"),
    ("[[foo]]", "array-table header [[foo]]"),
]:
    try:
        r = loads(src)
        note(f"{label} {src!r}", False, f"did not raise (SILENT parse {r!r})")
    except NotImplementedError:
        note(f"{label} {src!r}", True, "-> NotImplementedError (correct)")
    except TOMLDecodeError as exc:
        note(f"{label} {src!r}", False, f"-> TDE {exc.line},{exc.col} (should be NIE)")
    except Exception as e:
        note(f"{label} {src!r}", False, f"-> {type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# 6. Strict UTF-8 / BOM / UTF-16 / surrogate -> TDE with real (line,col)
# ---------------------------------------------------------------------------
print("\n=== 6. Encoding strictness (load/BytesIO) ===")

def enc_probe(label, data):
    try:
        r = load(io.BytesIO(data))
        return label, "PARSED", r
    except TOMLDecodeError as exc:
        return label, "TDE", (exc.line, exc.col, exc.msg)
    except Exception as e:
        return label, type(e).__name__, str(e)

probes = [
    ("leading BOM + a=true", b"\xef\xbb\xbf" + b"a = true"),
    ("in-text BOM", b"a = " + b"\xef\xbb\xbf"),
    ("bad utf8 mid", b"a = " + b"\xc3"),
    ("bad utf8 end", b"a = true " + b"\xff"),
    ("utf16-le bom", b"\xff\xfe" + b"a\x00=\x00t\x00r\x00u\x00e\x00"),
    ("utf16-le no bom", b"a\x00=\x001"),
    ("surrogate via bytes (invalid utf8 surrogate half)", b"\xed\x80\x80"),
]
for label, data in probes:
    lbl, kind, info = enc_probe(label, data)
    if label in ("leading BOM + a=true",):
        note(label, (kind == "PARSED" and info == {'a': True}), f"-> {kind} {info!r}")
    else:
        # expect a TDE (bad-utf8 mid/end give TDE; utf16/surrogate give TDE via decode)
        note(label, (kind == "TDE"), f"-> {kind} {info!r}")

# surrogate code point passed directly to loads (str containing surrogate)
try:
    loads("a = \ud800")
    note("surrogate str -> loads", False, "did not raise")
except Exception as e:
    # loads() does NOT check surrogates (only load() does); per contract loads
    # should still error. Check type.
    ok = isinstance(e, TOMLDecodeError)
    note(f"surrogate str -> loads({chr(0xD800)!r})", ok,
         f"-> {type(e).__name__} {e.msg if isinstance(e,TOMLDecodeError) else e}")

# ---------------------------------------------------------------------------
# 7. Unsupported VALUE syntax -> NIE (never silently parsed)
# ---------------------------------------------------------------------------
print("\n=== 7. Unsupported VALUE kinds -> NIE ===")
for src, label in [
    ('key = "abc"', "basic string"),
    ('key = \'abc\'', "literal string"),
    ('key = 123', "integer"),
    ('key = 1.5', "float"),
    ('key = +1', "plus"),
    ('key = -1', "minus"),
    ('key = 0xff', "hex"),
    ('key = 0o17', "octal"),
    ('key = 0b101', "binary"),
    ('key = inf', "inf"),
    ('key = -inf', "-inf"),
    ('key = nan', "nan"),
    ('key = 2024-01-01', "date-looking"),
    ('key = [1,2]', "array"),
    ('key = {}', "inline table"),
]:
    try:
        r = loads(src)
        note(label, False, f"{src!r} -> SILENT parse {r!r}")
    except NotImplementedError:
        note(label, True, f"{src!r} -> NotImplementedError")
    except TOMLDecodeError as exc:
        note(label, False, f"{src!r} -> TDE {exc.line},{exc.col} (should be NIE)")
    except Exception as e:
        note(label, False, f"{src!r} -> {type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# 8. Every TDE carries a real (line>=1, col>=1)
# ---------------------------------------------------------------------------
print("\n=== 8. Every TDE carries real position (line>=1,col>=1) ===")
# sample: parse each invalid lexer case, capture TDE, assert positions >=1
badpos = 0
for cid in sorted(cid for cid in lexer_ids if cid.startswith("invalid/")):
    toml = open(os.path.join(BASE, cid + ".toml"), "rb").read()
    try:
        load(io.BytesIO(toml))
        continue
    except TOMLDecodeError as exc:
        if not (exc.line >= 1 and exc.col >= 1):
            badpos += 1
            note(f"bad position {cid}", False, f"line={exc.line} col={exc.col}")
    except Exception as e:
        note(f"non-TDE {cid}", False, f"{type(e).__name__}")
note("all TDE positions real", (badpos == 0), f"{badpos} bad positions")

# ---------------------------------------------------------------------------
# 9. No silent-parse across ALL invalid lexer cases (explicit rule 3)
# ---------------------------------------------------------------------------
silent = []
for cid in sorted(cid for cid in lexer_ids if cid.startswith("invalid/")):
    toml = open(os.path.join(BASE, cid + ".toml"), "rb").read()
    try:
        r = load(io.BytesIO(toml))
        silent.append((cid, r))
    except (TOMLDecodeError, Exception):
        pass
note("no silent-parse of invalid lexer cases", (len(silent) == 0),
     f"{len(silent)} silently parsed: {silent[:5]}")

# ---------------------------------------------------------------------------
print("\n" + "=" * 60)
if FAIL:
    print(f"RESULT: FAIL ({len(FAIL)} failures)")
    sys.exit(1)
print("RESULT: ALL CHECKS GREEN")
sys.exit(0)
