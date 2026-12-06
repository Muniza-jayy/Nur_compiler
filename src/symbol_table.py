"""
symbol_table.py — Symbol table with nested scopes (Phase 4).

Organisation: a STACK OF SCOPES. Each scope is a hash table (dict)
name -> Symbol, with a link to its parent scope.

    global  (level 0)
     ├── function jama(adad, adad)   (level 1)
     │    └── block                   (level 2)
     └── for                          (level 1)

  enter_scope() pushes a new scope, exit_scope() pops it.
  lookup(name) searches the current scope, then its parent, ... up to
  global: the nearest declaration wins (this is how shadowing works).

Functions live in a separate table (name -> list of overloads), because
Nur allows several functions with the same name (overloading).
Every scope ever created is kept in `all_scopes`, so the full table can be
printed after analysis.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from nur_types import show


@dataclass
class Symbol:
    name: str
    kind: str                 # "variable", "parameter", "array"
    type: object              # "adad", ..., or ArrayType
    scope: "Scope"
    line: int
    col: int


@dataclass
class FunctionSymbol:
    name: str
    return_type: str
    param_types: list
    param_names: list
    line: int
    col: int

    @property
    def signature(self) -> str:
        return f"{self.name}({', '.join(map(show, self.param_types))})"

    @property
    def label(self) -> str:
        """Unique name used by later phases, e.g. jama_adad_adad."""
        return "_".join([self.name] + [show(t) for t in self.param_types]) \
            if self.param_types else self.name


@dataclass
class Scope:
    name: str
    level: int
    parent: "Scope | None"
    symbols: dict = field(default_factory=dict)

    def __repr__(self) -> str:          # avoid recursive printing
        return f"Scope({self.name!r}, level={self.level})"


class SymbolTable:
    def __init__(self):
        self.global_scope = Scope("global", 0, None)
        self.current = self.global_scope
        self.all_scopes = [self.global_scope]
        self.functions: dict[str, list[FunctionSymbol]] = {}

    # ---------------- scopes ----------------

    def enter_scope(self, name: str) -> Scope:
        scope = Scope(name, self.current.level + 1, self.current)
        self.all_scopes.append(scope)
        self.current = scope
        return scope

    def exit_scope(self) -> None:
        self.current = self.current.parent

    # ---------------- variables ----------------

    def declare(self, sym: Symbol) -> Symbol | None:
        """Add to the CURRENT scope. Returns the old symbol if it is a redeclaration."""
        old = self.current.symbols.get(sym.name)
        if old is not None:
            return old
        sym.scope = self.current
        self.current.symbols[sym.name] = sym
        return None

    def lookup(self, name: str) -> Symbol | None:
        scope = self.current
        while scope is not None:
            if name in scope.symbols:
                return scope.symbols[name]
            scope = scope.parent
        return None

    # ---------------- functions ----------------

    def declare_function(self, fn: FunctionSymbol) -> FunctionSymbol | None:
        """Returns the existing function if one with the same parameter types exists."""
        for other in self.functions.get(fn.name, []):
            if other.param_types == fn.param_types:
                return other
        self.functions.setdefault(fn.name, []).append(fn)
        return None

    def overloads(self, name: str) -> list:
        return self.functions.get(name, [])

    # ---------------- printing ----------------

    def format(self) -> str:
        rows = []
        for fns in self.functions.values():
            for f in fns:
                rows.append((f.name, "function", f"{f.return_type} ({', '.join(map(show, f.param_types))})",
                             "global", "0", f"{f.line}:{f.col}"))
        for scope in self.all_scopes:
            for s in scope.symbols.values():
                rows.append((s.name, s.kind, show(s.type), scope.name, str(scope.level),
                             f"{s.line}:{s.col}"))
        headers = ("NAME", "KIND", "TYPE", "SCOPE", "LEVEL", "DECLARED")
        widths = [max(len(r[i]) for r in rows + [headers]) for i in range(len(headers))]
        line = lambda r: "  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip()
        return "\n".join([line(headers), "-" * len(line(headers))] + [line(r) for r in rows])
