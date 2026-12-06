# Phase 3 — Syntax Analysis (Nur)

**Code**
| File | What it is |
|---|---|
| [src/parser.py](../src/parser.py) | **Recursive-descent parser** that builds the AST (the main parser) |
| [src/ast_nodes.py](../src/ast_nodes.py) | AST node classes, tree printer, Graphviz export |
| [src/binary_ast.py](../src/binary_ast.py) | Converts the AST to a **binary AST** (statements included), draws it top-down |
| [src/parse_tree.py](../src/parse_tree.py) | Draws **parse trees** (top-down, sideways, Graphviz) |
| [theory/parse_tree_demo.py](../theory/parse_tree_demo.py) | Parse trees + syntax tree for any expression, using the Lecture 9 grammar |
| [src/nur_ll1.grammar](../src/nur_ll1.grammar) | Nur's **LL(1) grammar** (machine-readable) |
| [src/ll1_parser.py](../src/ll1_parser.py) | **Table-driven LL(1) parser** (second parser, same language) |
| [src/grammar_tools.py](../src/grammar_tools.py) | FIRST/FOLLOW, LL(1) table, left recursion and left factoring, LR(0)/SLR/CLR/LALR, operator precedence |
| [theory/run_demos.py](../theory/run_demos.py) | Generates all theory tables into [theory/output/](../theory/output/) |
| [tests/test_parser.py](../tests/test_parser.py) | 22 tests |

```bash
python3 src/main.py tests/programs/demo.nur --ast            # print the AST
python3 src/main.py tests/programs/hello.nur --ast-binary    # draw the binary AST
python3 src/main.py tests/programs/hello.nur --parse-tree    # draw the parse tree
python3 theory/parse_tree_demo.py "3 * 5 + 4"                # lecture-style parse + syntax trees
python3 src/main.py tests/programs/demo.nur --ll1            # also run the LL(1) table parser
python3 src/main.py tests/programs/hello.nur --ll1 --trace   # every LL(1) step
python3 src/main.py tests/programs/syntax_errors.nur         # syntax errors + recovery
python3 src/main.py tests/programs/demo.nur --ast-dot ast.dot   # Graphviz picture of the AST
python3 theory/run_demos.py                                  # regenerate all theory tables
```

---

## 1. Role of the parser

```
 tokens ──▶ [ Parser ] ──▶ AST ──▶ semantic analysis (Phase 4)
                │
                └──▶ syntax errors (with line/col) + recovery
```

The parser checks that the token stream follows the grammar, and builds an
**Abstract Syntax Tree**. The AST keeps only the meaningful structure: no
`;`, no parentheses, no single-child chains like `expr → and_expr → … → primary`.

Example: `idha (umr >= 18) { itba("Eligible"); } illa { itba("Not Eligible"); }`

```
IfStmt
├── cond: Binary >=
│   ├── left: Var umr
│   └── right: Literal adad 18
├── then_block: Block
│   └── statements
│       └── Print
│           └── args
│               └── Literal nass 'Eligible'
└── else_branch: Block
    └── statements
        └── Print
            └── args
                └── Literal nass 'Not Eligible'
```

### 1.1 The binary AST (statements included)

The tree above is **n-ary**: `IfStmt` has 3 children and a block can have
any number. [src/binary_ast.py](../src/binary_ast.py) converts it into a **binary AST**, where every
node has **at most 2 children** and statements are part of the tree:

| Construct | Binary form |
|---|---|
| statements `s1 s2 s3` | `SEQ(s1, SEQ(s2, s3))` |
| `idha (c) {A}` | `IF(c, A)` |
| `idha (c) {A} illa {B}` | `IF(c, ELSE(A, B))` |
| `talama (c) {B}` | `WHILE(c, B)` |
| `ifal {B} talama (c);` | `DO-WHILE(B, c)` |
| `likull (i; c; u) {B}` | `FOR(HEAD(i, c), LOOP(B, u))` |
| `ikhtar (e) { hala v: B ... iftirad: D }` | `SWITCH(e, CASES(CASE(v, B), ... DEFAULT(D)))` |
| `dalla adad f(a, b) {B}` | `dalla adad f(,(a, b), B)` |
| `f(a, b, c)` | `CALL f(,(a, ,(b, c)))` |
| `x = e`,  `a + b`,  `arr[i]` | `=(x, e)`,  `+(a, b)`,  `[ ](arr, i)` |
| missing part (e.g. empty `for` condition) | leaf `ε` |

