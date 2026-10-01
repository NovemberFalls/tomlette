"""tests/test_basics.py — minimal sanity checks for the scaffold."""

import importlib
import json
import subprocess
import sys

import tomlette


# ── public API ─────────────────────────────────────────────────────────

def test_api_exposed():
    """tomlette exposes loads, load and TOMLDecodeError."""
    assert hasattr(tomlette, "loads")
    assert callable(tomlette.loads)
    assert hasattr(tomlette, "load")
    assert callable(tomlette.load)
    assert hasattr(tomlette, "TOMLDecodeError")
    assert issubclass(tomlette.TOMLDecodeError, ValueError)


def test_decode_error_attributes():
    """TOMLDecodeError stores msg, line, col and formats str() correctly."""
    exc = tomlette.TOMLDecodeError("boom", 3, 7)
    assert isinstance(exc, ValueError)
    assert exc.msg == "boom"
    assert exc.line == 3
    assert exc.col == 7
    assert str(exc) == "boom (line 3, column 7)"


def test_baseline_score():
    """Running suite_score --record then --check baseline must exit 0."""
    # Record first (idempotent — upserts same label)
    r1 = subprocess.run(
        [sys.executable, "scripts/suite_score.py", "--record", "baseline"],
        cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent),
        capture_output=True,
        text=True,
    )
    assert r1.returncode == 0, f"record failed: {r1.stderr}"

    # Now check
    r2 = subprocess.run(
        [sys.executable, "scripts/suite_score.py", "--check", "baseline"],
        cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent),
        capture_output=True,
        text=True,
    )
    assert r2.returncode == 0, f"check failed: {r2.stderr}\n{r2.stdout}"
