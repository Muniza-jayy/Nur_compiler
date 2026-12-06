"""
sdd_demo.py — Syntax-Directed Definitions and Translation (Phase 4 theory),
using the examples from Lecture 9.

    python3 theory/sdd_demo.py                 # all examples
    python3 theory/sdd_demo.py "3 * 5 + 4"     # S-attributed example for your own input

  1. S-attributed SDD (only synthesized attributes): desk calculator
        L -> E n      print(E.val)
        E -> E + T    E.val = E1.val + T.val
        ...
     → annotated parse tree, evaluated bottom-up (post-order)
  2. Dependency graph and evaluation order for that tree
  3. L-attributed SDD with inherited attributes:  T -> F T'  (T'.inh, T'.syn)
  4. L-attributed SDD for declarations:            D -> T L   (L.in = T.type)
  5. SDT (translation scheme): infix → postfix, actions run during the parse
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)

from grammar_tools import EPS, Grammar, LRBuilder, format_rows   # noqa: E402
from parse_tree import draw_top_down                             # noqa: E402
from parse_tree_demo import tokenize                             # noqa: E402

# ---------------------------------------------------------------------------
# Grammars (as in Lecture 9)
# ---------------------------------------------------------------------------

CALC = """
L -> E n
E -> E + T | E - T | T
T -> T * F | T / F | F
F -> ( E ) | digit
"""
CALC_RULES = [
    ("L → E n", "print(E.val)"),
    ("E → E1 + T", "E.val = E1.val + T.val"),
    ("E → E1 - T", "E.val = E1.val - T.val"),
    ("E → T", "E.val = T.val"),
    ("T → T1 * F", "T.val = T1.val × F.val"),
    ("T → T1 / F", "T.val = T1.val / F.val"),
    ("T → F", "T.val = F.val"),
    ("F → ( E )", "F.val = E.val"),
    ("F → digit", "F.val = digit.lexval"),
]

TERM_LL = """
T  -> F T'
T' -> * F T' | ε
F  -> digit
"""
TERM_RULES = [
    ("T → F T'", "T'.inh = F.val ;  T.val = T'.syn"),
    ("T' → * F T1'", "T1'.inh = T'.inh × F.val ;  T'.syn = T1'.syn"),
    ("T' → ε", "T'.syn = T'.inh"),
    ("F → digit", "F.val = digit.lexval"),
]

DECL = """
D -> T L
T -> adad | ashri
L -> L , id | id
"""
DECL_RULES = [
    ("D → T L", "L.in = T.type"),
    ("T → adad", "T.type = adad"),
    ("T → ashri", "T.type = ashri"),
    ("L → L1 , id", "L1.in = L.in ;  addtype(id.entry, L.in)"),
    ("L → id", "addtype(id.entry, L.in)"),
]

_calc_table = LRBuilder(Grammar.from_text(CALC)).build("SLR")
_term_grammar = Grammar.from_text(TERM_LL)
_decl_table = LRBuilder(Grammar.from_text(DECL)).build("SLR")


def rules_table(rules) -> str:
    return format_rows(["PRODUCTION", "SEMANTIC RULES"], rules)


# ---------------------------------------------------------------------------
# 1 + 2. S-attributed: calculator
# ---------------------------------------------------------------------------

def evaluate_calc(n, order):
    """Post-order (bottom-up) evaluation: children first, then the parent."""
    for c in n.children:
        evaluate_calc(c, order)
    k = n.children
    s = n.symbol
    if s == "digit":
        n.attrs["lexval"] = int(n.lexeme)
        order.append((n, "lexval", "from the lexer", []))
    elif s == "F":
        if k[0].symbol == "digit":
            n.attrs["val"] = k[0].attrs["lexval"]
            order.append((n, "val", "F.val = digit.lexval", [k[0]]))
        else:
            n.attrs["val"] = k[1].attrs["val"]
            order.append((n, "val", "F.val = E.val", [k[1]]))
    elif s in ("E", "T"):
        if len(k) == 3:
            a, op, b = k[0].attrs["val"], k[1].symbol, k[2].attrs["val"]
            v = {"+": a + b, "-": a - b, "*": a * b, "/": a // b if b else 0}[op]
            n.attrs["val"] = v
            order.append((n, "val", f"{s}.val = {s}1.val {op} {k[2].symbol}.val = {a} {op} {b}",
                          [k[0], k[2]]))
        else:
            n.attrs["val"] = k[0].attrs["val"]
            order.append((n, "val", f"{s}.val = {k[0].symbol}.val", [k[0]]))
    elif s == "L":
        n.attrs["val"] = k[0].attrs["val"]
        order.append((n, "val", f"print(E.val) → prints {n.attrs['val']}", [k[0]]))


def calc_label(n) -> str:
    if n.symbol == "digit":
        return f"digit.lexval={n.attrs['lexval']}"
    if "val" in n.attrs and n.children:
        return f"{n.symbol}.val={n.attrs['val']}"
    return n.symbol


def s_attributed(expr: str) -> str:
    terms, lexemes = tokenize(expr)
    ok, root = _calc_table.parse_tree(terms + ["n"], lexemes + ["n"])
    if not ok:
        return f"'{expr}' is not a valid expression."
    order = []
    evaluate_calc(root, order)

    number = {id(n): i for i, (n, *_rest) in enumerate(order, 1)}
    rows = []
    for i, (n, attr, rule, deps) in enumerate(order, 1):
        name = f"{n.symbol}.{attr} = {n.attrs[attr]}"
        rows.append((f"({i})", name, ", ".join(f"({number[id(d)]})" for d in deps) or "—", rule))
    edges = sum(len(d) for *_x, d in order)
    return f"""ANNOTATED PARSE TREE for  {expr} n
