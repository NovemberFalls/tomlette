# tomlette — Score Summary

`tomlette` is a pure-Python TOML 1.0.0 parser (standard library only) scored against the [toml-test](https://github.com/toml-lang/toml-test) suite **v2.2.0** (ce08da1ddb07), the official interoperability test suite.


![progress](progress.svg)

| Area | Passed | Total | % |
| --- | ---: | ---: | ---: |
| lexer | 43 | 43 | 100.0 |
| strings | 124 | 124 | 100.0 |
| numbers | 95 | 95 | 100.0 |
| datetimes | 79 | 79 | 100.0 |
| arrays | 37 | 37 | 100.0 |
| tables | 121 | 121 | 100.0 |
| inline-tables | 40 | 40 | 100.0 |
| array-tables | 24 | 24 | 100.0 |
| redefinition | 54 | 54 | 100.0 |
| spec | 62 | 62 | 100.0 |
| error-positions | 14 | 14 | 100.0 |
| **Total** | **693** | **693** | **100.0** |

| Task | Passed | Gained |
| --- | ---: | ---: |
| baseline | 0 | 0 |
| lexer | 87 | 87 |
| strings | 246 | 159 |
| numbers | 360 | 114 |
| datetimes | 437 | 77 |
| arrays | 478 | 41 |
| tables | 584 | 106 |
| inline-tables | 649 | 65 |
| array-tables | 686 | 37 |
| redefinition | 692 | 6 |
| spec | 693 | 1 |
| error-positions | 693 | 0 |

**Result:** 693 / 693 — all cases pass.

