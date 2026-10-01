# QA — T-8ba58d55b3

> **About this report.** The review chain ran, checked and photographed this work to get you through QA faster, and it is usually right. It is still AI judgement, and it is not a replacement for yours: results depend on how the task was prompted and on your project, and what works reliably for us may not for you. **Treat every AI verdict below as a lead to confirm, not a sign-off.** Your verdicts are recorded, and they are what makes the next report more accurate.

Generated 2026-10-01T10:22:20-04:00 by the review chain.

**Task:** You are setting up the repo `tomlette` (you are in its root; it currently holds only README.md, LICENSE, .gitignore and possibly an empty `tomlette/` directory with a stale __pycache__). Goal of the whole project: a TOML 1.0.0 parser in pure Python 3.11+, standard library only (never import tomllib/tomli or any TOML library), that passes 100% of the official toml-test suite. YOUR task is ONLY the scaffold: package stub, vendored test suite, the scoring script, a tiny pytest file and the contract doc. Do NOT implement any parsing. Later tasks (one per spec area) will fill in the parser and are 

**Branch:** `plexar/T-8ba58d55b3` · **commit:** `6b0d05394504` · **chain result:** `approved`

Record your verdict per case in `/app` (open the task, then *QA cases*), or edit *Your status* here.

## 1 · Seen by the AI: confirm what it claims to see (VISUAL)

None.

## 2 · Needs your eyes: the AI could not capture it (MANUAL)

None.

## 3 · Proven by a command (AUTO: backend smoke)

Re-runnable; these belong in the larger QA as regression checks. Spot-check any you doubt.

