"""Content-addressed source locations and verified readback."""

from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import Literal


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """One-based inclusive lines and columns. A tab advances to the next 8-column stop."""

    start_line: int
    start_column: int
    end_line: int
    end_column: int

    def __post_init__(self) -> None:
        start = (self.start_line, self.start_column)
        end = (self.end_line, self.end_column)
        if min(*start, *end) < 1 or end < start:
            raise ValueError("Invalid R source span")


@dataclass(frozen=True, slots=True)
class CodeFact:
    kind: Literal["parameter", "default", "comparison", "control", "call"]
    text: str
    line: int
    operator: str = ""


@dataclass(frozen=True, slots=True)
class CodeUnit:
    """An indexed source region identified by repository-relative path, bytes and span."""

    unit_id: str
    relative_path: str
    file_sha256: str
    span: SourceSpan
    kind: Literal["function", "top_level", "logic_block"]
    parent_id: str | None
    source_version: str
    symbol: str | None = None
    parameters: tuple[str, ...] = ()
    call_candidates: tuple[str, ...] = ()
    logic_type: str | None = None
    language: Literal["r"] = "r"
    facts: tuple[CodeFact, ...] = ()


def source_bytes(root: Path, relative_path: str) -> bytes:
    """Read a file inside the caller-selected root, resolving symlinks before reading."""
    root = root.resolve(strict=True)
    file = root / relative_path
    if Path(relative_path).is_absolute():
        raise ValueError("Expected a repository-relative path")
    resolved = file.resolve(strict=True)
    if not resolved.is_relative_to(root):
        raise ValueError("Source path escapes the repository root")
    return resolved.read_bytes()


class SourceText:
    def __init__(self, text: str) -> None:
        self.lines = tuple(StringIO(text, newline=""))
        self._boundaries: dict[int, dict[int, int]] = {}

    def _offset(self, line: int, column: int) -> int:
        if not 1 <= line <= len(self.lines):
            raise ValueError(f"Line {line} is outside the source")
        if line not in self._boundaries:
            by_column = {1: 0}
            position = 1
            for offset, char in enumerate(self.lines[line - 1].rstrip("\r\n"), start=1):
                position += 8 - (position - 1) % 8 if char == "\t" else 1
                by_column[position] = offset
            self._boundaries[line] = by_column
        try:
            return self._boundaries[line][column]
        except KeyError:
            message = f"Column {column} is not a character boundary on line {line}"
            raise ValueError(message) from None

    def slice(self, span: SourceSpan) -> str:
        start = self._offset(span.start_line, span.start_column)
        end = self._offset(span.end_line, span.end_column + 1)
        first, last = span.start_line - 1, span.end_line - 1
        if first == last:
            return self.lines[first][start:end]
        parts = (self.lines[first][start:], *self.lines[first + 1 : last], self.lines[last][:end])
        return "".join(parts)


def read_original(root: Path, unit: CodeUnit) -> str:
    """Return exactly the indexed source slice, rejecting edited or substituted files."""
    raw = source_bytes(root, unit.relative_path)
    if sha256(raw).hexdigest() != unit.file_sha256:
        raise ValueError(f"Source hash mismatch for {unit.relative_path}")
    return SourceText(raw.decode("utf-8-sig")).slice(unit.span)
