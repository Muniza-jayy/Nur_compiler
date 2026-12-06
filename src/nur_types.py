"""
nur_types.py — The type system of Nur (used by Phase 4).

Basic types are plain strings ("adad", "ashri", ...). Arrays are ArrayType.
ERROR is a special type given to an expression that already produced an
error: every rule accepts it silently, so one mistake gives one message
(no cascade of follow-up errors).
"""

from __future__ import annotations

from dataclasses import dataclass

INT = "adad"
FLOAT = "ashri"
CHAR = "harf"
STRING = "nass"
BOOL = "mantiqi"
VOID = "farigh"
ERROR = "<error>"

BASIC_TYPES = (INT, FLOAT, CHAR, STRING, BOOL)
NUMERIC = (INT, FLOAT, CHAR)          # harf takes part in arithmetic as its code


@dataclass(frozen=True)
class ArrayType:
    elem: str
    size: int

    def __str__(self) -> str:
        return f"{self.elem}[{self.size}]"


def show(t) -> str:
    return str(t)


def is_numeric(t) -> bool:
    return t in NUMERIC


def is_array(t) -> bool:
    return isinstance(t, ArrayType)


def equivalent(a, b) -> bool:
    """
    Type equivalence.
      * Basic types: NAME equivalence (same type keyword).
      * Arrays: STRUCTURAL equivalence (same element type and same size).
    """
    if is_array(a) and is_array(b):
        return equivalent(a.elem, b.elem) and a.size == b.size
    return a == b


# Widening = implicit conversion that never loses information.
_WIDEN = {(CHAR, INT), (CHAR, FLOAT), (INT, FLOAT)}


def can_widen(src, dst) -> bool:
    return (src, dst) in _WIDEN


def assignable(src, dst) -> bool:
    """Can a value of type src be stored in a variable of type dst?"""
    if src == ERROR or dst == ERROR:
        return True
    return equivalent(src, dst) or can_widen(src, dst)


def arithmetic_result(a, b):
    """Result type of + - * / on two numeric operands."""
    return FLOAT if FLOAT in (a, b) else INT


def castable(src, dst) -> bool:
    """Explicit casts: adad(x), ashri(x), harf(x) between numeric types."""
    return is_numeric(src) and is_numeric(dst)