| ID | Section | Test | Class | AI verdict | Your status | What the AI observed | Commit | What & how to test |
|---|---|---|---|---|---|---|---|---|
| QA-1 | scoring-script | Gate: python<br>  scripts/suite_score.py exits 0 and prints the 11 areas + total | AUTO | pass | VERIFIED (chain) | exit 0; lexer 0/43 ... error-positions 0/14; total 0/693 | 6b0d053945 | cd<br>  C:/Code/Personal/tomlette && python scripts/suite_score.py — expect: exit 0, 11 area lines<br>  in order + total: 0/693 |
| QA-2 | scoring-script | --check baseline exits<br>  0 (totals correct, history entry present, no regression) | AUTO | pass | VERIFIED (chain) | exit 0 with score lines | 6b0d053945 | python scripts/suite_score.py<br>  --check baseline — expect: exit 0 |
| QA-3 | pytest | python -m pytest -q collects<br>  >=1 test and passes | AUTO | pass | VERIFIED (chain) | 3 passed in 0.15s, exit 0 | 6b0d053945 | python -m pytest -q — expect: exit 0, 3 passed |
| QA-4 | vendored-suite | files-toml-1.0.0 lists<br>  exactly 679 .toml paths (205 valid, 474 invalid) | AUTO | pass | VERIFIED (chain) | 679 / 205 / 474 | 6b0d053945 | grep -c '\.toml$'; grep -c<br>  '^valid/.*\.toml$'; grep -c '^invalid/.*\.toml$' on tests/toml-test/files-toml-1.0.0 — expect: 679 / 205 / 474 |
| QA-5 | vendored-suite | newline-crlf.toml has<br>  CRLF; newline-lf.toml has no CR (line-endings intact) | AUTO | pass | VERIFIED (chain) | crlf file contains \r\n; lf file has no CR byte | 6b0d053945 | python read bytes of both files,<br>  check for b'\r\n' and b'\r' — expect: crlf file has CRLF; lf file has no CR |
| QA-6 | vendored-suite | Vendored tests/ is<br>  byte-for-byte identical to official v2.2.0 (HEAD ce08da1) | AUTO | pass | VERIFIED (chain) | HEAD sha ce08da1... exact; 0 mismatches; LICENSE byte-identical; only added<br>  VERSION | 6b0d053945 | git clone --branch v2.2.0<br>  toml-test; python md5-compare all tests/ files — expect: HEAD sha exact; 0 byte mismatches |
| QA-7 | error-positions | cases.json has the 14<br>  correctly-encoded position cases | AUTO | pass | VERIFIED (chain) | 14 cases present with correct encodings (\n, \r\n, \t, \\q, \u00e9)<br>  and spec line/col | 6b0d053945 | read tests/error-positions/cases.json (14 entries with<br>  name/toml/line/col, CRLF/tab/backslash/é encoded) — expect: 14 cases, correct line/col per<br>  spec |
| QA-8 | tagged-json-comparison | _compare_tagged<br>  distinguishes int/float, bool/int, naive/aware datetime, datetime/date | AUTO | pass | VERIFIED (chain) | int/float mismatch,<br>  bool/int mismatch, naive/aware datetime mismatch, datetime/date mismatch; same-type match (incl<br>  nan) | 6b0d053945 | python importlib<br>  load scripts/suite_score.py; call _compare_tagged on hand-made values — expect: all four<br>  cross-type pairs -> mismatch; same-type equal -> match |
| QA-9 | scoring-script-cli | --failures --area X<br>  filters to that area | AUTO | pass | VERIFIED (chain) | lexer 43 FAIL; strings<br>  124 FAIL | 6b0d053945 | python scripts/suite_score.py --failures --area lexer ; --area<br>  strings — expect: 43 and 124 FAIL lines respectively |
| QA-10 | scoring-script-cli | --check conditions<br>  exit 1 on violations, 0 when valid; --require-all; bad label | AUTO | pass | VERIFIED (chain) | bad-label 1; --require-all 1 (0/693);<br>  area-name 1; baseline 0 | 6b0d053945 | python<br>  scripts/suite_score.py --check bad-label ; --check baseline --require-all ; --check lexer ;<br>  --check baseline — expect: 1,1,1,0 |
| QA-11 | scoring-script-cli | --record upserts<br>  same label, appends new; history.json pretty + ISO-8601 UTC | AUTO | pass | VERIFIED (chain) | alpha upsert (no dup), beta appended; keys correct; indent=2, trailing newline, tz UTC | 6b0d053945 | temp copy of repo; --record<br>  alpha x2 then --record beta; python checks structure + raw bytes — expect: no duplicate for<br>  same label; new label appended; indent=2, trailing newline, UTC iso timestamp |
| QA-12 | line-endings | .gitattributes prevents<br>  CRLF conversion for tests/toml-test (committed CRLF preserved) | AUTO | pass | VERIFIED (chain) | core.autocrlf true; disk=index=HEAD=30 bytes; no conversion message; HEAD retains \r\n;<br>  working tree clean | 6b0d053945 | git config<br>  core.autocrlf; compare disk/index/HEAD bytes for newline-crlf.toml; git add --dry-run; git<br>  status — expect: no conversion message; HEAD retains CRLF; clean tree |
| QA-13 | scoring-script | A case id matching no<br>  area rule is a hard error (exit 2) | AUTO | pass | VERIFIED (chain) | EXIT 2, ERROR: unmatched case id: valid/mystery/foo; file restored | 6b0d053945 | temp copy: append 'valid/mystery/foo.toml' to<br>  files-toml-1.0.0; run suite_score.py — expect: exit 2 with 'unmatched case id' |
| QA-14 | contract-docs | CONTRACT.md and<br>  README.md cover all required content | AUTO | pass | VERIFIED (chain) | CONTRACT 176<br>  lines has all sections; README has score script run + record/check/pytest instructions | 6b0d053945 | read/grep docs/CONTRACT.md and README.md — expect: API, value types, stdlib/no-tomllib, NOT-YET-IMPLEMENTED rule, R1-R4, area rules,<br>  CLI, workflow, task order, protected paths; README has how to run |

## The chain, hop by hop

