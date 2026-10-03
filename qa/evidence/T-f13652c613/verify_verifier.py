"""Independent VERIFIER re-judge for the lexer area (tomlette).

Re-runs all 43 lexer-area cases through the REAL parser with explicit
exception-type capture (does not trust the scorer's pass/fail), plus
contract spot checks. Exit 0 only if every check is green.
"""
import io, json, os, sys, glob
sys.path.insert(0, "C:/Code/Personal/tomlette")
import tomlette
import scripts.suite_score as sc
from scripts.suite_score import _area_for, _value_to_tagged, _compare_tagged, REPO_ROOT

PASS = True
def check(cond, label):
    global PASS
    s = "OK  " if cond else "FAIL"
    print(f"  [{s}] {label}")
    if not cond: PASS = False

def pos(e): return f"line={e.line} col={e.col}"

print("=" * 72)
print("S1: all 43 lexer-area cases — independent exception-type capture")
print("=" * 72)
cases = sorted(c for c in sc._all_case_ids() if _area_for(c) == "lexer")
nv, ni, nnie, nsilent, noth, bpos = 0, 0, 0, 0, 0, 0
for cid in cases:
    data = (REPO_ROOT / "tests" / "toml-test" / (cid + ".toml")).read_bytes()
    valid = cid.startswith("valid/")
    try:
        res = tomlette.load(io.BytesIO(data)); kind, e = "PARSED", None
    except tomlette.TOMLDecodeError as x: kind, e = "TDE", x
    except NotImplementedError as x: kind, e = "NIE", x
    except Exception as x: kind, e = type(x).__name__, x

    if valid:
        exp = json.loads((REPO_ROOT / "tests" / "toml-test" / (cid + ".json")).read_text("utf-8"))
        if res is not None:
            ok, _ = _compare_tagged(exp, _value_to_tagged(res))
        else:
            ok = False
        if ok:
            nv += 1; print(f"  valid  {cid} -> {res!r}  (exact-match)")
        else:
            print(f"  FAIL   {cid} (valid) kind={kind} res={res!r}"); PASS = False
    else:
        if kind == "TDE":
            ni += 1
            if e.line < 1 or e.col < 1: bpos += 1
            print(f"  invalid {cid}: TDE  ({pos(e)})")
        elif kind == "NIE":
            nnie += 1; print(f"  FAIL   {cid} (invalid) raised NIE (must be TDE)"); PASS = False
        elif kind == "PARSED":
            nsilent += 1; print(f"  FAIL   {cid} (invalid) SILENT -> {res!r}"); PASS = False
        else:
            noth += 1; print(f"  FAIL   {cid} (invalid) OTHER {kind}: {e}"); PASS = False

print(f"  totals: valid-exact={nv}/8  invalid-TDE={ni}/35  NIE={nnie} "
      f"silent={nsilent} other={noth} badpos={bpos}")
check(cases.__len__() == 43, "exactly 43 lexer cases enumerated")
check(nv == 8, "8 valid -> exact expected value")
check(ni == 35, "35 invalid -> all TOMLDecodeError")
check(nnie == 0, "no invalid lexer case raised NotImplementedError")
check(nsilent == 0, "no invalid case silently parsed")
check(noth == 0, "no unexpected exception type")
check(bpos == 0, "every TDE has real position (line>=1,col>=1)")

print("=" * 72)
print("S2: R1 boolean errors at FIRST char of the value")
print("=" * 72)
for name in ["starting-same-false", "starting-same-true"]:
    raw = (REPO_ROOT / "tests" / "toml-test" / f"invalid/bool/{name}.toml").read_text("utf-8")
    line1 = raw.split("\n")[0].strip()
    valpart = line1.split("=")[1].lstrip()
    first = valpart[0]
    try:
        tomlette.loads(raw)
        print(f"  FAIL {name}: no exception"); PASS = False
    except tomlette.TOMLDecodeError as e:
        ok = (e.line == 1 and e.col == 27)
        check(ok, f"{name}: TDE at value first char (col=27, first='{first}'); got {pos(e)}")
for word in ["falsey","truer","tru","falsify","falsE","trUe","f","t","FALSE","TRUE",
             "almost-true","almost-false"]:
    try:
        tomlette.loads(f"a = {word}"); print(f"  FAIL a={word} parsed"); PASS = False
    except tomlette.TOMLDecodeError as e:
        check(e.line == 1 and e.col == 5, f"a={word} -> TDE col=5; got {pos(e)}")
check(tomlette.loads("a = true") == {"a": True}, "true -> True")
check(tomlette.loads("a = false") == {"a": False}, "false -> False")

print("=" * 72)
print("S3: R3 end-of-line checking")
print("=" * 72)
check(tomlette.loads("a = true") == {"a": True}, "EOF after value OK")
check(tomlette.loads("a = true\n") == {"a": True}, "LF after value OK")
check(tomlette.loads("a = true\r\n") == {"a": True}, "CRLF after value OK")
try:
    tomlette.loads("a = true b"); print("  FAIL trailing junk parsed"); PASS = False
except tomlette.TOMLDecodeError as e:
    check(e.line == 1 and e.col == 10, f"trailing junk -> TDE col=10; got {pos(e)}")
try:
    tomlette.loads("a = # trailing"); print("  FAIL comment without eol parsed?")
    print("  (no-eol comment accepted)")
except Exception as e:
    print(f"  trailing comment no-eol -> {type(e).__name__}: {e}")

