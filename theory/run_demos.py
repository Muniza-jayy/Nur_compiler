"""
run_demos.py — Generates every parsing-theory demonstration for Phase 3.

    python3 theory/run_demos.py

Writes one text file per topic into theory/output/ and prints a summary.
All tables are COMPUTED by src/grammar_tools.py, not typed by hand.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from grammar_tools import (  # noqa: E402
    EPS, Grammar, LRBuilder, format_rows, operator_precedence_parse,
    precedence_relations,
)

OUT = os.path.join(HERE, "output")
os.makedirs(OUT, exist_ok=True)

# Expression subset of Nur (Phase 1 design grammar, terminals simplified):
#   + stands for add_op, * for mul_op, id for any operand.
EXPR = """
E -> E + T | T
T -> T * F | F
F -> ( E ) | id
"""

# Same subset after left-recursion elimination (LL(1) form).
EXPR_LL1 = """
E  -> T E'
E' -> + T E' | ε
T  -> F T'
T' -> * F T' | ε
F  -> ( E ) | id
"""

# Original (Phase 1) rules of Nur that share common prefixes.
NEEDS_FACTORING = """
else_part -> illa block | illa if_stmt | ε
primary   -> literal | IDENTIFIER | IDENTIFIER [ expr ] | IDENTIFIER ( args ) | ( expr )
statement -> IDENTIFIER = expr ; | IDENTIFIER [ expr ] = expr ; | IDENTIFIER ( args ) ;
"""

# Dangling-else grammar (C style): i = idha (expr) , e = illa , a = other stmt.
DANGLING = """
S -> i S e S | i S | a
"""

# Classic grammar that is LALR(1) but NOT SLR(1) (pointer assignment).
NOT_SLR = """
S -> L = R | R
L -> * R | id
R -> L
"""

summary = []


def write(name: str, text: str) -> None:
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")
    summary.append(f"  theory/output/{name}")


def sets_table(g: Grammar) -> str:
    rows = []
    for a in g.nonterminals:
        first = " ".join(sorted(g.first[a]))
        follow = " ".join(sorted(g.follow[a]))
        rows.append((a, "{ " + first + " }", "{ " + follow + " }"))
    return format_rows(["NON-TERMINAL", "FIRST", "FOLLOW"], rows)


def ll1_grid(g: Grammar) -> str:
    table = g.ll1_table()
    terms = g.terminals + ["$"]
    rows = []
    for a in g.nonterminals:
        row = [a]
        for t in terms:
            cell = table.get((a, t), [])
            row.append(" / ".join(f"{g.productions[p][0]}→{' '.join(g.productions[p][1]) or EPS}"
                                  for p in cell))
        rows.append(row)
    return format_rows(["M[A,a]"] + terms, rows)


def trace_rows(steps):
    return format_rows(["STEP", "STACK", "INPUT", "ACTION"],
                       [(i, s, inp, a) for i, (s, inp, a) in enumerate(steps, 1)])


# ---------------------------------------------------------------------------
# 1. Left-recursion elimination
# ---------------------------------------------------------------------------
g = Grammar.from_text(EXPR)
g2 = g.eliminate_left_recursion()
write("01_left_recursion.txt", f"""LEFT-RECURSION ELIMINATION
===========================
Rule:  A -> A α | β    becomes    A -> β A'     A' -> α A' | ε

Original grammar (left-recursive, from Phase 1):
{g}

After elimination (computed):
{g2}
""")

# ---------------------------------------------------------------------------
# 2. Left factoring
# ---------------------------------------------------------------------------
g = Grammar.from_text(NEEDS_FACTORING)
write("02_left_factoring.txt", f"""LEFT FACTORING
==============
Rule:  A -> α β1 | α β2    becomes    A -> α A'     A' -> β1 | β2

Original rules (common prefixes):
{g}

After left factoring (computed):
{g.left_factor()}
""")

# ---------------------------------------------------------------------------
# 3. FIRST / FOLLOW, LL(1) table and LL(1) parse (expression grammar)
# ---------------------------------------------------------------------------
g = Grammar.from_text(EXPR_LL1)
ok, steps, _ = g.ll1_parse("id + id * id".split())
write("03_ll1_expression.txt", f"""FIRST, FOLLOW AND LL(1) TABLE: expression grammar
==================================================
Grammar:
{g}

FIRST and FOLLOW sets:
{sets_table(g)}

LL(1) parsing table M[A, a]  (empty cell = syntax error):
{ll1_grid(g)}

Conflicts: {g.ll1_conflicts() or 'none, so the grammar is LL(1)'}

LL(1) parse of:  id + id * id
{trace_rows(steps)}