`python3 src/main.py tests/programs/hello.nur --ast-binary`:
```
             ______________________________________________bidaya Salam
            /
         __SEQ________
        /             \
     ___=_         __IF________________
    /     \       /                    \
adad umr 20     _>=_                _ELSE________________
               /    \              /                     \
              umr  18        ____itba            ______itba
                            /                   /
                       "Eligible"        "Not Eligible"
```

To get a picture (needs Graphviz: `brew install graphviz`):
```bash
python3 src/main.py tests/programs/hello.nur --ast-binary-dot binary_ast.dot
dot -Tpng binary_ast.dot -o binary_ast.png && open binary_ast.png
```

**Why keep both forms?** The parser builds the n-ary AST because later
phases (semantic analysis, TAC) are simpler with direct fields such as
`if.cond` and `for.update`. The binary AST is derived from it, and the two
are equivalent: the binary form uses helper nodes (`SEQ`, `ELSE`, `HEAD`,
`LOOP`, `CASES`, `,`) so that no node needs more than two children.
[tests/test_binary_ast.py](../tests/test_binary_ast.py) checks every construct's shape and that no
node in the sample programs has more than 2 children.

### 1.2 Parse trees (derivation trees)

A **parse tree** is not the same as a syntax tree. It has a node for
**every grammar symbol** in the derivation (`E'`, `T'`, `;`, `(`, `ε` ...), so a
node has as many children as the right side of the production used
(`E → E + T` gives 3 children). The leaves, read left to right, are exactly
the input tokens. This is the tree style used in the lecture slides
(Lecture 5, and the annotated parse trees of Lecture 9).

| Tree | Shape | Command |
|---|---|---|
| **Syntax tree / AST** (Lecture 4, slide 6: `id1 = id2 + id3 * 60`) | binary: operators inside, operands at the leaves | `--ast-binary` |
| **Parse tree** (Lectures 5 and 9) | n-ary: one node per grammar symbol | `--parse-tree`, `--parse-tree-dot FILE` |
| Annotated parse tree (Lecture 9) | parse tree + attribute values | Phase 4 |

The parse tree is built by **both** table-driven parsers in
[src/grammar_tools.py](../src/grammar_tools.py):
- **LL(1), top-down:** expanding `A → X1 … Xn` creates the children of node A.
- **LR, bottom-up:** reducing by `A → X1 … Xn` makes the popped nodes the children of a new node A.

For a Nur program, the LL(1) parser builds it from the Nur grammar:
```bash
python3 src/main.py tests/programs/hello.nur --parse-tree          # top-down if it fits, else sideways
python3 src/main.py tests/programs/hello.nur --parse-tree-dot pt.dot
dot -Tpng pt.dot -o parse_tree.png && open parse_tree.png
```
Full-program parse trees are large: `id1 = id2 + id3 * 60;` already has 59
nodes, because the literal `60` sits below the 8 precedence levels
`expr → and_expr → … → primary → literal`. That is why the compiler uses the
AST internally.

**The lecture examples.** `theory/parse_tree_demo.py` uses the grammar from
Lecture 9 (`L → E n`, `E → E + T | T`, `T → T * F | F`, `F → ( E ) | digit`):
```bash
python3 theory/parse_tree_demo.py "3 * 5 + 4"
```
```
1) PARSE TREE, bottom-up (SLR)        2) PARSE TREE, top-down (LL(1))        3) SYNTAX TREE
        ___L___                            ______E_______                         _+
       /       \                          /              \                       /  \
    ___E____   n                        __T__        ___E'_____                  *  4
   /     |  \                          /     \      /    |     \                / \
   E     +  T                          F   _T'___   +   _T_   E'                3 5
   |        |                          |  /  |   \     /   \   |
 __T__      F                          3  *  F  T'     F  T'   ε
/  |  \     |                                |   |     |   |
T  *  F     4                                5   ε     4   ε
|     |
F     5
|
3
```
Tree 1 has the same structure as the Lecture 9 slide-21 tree (Phase 4 adds the
`.val` values). Tree 2 shows the `T'` nodes of the slide-32 example. Tree 3 is
the syntax tree obtained from tree 1 by removing chain nodes (`E → T → F`)
and punctuation. Both lecture examples are saved in
[theory/output/12_parse_trees.txt](../theory/output/12_parse_trees.txt).

