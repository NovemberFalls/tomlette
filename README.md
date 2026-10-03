# tomlette

A TOML 1.0.0 parser in pure Python (standard library only, no external
dependencies), checked against the official [toml-test](https://github.com/toml-lang/toml-test)
suite.

## Usage

```python
import tomlette

# Parse a TOML string
doc = tomlette.loads('[server]\nhost = "localhost"\nport = 8080')
# → {"server": {"host": "localhost", "port": 8080}}

# Parse from a binary file object
with open("config.toml", "rb") as f:
    doc = tomlette.load(f)

# Catch and inspect decode errors
try:
    tomlette.loads("a = 01\n")  # leading zero
except tomlette.TOMLDecodeError as exc:
    print(exc.msg)   # → "leading zero not allowed"
    print(exc.line)  # → 1
    print(exc.col)   # → 5
    # str(exc) → "leading zero not allowed (line 1, column 5)"
```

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

## Score

Current score: **693 / 693** (all test cases pass).

## Showcase

See [showcase/SUMMARY.md](showcase/SUMMARY.md) for the interactive progress chart and per-area breakdown.
