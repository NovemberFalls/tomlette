# tomlette

A TOML 1.0.0 parser in pure Python (standard library only, no external
dependencies), checked against the official [toml-test](https://github.com/toml-lang/toml-test)
suite.

## Development

Run the full suite and score:

```bash
python scripts/suite_score.py
```

Record a checkpoint:

```bash
python scripts/suite_score.py --record <label>
```

Check a checkpoint against history:

```bash
python scripts/suite_score.py --check <label>
```

Run tests:

```bash
python -m pytest -q
```

See `docs/CONTRACT.md` for the full development contract.