---

## 2. From the design grammar to an LL(1) grammar

The Phase 1 grammar is unambiguous but **not LL(1)**. A top-down parser
needs two transformations.

### 2.1 Left-recursion elimination

A top-down parser for `A → A α` would call `A()` forever without
consuming input. The rule is:

```
A → A α | β         becomes         A  → β A'
                                    A' → α A' | ε
```

Computed by `Grammar.eliminate_left_recursion()` (Dragon Book Algorithm
4.19), from [theory/output/01_left_recursion.txt](../theory/output/01_left_recursion.txt):

```
Original grammar (left-recursive, from Phase 1):     After elimination (computed):
E -> E + T | T                                       E  -> T E'
T -> T * F | F                                       E' -> + T E' | ε
F -> ( E ) | id                                      T  -> F T'
                                                     T' -> * F T' | ε
                                                     F  -> ( E ) | id
```

Applied to Nur, this gives the rules `expr'`, `and_expr'`, `eq_expr'`, `rel_expr'`,
`add_expr'`, `mul_expr'`, and the list tails `params_tail`, `decl_tail`,
`expr_list_tail`, `lvalue_tail`.

**Associativity is preserved.** In code, `A' → op B A' | ε` is a `while` loop
that builds the tree **left to right**:
```python
def _binary_level(self, ops, next_level):     # X → Y X'   X' → op Y X' | ε
    node = next_level()
    while self.cur.type in ops:
        op = self.advance()
        node = Binary(op.lexeme, node, next_level())   # (left op right): left-assoc
    return node
```

### 2.2 Left factoring

If two alternatives start with the same symbols, one token of lookahead
cannot choose between them. The rule is:
```
A → α β1 | α β2        becomes        A → α A'      A' → β1 | β2
```

From [theory/output/02_left_factoring.txt](../theory/output/02_left_factoring.txt), computed by `Grammar.left_factor()`:
```
else_part -> illa block | illa if_stmt | ε          else_part  -> illa else_part' | ε
                                                    else_part' -> block | if_stmt

primary -> literal | IDENTIFIER | IDENTIFIER [ expr ]     primary  -> literal | IDENTIFIER primary' | ( expr )
         | IDENTIFIER ( args ) | ( expr )                 primary' -> ε | [ expr ] | ( args )

statement -> IDENTIFIER = expr ; | IDENTIFIER [ expr ] = expr ;    statement  -> IDENTIFIER statement'
           | IDENTIFIER ( args ) ;                                 statement' -> = expr ; | [ expr ] = expr ; | ( args ) ;
```
In Nur's grammar these become `else_tail`, `id_tail`, `id_stmt_tail`,
`declarator_rest` and `array_rest`.

### 2.3 The final LL(1) grammar

The full grammar is in [src/nur_ll1.grammar](../src/nur_ll1.grammar):
**65 non-terminals, 57 terminals, 136 productions**. Highlights:

```
statement       -> declaration ; | IDENTIFIER id_stmt_tail ; | if_stmt | switch_stmt
                 | for_stmt | while_stmt | do_while_stmt | jump_stmt | print_stmt
                 | input_stmt | block
id_stmt_tail    -> ( arg_list ) | index_opt assign_op expr
if_stmt         -> idha ( expr ) block else_part
else_part       -> illa else_tail | ε
else_tail       -> block | if_stmt
add_expr        -> mul_expr add_expr'
add_expr'       -> add_op mul_expr add_expr' | ε
primary         -> literal | IDENTIFIER id_tail | type ( expr ) | ( expr )
id_tail         -> [ expr ] | ( arg_list ) | ε
```

---

## 3. FIRST and FOLLOW sets

**FIRST(α)** is the set of terminals that can begin a string derived from α
(plus ε if α can derive the empty string).
**FOLLOW(A)** is the set of terminals that can appear immediately after A
in some sentential form (plus `$` for the start symbol).

