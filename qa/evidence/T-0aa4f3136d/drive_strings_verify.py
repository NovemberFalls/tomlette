#!/usr/bin/env python
"""Independent verifier for the `strings` area of tomlette (task T-0aa4f3136d).

Re-implements pass/fail semantics on its own (own case collection, own
de-tagging, own comparison) so the 124/124 claim is checked independently of
scripts/suite_score.py:
  * valid cases   -> parse and compare against the expected JSON
  * invalid cases -> pass ONLY if TOMLDecodeError is raised (with a real 1-based
                     (line, col)); NotImplementedError or any other exception
                     type, or silent acceptance, is a failure
Also checks:
  * no strings-area case raises NotImplementedError (not-yet-implemented rule)
  * regression: every case passing in ANY earlier history.json entry still passes
  * hand-computed R2 error positions for selected strings cases
  * out-of-suite edge cases (quoted keys, escapes, CRLF trim, quote runs, surrogates)

Exit 0 iff all checks pass.
"""
import io
import json
import math
import os
import re
import sys
from datetime import datetime, date, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
import tomlette  # noqa: E402
from tomlette import TOMLDecodeError  # noqa: E402

FAILS = []
Q, A = '"', "'"


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(f"{name} FAILED" + (f": {detail}" if detail else ""))
        print(f"  FAIL  {name}")
    else:
        print(f"  ok    {name}")


AREA_RULES = [
    (re.compile(r'^(valid|invalid)/spec-1\.0\.0/'), 'spec'),
    (re.compile(r'^valid/(example|spec-example-1|spec-example-1-compact|multibyte)$'), 'spec'),
    (re.compile(r'^valid/comment/(everywhere|tricky)$'), 'spec'),
    (re.compile(r'^invalid/(table|key|inline-table)/(duplicate|overwrite|redefine|append-with-dotted-keys|dotted-redefine|super-twice)'), 'redefinition'),
    (re.compile(r'^invalid/array/(extend-defined-aot|extending-table|tables-)'), 'redefinition'),
    (re.compile(r'^(valid|invalid)/table/array-'), 'array-tables'),
    (re.compile(r'^valid/key/(dotted-04|like-date)$'), 'array-tables'),
    (re.compile(r'^valid/inline-table/key-dotted-04$'), 'array-tables'),
    (re.compile(r'^invalid/key/(after-array|no-eol-04)$'), 'array-tables'),
    (re.compile(r'^invalid/table/rrbrace$'), 'array-tables'),
    (re.compile(r'^valid/array/(array-subtables|open-parent-table|table-array-string-backslash)'), 'array-tables'),
    (re.compile(r'^(valid|invalid)/inline-table/'), 'inline-tables'),
    (re.compile(r'^valid/array/(mixed-string-table|nested-inline-table)$'), 'inline-tables'),
    (re.compile(r'^invalid/array/no-close-(table-|0[4-7]$)'), 'inline-tables'),
    (re.compile(r'^invalid/string/missing-quotes-inline-table$'), 'inline-tables'),
    (re.compile(r'^valid/key/start$'), 'inline-tables'),
    (re.compile(r'^invalid/string/(missing-quotes-array|no-open-0[2468])$'), 'arrays'),
    (re.compile(r'^valid/comment/after-literal-no-ws$'), 'numbers'),
    (re.compile(r'^(valid|invalid)/(table|key)/'), 'tables'),
    (re.compile(r'^valid/implicit-'), 'tables'),
    (re.compile(r'^(valid|invalid)/array/'), 'arrays'),
    (re.compile(r'^(valid|invalid)/(datetime|local-date|local-datetime|local-time)/'), 'datetimes'),
    (re.compile(r'^(valid|invalid)/(integer|float)/'), 'numbers'),
    (re.compile(r'^(valid|invalid)/string/'), 'strings'),
    (re.compile(r'^invalid/control/(only-|bare-cr$|bare-formfeed$|bare-vertical-tab$)'), 'lexer'),
    (re.compile(r'^invalid/control/'), 'strings'),
    (re.compile(r'^valid/comment/(at-eof|at-eof2)$'), 'strings'),
    (re.compile(r'^valid/newline-'), 'strings'),
    (re.compile(r'^invalid/encoding/'), 'lexer'),
    (re.compile(r'^(valid|invalid)/bool/'), 'lexer'),
    (re.compile(r'^valid/comment/'), 'lexer'),
    (re.compile(r'^valid/empty-'), 'lexer'),
    (re.compile(r'^error-positions/'), 'error-positions'),
]


