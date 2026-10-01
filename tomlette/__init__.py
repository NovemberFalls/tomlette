"""tomlette — a TOML 1.0.0 parser (stdlib only, no tomllib/tomli)."""

from __future__ import annotations


class TOMLDecodeError(ValueError):
    """Exception raised when TOML parsing fails.

    Attributes:
        msg: Human-readable error message.
        line: 1-based line number of the error.
        col: 1-based column number (counting Unicode code points) of the error.
    """

    def __init__(self, msg: str, line: int, col: int) -> None:
        super().__init__(f"{msg} (line {line}, column {col})")
        self.msg = msg
        self.line = line
        self.col = col

    def __str__(self) -> str:
        return f"{self.msg} (line {self.line}, column {self.col})"


def loads(s: str) -> dict:
    """Parse a TOML string and return a dict.

    Raises:
        NotImplementedError: This is the default — later tasks implement parsing.
        TOMLDecodeError: When the input is invalid TOML.
    """
    raise NotImplementedError("parser not yet implemented")


def load(fp) -> dict:
    """Parse TOML from a binary file object and return a dict.

    Raises:
        NotImplementedError: This is the default — later tasks implement parsing.
        TOMLDecodeError: When the input is invalid TOML.
    """
    raise NotImplementedError("parser not yet implemented")
