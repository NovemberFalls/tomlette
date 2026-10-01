#!/usr/bin/env python3
"""Independent VERIFIER script for the tomlette `lexer` task (T-f13652c613).

Re-runnable gate + independent, case-by-case verification. It does NOT trust
the worker summary:
  1. re-runs the three required gates (suite_score.py, --check lexer, pytest);
  2. re-enumerates the 43 lexer-area cases via the repo scorer's area rules,
     cross-checked against an explicit expected set;
  3. judges each case ITSELF through the real parser on the raw bytes
     (valid -> exact expected tagged value; invalid -> TOMLDecodeError with a
     real (line, col); never NIE, never silently parsed);
  4. runs targeted probes: R1 boolean error positions, CRLF-in-comment
     (attempt-4 fix), bare CR, strict UTF-8 decoding with computed byte
     positions, and the NotImplementedError boundary;
  5. re-runs every previously-passing case from scores/history.json
     independently (no-regression check);
  6. checks the history file and that no protected paths were modified.

Exit 0 = every assertion held; non-zero = any failure.
"""
from __future__ import annotations

import io
import json
import math
import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[3]
os.chdir(BASE)
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "scripts"))

import suite_score  # read-only import of the repo scorer for case enumeration
import tomlette
from tomlette import TOMLDecodeError, load, loads

TAGGED_LEAF = {
    "bool", "integer", "float", "string",
    "date-local", "time-local", "datetime-local", "datetime",
}

PASS = 0
FAIL = 0
FAILS: list[str] = []


