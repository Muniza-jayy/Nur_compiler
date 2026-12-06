"""
runtime.py — Run-time semantics of Nur values, shared by the two executors:

  * the TAC interpreter (tac.py, Phase 5)  — runs intermediate code
  * the virtual machine (vm.py, Phase 7)   — runs target code

Both use these helpers, so they compute exactly the same results.

Value representation:
  adad    → Python int          ashri  → Python float
  harf    → 1-character str     nass   → str
  mantiqi → Python bool
"""

from __future__ import annotations

import sys

INT, FLOAT, CHAR, STRING, BOOL = "adad", "ashri", "harf", "nass", "mantiqi"


class NurRuntimeError(Exception):
    """Errors detected while the program runs (division by zero, bad index...)."""


def default_value(ty):
    return {INT: 0, FLOAT: 0.0, CHAR: "\0", STRING: "", BOOL: False}[ty]


def width(ty) -> int:
    """Storage size in bytes (used for array offsets and the layout table)."""
    return {INT: 4, FLOAT: 8, CHAR: 1, BOOL: 1, STRING: 8}[ty]


def fmt(v) -> str:
    """How itba prints a value."""
    if isinstance(v, bool):
        return "sahih" if v else "khata"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def _int_div(a: int, b: int) -> int:
    if b == 0:
        raise NurRuntimeError("division by zero")
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q          # truncate toward zero (like C)


def binop(op: str, a, b, ty: str):
    """Binary operation. ty = type of the RESULT (decides int vs float division)."""
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if ty == FLOAT:
            if b == 0:
                raise NurRuntimeError("division by zero")
            return a / b
        return _int_div(a, b)
    if op == "%":
        return a - b * _int_div(a, b)
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    if op == ">=":
        return a >= b
    if op == "==":
        return a == b
    if op == "!=":
        return a != b
    raise ValueError(op)


def unop(op: str, a):
    if op == "-":
        return -a
    if op == "laysa":
        return not a
    raise ValueError(op)


def convert(v, to: str):
    """Type conversion (implicit coercions and explicit casts)."""
    if to == STRING:
        return fmt(v)
    if to == FLOAT:
        return float(ord(v)) if isinstance(v, str) else float(v)
    if to == INT:
        if isinstance(v, str):
            return ord(v)
        return int(v)                                  # float → int truncates toward zero
    if to == CHAR:
        n = ord(v) if isinstance(v, str) else int(v)
        if not 0 <= n <= 0x10FFFF:
            raise NurRuntimeError(f"harf({n}) is not a valid character code")
        return chr(n)
    if to == BOOL:
        return bool(v)
    raise ValueError(to)


NEGATE = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}


class InputSource:
    """Values for iqra(...). Reads from a given list, or from stdin when empty."""

    def __init__(self, tokens=None):
        self.tokens = list(tokens) if tokens is not None else None
        self.interactive = tokens is None
        self.consumed = []            # every value read (to replay the same input later)

    def next(self, ty: str):
        if self.tokens is None:
            self.tokens = []
        while not self.tokens:
            if not self.interactive:
                raise NurRuntimeError("iqra: no more input")
            line = sys.stdin.readline()
            if line == "":
                raise NurRuntimeError("iqra: end of input")
            self.tokens = line.split() if ty != STRING else [line.rstrip("\n")]
        tok = self.tokens.pop(0)
        self.consumed.append(tok)
        try:
            if ty == INT:
                return int(tok)
            if ty == FLOAT:
                return float(tok)
            if ty == CHAR:
                return tok[0]
            if ty == BOOL:
                if tok in ("sahih", "khata"):
                    return tok == "sahih"
                raise ValueError(tok)
            return tok
        except (ValueError, IndexError):
            raise NurRuntimeError(f"iqra: '{tok}' is not a valid {ty} value") from None
