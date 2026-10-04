# tomlette

A TOML 1.0.0 parser in pure Python (standard library only, no external
dependencies), checked against the official [toml-test](https://github.com/toml-lang/toml-test)
suite.

## Try it

Parse a TOML file and print the result as JSON:

```bash
python -m tomlette FILE
```

Parse TOML from standard input:

```bash
python -m tomlette -
```

Start a local playground server for interactive testing:

```bash
python -m tomlette playground
```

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

See [showcase/SUMMARY.md](showcase/SUMMARY.md) for the progress chart and per-area breakdown.

## How it was built

tomlette was built in 13 steps by [Plexar Framework](https://github.com/NovemberFalls/plexar-framework). A local model (Qwen3.6-35B-A3B) wrote the code, a second local model (Ternary-Bonsai-2-27B) and Claude Opus reviewed every step, and Claude finished the one step the local models could not.

- [showcase/SUMMARY.md](showcase/SUMMARY.md): the score, charted from 0 to 693 across the steps.
- [showcase/BUILD.md](showcase/BUILD.md): the full record from the framework's logs: the goal as typed, every step's check, every reviewer verdict including the rejections, and the raw log.

![progress](showcase/progress.svg)
