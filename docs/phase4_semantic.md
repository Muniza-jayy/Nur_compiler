# Phase 4 — Semantic Analysis & Syntax-Directed Translation (Nur)

**Code**
| File | What it is |
|---|---|
| [src/semantic.py](../src/semantic.py) | The **semantic analyzer**: scopes, type checking, coercion, overloading, all semantic errors |
| [src/symbol_table.py](../src/symbol_table.py) | **Symbol table**: a stack of scopes, plus a function table for overloads |
| [src/nur_types.py](../src/nur_types.py) | The **type system**: equivalence, widening, casts |
| [src/dag.py](../src/dag.py) | **DAG** construction (value-number method) |
| [theory/sdd_demo.py](../theory/sdd_demo.py) | **SDD / SDT** examples from Lecture 9 (annotated parse trees, dependency graph, inherited attributes, translation scheme) |
| [tests/test_semantic.py](../tests/test_semantic.py) | 31 tests |

```bash
python3 src/main.py tests/programs/practice/p4_semantic.nur --symbols      # symbol table
python3 src/main.py tests/programs/practice/p4_semantic.nur --typed-ast    # AST with types
python3 src/main.py tests/programs/practice/p4_dag.nur --dag               # DAGs
python3 src/main.py tests/programs/semantic_errors.nur                     # 20 semantic errors
python3 theory/sdd_demo.py                                                 # Lecture 9 examples
```

---

## 1. Role of semantic analysis

The parser only checks **form**. `adad n = "das";` follows the grammar
perfectly but makes no sense. Semantic analysis checks **meaning**
(Lecture 9: "CFG + semantic rules = syntax-directed definition").

```
 AST (from parser) ──▶ [ Semantic analyzer ] ──▶ annotated AST + symbol table ──▶ TAC (Phase 5)
                              │       ▲
                              ▼       │
                         Symbol table (scopes)
```

It produces, for the later phases:
- `node.ty`: the type of every expression
- `node.symbol`: which declaration a name refers to
- `call.function`: which overload a call uses
- implicit `Cast` nodes wherever a value is converted automatically

---

## 2. Syntax-directed definitions (Lecture 9)

### 2.1 Definitions
- An **SDD** is a context-free grammar plus **attributes** on grammar symbols plus **semantic rules** on productions.
- A **synthesized** attribute is computed from the node's **children**. It flows up.
- An **inherited** attribute is computed from the **parent and siblings**. It flows down and right.
- **S-attributed SDD:** only synthesized attributes. Evaluate bottom-up (post-order), which suits LR parsers.
- **L-attributed SDD:** inherited attributes only from the parent or **left** siblings. Evaluate in one depth-first, left-to-right pass, which suits LL parsers.
- An **annotated parse tree** is a parse tree showing the attribute values at each node.
- A **dependency graph** has one node per attribute instance, with an edge M → N if N is computed from M. Any **topological order** is a valid evaluation order.
- An **SDT (translation scheme)** puts semantic actions `{ ... }` inside productions, which fixes when they run.

All examples below are **computed** by [theory/sdd_demo.py](../theory/sdd_demo.py). The full output is
in [theory/output/13_sdd_sdt.txt](../theory/output/13_sdd_sdt.txt).

### 2.2 S-attributed: the desk calculator (Lecture 9, slides 19-21)

| Production | Semantic rule |
|---|---|
| L → E n | print(E.val) |
| E → E1 + T | E.val = E1.val + T.val |
| E → T | E.val = T.val |
| T → T1 * F | T.val = T1.val × F.val |
| T → F | T.val = F.val |
| F → ( E ) | F.val = E.val |
| F → digit | F.val = digit.lexval |

Annotated parse tree for `3 * 5 + 4 n` (same as the slide):
```
                               _______L.val=19________
                              /                       \
                 _________E.val=19___________         n
                /                  |         \
            E.val=15               +      T.val=4
                |                            |
        ____T.val=15______                F.val=4
       /        |         \                  |
    T.val=3     *      F.val=5        digit.lexval=4
       |                  |
    F.val=3        digit.lexval=5
       |
digit.lexval=3
```