Result: {'ACCEPTED' if ok else 'REJECTED'}
""")

# ---------------------------------------------------------------------------
# 4. Full Nur grammar: FIRST/FOLLOW + LL(1) check
# ---------------------------------------------------------------------------
nur = Grammar.from_file(os.path.join(HERE, "..", "src", "nur_ll1.grammar"))
table = nur.ll1_table()
conf = nur.ll1_conflicts(table)
entries = [(a, t, nur.show_production(ps[0]))
           for (a, t), ps in sorted(table.items(), key=lambda kv: (nur.nonterminals.index(kv[0][0]), kv[0][1]))]
write("04_nur_first_follow_ll1.txt", f"""FULL NUR GRAMMAR: FIRST, FOLLOW, LL(1) TABLE
===========================================
Grammar file: src/nur_ll1.grammar
Non-terminals: {len(nur.nonterminals)}   Terminals: {len(nur.terminals)}   Productions: {len(nur.productions)}

LL(1) conflicts: {len(conf)}  →  {'the Nur grammar IS LL(1)' if not conf else conf}

FIRST and FOLLOW sets:
{sets_table(nur)}

LL(1) table entries M[A, a] = production  ({len(entries)} non-empty cells):
{format_rows(["A", "a", "PRODUCTION"], entries)}
""")

# ---------------------------------------------------------------------------
# 5–8. LR(0), SLR(1), CLR(1), LALR(1) on the expression grammar
# ---------------------------------------------------------------------------
b = LRBuilder(Grammar.from_text(EXPR))
tables = {k: b.build(k) for k in ("LR0", "SLR", "CLR", "LALR")}
numbered = "\n".join(f"  ({i}) {tables['SLR'].prod_str(i)}" for i in range(len(b.prods)))


def lr_report(kind, title, extra=""):
    t = tables[kind]
    c = t.conflicts()
    ctext = "none" if not c else "\n".join(
        f"  state {s}, on '{a}': {k} conflict ({acts})" for s, a, k, acts in c)
    return f"""{title}
{'=' * len(title)}
Augmented grammar (numbered productions):
{numbered}

Canonical collection: {len(t.states)} states
{t.format_states()}

Parsing table (sN = shift and go to state N, rN = reduce by production N):
{t.format_table()}

Conflicts: {ctext}
{extra}"""


write("05_lr0.txt", lr_report("LR0", "LR(0) ITEMS AND TABLE: expression grammar",
                              "\nLR(0) reduces on EVERY terminal, so states with a complete item\n"
                              "and a shift item conflict. The grammar is NOT LR(0); SLR fixes this\n"
                              "by reducing only on FOLLOW(A).\n"))

ok, steps = tables["SLR"].parse("id + id * id".split())
write("06_slr1.txt", lr_report("SLR", "SLR(1) TABLE: expression grammar",
                               f"\nFOLLOW sets used for reductions:\n"
                               + "\n".join(f"  FOLLOW({a}) = {{ {' '.join(sorted(b.g.follow[a]))} }}"
                                           for a in b.nonterminals)
                               + f"\n\nSHIFT-REDUCE (bottom-up) parse of: id + id * id\n"
                               f"{trace_rows(steps)}\n\nResult: {'ACCEPTED' if ok else 'REJECTED'}\n"))

write("07_clr1.txt", lr_report("CLR", "CANONICAL LR(1) (CLR) ITEMS AND TABLE: expression grammar",
                               "\nEach item carries a LOOKAHEAD: [A -> α • β, a]. A reduction is\n"
                               "made only on its lookahead, which is more precise than FOLLOW.\n"))

lalr = tables["LALR"]
groups = {}
for clr_state, lalr_state in lalr.merge_info.items():
    groups.setdefault(lalr_state, []).append(clr_state)
merge_txt = "\n".join(f"  LALR state {k} = CLR states {', '.join(map(str, v))}"
                      for k, v in sorted(groups.items()) if len(v) > 1)
write("08_lalr1.txt", lr_report("LALR", "LALR(1) TABLE: expression grammar",
                                f"\nLALR merges CLR states that have the same CORE (same LR(0) items):\n"
                                f"{merge_txt}\n\nState count: LR(0)/SLR = {len(tables['SLR'].states)}, "
                                f"CLR = {len(tables['CLR'].states)}, LALR = {len(lalr.states)}\n"))

# ---------------------------------------------------------------------------
# 9. SLR vs LALR vs CLR on a grammar that is NOT SLR(1)
# ---------------------------------------------------------------------------
b2 = LRBuilder(Grammar.from_text(NOT_SLR))
t2 = {k: b2.build(k) for k in ("SLR", "CLR", "LALR")}
lines = []
for k in ("SLR", "LALR", "CLR"):
    c = t2[k].conflicts()
    lines.append(f"  {k:<5} states = {len(t2[k].states):<3} conflicts = "
                 + ("none" if not c else "; ".join(f"state {s} on '{a}': {kind} ({acts})"
                                                   for s, a, kind, acts in c)))
ok, steps = t2["LALR"].parse("* id = id".split())
write("09_slr_vs_lalr_vs_clr.txt", f"""COMPARING SLR(1), LALR(1) AND CLR(1)
====================================
Grammar (pointer assignment, Dragon Book example 4.48):
{Grammar.from_text(NOT_SLR)}