Rules used by `grammar_tools.py`, repeated until nothing changes:
- FIRST(terminal a) = {a}
- For A → X1 X2 … Xn: add FIRST(X1) − {ε}. If X1 ⇒* ε, also add FIRST(X2) − {ε}, and so on. If all Xi ⇒* ε, add ε.
- FOLLOW(start) ∋ $
- For A → α B β: add FIRST(β) − {ε} to FOLLOW(B). If β ⇒* ε, add FOLLOW(A) to FOLLOW(B).

**Expression grammar** ([theory/output/03_ll1_expression.txt](../theory/output/03_ll1_expression.txt)):
```
NON-TERMINAL  FIRST     FOLLOW
------------------------------
E             { ( id }  { $ ) }
E'            { + ε }   { $ ) }
T             { ( id }  { $ ) + }
T'            { * ε }   { $ ) + }
F             { ( id }  { $ ) * + }
```

**Full Nur grammar:** FIRST and FOLLOW for all 65 non-terminals are in
[theory/output/04_nur_first_follow_ll1.txt](../theory/output/04_nur_first_follow_ll1.txt). Some examples:

| Non-terminal | FIRST | FOLLOW |
|---|---|---|
| `else_part` | `illa ε` | everything that can follow a statement (never `illa`) |
| `stmt_list` | statement starters + `ε` | `}` `hala` `iftirad` |
| `id_tail` | `[ ( ε` | operators, `)` `]` `;` `,` `}` |
| `opt_expr` | FIRST(expr) + `ε` | `;` |

---

## 4. LL(1) parsing table

For each production A → α:
1. For each terminal a in FIRST(α), put A → α in M[A, a].
2. If ε ∈ FIRST(α), put A → α in M[A, b] for every b in FOLLOW(A).

A grammar is **LL(1)** if no cell gets two productions.

**Expression grammar:**
```
M[A,a]  +          *          (        )     id      $
------------------------------------------------------
E                             E→T E'         E→T E'
E'      E'→+ T E'                      E'→ε          E'→ε
T                             T→F T'         T→F T'
T'      T'→ε       T'→* F T'           T'→ε          T'→ε
F                             F→( E )        F→id
```

**Full Nur grammar:** `grammar_tools.py` computes the table (459 non-empty
cells) and finds **0 conflicts**, which proves the Nur grammar is LL(1). The
check also runs automatically every time the LL(1) parser loads, and in
the tests.

### 4.1 Table-driven LL(1) parse (stack trace)

Algorithm: push `$` and the start symbol. Repeat: if the top is a terminal,
it must match the input. If it is a non-terminal A, replace it by the
right side of M[A, current token] (in reverse order).

```
STEP  STACK        INPUT           ACTION
-----------------------------------------
1     $ E          id + id * id $  E -> T E'
2     $ E' T       id + id * id $  T -> F T'
3     $ E' T' F    id + id * id $  F -> id
4     $ E' T' id   id + id * id $  match id
5     $ E' T'      + id * id $     T' -> ε
6     $ E'         + id * id $     E' -> + T E'
7     $ E' T +     + id * id $     match +
 ...
16    $ E'         $               E' -> ε
17    $            $               accept
```

On real Nur programs, run `python3 src/main.py tests/programs/hello.nur --ll1 --trace`.
`ll1_parser.py` maps each lexer token to a grammar terminal (`IDHA → idha`,
`IDENTIFIER → IDENTIFIER`, `EOF → $`) and runs the same algorithm on the
full Nur table.

---

## 5. Recursive-descent parser (the main parser)

Each non-terminal of the LL(1) grammar becomes one method. The current
token (one-token lookahead) chooses the production, exactly like a row of
the LL(1) table:

| Grammar rule | Method |
|---|---|
| `program → bidaya IDENTIFIER { top_list } nihaya` | `parse()` |
| `function_def → dalla return_type IDENTIFIER ( param_list ) block` | `parse_function_def()` |
| `statement → …` (choose by first token) | `parse_statement()` |
| `if_stmt → idha ( expr ) block else_part` | `parse_if_stmt()` |
| `switch_stmt → ikhtar ( expr ) { case_list default_part }` | `parse_switch_stmt()` |
| `for_stmt → likull ( for_init ; opt_expr ; for_update ) block` | `parse_for_stmt()` |
| `expr → and_expr expr'` … `mul_expr → unary_expr mul_expr'` | `parse_expr()` … `parse_mul_expr()` |
| `unary_expr → - unary_expr \| laysa unary_expr \| primary` | `parse_unary_expr()` (right-recursive → right-assoc) |
| `primary → literal \| IDENTIFIER id_tail \| type ( expr ) \| ( expr )` | `parse_primary()` |