**Dependency graph and evaluation order** (12 attribute instances, 11 edges; the
numbering is a topological order):
```
(1)  digit.lexval = 3  —         (7)  E.val = 15        (6)
(2)  F.val = 3         (1)       (8)  digit.lexval = 4  —
(3)  T.val = 3         (2)       (9)  F.val = 4         (8)
(4)  digit.lexval = 5  —         (10) T.val = 4         (9)
(5)  F.val = 5         (4)       (11) E.val = 19        (7), (10)
(6)  T.val = 15        (3), (5)  (12) L.val = 19        (11)  → prints 19
```

### 2.3 L-attributed with inherited attributes: T → F T′ (slides 30-32)

| Production | Semantic rules |
|---|---|
| T → F T′ | T′.inh = F.val ;  T.val = T′.syn |
| T′ → * F T1′ | T1′.inh = T′.inh × F.val ;  T′.syn = T1′.syn |
| T′ → ε | T′.syn = T′.inh |
| F → digit | F.val = digit.lexval |

```
        ______T.val=15________
       /                      \
    F.val=3      ____T'.inh=3 T'.syn=15_____
       |        /         |                 \
digit.lexval=3  *      F.val=5     T'.inh=15 T'.syn=15
                          |                 |
                   digit.lexval=5           ε
```
`T′.inh` comes from the **left sibling** F (inherited). The product travels down
the T′ chain, and at ε it is handed back up as `syn` (synthesized).

### 2.4 L-attributed for declarations: D → T L (slide 29)

| Production | Semantic rules |
|---|---|
| D → T L | L.in = T.type |
| T → adad | T.type = adad |
| L → L1 , id | L1.in = L.in ;  addtype(id.entry, L.in) |
| L → id | addtype(id.entry, L.in) |

For `adad a , b , c`, the inherited `L.in = adad` runs down the L chain, and
`addtype(a, adad)`, `addtype(b, adad)`, `addtype(c, adad)` put the three
variables in the symbol table. **This is exactly what the Nur compiler does for
`adad a, b, c;`** (`stmt_Declaration` passes `d.var_type` to every declarator).

### 2.5 SDT: translation scheme infix → postfix
```
E → E1 + T { print('+') }      T → T1 * F { print('*') }      F → digit { print(digit.lexval) }
```
The actions sit at the **end** of the productions (a postfix SDT), so they run
when the LR parser **reduces**. For `3 * 5 + 4` the output is `3 5 * 4 +`. The demo
prints the parser trace with a "PRINTED" column showing when each action fires.

### 2.6 How the Nur semantic analyzer is an SDT
The analyzer evaluates attributes over the AST in **one left-to-right pass**:

| Attribute | Kind | Example rule |
|---|---|---|
| `expr.ty` | **synthesized** | `Binary.ty = arithmetic_result(left.ty, right.ty)` |
| current scope | **inherited** | a block's statements inherit the scope opened for that block |
| function return type | **inherited** | `arji e` inherits the enclosing function's return type |
| "inside a loop?" | **inherited** | `qif` / `istamir` inherit `loop_depth` |
| declared type | **inherited** | each declarator inherits `var_type` from its declaration (`D → T L`) |

Inherited values come only from the parent or from **earlier** statements
(declarations to the left), so the scheme is **L-attributed**.

---

## 3. Symbol table and scopes

A **stack of scopes**. Each scope is a hash table `name → Symbol` with a parent link.

```
global (level 0)                 jama(adad,adad), jama(ashri,ashri), x : adad, a : adad[3], ...
 ├── function jama(adad, adad)   a : adad (parameter), b : adad (parameter)
 ├── function jama(ashri, ashri) a : ashri, b : ashri
 └── block @16 (level 1)         x : ashri      ← shadows the global x
```

| Operation | When | What it does |
|---|---|---|
| `enter_scope(name)` | function body, every `{ }`, `likull`, `ikhtar` | push a new scope |
| `exit_scope()` | end of that construct | pop it |
| `declare(sym)` | declarations, parameters | insert into the **current** scope. If the name already exists **there** → "already declared" |
| `lookup(name)` | every use of a name | search current → parent → … → global. Not found → "not declared" |