{chr(10).join(lines)}

Why SLR fails: '=' is in FOLLOW(R), so after seeing L the SLR parser may
reduce R -> L on '=' even when it should shift '='. LR(1) lookaheads know
that R -> L can only be followed by $ in that state, so CLR and LALR have
no conflict. LALR has as few states as SLR but the power of lookaheads.
This is why YACC/Bison use LALR(1).

Power:  LR(0)  ⊂  SLR(1)  ⊂  LALR(1)  ⊂  CLR(1)

LALR(1) table:
{t2['LALR'].format_table()}

LALR(1) parse of:  * id = id
{trace_rows(steps)}

Result: {'ACCEPTED' if ok else 'REJECTED'}
""")

# ---------------------------------------------------------------------------
# 10. Dangling else as a shift-reduce conflict
# ---------------------------------------------------------------------------
b3 = LRBuilder(Grammar.from_text(DANGLING))
t3 = b3.build("SLR")
c = t3.conflicts()
ok, steps = t3.parse("i i a e a".split(), prefer_shift=True)
write("10_dangling_else.txt", f"""DANGLING-ELSE AS A SHIFT-REDUCE CONFLICT
=========================================
Ambiguous C-style grammar  (i = if (cond), e = else, a = other statement):
{Grammar.from_text(DANGLING)}

SLR(1) table:
{t3.format_table()}

Conflicts found:
{chr(10).join(f"  state {s}, on '{a}': {k} ({acts})" for s, a, k, acts in c)}

With "i i a" on the stack and 'e' (else) next, the parser can
  * SHIFT 'e'  → the else belongs to the INNER if     (nearest-if rule)
  * REDUCE S -> i S → the else belongs to the OUTER if
YACC/Bison resolve this by preferring SHIFT. Parse of  i i a e a  with
"prefer shift":
{trace_rows(steps)}

Result: {'ACCEPTED' if ok else 'REJECTED'}: the else was attached to the inner if.

How Nur avoids it entirely: bodies must be blocks, so the grammar is
  if_stmt -> idha ( expr ) block else_part      block -> {{ stmt_list }}
and the braces decide which idha an illa belongs to (no conflict at all).
""")

# ---------------------------------------------------------------------------
# 11. Operator-precedence parsing
# ---------------------------------------------------------------------------
g = Grammar.from_text(EXPR)
rel, lead, trail = precedence_relations(g)
terms = g.terminals + ["$"]
sym = {"<": "⋖", "=": "≐", ">": "⋗"}
grid = [[a] + ["".join(sym[r] for r in sorted(rel.get((a, b2_), set()))) for b2_ in terms]
        for a in terms]
ok, steps = operator_precedence_parse(rel, "id + id * id".split())
write("11_operator_precedence.txt", f"""OPERATOR-PRECEDENCE PARSING
===========================
Operator grammar (no ε, no two adjacent non-terminals):
{g}

LEADING and TRAILING sets:
{format_rows(["NT", "LEADING", "TRAILING"],
             [(a, "{ " + " ".join(sorted(lead[a])) + " }", "{ " + " ".join(sorted(trail[a])) + " }")
              for a in g.nonterminals])}

Precedence relation table (row = top-of-stack terminal, column = input):
  a ⋖ b : b has higher precedence, shift
  a ≐ b : same handle, shift
  a ⋗ b : a has higher precedence, reduce
{format_rows(["", *terms], grid)}

Parse of:  id + id * id
{format_rows(["STACK", "INPUT", "RELATION", "ACTION"], steps)}

Result: {'ACCEPTED' if ok else 'REJECTED'}
Note: '*' was reduced before '+' because + ⋖ * (higher precedence), and
'+' ⋗ '+' makes + left-associative.
""")

# ---------------------------------------------------------------------------
# 12. Parse trees vs syntax trees (lecture examples)
# ---------------------------------------------------------------------------
from parse_tree_demo import demo as tree_demo  # noqa: E402

write("12_parse_trees.txt", f"""PARSE TREES AND SYNTAX TREES (examples from Lecture 9, slides 20 and 22)
=======================================================================
A PARSE TREE has a node for every grammar symbol of the derivation, so a
node has as many children as its production's right side (E -> E + T gives
3 children). A SYNTAX TREE keeps only operators (interior nodes) and
operands (leaves), so for binary operators it is a binary tree.

Generate these for any expression with:
    python3 theory/parse_tree_demo.py "3 * 5 + 4"

-----------------------------------------------------------------------
{tree_demo("3 * 5 + 4")}
-----------------------------------------------------------------------
{tree_demo("(3 + 4) * (5 + 6)")}""")

# ---------------------------------------------------------------------------
# 13. Phase 4: SDD / SDT examples (Lecture 9)
# ---------------------------------------------------------------------------
from sdd_demo import all_examples  # noqa: E402

write("13_sdd_sdt.txt", all_examples("3 * 5 + 4"))

print("Parsing-theory demos written:")
print("\n".join(summary))