```python
def parse_statement(self):
    t = self.cur.type                    # one token of lookahead
    if t in TYPE_TOKENS:  ...declaration         # FIRST(declaration) = {adad, ashri, ...}
    if t is T.IDENTIFIER: ...call or assignment  # left-factored: look at the next token
    if t is T.IDHA:       return self.parse_if_stmt()
    ...
```

**Why two parsers?** The project asks us to demonstrate both recursive-descent
and LL(1) parsing. Both accept exactly the same language. A test runs both
on the same inputs and checks that they agree.

---

## 6. Ambiguity resolution and the dangling-else problem

| Ambiguity | Resolution in Nur |
|---|---|
| Operator precedence (`a + b * c`) | one non-terminal per level (Phase 1 §6.1) |
| Associativity (`a - b - c`) | left recursion, implemented as left-to-right loops |
| **Dangling else** | **mandatory braces**: `idha (…) block`, `illa block` |

### Dangling-else in a bottom-up parser
[theory/output/10_dangling_else.txt](../theory/output/10_dangling_else.txt) builds the SLR(1) table for the
classic ambiguous grammar `S → i S e S | i S | a` (i = if, e = else).
The tool finds exactly one conflict:

```
state 4, on 'e': shift-reduce (s5/r2)
```

With `i i a` already reduced to `i i S` and `e` next, the parser can either
shift `e` (the else belongs to the **inner** if) or reduce `S → i S` (the
else belongs to the **outer** if). YACC/Bison choose **shift**:

```
5     0 i 2 i 2 S 4          e a $        shift 5  (conflict s5/r2 → shift)
...
8     0 i 2 i 2 S 4 e 5 S 6  $            reduce S -> i S e S
9     0 i 2 S 4              $            reduce S -> i S
10    0 S 1                  $            accept
```

**Nur never has this conflict**, because braces make the structure explicit.
The tests check both nestings:
```
idha (a) { idha (b) { x = 1; } illa { x = 2; } }   → illa belongs to the inner idha
idha (a) { idha (b) { x = 1; } } illa { x = 2; }   → illa belongs to the outer idha
```

---

## 7. Operator-precedence parsing

An operator-precedence parser works on **operator grammars**, which have no
ε-productions and no two adjacent non-terminals. It uses three relations
between terminals: `a ⋖ b` (shift, b binds tighter), `a ≐ b` (same handle),
`a ⋗ b` (reduce, a binds tighter). These are computed from the **LEADING**
and **TRAILING** sets ([theory/output/11_operator_precedence.txt](../theory/output/11_operator_precedence.txt)):

```
NT  LEADING          TRAILING
-------------------------------
E   { ( * + id }     { ) * + id }
T   { ( * id }       { ) * id }
F   { ( id }         { ) id }

    +  *  (  )  id  $
---------------------
+   ⋗  ⋖  ⋖  ⋗  ⋖   ⋗
*   ⋗  ⋗  ⋖  ⋗  ⋖   ⋗
(   ⋖  ⋖  ⋖  ≐  ⋖
)   ⋗  ⋗     ⋗      ⋗
id  ⋗  ⋗     ⋗      ⋗
$   ⋖  ⋖  ⋖     ⋖
```
- `+ ⋖ *`: `*` has higher precedence.
- `+ ⋗ +`: `+` is left-associative.

Parse of `id + id * id`:
```
STACK         INPUT           RELATION  ACTION
----------------------------------------------
$             id + id * id $  $ ⋖ id    shift id
$ id          + id * id $     id ⋗ +    reduce id → N
$ N           + id * id $     $ ⋖ +     shift +
$ N +         id * id $       + ⋖ id    shift id
$ N + id      * id $          id ⋗ *    reduce id → N
$ N + N       * id $          + ⋖ *     shift *
$ N + N *     id $            * ⋖ id    shift id
$ N + N * id  $               id ⋗ $    reduce id → N
$ N + N * N   $               * ⋗ $     reduce N * N → N     ← * first
$ N + N       $               + ⋗ $     reduce N + N → N
$ N           $                         accept
```