def ok(name: str, cond, note: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        FAILS.append(f"{name} -> {note}")
        print(f"  [FAIL] {name}  {note}")


# ── independent helpers (independent of the repo's judgement code) ─────

def line_col_at(text: str, idx: int):
    """0-based char index -> 1-based (line, col); CRLF/LF line breaks."""
    line, col, i = 1, 1, 0
    while i < idx:
        ch = text[i]
        if ch == "\r" and i + 1 < len(text) and text[i + 1] == "\n":
            i += 2
            line += 1
            col = 1
        elif ch == "\n":
            i += 1
            line += 1
            col = 1
        else:
            i += 1
            col += 1
    return line, col


def tag(v):
    """Convert a parsed value to toml-test tagged form (bool checked first)."""
    if isinstance(v, bool):
        return {"type": "bool", "value": "true" if v else "false"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        if math.isnan(v):
            return {"type": "float", "value": "nan"}
        if math.isinf(v):
            return {"type": "float", "value": "inf" if v > 0 else "-inf"}
        return {"type": "float", "value": str(v)}
    if isinstance(v, str):
        return {"type": "string", "value": v}
    if isinstance(v, list):
        return [tag(x) for x in v]
    if isinstance(v, dict):
        return {k: tag(x) for k, x in v.items()}
    raise TypeError(f"unsupported type: {type(v)}")


def cmp(e, g):
    """Type-aware tagged comparison. Returns (bool, reason)."""
    if isinstance(e, dict) and isinstance(g, dict):
        e_leaf = (set(e) == {"type", "value"}
                  and isinstance(e.get("type"), str)
                  and isinstance(e.get("value"), str))
        g_leaf = (set(g) == {"type", "value"}
                  and isinstance(g.get("type"), str)
                  and isinstance(g.get("value"), str))
        if e_leaf and g_leaf:
            if e["type"] not in TAGGED_LEAF or g["type"] not in TAGGED_LEAF:
                return False, "bad type tag"
            m = e == g
            return m, "" if m else f"leaf mismatch {e} vs {g}"
        if set(e) != set(g):
            return False, f"keys {sorted(e)} vs {sorted(g)}"
        for k in sorted(e):
            m, r = cmp(e[k], g[k])
            if not m:
                return False, f"{k}: {r}"
        return True, ""
    if isinstance(e, list) and isinstance(g, list):
        if len(e) != len(g):
            return False, f"len {len(e)} vs {len(g)}"
        for i, (a, b) in enumerate(zip(e, g)):
            m, r = cmp(a, b)
            if not m:
                return False, f"[{i}]: {r}"
        return True, ""
    m = e == g
    return m, "" if m else f"{e!r} vs {g!r}"


def first_bad_byte_pos(data: bytes):
    """Smallest b with data[:b] valid UTF-8 but data[:b+1] invalid, else None."""
    for b in range(len(data)):
        try:
            data[:b].decode("utf-8")
        except UnicodeDecodeError:
            continue
        try:
            data[:b + 1].decode("utf-8")
        except UnicodeDecodeError:
            return b
    return None


# ── case-level judging (independent of the scorer's judge) ──────────────

def judge(cid: str):
    """Run one suite case through the real parser on raw bytes. -> (bool, reason)."""
    toml_bytes = (BASE / "tests" / "toml-test" / (cid + ".toml")).read_bytes()
    is_valid = cid.startswith("valid/")
    try:
        res = load(io.BytesIO(toml_bytes))
    except tomlette.TOMLDecodeError as e:
        if is_valid:
            return False, f"valid case raised TDE (line={e.line}, col={e.col}): {e.msg}"
        return True, f"TDE (line={e.line}, col={e.col}) '{e.msg}'"
    except NotImplementedError as e:
        return False, f"NotImplementedError on an INVALID case (must be TDE): {e}"
    except Exception as e:
        return False, f"UNEXPECTED {type(e).__name__}: {e}"
    if is_valid:
        exp = json.loads(
            (BASE / "tests" / "toml-test" / (cid + ".json")).read_text("utf-8"))
        m, why = cmp(exp, tag(res))
        detail = "exact match" if m else why
        return m, f"{detail} [parsed {res!r}]"
    return False, f"invalid case parsed silently -> {res!r}"


# ── probe helpers ─────────────────────────────────────────────────────────

def probe_tde(s: str, line: int, col: int, label: str) -> None:
    try:
        loads(s)
        ok(label, False, "no exception raised")
    except tomlette.TOMLDecodeError as e:
        ok(label, (e.line, e.col) == (line, col),
           f"got TDE(line={e.line}, col={e.col}) '{e.msg}', expected ({line},{col})")
    except NotImplementedError as e:
        ok(label, False, f"raised NotImplementedError instead of TDE: {e}")
    except Exception as e:
        ok(label, False, f"unexpected {type(e).__name__}: {e}")


def probe_tde_bytes(data: bytes, line: int, col: int, label: str) -> None:
    try:
        load(io.BytesIO(data))
        ok(label, False, "no exception raised")
    except tomlette.TOMLDecodeError as e:
        ok(label, (e.line, e.col) == (line, col),
           f"got TDE(line={e.line}, col={e.col}) '{e.msg}', expected ({line},{col})")
    except Exception as e:
        ok(label, False, f"unexpected {type(e).__name__}: {e}")


def probe_nie(s: str, label: str) -> None:
    try:
        res = loads(s)
    except NotImplementedError:
        ok(label, True)
        return
    except tomlette.TOMLDecodeError as e:
        ok(label, False, f"raised TDE (line={e.line}, col={e.col}) instead of NIE")
        return
    except Exception as e:
        ok(label, False, f"unexpected {type(e).__name__}: {e}")
        return
    ok(label, False, f"silently parsed -> {res!r}")


def probe_parse(s: str, expected: dict, label: str) -> None:
    try:
        res = loads(s)
    except Exception as e:
        ok(label, False, f"raised {type(e).__name__}: {e} (expected parsed)")
        return
    ok(label, res == expected, f"got {res!r}, expected {expected!r}")


# ══════════════════════════════════════════════════════════════════════════
# SECTION 1: required gates
# ══════════════════════════════════════════════════════════════════════════
print("== SECTION 1: required gates ==")
for name, cmd in [
    ("suite_score.py (GATE)", ["python", "scripts/suite_score.py"]),
    ("suite_score.py --check lexer", ["python", "scripts/suite_score.py", "--check", "lexer"]),
    ("python -m pytest -q", ["python", "-m", "pytest", "-q"]),
]:
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=BASE)
    out = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
    if p.returncode == 0:
        ok(name, True, f"exit {p.returncode}; last line: {out}")
    else:
        ok(name, False, f"exit {p.returncode}; stdout tail: {''.join(out[:4])!r}; "
                         f"stderr: {p.stderr.strip()[:200]}")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 2: all 43 lexer cases, judged independently
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 2: 43 lexer-area cases judged independently ==")
lexer_cases = sorted(cid for cid in suite_score._all_case_ids()
                     if suite_score._area_for(cid) == "lexer")
expected_set = (
    [f"valid/bool/{p.stem}" for p in (BASE / "tests/toml-test/valid/bool").glob("*.toml")]
    + [f"valid/{p.stem}" for p in (BASE / "tests/toml-test/valid").glob("empty-*.toml")]
    + ["valid/comment/noeol", "valid/comment/nonascii"]
    + [f"invalid/bool/{p.stem}" for p in (BASE / "tests/toml-test/invalid/bool").glob("*.toml")]
    + [f"invalid/encoding/{p.stem}" for p in (BASE / "tests/toml-test/invalid/encoding").glob("*.toml")]
    + [f"invalid/control/{n}" for n in
       ["only-ff", "only-null", "only-vt", "bare-cr", "bare-formfeed", "bare-vertical-tab"]]
)
ok("lexer area has 43 cases (scorer rules)", len(lexer_cases) == 43, f"got {len(lexer_cases)}")
ok("case set matches explicit expected set",
   sorted(lexer_cases) == sorted(expected_set))

valid_n = invalid_n = tde_n = nie_n = silent_n = 0
case_results = {}
for cid in lexer_cases:
    m, reason = judge(cid)
    case_results[cid] = (m, reason)
    if cid.startswith("valid/"):
        valid_n += 1
        ok(f"  valid case {cid}", m, reason)
    else:
        invalid_n += 1
        if "TDE" in reason:
            tde_n += 1
        elif "NotImplementedError" in reason:
            nie_n += 1
        elif "parsed silently" in reason:
            silent_n += 1
        ok(f"  invalid case {cid}", m, reason)

ok("8 valid cases all exact-match", valid_n == 8 and all(case_results[c][0] for c in lexer_cases if c.startswith("valid/")),
   f"valid={valid_n}")
ok("35 invalid cases all TDE (0 NIE, 0 silent-parse)",
   invalid_n == 35 and tde_n == 35 and nie_n == 0 and silent_n == 0,
   f"tde={tde_n} nie={nie_n} silent={silent_n}")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 3: R1 error-position contract (booleans at first value character)
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 3: R1 boolean error positions ==")
probe_parse("a = true", {"a": True}, "R1: 'a = true' parses to {'a': True}")
probe_parse("a = false", {"a": False}, "R1: 'a = false' parses to {'a': False}")
bad_bools = ["falsey", "truer", "tru", "fals", "false1", "truer2",
             "falsify", "falsE", "trUe", "FALSE", "True",
             "just-t", "just-f",
             "almost-true", "almost-false",
             "almost-true-with-extra", "almost-false-with-extra"]
for w in bad_bools:
    probe_tde(f"a = {w}", 1, 5, f"R1: 'a = {w}' -> TDE at value start (col 5)")

# real test files: value sits at col 27 (keys are space-padded)
for cid, word in [("invalid/bool/starting-same-false", "falsey"),
                 ("invalid/bool/starting-same-true", "truer")]:
    txt = (BASE / "tests/toml-test" / (cid + ".toml")).read_text("utf-8")
    value_col = txt.index("=") + 2 + 1  # ' = ' then value char -> 1-based col
    probe_tde(txt.strip() + "\n", 1, value_col,
              f"R1: {cid} -> TDE at value first char, computed col={value_col}")

# trailing junk after a valid value is R3 (expected end of line at the junk)
probe_tde("a = true b", 1, 10, "R3: 'a = true b' -> TDE at the trailing 'b' (col 10)")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 4: CRLF comments / bare CR (attempt-4 fix)
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 4: CRLF comments and bare CR ==")
probe_parse("# comment\r\na = true\r\n", {"a": True}, "CRLF-terminated comment then key/value parses")
probe_parse("a = true # c\r\n", {"a": True}, "value + CRLF-terminated end-of-line comment parses")
probe_parse("a = true # c\r\nb = false\r\n", {"a": True, "b": False}, "CRLF-terminated comment mid-document parses")
probe_parse("# c\r\na = true", {"a": True}, "CRLF-terminated comment, no trailing EOL, parses")
probe_tde("# a\rb = true", 1, 4, "bare CR inside a comment -> TDE at the CR (1,4)")
probe_tde("a = true\rb", 1, 9,
          "bare CR after a value on the same line -> TDE at the CR itself (line 1, col 9)")
raw = (BASE / "tests/toml-test/invalid/control/bare-cr.toml").read_bytes()
probe_tde_bytes(raw, 2, 1, "invalid/control/bare-cr.toml -> TDE at the actual bare CR (line 2, col 1)")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 5: strict UTF-8 decoding in load()
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 5: strict UTF-8 / encoding in load() ==")
try:
    r = load(io.BytesIO(b"\xef\xbb\xbf"))
    ok("leading BOM only -> stripped, doc parses as {}", r == {}, f"got {r!r}")
except Exception as e:
    ok("leading BOM only -> stripped, doc parses as {}", False,
       f"raised {type(e).__name__}: {e}")
probe_tde_bytes(b"a = true\xef\xbb\xbf", 1, 9, "in-text BOM -> TDE at the BOM (1,9)")
probe_tde_bytes(b"a = tr\x80ue", 1, 7, "invalid UTF-8 byte mid-value -> TDE at the bad byte (1,7)")
probe_tde_bytes(b"\x00", 1, 1, "NUL byte -> TDE (1,1)")
probe_tde_bytes(b"\x00k\x00 \x00=\x00 \x00\"\x00v\x00\"\x00\n", 1, 1,
                "UTF-16-LE no BOM (utf16-key file bytes) -> TDE (1,1)")
probe_tde_bytes(b"\xfe\xff\x00#\x00 \x00U\x00T\x00F\x00-\x001\x006\x00 \x00w\x00i\x00t\x00h\x00 \x00B\x00O\x00M\x00\n",
                1, 1, "UTF-16-LE with BOM (utf16-bom file bytes) -> TDE (1,1)")
probe_tde("a = \ud800", 1, 5, "surrogate code point in loads() -> TDE at the surrogate (1,5)")

# leading BOM must be ACCEPTED (stripped)
try:
    r = load(io.BytesIO(b"\xef\xbb\xbf a = true"))
    ok("leading BOM stripped and doc parsed", r == {"a": True}, f"got {r!r}")
except Exception as e:
    ok("leading BOM stripped and doc parsed", False, f"raised {type(e).__name__}: {e}")

# the 14 real encoding cases: TDE at the real position
enc = sorted((BASE / "tests/toml-test/invalid/encoding").glob("*.toml"))
ok("found 14 encoding files", len(enc) == 14, f"got {len(enc)}")
for p in enc:
    cid = f"invalid/encoding/{p.stem}"  # e.g. invalid/encoding/bad-codepoint
    data = p.read_bytes()
    m, reason = judge(cid)
    ok(f"encoding case {p.stem}: TDE", m, reason)
    bad = first_bad_byte_pos(data)
    exp = None
    if bad is not None:
        pre = data[:bad].decode("utf-8")
        exp = line_col_at(pre, bad)
    else:
        # decodes fine but is still invalid: known parse-error positions
        # (NUL-prefixed text from UTF-16; U+3000 starts the line 2 key)
        exp = {
            "ideographic-space": (2, 1),
            "utf16-key": (1, 1),
            "utf16-comment": (1, 1),
        }.get(p.stem)
    if exp is not None:
        try:
            e = load(io.BytesIO(data))
        except tomlette.TOMLDecodeError as exc:
            ok(f"  {p.stem}: TDE at real position {exp}",
               (exc.line, exc.col) == exp,
               f"got ({exc.line},{exc.col}) '{exc.msg}'")
        except Exception as ex:
            ok(f"  {p.stem}: TDE at real position {exp}", False, f"no TDE: {type(ex).__name__}")
    else:
        ok(f"  {p.stem}: decode failed at bad byte -> TDE at {bad}", True,
           f"bad byte at index {bad}")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 6: NotImplementedError boundary (never silently accepted)
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 6: unsupported syntax -> NotImplementedError ==")
for s, label in [
    ('a = "abc"', "basic string"),
    ("a = 'abc'", "literal string"),
    ("a = 123", "integer"),
    ("a = 1.5", "float"),
    ("a = +1", "positive int"),
    ("a = -1", "negative int"),
    ("a = 0x1", "hex"),
    ("a = 0b1", "binary"),
    ("a = 0o1", "octal"),
    ("a = inf", "inf"),
    ("a = -inf", "-inf"),
    ("a = nan", "nan"),
    ("a = 2024-01-01", "date"),
    ("a = 2024-01-01T00:00:00", "datetime"),
    ("a = [1,2]", "array"),
    ("a = []", "empty array"),
    ("a = {}", "inline table"),
    ("[foo]\nb = 1", "table header"),
    ("[[foo]]\nb = 1", "array-of-tables header"),
    ('"a" = true', "quoted key (basic)"),
    ("'a' = true", "quoted key (literal)"),
    ("a.b = true", "dotted key"),
    ("a . b = true", "dotted key with whitespace"),
]:
    probe_nie(s, f"unsupported -> NIE ({label})")
# recognized-invalid letters -> TDE, not NIE
probe_tde("a = xyz", 1, 5, "unsupported-letter value 'xyz' -> TDE invalid value (1,5)")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 7: empty docs / comments / EOL
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 7: empty docs / comments / EOL / whitespace ==")
probe_parse("", {}, "empty doc -> {}")
probe_parse("   ", {}, "spaces only -> {}")
probe_parse("\t\t", {}, "tabs only -> {}")
probe_parse("\n", {}, "LF only -> {}")
probe_parse("\r\n", {}, "CRLF only -> {}")
probe_parse("# only a comment", {}, "comment only (no EOL) -> {}")
probe_parse("# ~ \u0080\n", {}, "comment with U+0080 (not a control char) -> {}")
probe_parse("a = true", {"a": True}, "value at EOF (no EOL) parses")
probe_parse("a = true\n", {"a": True}, "value + LF parses")
probe_parse("a = true\r\n", {"a": True}, "value + CRLF parses")
probe_parse("a\t=\ttrue\n", {"a": True}, "tabs as whitespace parse")
probe_tde("a =", 1, 4, "missing value -> TDE right after '=' (1,4)")
probe_tde("\u00a1 = 1", 1, 1, "non-key-char start -> TDE at (1,1)")
probe_tde("= true", 1, 1, "line starting with '=' -> TDE at (1,1)")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 8: no-regression — every previously-passing case still passes
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 8: no-regression over all history-passing cases ==")
history = json.loads((BASE / "scores" / "history.json").read_text("utf-8"))
ok("history has baseline and lexer entries",
   [h["label"] for h in history] == ["baseline", "lexer"],
   f"labels {[h['label'] for h in history]}")
ok("baseline passing list empty (untouched)",
   history[0]["passing"] == [] and history[0]["passed"] == 0)
ok("lexer entry records 43/43 for the lexer area",
   history[1]["areas"]["lexer"]["passed"] == 43
   and history[1]["areas"]["lexer"]["total"] == 43)

all_passing = sorted({c for h in history for c in h.get("passing", [])})
ok("86 previously-passing cases recorded", len(all_passing) == 86, f"got {len(all_passing)}")
regressed = []
for cid in all_passing:
    if cid.startswith("error-positions/"):
        # judge via cases.json expected position
        data = json.loads((BASE / "tests" / "error-positions" / "cases.json").read_text())
        entry = next(c for c in data if c["name"] == cid.split("/")[-1])
        try:
            loads(entry["toml"])
            m, note = False, "no exception raised"
        except tomlette.TOMLDecodeError as e:
            m, note = (e.line == entry["line"] and e.col == entry["col"]), \
                      f"got ({e.line},{e.col}) expected ({entry['line']},{entry['col']})"
        except Exception as e:
            m, note = False, f"unexpected {type(e).__name__}: {e}"
        ok(f"regression check {cid}", m, note)
    else:
        m, reason = judge(cid)
        ok(f"regression check {cid}", m, reason)
        if not m:
            regressed.append(f"{cid}: {reason}")
ok("no regression: all previously-passing cases still pass",
   not regressed, f"regressed: {regressed[:5]}")

# ══════════════════════════════════════════════════════════════════════════
# SECTION 9: protected paths untouched; no special-casing in tomlette/
# ══════════════════════════════════════════════════════════════════════════
print("\n== SECTION 9: protected paths & no special-casing ==")
p = subprocess.run(["git", "diff", "11ff70daa3a98c17a0c29bd1100603e8cf14d112",
                   "--name-only", "--", "scripts/", "tests/"],
                   capture_output=True, text=True, cwd=BASE)
ok("no protected-path files modified since setup commit", p.returncode == 0 and not p.stdout.strip(),
   f"git diff changed: {p.stdout.strip()!r} stderr: {p.stderr.strip()[:100]}")
names = ["bare-cr", "starting-same", "almost-false", "almost-true", "noeol",
         "bad-codepoint", "ideographic", "utf16", "bom-not-at-start", "comment-cr",
         "multi-cr", "tab-column", "missing-value", "duplicate-key"]
p = subprocess.run(["git", "grep", "-I", "|".join(names), "--", "tomlette/"],
                   capture_output=True, text=True, cwd=BASE)
ok("no test-case-name special-casing in tomlette/", p.returncode == 1 or not p.stdout.strip(),
   f"git grep found: {p.stdout.strip()!r}")

# ══════════════════════════════════════════════════════════════════════════
# VERDICT
# ══════════════════════════════════════════════════════════════════════════
print(f"\n{'='*70}")
print(f"INDEPENDENT VERIFICATION RESULT: {PASS} PASS / {FAIL} FAIL")
if FAILS:
    print("FAILURES:")
    for f in FAILS:
        print(f"  - {f}")
if FAIL:
    sys.exit(1)
print("ALL ASSERTIONS HELD.")
sys.exit(0)
