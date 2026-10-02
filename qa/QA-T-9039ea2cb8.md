# QA — T-9039ea2cb8

> **About this report.** The review chain ran, checked and photographed this work to get you through QA faster, and it is usually right. It is still AI judgement, and it is not a replacement for yours: results depend on how the task was prompted and on your project, and what works reliably for us may not for you. **Treat every AI verdict below as a lead to confirm, not a sign-off.** Your verdicts are recorded, and they are what makes the next report more accurate.

Generated 2026-10-02T18:15:33-04:00 by the review chain.

**Task:** You are working in the repo `tomlette` (you are in its root): a TOML 1.0.0 parser in pure Python 3.11+, standard library only (never import tomllib, tomli or any TOML library), built one spec area at a time against the vendored official toml-test suite. FIRST read docs/CONTRACT.md (public API, value types, the not-yet-implemented rule, the error-position convention R1-R4, protected paths), docs/ARCHITECTURE.md, the existing code under tomlette/, and the Keys, Key/Value Pair and Table sections of docs/toml-v1.0.0.md. Extend the existing parser in its style; do not rewrite it.  YOUR AREA: `table

**Branch:** `plexar/T-9039ea2cb8` · **commit:** `9096a9c81358` · **chain result:** `approved`

Record your verdict per case in `/app` (open the task, then *QA cases*), or edit *Your status* here.

## 1 · Seen by the AI: confirm what it claims to see (VISUAL)

None.

## 2 · Needs your eyes: the AI could not capture it (MANUAL)

None.

## 3 · Proven by a command (AUTO: backend smoke)

Re-runnable; these belong in the larger QA as regression checks. Spot-check any you doubt.

None.

**The verifier wrote no cases: NOT RUN. This cannot count as verified.**

## The chain, hop by hop

| hop | attempt | stage | model | verdict | judgement | feedback |
|---|---|---|---|---|---|---|
| 1 | 1 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |
| 2 | 1 | approver | opus | **reject** | The gates pass, but the table-tracking data model the task asked for records relative paths instead of full ones, so the valid document [x] / b.c = 1 / [b.c] / [b] is rejected. The duplicate-header error also reports the wrong position, breaking rule R4, and a.b = 1 / a.b = 2 is silently accepted. | 1) _table_owners must be keyed by the FULL path from the root. Prefix dotted-key paths with the current header's path (keep the header path alongside _current_target), or store ownership per dict object. Right now `[x]` then `b.c = 1` records 'b' instead of 'x.b', so the valid document `[x]\nb.c = 1\n[b.c]\n[b]` is wrongly rejected. Also add the 'inline' (frozen) kind the task asked for, and updat |
| 3 | 2 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |
| 4 | 2 | approver | opus | **approve** | The tables area passes all 121 cases, the official check exits 0 with no earlier case broken, and pytest passes. The protected files are untouched and the history file only gains lines. Hand-written probes show array-of-tables and inline tables still raise NotImplementedError, and invalid headers and keys are rejected with real positions. |  |

## Evidence the reviewers recorded

**hop 2 (approver)** `python scripts/suite_score.py --check tables; echo exit=$?`

```
tables: 121/121 ... total: 577/693, exit=0
```

**hop 2 (approver)** `python -m pytest -q`

```
54 passed in 0.25s
```

**hop 2 (approver)** `tomlette.loads('[x]\nb.c = 1\n[b.c]\n[b]\n')`

```
TOMLDecodeError duplicate key in table header (line 5, column 1) — this document is valid TOML
```

**hop 2 (approver)** `tomlette.loads('[a]\n[a]\n')`

```
TOMLDecodeError duplicate key in table header (line 3, column 1) — R4 requires line 2, column 2
```

**hop 2 (approver)** `tomlette.loads('a.b = 1\na.b = 2\n')`

```
OK {'a': {'b': 2}} — duplicate silently overwritten
```

**hop 2 (approver)** `tomlette.loads('[[a]]\n') and tomlette.loads('a = {x=1}\n')`

```
NotImplementedError for both, as required
```

**hop 2 (approver)** `tomlette.loads('"a" = 1\r\nb = 2\r\n') on HEAD and on HEAD~1`

```
TOMLDecodeError unexpected character (line 2, column 3) on both (pre-existing bug)
```

**hop 4 (approver)** `python scripts/suite_score.py --check tables; echo EXIT=$?`

```
lexer 43/43, strings 124/124, numbers 95/95, datetimes 79/79, arrays 37/37, tables 121/121, inline-tables 0/40, array-tables 0/24, redefinition 21/54, spec 52/62, error-positions 12/14, total 584/693, EXIT=0
```

**hop 4 (approver)** `python -m pytest -q`

```
58 passed in 0.26s
```

**hop 4 (approver)** `git diff --numstat 2eb69b4 HEAD; git diff 2eb69b4 HEAD -- scores/history.json | grep '^-'`

```
ARCHITECTURE.md 37/6, history.json 638/0, test_basics.py 48/0, _parser.py 332/24; the only '-' line is the '--- a/scores/history.json' file header, so no history lines were removed
```

**hop 4 (approver)** `grep -rn 'tomllib|tomli|toml-test|.toml"' tomlette/`

```
only a docstring saying 'no tomllib/tomli'; no test-name special-casing
```

**hop 4 (approver)** `PYTHONPATH=. python /tmp/p.py (25 probe inputs)`

```
[[a]] -> NIE; a={} -> NIE; ' [ a . 'b' . "c" ] # c' -> {'a':{'b':{'c':{'x':1}}}}; '1.2=3' -> {'1':{'2':3}}; '"""a"""=1' -> ERR 1:1; '[a]b=1' -> ERR 1:4; '[a.]' -> ERR 1:4; '[.a]' -> ERR 1:2; '[a\n]' -> ERR 1:3; '[a]\n\tx=1\n[a.b.c]\n[a.b]' -> {'a':{'x':1,'b':{'c':{}}}}; 'a.b.c=1\n[a.b]' -> ERR 2:2; '[a] \r\nx=1' -> {'a':{'x':1}}
```