- **Shadowing** works naturally: the inner `x` is found first.
- **Functions** are stored in a separate table `name → [overloads]` and are collected in **pass 1**, so a function can be called before its definition, and recursion works.
- `--symbols` prints every scope:

```
NAME  KIND       TYPE                  SCOPE                        LEVEL  DECLARED
jama  function   adad (adad, adad)     global                       0      3:5
jama  function   ashri (ashri, ashri)  global                       0      4:5
x     variable   adad                  global                       0      6:10
a     array      adad[3]               global                       0      22:10
a     parameter  adad                  function jama(adad, adad)    1      3:21
x     variable   ashri                 block @16                    1      17:15
```

---

## 4. Type checking

### 4.1 Type equivalence
- **Basic types:** name equivalence. `adad` equals `adad` only.
- **Arrays:** structural equivalence. Same element type **and** same size. Used for whole-array copy:
  `adad a[3]; adad b[3]; b = a;` ✅ &nbsp; `adad c[4]; c = a;` ❌ "array types adad[3] and adad[4] are not equivalent"

### 4.2 Type conversion
| Kind | Rule | Example |
|---|---|---|
| **Implicit widening (coercion)** | `harf→adad`, `adad→ashri`, `harf→ashri` | `ashri y = x * 2;` inserts `Cast ashri implicit=True` |
| **To nass with `+`** | any printable value next to a `nass` | `"x = " + 5` → `"x = 5"` |
| **Explicit cast** | between `adad`, `ashri`, `harf` | `adad(3.9)` → 3 |
| **Narrowing without a cast** | error | `adad m = 2.5;` → "use a cast: adad(...)" |

The analyzer **inserts** the conversions into the AST (`--typed-ast` shows
`implicit=True`), so Phase 5 can generate the conversion code.

### 4.3 Operator type rules (synthesized `ty`)
| Operator | Operands | Result |
|---|---|---|
| `+ - * /` | numeric | `ashri` if either is `ashri`, else `adad` |
| `+` | at least one `nass` | `nass` (concatenation) |
| `%` | `adad`/`harf` | `adad` |
| `< <= > >=` | numeric | `mantiqi` |
| `== !=` | both numeric, or both `nass`, or both `mantiqi` | `mantiqi` |
| `wa aw laysa` | `mantiqi` | `mantiqi` |

### 4.4 Avoiding error cascades
An expression that already has an error gets the special type `<error>`. Every
rule accepts `<error>` silently, so `x = y + 1;` with an undeclared `y` gives
**one** error, not three.

---

## 5. Functions, overloading and polymorphism

- **Arguments:** the count must match, and each argument must be assignable to its parameter (widening allowed).
- **Return:** a non-`farigh` function must return a compatible value **on every path** (if/else analysis). A `farigh` function cannot return a value, and a `farigh` call cannot be used as a value.
- **Overload resolution:**
  1. an exact match wins
  2. otherwise, the closest widening match (cost harf→adad 1, adad→ashri 1, harf→ashri 2)
  3. no match, or a tie → error

| Call | Chosen | Why |
|---|---|---|
| `jama(1, 2)` | `jama(adad, adad)` | exact |
| `jama(1.5, 2.5)` | `jama(ashri, ashri)` | exact |
| `jama(1, 2.5)` | `jama(ashri, ashri)` | only match: 1 is widened |
| `jama('a', 'b')` | `jama(adad, adad)` | cost 2, versus 4 for the ashri version |
| `jama("a", 1)` | error | "no version of 'jama' accepts (nass, adad)" |

**Polymorphism in Nur:**
- **Ad-hoc polymorphism (function overloading):** one name, several functions (`jama`).
- **Operator overloading:** `+` means addition for numbers and concatenation for `nass`. Arithmetic operators work for both `adad` and `ashri`.
- **Coercion polymorphism:** an `adad` can be used wherever an `ashri` is expected.

---

## 6. DAG (directed acyclic graph)

