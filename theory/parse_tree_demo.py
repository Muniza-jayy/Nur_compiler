"""
parse_tree_demo.py — Parse trees and syntax trees for an arithmetic expression,
using the grammars from the lecture slides.

    python3 theory/parse_tree_demo.py "3 * 5 + 4"
    python3 theory/parse_tree_demo.py "(3 + 4) * (5 + 6)"

Shows three trees for the same input:
  1. Parse tree, bottom-up (SLR), grammar from Lecture 9:
         L -> E n     E -> E + T | T     T -> T * F | F     F -> ( E ) | digit
  2. Parse tree, top-down (LL(1)), the same grammar without left recursion:
         E -> T E'    E' -> + T E' | ε   T -> F T'   T' -> * F T' | ε   F -> ( E ) | digit
  3. Syntax tree (binary): operators are interior nodes, operands are leaves
     (built from parse tree 1 by removing chain nodes and punctuation).
"""

from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from binary_ast import BNode, draw as draw_binary   # noqa: E402
from grammar_tools import Grammar, LRBuilder, PNode  # noqa: E402
from parse_tree import draw_top_down                 # noqa: E402

LR_GRAMMAR = """
L -> E n
E -> E + T | E - T | T
T -> T * F | T / F | F
F -> ( E ) | digit
"""

LL_GRAMMAR = """
E  -> T E'
E' -> + T E' | - T E' | ε
T  -> F T'
T' -> * F T' | / F T' | ε
F  -> ( E ) | digit
"""

OPERATORS = {"+", "-", "*", "/"}

_lr_table = LRBuilder(Grammar.from_text(LR_GRAMMAR)).build("SLR")
_ll_grammar = Grammar.from_text(LL_GRAMMAR)


def tokenize(expr: str):
    """'3 * 5 + 4' -> terminals ['digit','*','digit','+','digit'] and lexemes."""
    lexemes = re.findall(r"\d+|[()+\-*/]", expr)
    if "".join(lexemes) != re.sub(r"\s+", "", expr):
        raise ValueError(f"only numbers, + - * / and parentheses are allowed: {expr!r}")
    terms = ["digit" if x.isdigit() else x for x in lexemes]
    return terms, lexemes


def syntax_tree(n: PNode) -> BNode:
    """Parse tree -> syntax tree: keep operators and operands, drop the rest."""
    kids = n.children
    if not kids:
        return BNode(n.lexeme or n.symbol)
    ops = [i for i, c in enumerate(kids) if c.symbol in OPERATORS and not c.children]
    if len(kids) == 3 and ops == [1]:                     # E -> E + T
        return BNode(kids[1].symbol, syntax_tree(kids[0]), syntax_tree(kids[2]))
    if len(kids) == 3 and kids[0].symbol == "(":          # F -> ( E )
        return syntax_tree(kids[1])
    if n.symbol == "L":                                   # L -> E n
        return syntax_tree(kids[0])
    return syntax_tree(kids[0])                           # chain: E -> T, T -> F, F -> digit


def demo(expr: str) -> str:
    terms, lexemes = tokenize(expr)
    ok1, lr_root = _lr_table.parse_tree(terms + ["n"], lexemes + ["n"])
    ok2, ll_root = _ll_grammar.ll1_parse_tree(terms, lexemes)
    if not (ok1 and ok2):
        return f"'{expr}' is not a valid expression for these grammars."
    return f"""Input: {expr}

1) PARSE TREE, bottom-up (SLR parser), grammar of Lecture 9:
{LR_GRAMMAR.strip()}
   ({lr_root.count()} nodes; every node has the children of the production used)

{draw_top_down(lr_root)}

2) PARSE TREE, top-down (LL(1) parser), same language without left recursion:
{LL_GRAMMAR.strip()}
   ({ll_root.count()} nodes; note the E', T' and ε nodes)

{draw_top_down(ll_root)}

3) SYNTAX TREE (binary): operators inside, operands at the leaves:

{draw_binary(syntax_tree(lr_root))}
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    print(demo(sys.argv[1]))