---

## 8. Bottom-up (shift-reduce) parsing: LR(0), SLR(1), CLR(1), LALR(1)

A shift-reduce parser reads tokens left to right, **shifts** them onto a
stack, and **reduces** a handle (the right side of a production) to its
left side. It builds a **rightmost derivation in reverse**. The four LR
methods differ only in **when to reduce**:

| Method | Items | Reduce A → α on | Tool output |
|---|---|---|---|
| **LR(0)** | `[A → α • β]` | every terminal | [05_lr0.txt](../theory/output/05_lr0.txt) |
| **SLR(1)** | LR(0) items | terminals in **FOLLOW(A)** | [06_slr1.txt](../theory/output/06_slr1.txt) |
| **CLR(1)** | `[A → α • β, a]` (with lookahead) | only the item's **lookahead a** | [07_clr1.txt](../theory/output/07_clr1.txt) |
| **LALR(1)** | CLR items, states with the same core **merged** | merged lookaheads | [08_lalr1.txt](../theory/output/08_lalr1.txt) |

**Construction.** Augment the grammar with `E' → E`. Then:
- **closure(I):** if `[A → α • B β] ∈ I`, add `[B → • γ]` for each B-production. For LR(1), add `[B → • γ, b]` for each b in FIRST(β a).
- **goto(I, X):** move the dot over X in every item that allows it, then take the closure.
- **Canonical collection:** start from closure({[E' → • E]}) and apply goto with every symbol until no new states appear.

### Results on the expression grammar (computed)

Numbered productions: `(0) E' → E  (1) E → E + T  (2) E → T  (3) T → T * F  (4) T → F  (5) F → ( E )  (6) F → id`

| Method | States | Conflicts |
|---|---|---|
| LR(0) | 12 | **2 shift-reduce** (state 2 and state 9, on `*`) → not LR(0) |
| SLR(1) | 12 | none |
| CLR(1) | 22 | none |
| LALR(1) | 12 | none (10 pairs of CLR states merged, e.g. CLR 2 + 9 → LALR 2) |

**SLR(1) table:**
```
             ACTION                GOTO
state  +   *   (    )   id   $   |  E  T  F
--------------------------------------------
  0            s4       s5       |  1  2  3
  1    s6                   acc  |
  2    r2  s7       r2       r2  |
  3    r4  r4       r4       r4  |
  4            s4       s5       |  8  2  3
  5    r6  r6       r6       r6  |
  6            s4       s5       |     9  3
  7            s4       s5       |        10
  8    s6          s11           |
  9    r1  s7       r1       r1  |
  10   r3  r3       r3       r3  |
  11   r5  r5       r5       r5  |
```
Why LR(0) fails: state 2 contains both `E → T •` (complete) and
`T → T • * F` (shift on `*`). LR(0) reduces on every symbol, so it clashes
with the shift. SLR reduces `E → T` only on FOLLOW(E) = { + ) $ }, which
does not contain `*`, so the conflict disappears.

**Shift-reduce parse of `id + id * id` (SLR):**
```
STEP  STACK                   INPUT           ACTION
----------------------------------------------------
1     0                       id + id * id $  shift 5
2     0 id 5                  + id * id $     reduce F -> id
3     0 F 3                   + id * id $     reduce T -> F
4     0 T 2                   + id * id $     reduce E -> T
5     0 E 1                   + id * id $     shift 6
6     0 E 1 + 6               id * id $       shift 5
7     0 E 1 + 6 id 5          * id $          reduce F -> id
8     0 E 1 + 6 F 3           * id $          reduce T -> F
9     0 E 1 + 6 T 9           * id $          shift 7        ← shift, because * binds tighter
10    0 E 1 + 6 T 9 * 7       id $            shift 5
11    0 E 1 + 6 T 9 * 7 id 5  $               reduce F -> id
12    0 E 1 + 6 T 9 * 7 F 10  $               reduce T -> T * F
13    0 E 1 + 6 T 9           $               reduce E -> E + T
14    0 E 1                   $               accept
```

### Where SLR, LALR and CLR differ
[theory/output/09_slr_vs_lalr_vs_clr.txt](../theory/output/09_slr_vs_lalr_vs_clr.txt) uses the classic grammar
`S → L = R | R,  L → * R | id,  R → L`:

| Method | States | Conflicts |
|---|---|---|
| SLR(1) | 10 | shift-reduce in state 2 on `=` |
| LALR(1) | 10 | none |
| CLR(1) | 14 | none |

SLR fails because `=` ∈ FOLLOW(R). LR(1) lookaheads know that, in that
state, `R → L` can only be followed by `$`. LALR keeps the small state
count of SLR but has (almost) the power of CLR, which is why YACC/Bison use
LALR(1).

**Power:** LR(0) ⊂ SLR(1) ⊂ LALR(1) ⊂ CLR(1)

**Why Nur's compiler uses recursive descent instead of YACC/Bison:** the
Nur grammar is LL(1) (proved by the tool), so a hand-written predictive
parser is simpler, gives better error messages, and every function maps
to a grammar rule. The LR methods are fully built and demonstrated by
`grammar_tools.py`, which plays the role of a small parser generator.

---

## 9. Syntax error handling and recovery

| Strategy | Used for | Example |
|---|---|---|
| **Phrase-level recovery** (insert the missing token, continue) | missing `;`, missing `(` around a condition, misplaced `iftirad` | `adad x = 5` + newline → reports, then continues as if `;` were there |
| **Panic mode** (skip to a synchronizing token) | all other errors | skip until `;`, `}`, or a token in FIRST(statement) |
| **Error productions / special messages** | common mistakes | `illa` without `idha`, `hala` outside `ikhtar`, `dalla` inside a block |
| **Cascade suppression** | avoid many errors for one mistake | at most one error per token position |

The synchronizing set is FIRST(statement) ∪ { `;` `}` `dalla` `hala` `iftirad` }.
Those tokens can safely start or end a statement, which is the reason for
choosing them.

Output for [tests/programs/syntax_errors.nur](../tests/programs/syntax_errors.nur). Each of the 9 mistakes is
reported once, and the parser reaches the end of the program:
```
Phase 3 (recursive-descent parser): 9 error(s)
[Syntax Error] line 3, col 15: missing ';' after literal 5
[Syntax Error] line 6, col 10: expected '(' after 'idha' but found identifier 'x' (conditions are written idha ( ... ))
[Syntax Error] line 10, col 19: expected ')' after the condition of 'talama' but found '{'
[Syntax Error] line 14, col 5: 'illa' without a matching 'idha' (check the braces before it)
[Syntax Error] line 18, col 16: array 'arr[]' without a size needs an initializer list, e.g. arr[] = {1, 2, 3}
[Syntax Error] line 19, col 10: 'itba' needs at least one value to print
[Syntax Error] line 20, col 7: expected an assignment operator (=, +=, -=, *=, /=, %=) after 'x' but found '+'
[Syntax Error] line 23, col 18: expected an expression but found ';'
[Syntax Error] line 28, col 9: 'iftirad' must be the last label in 'ikhtar' (found 'hala' after it)
```

---

## 10. Constructs recognized

The parser recognizes every construct the project requires. Each one is
covered by `tests/programs/demo.nur` and `tests/test_parser.py`:

| Construct | Nur syntax | AST node |
|---|---|---|
| IF / IF-ELSE / nested / else-if | `idha (…) { } illa idha (…) { } illa { }` | `IfStmt` |
| SWITCH / CASE / DEFAULT | `ikhtar (x) { hala 1: … qif; iftirad: … }` | `SwitchStmt`, `Case` |
| FOR | `likull (adad i = 0; i < n; i += 1) { }` | `ForStmt` |
| WHILE | `talama (…) { }` | `WhileStmt` |
| DO-WHILE | `ifal { } talama (…);` | `DoWhileStmt` |
| Function definition / call / return | `dalla adad f(adad a) { arji a; }`, `f(1)` | `FunctionDef`, `Call`, `Return` |
| Declarations / arrays | `adad a, b = 2;  adad m[3] = {1, 2, 3};  m[0] = 5;` | `Declaration`, `Declarator`, `Index` |
| I/O | `itba(…);  iqra(x, arr[i]);` | `Print`, `Input` |
| Casts | `adad(3.9)` | `Cast` |
| break / continue | `qif;  istamir;` | `Break`, `Continue` |
