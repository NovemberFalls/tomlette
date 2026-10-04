# How tomlette was built

tomlette was built by agents under [Plexar Framework](https://github.com/NovemberFalls/plexar-framework). This folder is the record of how, taken from the framework's own logs. It includes the tries that failed.

A TOML 1.0 parser in pure Python. The measure of done is the official toml-test suite, which no agent wrote: 693 cases, charted from 0 to 693 in [SUMMARY.md](SUMMARY.md).

1. **A goal went in** ([goal.md](goal.md)).
2. **A planner split it** into 13 steps, each with a lane (how hard or risky it is), what it waits for, and a check: a command that must fail before the step and pass after it.
3. **A named person approved the plan once** (Leonard D Boord III).
4. **A local model built each step** on its own branch: Qwen3.6-35B-A3B (the 35B). After each one, the repository's tests (the gate) and the step's check ran.
5. **A review chain judged every step:** a second local model (Ternary-Bonsai-2-27B, the 27B) reviewed first, then Claude Opus approved it or sent it back. A review that gave no verdict in time is recorded as `error` and went straight to Opus.
6. **When a try failed**, the 27B acted as adviser and told the builder what to fix; the 35B tried once more. When that failed too, the step went to the last tier: Claude, the session that planned the work.
7. **A final review** checked the whole plan against the goal: **approve**. On the plan branch the pinned toml-test v2.2.0 suite scores 693/693 with --require-all, and an independent cross-check against tomllib as an oracle agreed on all 205 valid cases and saw TOMLDecodeError with real positions on all 474 invalid ones, with no tomllib/tomli use in the package. scores/history.json records all 12 tasks from 0 to 693, the showcase check and the 98 pytest tests pass, and the SVG chart and summary exist. The only blemish is a stale value-kind table in docs/ARCHITECTURE.md, which does not affect the goal.

**Result by step:** 8 of 13 passed on the first try, 4 on a later try, and 1 finished by Claude (the last tier). A try can include several rounds with the reviewers.

| Step | What | Lane | Waits for | Check before → after | Built by | Reviews |
|---|---|---|---|---|---|---|
| t1 | Scaffold, vendored suite, score script | critical | — | fail → pass | 35B, try 2, 2 rounds with the reviewers | verifier fail, verifier error, verifier error, verifier pass, approver reject, verifier pass, approver approve |
| t2 | Lexer: comments, whitespace, booleans, UTF-8 | critical | t1 | fail → pass | 35B, try 3 | verifier fail, verifier pass, approver reject, verifier pass, approver reject, verifier pass, approver reject, verifier pass, approver reject, verifier error, verifier pass, approver approve |
| t3 | Strings: basic, literal, multiline, escapes | critical | t2 | fail → pass | finished by Claude (last tier) | verifier error, verifier pass, approver reject, verifier error, verifier error, verifier error, verifier pass, approver reject |
| t4 | Integers and floats | critical | t3 | fail → pass | 35B, try 2, 2 rounds with the reviewers | verifier error, verifier error, approver reject, verifier error, approver reject, verifier error, approver reject, verifier error, approver reject, verifier error, approver reject, verifier error, approver reject, verifier error, approver reject, verifier error, approver approve |
| t5 | Dates and times | workhorse | t4 | fail → pass | 35B, first try, 3 rounds with the reviewers | verifier error, approver reject, verifier error, approver reject, verifier error, approver approve |
| t6 | Arrays | workhorse | t5 | fail → pass | 35B, first try | verifier error, approver approve |
| t7 | Keys and [table] headers | workhorse | t6 | fail → pass | 35B, first try, 2 rounds with the reviewers | verifier error, approver reject, verifier error, approver approve |
| t8 | Inline tables | workhorse | t7 | fail → pass | 35B, first try | verifier error, approver reject, verifier error, approver reject, verifier error, approver approve |
| t9 | Arrays of tables | workhorse | t8 | fail → pass | 35B, first try, 2 rounds with the reviewers | verifier error, approver reject, verifier error, approver approve |
| t10 | Key and table redefinition errors | workhorse | t9 | fail → pass | 35B, first try, 2 rounds with the reviewers | verifier error, approver reject, verifier error, approver approve |
| t11 | Whole-document spec examples pass | workhorse | t10 | fail → pass | 35B, first try, 2 rounds with the reviewers | verifier error, approver reject, verifier error, approver approve |
| t12 | Error positions exact; suite at 693/693 | critical | t11 | fail → pass | 35B, try 2 with the adviser's instructions | verifier error, approver reject, verifier error, approver reject, verifier error, approver reject, verifier error, approver approve |
| t13 | Showcase: progress chart and score summary | workhorse | t12 | fail → pass | 35B, first try, 3 rounds with the reviewers | verifier error, approver reject, verifier error, approver reject, verifier error, approver approve |

[tasks.md](tasks.md) has each step's check and every reviewer verdict. [log.jsonl](log.jsonl) is the raw record. The review files for every step are in [`../qa/`](../qa/).