def area_for(cid):
    for pat, area in AREA_RULES:
        if pat.search(cid):
            return area
    raise ValueError(f"unmatched case id: {cid}")


ERROR_CASES = json.load(open(ROOT + "/tests/error-positions/cases.json", encoding="utf-8"))
ERROR_CASE_BY_NAME = {d["name"]: d for d in ERROR_CASES}


def collect_case_ids():
    ids = []
    text = open(ROOT + "/tests/toml-test/files-toml-1.0.0", encoding="utf-8").read()
    for line in text.splitlines():
        line = line.strip()
        if line.endswith(".toml"):
            ids.append(line[:-len(".toml")])
    for d in ERROR_CASES:
        ids.append("error-positions/" + d["name"])
    return sorted(ids)


def untag(v):
    if isinstance(v, dict):
        if len(v) == 2 and set(v) == {"type", "value"} and isinstance(v["type"], str) \
                and isinstance(v["value"], str):
            t, val = v["type"], v["value"]
            if t == "string":
                return val
            if t == "integer":
                return int(val)
            if t == "float":
                return float("nan") if val == "nan" else float(val)
            if t == "bool":
                return val == "true"
            if t == "datetime":
                return datetime.fromisoformat(val)
            if t == "datetime-local":
                return datetime.fromisoformat(val)
            if t == "date-local":
                return date.fromisoformat(val)
            if t == "time-local":
                return time.fromisoformat(val)
            raise ValueError(f"unknown tag {t}")
        return {k: untag(x) for k, x in v.items()}
    if isinstance(v, list):
        return [untag(x) for x in v]
    return v


def cmp(a, b):
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    if isinstance(a, dict):
        if not isinstance(b, dict) or set(a) != set(b):
            return False
        return all(cmp(a[k], b[k]) for k in a)
    if isinstance(a, list):
        if not isinstance(b, list) or len(a) != len(b):
            return False
        return all(cmp(x, y) for x, y in zip(a, b))
    return a == b


def run_case(case_id):
    # error-positions cases carry their text + expected position inline
    if case_id.startswith("error-positions/"):
        meta = ERROR_CASE_BY_NAME[case_id.split("/", 1)[1]]
        try:
            res = tomlette.loads(meta["toml"])
            return False, "expected-invalid parsed: " + repr(res), None, None
        except TOMLDecodeError as exc:
            ok = exc.line == meta["line"] and exc.col == meta["col"]
            reason = "" if ok else f"expected ({meta['line']},{meta['col']}) got ({exc.line},{exc.col})"
            return ok, reason, exc.line, exc.col
        except NotImplementedError:
            return False, "NotImplementedError", None, None
        except Exception as exc:
            return False, f"wrong exception type {type(exc).__name__}: {exc}", None, None
    is_valid = case_id.startswith("valid/")
    try:
        data = open(ROOT + "/tests/toml-test/" + case_id + ".toml", "rb").read()
    except FileNotFoundError:
        return False, f"missing file {case_id}", None, None
    line = col = None
    try:
        result = tomlette.load(io.BytesIO(data))
    except TOMLDecodeError as exc:
        line, col = exc.line, exc.col
        if is_valid:
            return False, f"TOMLDecodeError in valid case: {exc}", line, col
        if not (isinstance(line, int) and isinstance(col, int) and line >= 1 and col >= 1):
            return False, f"invalid case raised TOMLDecodeError with bad position {line}/{col}", line, col
        return True, "", line, col
    except NotImplementedError:
        return False, "NotImplementedError", line, col
    except Exception as exc:
        if is_valid:
            return False, f"unexpected exception {type(exc).__name__}: {exc}", line, col
        return False, f"wrong exception type {type(exc).__name__}: {exc}", line, col
    if is_valid:
        try:
            expected = json.load(open(ROOT + "/tests/toml-test/" + case_id + ".json", encoding="utf-8"))
        except FileNotFoundError:
            return False, "missing .json", line, col
        ok = cmp(untag(expected), untag(result))
        return ok, "" if ok else "value mismatch", line, col
    return False, "invalid case did not raise TOMLDecodeError", line, col