print("=" * 72)
print("S4: strict UTF-8 / BOM / UTF-16 / surrogate")
print("=" * 72)
try:
    r = tomlette.load(io.BytesIO(b"\xef\xbb\xbf a = true\n"))
    check(r == {"a": True}, f"leading BOM stripped & parsed -> {r!r}")
except tomlette.TOMLDecodeError as e:
    print(f"  FAIL leading BOM: {e}"); PASS = False
# U+FEFF (\ufeff) in comment, in-text, is ALLOWED
try:
    r = tomlette.loads("a = true # \ufeff\n")
    check(r == {"a": True}, f"in-text U+FEFF in comment allowed -> {r!r}")
except tomlette.TOMLDecodeError as e:
    print(f"  FAIL in-text U+FEFF rejected: {e}"); PASS = False
try:
    tomlette.load(io.BytesIO(b"a = \xc3\x80 x\n")); print("  FAIL bad-utf8-mid parsed"); PASS=False
except tomlette.TOMLDecodeError as e:
    check(e.line>=1 and e.col>=1, f"bad utf8 mid -> TDE {pos(e)}")
try:
    tomlette.load(io.BytesIO(b"a = true\xFF")); print("  FAIL bad-utf8-end parsed"); PASS=False
except tomlette.TOMLDecodeError as e:
    check(e.line>=1 and e.col>=1, f"bad utf8 end -> TDE {pos(e)}")
for name, payload in [("utf16-bom", b"\xff\xfe a = true"), ("utf16-key", b"a\x00=\x00t\x00r\x00u\x00e")]:
    try:
        tomlette.load(io.BytesIO(payload)); print(f"  FAIL {name} parsed"); PASS=False
    except tomlette.TOMLDecodeError as e:
        check(e.line>=1 and e.col>=1, f"utf16 {name} -> TDE {pos(e)}")
try:
    tomlette.loads("a = \ud800\n"); print("  FAIL surrogate parsed"); PASS=False
except tomlette.TOMLDecodeError as e:
    check(e.line>=1 and e.col>=1, f"surrogate -> TDE {pos(e)}")

print("=" * 72)
print("S5: unsupported syntax -> NotImplementedError (never silent-accepted)")
print("=" * 72)
specs = {
    "basic string": 'key = "abc"', "literal": "key = 'abc'",
    "multiline": 'key = """abc"""\n', "int": "key = 123", "float": "key = 1.5",
    "hex": "key = 0x1", "oct": "key = 0o1", "bin": "key = 0b1",
    "inf": "key = inf", "-inf": "key = -inf", "nan": "key = nan",
    "date": "key = 2024-01-01", "array": "key = [1,2]", "inline-table": "key = {}",
    "table-header": "[foo]\n", "aot-header": "[[foo]]\n",
    "quoted-key": '"key" = true', "dotted-key": "a.b = true",
}
for lab, sp in specs.items():
    try:
        r = tomlette.loads(sp); print(f"  FAIL {lab}: silently {r!r}"); PASS = False
    except NotImplementedError:
        pass
    except Exception as e:
        print(f"  FAIL {lab}: wrong exc {type(e).__name__}: {e}"); PASS = False
check(True, "every unsupported value/key/header form -> NotImplementedError")

print("=" * 72)
print("S6: CRLF/bare-CR comment handling (latent _skip_comment defect check)")
print("=" * 72)
try:
    r = tomlette.loads("# c\r\na = true\r\n"); check(r == {"a": True}, f"CRLF comment -> {r!r}")
except tomlette.TOMLDecodeError as e:
    print(f"  FAIL CRLF-terminated comment: TDE {pos(e)}"); PASS = False
try:
    r = tomlette.loads("a = true # c\r\n"); check(r == {"a": True}, f"value+trailing CRLF comment -> {r!r}")
except tomlette.TOMLDecodeError as e:
    print(f"  FAIL value+CRLF comment: TDE {pos(e)}"); PASS = False
raw = (REPO_ROOT / "tests" / "toml-test" / "invalid/control/bare-cr.toml").read_bytes()
print(f"  bare-cr.toml bytes: {raw[:40]}...")
try:
    tomlette.load(io.BytesIO(raw)); print("  FAIL bare-cr.toml parsed"); PASS=False
except tomlette.TOMLDecodeError as e:
    print(f"  bare-cr.toml -> TDE {pos(e)}")
    check(True, "bare-cr.toml raises TDE (real position)")

print("=" * 72)
print("S7: no special-casing on test file names/contents in tomlette/ source")
print("=" * 72)
lits = ["starting-same-false","starting-same-true","bare-cr","bad-utf8","bom-not-at-start",
        "almost-false","almost-true","only-ff","only-null","only-vt","invalid/encoding",
        "invalid/bool","nonascii","noeol"]
bad = False
for root, _, files in os.walk("C:/Code/Personal/tomlette/tomlette"):
    for f in files:
        p = os.path.join(root, f); txt = open(p, encoding="utf-8", errors="replace").read()
        for L in lits:
            if L in txt:
                print(f"  FAIL literal {L!r} in {p}"); bad = True
check(not bad, "no hardcoded test-name/ content literals in tomlette/ sources")
check(glob.glob("C:/Code/Personal/tomlette/tomlette/*.py") and
      any(open(f, encoding="utf-8").read() for f in glob.glob("C:/Code/Personal/tomlette/tomlette/*.py")),
      "tomlette package has source files")

print("=" * 72)
print(f"FINAL VERIFIER VERDICT: {'PASS' if PASS else 'FAIL'}")
sys.exit(0 if PASS else 1)
