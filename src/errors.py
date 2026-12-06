"""
errors.py — Shared error handler used by every compiler phase.

Phases do not stop at the first error. They report it here and keep going,
so the user sees as many errors as possible in one run.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CompilerError:
    phase: str      # "Lexical", "Syntax", "Semantic", ...
    message: str
    line: int
    col: int

    def __str__(self) -> str:
        return f"[{self.phase} Error] line {self.line}, col {self.col}: {self.message}"


class ErrorReporter:
    def __init__(self):
        self.errors: list[CompilerError] = []

    def report(self, phase: str, message: str, line: int, col: int) -> None:
        self.errors.append(CompilerError(phase, message, line, col))

    def has_errors(self) -> bool:
        return bool(self.errors)

    def count(self, phase: str | None = None) -> int:
        if phase is None:
            return len(self.errors)
        return sum(1 for e in self.errors if e.phase == phase)

    def print_all(self) -> None:
        for e in self.errors:
            print(e)