def main():
    results = {cid: run_case(cid) for cid in collect_case_ids()}
    ids = sorted(results)
    by_area = {}
    for cid in ids:
        by_area.setdefault(area_for(cid), []).append(cid)

    print("== area totals (my own count) ==")
    EXPECTED = {'lexer': 43, 'strings': 124, 'numbers': 95, 'datetimes': 79,
                'arrays': 37, 'tables': 121, 'inline-tables': 40, 'array-tables': 24,
                'redefinition': 54, 'spec': 62, 'error-positions': 14}
    for a, exp in EXPECTED.items():
        print(f"  {a}: {len(by_area.get(a, []))}")
        check(f"area {a} total == {exp}", len(by_area.get(a, [])) == exp,
              f"got {len(by_area.get(a, []))}")
    check("total cases == 693", len(ids) == 693, f"got {len(ids)}")

    print("\n== strings area (124/124 expected) ==")
    strings_cases = by_area.get("strings", [])
    check("strings case count == 124", len(strings_cases) == 124, f"got {len(strings_cases)}")
    strings_fail = [cid for cid in strings_cases if not results[cid][0]]
    n_impl = sum(1 for cid in strings_cases if "NotImplementedError" in results[cid][1])
    n_badtype = sum(1 for cid in strings_cases if "wrong exception type" in results[cid][1])
    check("strings all pass (124/124)", len(strings_fail) == 0,
          "; ".join(strings_fail[:10]) if strings_fail else "")
    check("no NotImplementedError in strings", n_impl == 0, f"{n_impl} cases raised NotImplementedError")
    check("no other exception types in strings", n_badtype == 0)
    for cid in strings_fail[:8]:
        print(f"    FAIL {cid}: {results[cid][1]}")

    pre = ["invalid/string/missing-quotes", "invalid/string/no-open-01",
           "invalid/string/no-open-03", "invalid/string/no-open-05",
           "invalid/string/no-open-07"]
    for cid in pre:
        ok, reason, l, c = results.get(cid, (False, "missing", None, None))
        check(f"pre-existing strings case {cid} still raises correctly",
              ok, f"got: {reason} ({l}/{c})")

    print("\n== R2 error positions (hand-computed from case files) ==")
    raw = open(ROOT + "/tests/toml-test/invalid/control/string-bs.toml", "rb").read()
    line1 = raw.split(b"\n")[0]
    exp_col = line1.index(b"\x08") + 1
    ok, reason, l, c = results["invalid/control/string-bs"]
    check("string-bs error at U+0008", ok and l == 1 and c == exp_col, f"expected col {exp_col}, got {l}/{c}")

    line1 = open(ROOT + "/tests/toml-test/invalid/string/bad-uni-esc-01.toml", encoding="utf-8").read().split("\n")[0]
    i = line1.index("\\u")
    exp_col = None
    pos = i + 2
    while pos < len(line1):
        if line1[pos] in "0123456789abcdefABCDEF":
            pos += 1
        else:
            exp_col = pos + 1
            break
    ok, reason, l, c = results["invalid/string/bad-uni-esc-01"]
    check("bad-uni-esc-01 error at first non-hex char of escape",
          exp_col is not None and ok and l == 1 and c == exp_col,
          f"expected col {exp_col}, got {l}/{c}")

    ok, reason, l, c = results["error-positions/unterminated-string"]
    check("unterminated-string error at (1,9)", ok and l == 1 and c == 9, f"got {l}/{c}")

    ok, reason, l, c = results["invalid/control/rawstring-lf"]
    check("rawstring-lf error with real position", ok and l is not None and c is not None and l >= 1 and c >= 1,
          f"got {l}/{c}")

    print("\n== regression over all earlier history entries ==")
    history = json.load(open(ROOT + "/scores/history.json", encoding="utf-8"))
    union = set()
    for h in history:
        union.update(h.get("passing", []))
    regressed = [cid for cid in sorted(union) if not results.get(cid, (False,))[0]]
    check(f"no regression over {len(union)} earlier passing cases", len(regressed) == 0,
          f"REGRESSED: {regressed[:10]}")

    print("\n== out-of-suite edge cases ==")

    def parse(text):
        try:
            return ("ok", tomlette.loads(text), None, None)
        except Exception as e:
            return ("err", e, getattr(e, "line", None), getattr(e, "col", None))

    def expect_value(name, text, want):
        kind, got, l, c = parse(text)
        if kind == "err":
            check(name, False, f"unexpected error {ascii(got)} (line {l} col {c})")
        else:
            check(name, cmp(want, got), f"expected {ascii(want)} got {ascii(got)}")

    def expect_err(name, text, want_type=TOMLDecodeError):
        kind, got, l, c = parse(text)
        if kind == "err":
            ok = isinstance(got, want_type) and l is not None and l >= 1 and c is not None and c >= 1
            check(name, ok, f"got {type(got).__name__} {ascii(got)} (line {l} col {c})")
        else:
            check(name, False, f"silently accepted: {ascii(got)}")

    B = chr(92)  # the backslash character, to avoid ambiguous literal escaping
    expect_value("basic escapes b/t/n/f/r",
                 'a = ' + Q + B + "b" + B + "t" + B + "n" + B + "f" + B + "r" + Q,
                 {"a": "\b\t\n\f\r"})
    expect_value("escaped quote in basic string", 'a = ' + Q + B + '"' + Q, {"a": Q})
    expect_value("escaped backslash in basic string", 'a = ' + Q + B + B + Q, {"a": B})
    expect_value("escaped backslash then literal u", 'a = ' + Q + B + B + "u." + Q, {"a": B + "u."})
    expect_value("unicode escape \\u0041 -> A", 'a = "\\u0041"', {"a": "A"})
    expect_value("long escape \\U0001F600 -> emoji", 'a = "\\U0001F600"', {"a": "\U0001F600"})
    expect_err("surrogate \\ud800", 'a = "\\ud800"')
    expect_err("surrogate \\udfff", 'a = "\\udfff"')
    expect_value("max 4-digit escape \\uFFFF in range", 'a = "\\uFFFF"', {"a": chr(65535)})
    expect_err("above 0x10FFFF (8-digit)", 'a = "\\U99999999"')
    expect_err("only 3 hex digits \\u123", 'a = "\\u123"')
    expect_err("5 hex digits \\U12345", 'a = "\\U12345"')
    expect_err("backslash-x", 'a = "\\x41"')
    expect_err("backslash-e", 'a = "\\e"')
    expect_err("unknown escape \\qb", 'a = "\\qb"')
    expect_err("backslash at end of basic string", 'a = "abc\\')
    expect_err("raw LF in basic string", 'a = "ab\nc"')
    expect_err("raw LF in literal string", "a = 'ab\nc'")
    expect_err("NUL in basic string", 'a = "a\x00b"')
    expect_err("vertical tab in basic string", 'a = "a\x0bb"')
    expect_err("CR in basic string", 'a = "ab\rc"')
    expect_value("multiline basic allows raw LF", 'a = ' + Q * 3 + "ab\nc" + Q * 3,
                 {"a": "ab\nc"})
    expect_value("multiline basic allows CRLF", 'a = ' + Q * 3 + "ab\r\nc" + Q * 3, {"a": "ab\r\nc"})
    expect_err("bare CR in multiline basic", 'a = ' + Q * 3 + "ab\rc" + Q * 3)
    expect_value("tab in multiline basic", 'a = ' + Q * 3 + "a\tb" + Q * 3, {"a": "a\tb"})
    expect_value("LF trimmed after opening triple quotes", 'a = ' + Q * 3 + "\nfoo" + Q * 3, {"a": "foo"})
    expect_value("CRLF trimmed after opening triple quotes", 'a = ' + Q * 3 + "\r\nfoo" + Q * 3, {"a": "foo"})
    expect_value("LF trimmed after opening literal triple", "a = " + A * 3 + "\nfoo" + A * 3, {"a": "foo"})
    expect_value("CRLF trimmed after opening literal triple", "a = " + A * 3 + "\r\nfoo" + A * 3, {"a": "foo"})
    expect_value("line-ending backslash trims newline", 'a = ' + Q * 3 + "foo\\\nbar" + Q * 3, {"a": "foobar"})
    expect_value("line-ending backslash trims trailing spaces", 'a = ' + Q * 3 + "foo\\\n  \n bar" + Q * 3,
                 {"a": "foobar"})
    expect_value("line-ending backslash trims tab", 'a = ' + Q * 3 + "foo\\\t\n bar" + Q * 3, {"a": "foobar"})
    expect_value("line-ending backslash trims multiple blank lines",
                 'a = ' + Q * 3 + "foo\\\n\n\n bar" + Q * 3, {"a": "foobar"})
    expect_err("backslash-space mid-line is bad escape", 'a = "a\\ b"')
    expect_value("empty basic string", 'a = ' + Q * 2, {"a": ""})
    expect_value("empty literal string", "a = " + A * 2, {"a": ""})
    expect_value("empty multiline basic (3+3 quotes)", 'a = ' + Q * 6, {"a": ""})
    expect_value("empty multiline literal (3+3 quotes)", "a = " + A * 6, {"a": ""})
    expect_value("one content quote before closing basic (7 quotes)", 'a = ' + Q * 7, {"a": Q})
    expect_value("two content quotes before closing basic (8 quotes)", 'a = ' + Q * 8, {"a": Q * 2})
    expect_value("five closing quotes -> 2 content quotes",
                 'a = ' + Q * 3 + "\nClosing with five quotes\n" + Q * 5,
                 {"a": "Closing with five quotes\n" + Q * 2})
    expect_value("four closing quotes -> 1 content quote",
                 'a = ' + Q * 3 + "\nClosing with four quotes\n" + Q * 4,
                 {"a": "Closing with four quotes\n" + Q})
    expect_err("3+ consecutive quotes inside multiline basic", 'a = ' + Q * 10)
    expect_err("3+ consecutive apostrophes inside multiline literal", "a = " + A * 9)
    expect_value("escaped quote in multiline basic", 'a = ' + Q * 3 + "lol\\" + Q * 5,
                 {"a": "lol" + Q * 2})
    expect_value("mismatched quotes are content in multiline literal",
                 'a = ' + A * 3 + "aaa" + Q * 3 + "bbb" + A * 3, {"a": "aaa" + Q * 3 + "bbb"})
    expect_err("apostrophe not escapable in single-line literal", "a = " + A + "it" + A * 2 + "s" + A,
               TOMLDecodeError)
    expect_err("unterminated literal string", "a = " + A + "abc")
    expect_err("unterminated multiline basic", 'a = ' + Q * 3 + "abc")
    expect_err("unterminated multiline literal", "a = " + A * 3 + "abc")
    expect_value("quoted basic key", Q + "key" + Q + ' = ' + Q + "value" + Q, {"key": "value"})
    expect_value("quoted literal key", A + "key" + A + " = " + A + "value" + A, {"key": "value"})
    expect_value("quoted key unicode escape", Q + chr(92) + "u00e9" + Q + ' = "v"', {chr(233): "v"})
    expect_value("empty quoted key", Q * 2 + ' = "v"', {"": "v"})
    expect_value("quote in literal key", A + "a" + Q + "b" + A + ' = "v"', {"a" + Q + "b": "v"})
    expect_err("multiline triple-quotes as a key", Q * 3 + "a" + Q * 3 + ' = ' + Q + "x" + Q)
    expect_err("multiline literal triple-quotes as a key", A * 3 + "a" + A * 3 + " = " + A + "x" + A)

    print("\n=== SUMMARY ===")
    if FAILS:
        print(f"{len(FAILS)} CHECK(s) FAILED:")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