(S-attributed: every value is computed from the CHILDREN, so evaluate bottom-up)

{draw_top_down(root, calc_label)}

Result: L prints {root.attrs['val']}

DEPENDENCY GRAPH: one node per attribute instance, an edge from each
attribute to the attribute computed from it ({len(order)} nodes, {edges} edges).
The numbering below is a TOPOLOGICAL ORDER of the graph, i.e. a valid
evaluation order (here: post-order = the order an LR parser reduces).

{format_rows(["#", "ATTRIBUTE", "DEPENDS ON", "SEMANTIC RULE"], rows)}
"""


# ---------------------------------------------------------------------------
# 3. L-attributed: T -> F T'   (inherited + synthesized)
# ---------------------------------------------------------------------------

def evaluate_term(n, order, inh=None):
    s, k = n.symbol, n.children
    if s == "F":
        n.attrs["val"] = int(k[0].lexeme)
        order.append(f"F.val = digit.lexval = {n.attrs['val']}")
    elif s == "T":
        evaluate_term(k[0], order)
        f_val = k[0].attrs["val"]
        order.append(f"T'.inh = F.val = {f_val}                (inherited from left sibling F)")
        evaluate_term(k[1], order, f_val)
        n.attrs["val"] = k[1].attrs["syn"]
        order.append(f"T.val = T'.syn = {n.attrs['val']}             (synthesized from child T')")
    elif s == "T'":
        n.attrs["inh"] = inh
        if k[0].symbol == EPS:
            n.attrs["syn"] = inh
            order.append(f"T'.syn = T'.inh = {inh}            (ε: pass the value back up)")
        else:
            evaluate_term(k[1], order)
            new = inh * k[1].attrs["val"]
            order.append(f"T1'.inh = T'.inh × F.val = {inh} × {k[1].attrs['val']} = {new}")
            evaluate_term(k[2], order, new)
            n.attrs["syn"] = k[2].attrs["syn"]
            order.append(f"T'.syn = T1'.syn = {n.attrs['syn']}")


def term_label(n) -> str:
    if n.symbol == "T'":
        return f"T'.inh={n.attrs['inh']} T'.syn={n.attrs['syn']}"
    if n.symbol in ("T", "F"):
        return f"{n.symbol}.val={n.attrs['val']}"
    if n.symbol == "digit":
        return f"digit.lexval={n.lexeme}"
    return n.symbol


def l_attributed_term(expr: str = "3 * 5") -> str:
    terms, lexemes = tokenize(expr)
    ok, root = _term_grammar.ll1_parse_tree(terms, lexemes)
    if not ok:
        return f"'{expr}' is not valid for T -> F T'."
    order = []
    evaluate_term(root, order)
    steps = "\n".join(f"  {i:>2}. {s}" for i, s in enumerate(order, 1))
    return f"""ANNOTATED PARSE TREE for  {expr}   (Lecture 9, slides 30-32)
(L-attributed: T'.inh comes from the LEFT SIBLING F, T'.syn goes back UP)

{draw_top_down(root, term_label)}

