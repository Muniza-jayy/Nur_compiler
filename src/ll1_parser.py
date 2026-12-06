"""
ll1_parser.py — Table-driven LL(1) parser for Nur (second parser, Phase 3).

It loads the LL(1) grammar (nur_ll1.grammar), builds the predictive
parsing table M[A, a] with grammar_tools, and parses the token stream with
an explicit stack. This is the same language that the recursive-descent
parser accepts. The recursive-descent parser builds the AST; this one
accepts or rejects, can print a step-by-step trace, and can build the full
PARSE TREE (every grammar symbol is a node).
"""

from __future__ import annotations

import os

from errors import ErrorReporter
from grammar_tools import Grammar, PNode, format_rows
from tokens import Token, TokenType as T

GRAMMAR_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nur_ll1.grammar")

_CLASS_TOKENS = {T.IDENTIFIER, T.INT_LIT, T.FLOAT_LIT, T.CHAR_LIT, T.STRING_LIT, T.BOOL_LIT}

_grammar = None
_table = None


def load():
    """Load the grammar and table once. Raises if the grammar is not LL(1)."""
    global _grammar, _table
    if _grammar is None:
        g = Grammar.from_file(GRAMMAR_PATH)
        table = g.ll1_table()
        conflicts = g.ll1_conflicts(table)
        if conflicts:
            raise RuntimeError(f"grammar is not LL(1): {conflicts}")
        _grammar, _table = g, table
    return _grammar, _table


def terminal_of(tok: Token) -> str:
    """Map a lexer token to the grammar's terminal name."""
    if tok.type is T.EOF:
        return "$"
    if tok.type in _CLASS_TOKENS:
        return tok.type.name
    return tok.type.value           # keywords and symbols: their text


def ll1_check(tokens: list[Token], reporter: ErrorReporter | None = None,
              trace: bool = False) -> bool:
    g, table = load()
    terms = [terminal_of(t) for t in tokens if t.type is not T.EOF]
    ok, steps, err = g.ll1_parse(terms, table)
    if trace:
        rows = [(n, s if len(s) <= 60 else "... " + s[-56:], i, a)
                for n, (s, i, a) in enumerate(steps, 1)]
        print(format_rows(["STEP", "STACK (top at right)", "INPUT", "ACTION"], rows))
    if not ok and reporter is not None:
        tok = tokens[min(err, len(tokens) - 1)]
        reporter.report("Syntax (LL1)", f"LL(1) parser: {steps[-1][2]} at "
                        f"'{tok.lexeme or 'EOF'}'", tok.line, tok.col)
    return ok


def build_parse_tree(tokens: list[Token]) -> PNode | None:
    """Parse tree of a whole program (None if the program has syntax errors)."""
    g, table = load()
    real = [t for t in tokens if t.type is not T.EOF]
    ok, root = g.ll1_parse_tree([terminal_of(t) for t in real],
                                [t.lexeme for t in real], table)
    return root if ok else None
