# QA — T-4df66e1e34

> **About this report.** The review chain ran, checked and photographed this work to get you through QA faster, and it is usually right. It is still AI judgement, and it is not a replacement for yours: results depend on how the task was prompted and on your project, and what works reliably for us may not for you. **Treat every AI verdict below as a lead to confirm, not a sign-off.** Your verdicts are recorded, and they are what makes the next report more accurate.

Generated 2026-10-02T17:03:32-04:00 by the review chain.

**Task:** You are working in the repo `tomlette` (you are in its root): a TOML 1.0.0 parser in pure Python 3.11+, standard library only (never import tomllib, tomli or any TOML library), built one spec area at a time against the vendored official toml-test suite. FIRST read docs/CONTRACT.md (public API, value types, the not-yet-implemented rule, the error-position convention R1-R4, protected paths), docs/ARCHITECTURE.md, the existing code under tomlette/, and the Array section of docs/toml-v1.0.0.md. Extend the existing parser in its style; do not rewrite it.  YOUR AREA: `arrays` (37 cases). Implement a

**Branch:** `plexar/T-4df66e1e34` · **commit:** `4dab346dd381` · **chain result:** `approved`

Record your verdict per case in `/app` (open the task, then *QA cases*), or edit *Your status* here.

## 1 · Seen by the AI: confirm what it claims to see (VISUAL)

None.

## 2 · Needs your eyes: the AI could not capture it (MANUAL)

None.

## 3 · Proven by a command (AUTO: backend smoke)

Re-runnable; these belong in the larger QA as regression checks. Spot-check any you doubt.

| ID | Section | Test | Class | AI verdict | Your status | What the AI observed | Commit | What & how to test |
|---|---|---|---|---|---|---|---|---|
| QA-1 | gate | All 43 lexer suite cases pass for the RIGHT reasons (valid->exact value, invalid->TDE, no NIE, no silent-accept)<br>    [... tool result middle pruned ...]<br>    R bytes, so the 43/43 is genuine and not a false positive of the CRLF-in-comment path | AUTO | pass | VERIFIED (chain) |  | 4dab346dd3 |  — expect:  |

## The chain, hop by hop

| hop | attempt | stage | model | verdict | judgement | feedback |
|---|---|---|---|---|---|---|
| 1 | 1 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | reviewer exited 124: All explicit task requirements are met and independently verified by execution: the 43 lexer cases pass for the right reasons (8 valid -> exact expected value, 35 invalid -> TOMLDecodeError, 0 NotImplementedError, 0 silent-parse), the R1 boolean error-position contract (error at the FIRST character of the value) is satisfied on both real test files and 16 synthetic probes, loa |  |
| 2 | 1 | approver | opus | **approve** | The arrays area is 37/37 and passes for the right reasons: errors carry real line/col (R3 holds at end of input), `{` still raises NotImplementedError, and the regression check and pytest both exit 0 with no protected-path edits. Nesting about 500 deep still raises RecursionError, but no suite case does that, so the task as scoped is met. |  |

## Evidence the reviewers recorded

**hop 1 (verifier)** `python scripts/suite_score.py`

```
lexer: 43/43 ... error-positions: 1/14  total: 86/693  (EXIT 0)
```

**hop 1 (verifier)** `python scripts/suite_score.py --failures --area lexer`

```
lexer: 43/43 ... total: 86/693  (EXIT 0, no 'FAIL' lines)
```

**hop 1 (verifier)** `python scripts/suite_score.py --check lexer`

```
lexer: 43/43 ... total: 86/693  (EXIT 0, no-regression check passed)
```

**hop 1 (verifier)** `python -m pytest -q`

```
3 passed in 0.16s  (EXIT 0)
```

**hop 1 (verifier)** `python: enumerate all 43 lexer-area cases via scorer._area_for and run the real parser on each .toml with explicit exception-type capture`

```
8 valid -> parsed to exact expected tagged values; 35 invalid -> all TOMLDecodeError; 0 NotImplementedError; 0 silently parsed; 0 other exception
```

**hop 1 (verifier)** `python: real files invalid/bool/starting-same-{false,true}.toml + 16 synthetic 'a = <bad>' probes`

```
starting-same-false -> TDE line=1 col=27 'expected boolean' (value first char 'f', NOT trailing junk); starting-same-true -> TDE line=1 col=27; all 16 synthetic bad-bools -> TDE line=1 col=5; 'a = true' -> {'a':True}; 'a = false' -> {'a':False}; 'a = true b' -> TDE line=1 col=10 (R3)
```

**hop 1 (verifier)** `python: load(BytesIO(...)) over leading-BOM, in-text-BOM, bad-UTF-8 mid/end, UTF-16-LE w/ and w/o BOM, surrogate str, + the 14 real invalid/encoding cases`

```
leading BOM -> {'a':True}; in-text BOM -> TDE col=5 'BOM not allowed'; bad UTF-8 mid -> TDE col=5, end -> TDE col=10; UTF-16 -> TDE; surrogate -> TDE with real (line,col); 14/14 real encoding cases -> TOMLDecodeError with line>=1,col>=1
```

**hop 1 (verifier)** `python: loads() on unsupported value syntax (basic/literal strings, int/float/hex/oct/bin, inf/-inf/nan, date-looking, arrays, inline-tables, [foo]/[[foo]] headers, quoted keys, dotted keys)`

```
every unsupported kind raised NotImplementedError; none were silently parsed
```

**hop 1 (verifier)** `python: the 6 real invalid/control lexer-area cases`

```
bare-cr -> TDE line=1 col=73; bare-formfeed -> TDE line=1 col=21; bare-vertical-tab -> TDE line=1 col=21; only-ff/null/vt -> TDE line=1 col=1 (every TDE real, line>=1,col>=1)
```

**hop 1 (verifier)** `python: inspect valid/comment/noeol.toml and valid/comment/nonascii.toml bytes; git status --short; git diff HEAD~1 --name-only -- scripts/ tests/ | wc -l`

```
both valid comment files contain ZERO CR bytes (so the CRLF-in-comment path is not exercised and 43/43 is genuine); working tree clean; 0 protected-path (scripts/, tests/) files modified
```

**hop 2 (approver)** `python scripts/suite_score.py --failures --area arrays`

```
arrays: 37/37, no FAIL lines; lexer 43/43, strings 124/124, numbers 95/95, datetimes 79/79; total 478/693
```

**hop 2 (approver)** `python scripts/suite_score.py --check arrays; echo $?`

```
CHECK_EXIT=0
```

**hop 2 (approver)** `python -m pytest -q`

```
54 passed in 0.25s
```

**hop 2 (approver)** `git diff HEAD~1 --stat -- scripts tests`

```
empty (no protected-path changes)
```

**hop 2 (approver)** `python probe of loads() on array edge cases`

```
[] -> []; [1,] -> [1]; [,] -> TDE col 6; [1,,2] -> TDE col 8; [1 2] -> TDE col 8; 'a = [1' -> TDE line 1 col 7 (R3); [1] x -> TDE col 9; comments/newlines/CRLF between elements OK; [1, {b=1}] -> NotImplementedError; nested mixed -> [[1],['x',[2.5]]]; error attrs {'msg','line':1,'col':7}
```

**hop 2 (approver)** `python nesting-depth probe d in 100..1000`

```
100-400 ok; 500 and 1000 -> RecursionError (no suite case reaches this depth; arrays 37/37)
```