A DAG is an AST in which **identical subexpressions are shared**. It is built
with the **value-number method**: before creating `(op, left, right)`, look it
up in a hash table, and reuse it if it is already there.

`python3 src/main.py tests/programs/practice/p4_dag.nur --dag`
```
line 4: x = a + a * (b - c) + (b - c) * d
  n1   leaf  a           ← shared (2 parents)
  n2   leaf  b
  n3   leaf  c
  n4   op    -        n2  n3   ← shared (2 parents)
  n5   op    *        n1  n4
  n6   op    +        n1  n5
  n7   leaf  d
  n8   op    *        n4  n7
  n9   op    +        n6  n8
  AST nodes: 13, DAG nodes: 9 (4 saved by sharing)
```
```
AST (13 nodes)                          DAG (9 nodes)
            +                                   +
          /   \                               /   \
        +       *                           +       *
       / \     / \                         / \     / \
      a   *   -   d                        |  *    |  d
         / \ / \                           | / \   |
        a  - b  c                          a    (-)        ← one '-' node, two parents
          / \                                   / \
         b   c                                 b   c
```
Function calls are never shared, since two calls may return different values.
The optimizer (Phase 6) uses the same idea on TAC to remove common subexpressions.

---

## 7. Semantic errors detected

[tests/programs/semantic_errors.nur](../tests/programs/semantic_errors.nur): the grammar is correct, but there are 20 meaning errors, each reported once:
```
Phase 4 (semantic analysis): 20 error(s), 0 implicit conversion(s)
[Semantic Error] line 8, col 5: function 'bina_arji(adad)' must return an adad value on every path (add 'arji' at the end)
[Semantic Error] line 15, col 9: 'salam' is farigh and cannot return a value
[Semantic Error] line 19, col 10: 'x' is already declared in this scope (at line 18)
[Semantic Error] line 20, col 5: 'y' is not declared
[Semantic Error] line 21, col 14: cannot initialize 'n' (adad) with a nass value
[Semantic Error] line 22, col 14: cannot initialize 'm' (adad) with an ashri value (use a cast: adad(...))
[Semantic Error] line 23, col 20: cannot initialize 'ok' (mantiqi) with an adad value
[Semantic Error] line 25, col 11: the condition of 'idha' must be mantiqi, but it is adad (compare it, e.g. x != 0)
[Semantic Error] line 29, col 14: 'jama(adad, adad)' expects 2 argument(s) but got 3
[Semantic Error] line 30, col 19: argument 1 of 'jama' must be adad, but it is nass
[Semantic Error] line 31, col 14: 'salam' is a farigh function and does not produce a value
[Semantic Error] line 32, col 14: function 'gayab' is not declared
[Semantic Error] line 35, col 9: index 5 is out of bounds for 'arr' (size 3, valid indices 0..2)
[Semantic Error] line 36, col 9: array 'arr' must be indexed here, e.g. arr[0]
[Semantic Error] line 37, col 13: an array index must be adad, but this is ashri
[Semantic Error] line 39, col 5: 'qif' can only be used inside a loop or an 'ikhtar'
[Semantic Error] line 40, col 5: 'arji' can only be used inside a function (dalla)
[Semantic Error] line 44, col 14: duplicate case value 1 (first used at line 43)
[Semantic Error] line 47, col 23: operator '-' cannot be applied to nass and adad
[Semantic Error] line 48, col 14: division by zero
```

| Category | Checks |
|---|---|
| Declarations | undeclared, redeclared in the same scope, variable named like a function, duplicate function signature, overload differing only in return type |
| Types | assignment/initializer mismatch, narrowing without a cast, operator operand types, non-mantiqi conditions, invalid casts, division by constant zero |
| Functions | argument count/types, ambiguous or unmatched overload, missing return path, return type, value from a farigh function, `arji` outside a function |
| Arrays | non-positive size, too many initializers, element types, indexing a non-array, non-adad index, constant index out of bounds, whole array used as a value, non-equivalent array copy |
| Control | `qif` outside loop/switch, `istamir` outside loop, switch value type, case label type, duplicate case |