| hop | attempt | stage | model | verdict | judgement | feedback |
|---|---|---|---|---|---|---|
| 1 | 1 | verifier | prism-ml/Ternary-Bonsai-2-27B | **pass** | Executed the whole verification myself: the gate<br>  (suite_score.py) exits 0 with all 11 areas at their expected totals (total 0/693), --check<br>  baseline exits 0, pytest passes 3 tests, the vendored v2.2.0 suite is byte-accurate (CRLF<br>  preserved, no autocrlf conversion in git), the 14 error-position cases and stub API match the<br>  spec, the 32 area rules yield the expected totals, and e |  |
| 2 | 1 | approver | opus | **reject** | Most of the scaffold works, but test_basics.py records into scores/history.json before checking. Every pytest run therefore rewrites the protected baseline entry and will corrupt the regression baseline once cases start passing. pyproject.toml also names a build backend that does not exist. | 1) In tests/test_basics.py, remove the `--record baseline` subprocess call. The test must only run [sys.executable, 'scripts/suite_score.py', '--check', 'baseline'] with cwd = repo root and assert exit 0, as the spec says. pytest must never write to scores/history.json, because existing entries are protected and re-recording baseline breaks the regression check in later tasks. Restore the baseline |
| 3 | 2 | verifier | prism-ml/Ternary-Bonsai-2-27B | **pass** | All deliverables were verified by execution: the three gates pass (suite_score.py<br>  exit 0 at 0/693, --check baseline exit 0, pytest 3 passed), the vendored toml-test v2.2.0 suite<br>  is byte-for-byte faithful to the official repo (0 mismatches, HEAD sha exact, correct 679/205/474<br>  split and CRLF/LF sanity), the package stub/contract/cases.json/suite_score.py (rules,<br>  comparison, CLI u |  |
| 4 | 2 | approver | opus | **approve** | All deliverables match the spec and the gates pass (0/693, --check baseline exits 0, pytest 3 passed). I also confirmed the scoring script end to end: with the built-in parser standing in for tomlette.load in a temporary probe, it scores 668/693, and the remaining failures are the expected encoding and error-position ones, which shows the tagged-JSON comparison, area rules and pass/fail logic actu |  |

## Evidence the reviewers recorded

**hop 1 (verifier)** `cd /c/Code/Personal/tomlette && python scripts/suite_score.py; echo
  EXIT:$?`

```
lexer: 0/43, strings: 0/124, numbers: 0/95, datetimes: 0/79, arrays: 0/37,
  tables: 0/121, inline-tables: 0/40, array-tables: 0/24, redefinition: 0/54, spec: 0/62,
  error-positions: 0/14, total: 0/693, EXIT:0 (gate)
```

**hop 1 (verifier)** `python scripts/suite_score.py
  --check baseline; echo EXIT:$?`

```
same area lines, EXIT:0 (no area-label condition
  since 'baseline' is not an area, history has baseline entry, no regression, 0 passes so condition
  (e) not invoked)
```

**hop 1 (verifier)** `python -m pytest -q; echo EXIT:$?`

```
3 passed in 0.27s,
  EXIT:0
```

**hop 1 (verifier)** `python -c "... read tests/toml-test/files-toml-1.0.0 ..."`

```
total .toml: 679, valid: 205, invalid: 474, plus 205 .json companion lines; 0 matches for
  spec-1.1.0 (out of scope)
```

**hop 1 (verifier)** `python -c "... bytes check newline-crlf.toml /
  newline-lf.toml ..."; cmp git blobs to disk`

```
crlf file has \r\n (2 CR, 0 bare
  LF); lf file has no CR byte; git blob of newline-crlf.toml matches disk (2 CR/2 LF) and staged
  blob of bare-cr.toml matches disk => no autocrlf conversion; git diff --cached --check clean
```

**hop 1 (verifier)** `python scripts/suite_score.py --failures | grep -c '^FAIL'; ... grep -v
  NotImplementedError | head`

```
693 FAIL lines; 0 lines with a reason other than
  'NotImplementedError' => every case file loaded and stub raises NotImplementedError for all
```

**hop 1 (verifier)** `import scripts/suite_score.py module; m._area_for('unmatched/foo/baz')`

```
ValueError: unmatched case id -> main() returns exit 2 path
```

**hop 1 (verifier)** `python
  scripts/suite_score.py --check lexer; --check nonexistent-label; --check baseline --require-all
  (capture real exit codes, not after a pipe)`

```
--check lexer EXIT:1 (1 'no history
  entry' + 43 per-case 'FAIL lexer: <id>'); --check nonexistent-label EXIT:1 'no history entry for
  label'; --check baseline --require-all EXIT:1 'FAIL: 0/693 cases passed (require-all)'
```

**hop 1 (verifier)** `python scripts/suite_score.py --failures --area spec | grep -c '^FAIL'; --failures --area
  bogus`

```
spec -> 62 FAIL lines (filter correct); bogus -> 0 FAIL lines
```

**hop 1 (verifier)** `import module; run _value_to_tagged/_compare_tagged smoke matrix`

```
float vs int ->
  type tag mismatch; int vs bool -> type tag mismatch; aware vs naive datetime -> type tag
  mismatch; datetime-local vs date-local -> type tag mismatch; nan vs 3.14 -> mismatch, nan vs nan
  -> match; time-local -> match; microsecond truncation -> mismatch. All type distinctions
  correct.
```

**hop 1 (verifier)** `python -m pytest --collect-only -q`

```
3 tests collected, all in
  tests/test_basics.py; nothing under tests/toml-test (norecursedirs working)
```

**hop 1 (verifier)** `python
  scripts/suite_score.py --record baseline; inspect scores/history.json`

```
exit 0;
  single entry labelled baseline, passed 0, total 693, all 11 area totals correct, passing: []
  (upsert in place, pretty-printed)
```

**hop 2 (approver)** `python scripts/suite_score.py --check baseline; python -m pytest -q`

```
all areas at their expected totals, total: 0/693, EXIT:0; 3 passed
```

**hop 2 (approver)** `cat tests/test_basics.py`

```
test_baseline_score runs [sys.executable, 'scripts/suite_score.py', '--record', 'baseline'] and asserts it succeeds, then runs --check baseline
```

**hop 2 (approver)** `after running pytest: git diff --stat HEAD~1 -- scores/history.json; print history labels and timestamps`

```
1 file changed, 1 insertion(+), 1 deletion(-); [('baseline', '2026-10-01T14:04:38.107616+00:00')], so the pytest run rewrote the baseline entry
```

**hop 2 (approver)** `python -c "import setuptools.backends._legacy"`

```
ModuleNotFoundError: No module named 'setuptools.backends'
```

**hop 2 (approver)** `cat .gitattributes tests/toml-test/VERSION; dump cases.json`

```
both -text lines present; 'v2.2.0 ce08da1ddb075d1c7596d663c7fcba9a2ae02c5c'; the 14 cases match the table (\r\n, \t, backslash and U+00E9 encoded correctly)
```

**hop 3 (verifier)** `python scripts/suite_score.py`

```
11 area lines + total: 0/693 (lexer
  0/43, strings 0/124, numbers 0/95, datetimes 0/79, arrays 0/37, tables 0/121, inline-tables 0/40,
  array-tables 0/24, redefinition 0/54, spec 0/62, error-positions 0/14); EXIT 0
```

**hop 3 (verifier)** `python scripts/suite_score.py --check baseline`

```
same 11 area lines +
  total 0/693; EXIT 0
```

**hop 3 (verifier)** `python -m pytest -q`

```
3 passed in 0.15s; EXIT 0
```

**hop 3 (verifier)** `grep -c '\.toml$' tests/toml-test/files-toml-1.0.0 ; grep -c '^valid/.*\.toml$';
  grep -c '^invalid/.*\.toml$'`

```
679 total .toml; 205 valid; 474 invalid (matches
  spec)
```

**hop 3 (verifier)** `python (CRLF check on newline-crlf.toml / newline-lf.toml)`

```
newline-crlf.toml contains \r\n (b'os = "DOS"\r\nnewline = "crlf"\r\n');
  newline-lf.toml has NO CR byte
```

**hop 3 (verifier)** `git -c core.autocrlf=false clone --depth 1 --branch v2.2.0 github toml-test; python
  byte-compare tests/`

```
clone HEAD sha ce08da1ddb075d1c7596d663c7fcba9a2ae02c5c (exact
  match); Byte-mismatch count: 0 across vendored tests dir; only diffs are added LICENSE
  (byte-identical to official root) + VERSION
```

**hop 3 (verifier)** `grep -nE ... docs/CONTRACT.md ; cat README.md`

```
CONTRACT.md 176 lines
  covers API, value-types table, stdlib/no-tomllib, NOT-YET-IMPLEMENTED rule, R1-R4, area rules,
  CLI, workflow, task order, protected paths; README has score script run instructions
```

**hop 3 (verifier)** `python -c (import _compare_tagged/_value_to_tagged; test int/float, bool/int,
  naive/aware datetime, datetime/date)`

```
int 1 vs float 1.0 mismatch; bool True vs int
  1 mismatch; naive vs aware datetime mismatch; datetime vs date mismatch; same-type equal ->
  match; nan==nan match
```

**hop 3 (verifier)** `python scripts/suite_score.py --failures --area lexer ; --area strings`

```
lexer: 43 FAIL lines; strings: 124 FAIL lines (area filter works)
```

**hop 3 (verifier)** `python scripts/suite_score.py --check bad-label ; --check baseline --require-all ;
  --check lexer ; --check baseline`

```
bad-label EXIT 1 (no entry); --require-all EXIT 1
  (0/693); --check lexer EXIT 1 (no entry + lexer fails); --check baseline EXIT 0
```

**hop 3 (verifier)** `temp copy: --record alpha (x2) then --record beta; python structure/byte checks`

```
alpha appends then upserts (no dup); beta appends; entry keys
  {label,timestamp,passed,total,areas,passing}, passed 0 total 693, 11 areas; history.json
  indent=2, trailing newline, ISO-8601 UTC timestamp
```

**hop 3 (verifier)** `python (add bogus 'valid/mystery/foo.toml'); python scripts/suite_score.py`

```
EXIT 2, 'ERROR: unmatched case id: valid/mystery/foo' (hard error verified); file
  restored
```

**hop 3 (verifier)** `git show HEAD:.../newline-crlf.toml ; git add --dry-run ; git status --short ; git
  ls-files | grep pycache`

```
HEAD bytes = disk bytes = 30 (CRLF preserved, no
  conversion message); working tree clean; __pycache__/*.pyc untracked (covered by .gitignore)
```

**hop 4 (approver)** `git status --short; cat .gitattributes; cat tests/toml-test/VERSION`

```
only '?? qa/evidence/' untracked; .gitattributes has both -text lines; VERSION 'v2.2.0 ce08da1ddb075d1c7596d663c7fcba9a2ae02c5c'
```

**hop 4 (approver)** `python -c dump tests/error-positions/cases.json`

```
14 cases with exact names/strings/line/col per table, e.g. bad-escape 'x = "a\\qb"\n' 1 7; crlf-lines 'a = 1\r\nb = 2\r\nc = $\r\n' 3 5; tab-column '\tx = ?\n' 1 6; non-ascii codepoints include 0xe9 0xe9
```

**hop 4 (approver)** `python scripts/suite_score.py; --check baseline; python -m pytest -q`

```
lexer 0/43 ... error-positions 0/14, total: 0/693, EXIT 0; CHECK 0; 3 passed in 0.14s
```

**hop 4 (approver)** `temp probe /tmp/probe.py: monkeypatch tomlette.load with tomllib (mapping TOMLDecodeError) and run suite_score.py --failures`

```
strings 124/124, numbers 95/95, datetimes 79/79, arrays 37/37, tables 121/121, inline-tables 40/40, array-tables 24/24, redefinition 54/54, spec 62/62, lexer 32/43 (11 invalid/encoding cases fail with UnicodeDecodeError, correct per spec), total 668/693; repo unchanged afterwards
```

**hop 4 (approver)** `git cat-file -p :tests/toml-test/valid/newline-crlf.toml | od -c; git check-attr text`

```
index bytes contain \r \n; 'text: unset'
```

**hop 4 (approver)** `grep R1-R4 / NotImplementedError in docs/CONTRACT.md`

```
R1-R4 table rows at lines 75-78 matching spec; NotImplementedError mentioned 3 times
```