Evaluation order (depth-first, left to right: inherited values on the way
DOWN, synthesized values on the way back UP):
{steps}
"""


# ---------------------------------------------------------------------------
# 4. L-attributed: declarations  D -> T L
# ---------------------------------------------------------------------------

def evaluate_decl(root, added):
    t_node, l_node = root.children
    t_node.attrs["type"] = t_node.children[0].symbol            # T.type (synthesized)
    l_node.attrs["in"] = t_node.attrs["type"]                    # L.in = T.type (inherited)

    def walk_l(n):
        k = n.children
        if len(k) == 3:                                          # L -> L1 , id
            k[0].attrs["in"] = n.attrs["in"]                     # L1.in = L.in
            walk_l(k[0])
            added.append((k[2].lexeme, n.attrs["in"]))           # addtype(id, L.in)
        else:                                                    # L -> id
            added.append((k[0].lexeme, n.attrs["in"]))
    walk_l(l_node)


def decl_label(n) -> str:
    if n.symbol == "T" and "type" in n.attrs:
        return f"T.type={n.attrs['type']}"
    if n.symbol == "L" and "in" in n.attrs:
        return f"L.in={n.attrs['in']}"
    return n.lexeme if n.symbol == "id" else n.symbol


def l_attributed_decl(text: str = "adad a , b , c") -> str:
    words = text.split()
    terms = [w if w in ("adad", "ashri", ",") else "id" for w in words]
    ok, root = _decl_table.parse_tree(terms, words)
    if not ok:
        return f"'{text}' is not a valid declaration."
    added = []
    evaluate_decl(root, added)
    calls = "\n".join(f"  addtype({name}, {t})   → symbol table: {name} : {t}" for name, t in added)
    return f"""ANNOTATED PARSE TREE for  {text}   (Lecture 9, slide 29)
(L-attributed: the type flows from T to its RIGHT sibling L, then DOWN the L chain)

{draw_top_down(root, decl_label)}

Actions executed (in order):
{calls}

This is exactly how the Nur compiler handles  adad a, b, c;  — the type
'adad' is inherited by every declarator and entered into the symbol table.
"""


# ---------------------------------------------------------------------------
# 5. SDT: translation scheme, infix -> postfix
# ---------------------------------------------------------------------------

SDT_SCHEME = [
    ("E → E1 + T", "{ print('+') }"),
    ("E → E1 - T", "{ print('-') }"),
    ("E → T", ""),
    ("T → T1 * F", "{ print('*') }"),
    ("T → T1 / F", "{ print('/') }"),
    ("T → F", ""),
    ("F → ( E )", ""),
    ("F → digit", "{ print(digit.lexval) }"),
]


def sdt_postfix(expr: str) -> str:
    terms, lexemes = tokenize(expr)
    ok, steps = _calc_table.parse(terms + ["n"])
    if not ok:
        return f"'{expr}' is not a valid expression."
    digits = iter(x for x in lexemes if x.isdigit())
    out, rows = [], []
    for stack, inp, action in steps:
        printed = ""
        if action.startswith("reduce"):
            prod = action[len("reduce "):]
            if prod == "F -> digit":
                printed = next(digits)
            elif prod.split(" -> ")[1] in ("E + T", "E - T", "T * F", "T / F"):
                printed = prod.split()[3]
            if printed:
                out.append(printed)
        rows.append((stack, inp, action, printed))
    return f"""SDT (TRANSLATION SCHEME): infix → postfix for  {expr}
Actions are placed at the END of each production (a postfix SDT), so they
run exactly when the bottom-up parser REDUCES by that production.

{format_rows(["PRODUCTION", "ACTION"], SDT_SCHEME)}

{format_rows(["STACK", "INPUT", "PARSER ACTION", "PRINTED"], rows)}

Output: {' '.join(out)}
"""


# ---------------------------------------------------------------------------

def all_examples(expr: str = "3 * 5 + 4") -> str:
    return f"""SYNTAX-DIRECTED DEFINITIONS AND TRANSLATION (examples from Lecture 9)
=====================================================================
An SDD = context-free grammar + attributes + semantic rules.
  synthesized attribute: computed from the CHILDREN  (flows up)
  inherited attribute:   computed from the PARENT and LEFT SIBLINGS (flows down/right)
  S-attributed SDD: only synthesized attributes → evaluate bottom-up
  L-attributed SDD: inherited attributes only from parent / left siblings
                    → evaluate in one depth-first left-to-right pass

1) S-ATTRIBUTED SDD: desk calculator
{rules_table(CALC_RULES)}

{s_attributed(expr)}
---------------------------------------------------------------------
{s_attributed("(3 + 4) * (5 + 6)")}
---------------------------------------------------------------------
2) L-ATTRIBUTED SDD with inherited attributes: T -> F T'
{rules_table(TERM_RULES)}

{l_attributed_term("3 * 5")}
---------------------------------------------------------------------
3) L-ATTRIBUTED SDD for declarations: D -> T L
{rules_table(DECL_RULES)}

{l_attributed_decl("adad a , b , c")}
---------------------------------------------------------------------
4) {sdt_postfix(expr)}"""


if __name__ == "__main__":
    print(all_examples(sys.argv[1]) if len(sys.argv) > 1 else all_examples())
