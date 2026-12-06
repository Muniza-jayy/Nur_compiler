# Phase 1 — Language Specification & Grammar Design (Nur)

This document gives the **formal grammar** of Nur. The informal rules
(keywords, types, semantics) are in [language_spec.md](language_spec.md).

Contents
1. Notation
2. Terminal symbols (tokens)
3. Lexical grammar (regular definitions)
4. Syntactic grammar in BNF
5. Operator precedence and associativity
6. Ambiguities and their resolution (including dangling-else)
7. Example derivation and parse tree
8. Grammar properties to fix in Phase 3
9. Chomsky hierarchy classification
10. Compiler architecture

---

## 1. Notation

| Symbol | Meaning |
|---|---|
| `<name>` | non-terminal |
| `::=` | "is defined as" |
| `\|` | alternative ("or") |
| `ε` | the empty string |
| **bold** / plain words such as `idha`, `(`, `;` | terminals (tokens produced by the lexer) |
| `UPPERCASE` | token classes such as `IDENTIFIER`, `INT_LIT` |

Start symbol: **`<program>`**

---

## 2. Terminal Symbols (Tokens)

**Keywords (27):**
`bidaya nihaya adad ashri harf nass mantiqi farigh sahih khata idha illa
ikhtar hala iftirad likull talama ifal qif istamir dalla arji itba iqra
wa aw laysa`

**Token classes:** `IDENTIFIER`, `INT_LIT`, `FLOAT_LIT`, `CHAR_LIT`, `STRING_LIT`

**Operators:** `+ - * / % == != < <= > >= = += -= *= /= %=`

**Delimiters:** `; , ( ) { } [ ] :`

---

## 3. Lexical Grammar (Regular Definitions)

The lexer (Phase 2) recognizes tokens using these **regular definitions**.
They form a **Type-3 (regular)** grammar.

```
letter      →  [a-zA-Z]
digit       →  [0-9]
IDENTIFIER  →  (letter | _) (letter | digit | _)*        -- max 31 chars, not a keyword
INT_LIT     →  digit+
FLOAT_LIT   →  digit+ . digit+
escape      →  \ (n | t | r | 0 | ' | " | \)
CHAR_LIT    →  ' ( [^'\\\n] | escape ) '
STRING_LIT  →  " ( [^"\\\n] | escape )* "
LINE_COMM   →  ## [^\n]*                                 -- discarded
BLOCK_COMM  →  #* (any char)* *#  (shortest match)        -- discarded
WHITESPACE  →  ( ' ' | \t | \n | \r )+                    -- discarded
```

Conflict rules:
- **Longest match:** `>=` is one token, not `>` followed by `=`. `adadx` is one identifier, not `adad` + `x`.
- **Keyword priority:** a lexeme that matches `IDENTIFIER` and is also in the keyword table becomes a keyword token. `sahih` and `khata` become boolean literals.

---

## 4. Syntactic Grammar (BNF)

This is the **natural (design) grammar**. It is written for clarity and
uses left recursion to express left associativity. Phase 3 transforms it
into an LL(1) form for the recursive-descent parser (see §8).

### 4.1 Program structure

```
<program>        ::= bidaya IDENTIFIER { <top-list> } nihaya

<top-list>       ::= <top-item> <top-list>
                  |  ε

<top-item>       ::= <function-def>
                  |  <statement>
```

### 4.2 Types

```
<type>           ::= adad | ashri | harf | nass | mantiqi

<return-type>    ::= <type>
                  |  farigh
```

### 4.3 Functions

```
<function-def>   ::= dalla <return-type> IDENTIFIER ( <param-list> ) <block>

<param-list>     ::= <params>
                  |  ε

<params>         ::= <params> , <param>
                  |  <param>

<param>          ::= <type> IDENTIFIER
```

### 4.4 Blocks and statements

```
<block>          ::= { <stmt-list> }

<stmt-list>      ::= <statement> <stmt-list>
                  |  ε

<statement>      ::= <declaration> ;
                  |  <assignment> ;
                  |  <call> ;
                  |  <if-stmt>
                  |  <switch-stmt>
                  |  <for-stmt>
                  |  <while-stmt>
                  |  <do-while-stmt>
                  |  <jump-stmt>
                  |  <print-stmt>
                  |  <input-stmt>
                  |  <block>
```

### 4.5 Declarations and arrays

```
<declaration>    ::= <type> <declarator-list>

<declarator-list>::= <declarator-list> , <declarator>
                  |  <declarator>

<declarator>     ::= IDENTIFIER
                  |  IDENTIFIER = <expr>
                  |  IDENTIFIER [ INT_LIT ]
                  |  IDENTIFIER [ INT_LIT ] = <array-init>
                  |  IDENTIFIER [ ] = <array-init>

<array-init>     ::= { <expr-list> }

<expr-list>      ::= <expr-list> , <expr>
                  |  <expr>
```

### 4.6 Assignment

```
<assignment>     ::= <lvalue> <assign-op> <expr>

<lvalue>         ::= IDENTIFIER
                  |  IDENTIFIER [ <expr> ]

<assign-op>      ::= = | += | -= | *= | /= | %=
```

### 4.7 Function calls

```
<call>           ::= IDENTIFIER ( <arg-list> )

<arg-list>       ::= <expr-list>
                  |  ε
```

### 4.8 Conditional — `idha` / `illa`

```
<if-stmt>        ::= idha ( <expr> ) <block> <else-part>

<else-part>      ::= illa <block>
                  |  illa <if-stmt>
                  |  ε
```

### 4.9 Selection — `ikhtar`

```
<switch-stmt>    ::= ikhtar ( <expr> ) { <case-list> <default-part> }

<case-list>      ::= <case-clause> <case-list>
                  |  ε

<case-clause>    ::= hala <case-const> : <stmt-list>

<default-part>   ::= iftirad : <stmt-list>
                  |  ε

<case-const>     ::= INT_LIT
                  |  - INT_LIT
                  |  CHAR_LIT
```

This grammar forces `iftirad` to be **last** and to appear **at most once**.

### 4.10 Loops

```
<for-stmt>       ::= likull ( <for-init> ; <opt-expr> ; <for-update> ) <block>

<for-init>       ::= <type> IDENTIFIER = <expr>
                  |  <assignment>
                  |  ε

<for-update>     ::= <assignment>
                  |  ε

<opt-expr>       ::= <expr>
                  |  ε

<while-stmt>     ::= talama ( <expr> ) <block>

<do-while-stmt>  ::= ifal <block> talama ( <expr> ) ;
```

### 4.11 Jump statements

```
<jump-stmt>      ::= qif ;
                  |  istamir ;
                  |  arji <opt-expr> ;
```

### 4.12 Input / Output

```
<print-stmt>     ::= itba ( <expr-list> ) ;

<input-stmt>     ::= iqra ( <lvalue-list> ) ;

<lvalue-list>    ::= <lvalue-list> , <lvalue>
                  |  <lvalue>
```

### 4.13 Expressions (one non-terminal per precedence level)

```
<expr>           ::= <expr> aw <and-expr>                 -- level 8 (lowest)
                  |  <and-expr>

<and-expr>       ::= <and-expr> wa <eq-expr>              -- level 7
                  |  <eq-expr>

<eq-expr>        ::= <eq-expr> <eq-op> <rel-expr>         -- level 6
                  |  <rel-expr>

<rel-expr>       ::= <rel-expr> <rel-op> <add-expr>       -- level 5
                  |  <add-expr>

<add-expr>       ::= <add-expr> <add-op> <mul-expr>       -- level 4
                  |  <mul-expr>

<mul-expr>       ::= <mul-expr> <mul-op> <unary-expr>     -- level 3
                  |  <unary-expr>

<unary-expr>     ::= - <unary-expr>                       -- level 2
                  |  laysa <unary-expr>
                  |  <primary>

<primary>        ::= <literal>                            -- level 1 (highest)
                  |  IDENTIFIER
                  |  IDENTIFIER [ <expr> ]
                  |  <call>
                  |  <type> ( <expr> )                     -- type cast
                  |  ( <expr> )

<eq-op>          ::= == | !=
<rel-op>         ::= < | <= | > | >=
<add-op>         ::= + | -
<mul-op>         ::= * | / | %

<literal>        ::= INT_LIT | FLOAT_LIT | CHAR_LIT | STRING_LIT | sahih | khata
```

### 4.14 Grammar summary

| Item | Count |
|---|---|
| Terminals | 27 keywords + 5 token classes + 17 operators + 9 delimiters = **58** |
| Non-terminals | **52** |
| Start symbol | `<program>` |

---

## 5. Operator Precedence and Associativity

| Level | Operators | Associativity | How the grammar enforces it |
|---|---|---|---|
| 1 (highest) | `()` `[]` call, cast | left | `<primary>` |
| 2 | unary `-`, `laysa` | **right** | `<unary-expr> ::= - <unary-expr>` (right recursion) |
| 3 | `*` `/` `%` | left | `<mul-expr> ::= <mul-expr> <mul-op> <unary-expr>` (left recursion) |
| 4 | `+` `-` | left | `<add-expr> ::= <add-expr> <add-op> <mul-expr>` |
| 5 | `<` `<=` `>` `>=` | left | `<rel-expr>` |
| 6 | `==` `!=` | left | `<eq-expr>` |
| 7 | `wa` | left | `<and-expr>` |
| 8 (lowest) | `aw` | left | `<expr>` |
| statement | `=` `+=` `-=` `*=` `/=` `%=` | right* | `<assignment>` |

\* Assignment is a statement in Nur, so it never appears inside an
expression and chaining (`a = b = c`) is impossible.

**Two key principles:**
1. **Precedence comes from nesting depth.** An operator whose non-terminal sits *deeper* in the grammar binds *tighter*. `<mul-expr>` is inside `<add-expr>`, so `*` binds tighter than `+`.
2. **Associativity comes from the direction of recursion.** Left recursion (`A ::= A op B`) gives left associativity. Right recursion (`A ::= op A`) gives right associativity.

Examples:
- `a + b * c` → `a + (b * c)`
- `a - b - c` → `(a - b) - c`
- `- - x` → `-(-x)`
- `laysa a wa b` → `(laysa a) wa b`
- `x > 1 wa x < 10 aw y == 0` → `((x > 1) wa (x < 10)) aw (y == 0)`

---

## 6. Ambiguities and Their Resolution

A grammar is **ambiguous** if some sentence has **two or more distinct parse
trees** (equivalently, two different leftmost derivations).

### 6.1 Ambiguity 1: operator precedence

**Ambiguous grammar** (what a naive design would write):
```
E ::= E + E | E * E | ( E ) | id
```
The sentence `a + b * c` has two parse trees:

```
   Tree 1 (correct)             Tree 2 (wrong)
        E                             E
      / | \                         / | \
     E  +  E                       E  *  E
     |   / | \                   / | \    |
     a  E  *  E                 E  +  E   c
        |     |                 |     |
        b     c                 a     b
   = a + (b*c)                  = (a+b) * c
```

**Resolution:** split `E` into one non-terminal per precedence level
(`<add-expr>`, `<mul-expr>`, `<unary-expr>`, `<primary>`, §4.13). In Nur's
grammar, `*` can only appear in `<mul-expr>`, which is a child of
`<add-expr>`, so Tree 2 can no longer be built.

### 6.2 Ambiguity 2: associativity

With `E ::= E - E | id`, the sentence `a - b - c` has two trees:
`(a - b) - c` and `a - (b - c)`, which give different results.

**Resolution:** make the rule recursive on **one side only**:
`<add-expr> ::= <add-expr> - <mul-expr>`. The right operand cannot contain
another unparenthesized `-`, so only `(a - b) - c` is derivable.

### 6.3 Ambiguity 3: the dangling-else problem

**Classic ambiguous grammar** (C-style, braces optional):
```
S ::= if ( E ) S
   |  if ( E ) S else S
   |  other
```
The sentence `if (a) if (b) s1 else s2` has two parse trees:

```
 Tree 1: else belongs to inner if        Tree 2: else belongs to outer if
  if (a)                                   if (a)
     if (b) s1 else s2                        if (b) s1
                                           else s2
```

**How Nur resolves it: mandatory blocks.**
In Nur, the body of `idha` and of `illa` must be a `<block>`, which means
`{ ... }`:
```
<if-stmt>   ::= idha ( <expr> ) <block> <else-part>
<else-part> ::= illa <block> | illa <if-stmt> | ε
```
The programmer **must** write braces, so the two meanings are two
different programs:

```
## else belongs to the INNER idha
idha (a) {
    idha (b) { s1; } illa { s2; }
}

## else belongs to the OUTER idha
idha (a) {
    idha (b) { s1; }
} illa { s2; }
```

**Why this is unambiguous:** an `illa` can only appear in `<else-part>`,
which comes immediately after the `<block>` of an `idha`. A block is
delimited by its own `{` and `}`, so the inner `idha` is completely
enclosed in the outer block. When the parser sees `illa` after a `}`, there
is exactly one `idha` whose block just closed. The `illa idha` form
(else-if) is also unambiguous, because the nested `<if-stmt>` again needs
blocks.

(The usual alternative used by C is to keep the ambiguous grammar and add
the rule "match `else` with the nearest unmatched `if`". In Phase 3 we
demonstrate this as the shift preference in a shift-reduce conflict.)

### 6.4 Potential conflict 4: declaration vs. cast

`adad` begins both a declaration (`adad x = 5;`) and a cast (`adad(3.9)`).
This is **not ambiguous**:
- A cast is an *expression*, and no Nur statement begins with an expression. So `adad` at the start of a statement is always a declaration.
- Inside an expression, `adad` must be followed by `(`, whereas in a declaration it is followed by `IDENTIFIER`.

### 6.5 Potential conflict 5: assignment vs. call vs. array

`x = 5;`, `x[2] = 5;` and `x(5);` all begin with `IDENTIFIER`. The grammar
is unambiguous (the second token decides), but the rules share a **common
prefix**, which a predictive parser cannot handle directly. This is fixed
by **left factoring** in Phase 3.

**Conclusion:** after the resolutions in §6.1–§6.3, Nur's grammar is
**unambiguous**. Every valid program has exactly one parse tree.

---

## 7. Example Derivation and Parse Tree

Statement: `adad x = 2 + 3 * y;`

Token stream: `adad IDENTIFIER(x) = INT_LIT(2) + INT_LIT(3) * IDENTIFIER(y) ;`

**Leftmost derivation** (the left-most non-terminal is expanded at each step):

```
<statement>
⇒ <declaration> ;
⇒ <type> <declarator-list> ;
⇒ adad <declarator-list> ;
⇒ adad <declarator> ;
⇒ adad x = <expr> ;
⇒ adad x = <and-expr> ;
⇒ adad x = <eq-expr> ;
⇒ adad x = <rel-expr> ;
⇒ adad x = <add-expr> ;
⇒ adad x = <add-expr> <add-op> <mul-expr> ;
⇒ adad x = <mul-expr> <add-op> <mul-expr> ;
⇒ adad x = <unary-expr> <add-op> <mul-expr> ;
⇒ adad x = <primary> <add-op> <mul-expr> ;
⇒ adad x = <literal> <add-op> <mul-expr> ;
⇒ adad x = 2 <add-op> <mul-expr> ;
⇒ adad x = 2 + <mul-expr> ;
⇒ adad x = 2 + <mul-expr> <mul-op> <unary-expr> ;
⇒ adad x = 2 + <unary-expr> <mul-op> <unary-expr> ;
⇒ adad x = 2 + <primary> <mul-op> <unary-expr> ;
⇒ adad x = 2 + <literal> <mul-op> <unary-expr> ;
⇒ adad x = 2 + 3 <mul-op> <unary-expr> ;
⇒ adad x = 2 + 3 * <unary-expr> ;
⇒ adad x = 2 + 3 * <primary> ;
⇒ adad x = 2 + 3 * y ;
```

**Parse tree** (the single-child chains `<expr> → … → <add-expr>` are collapsed):

```
                 <statement>
                 /         \
         <declaration>      ;
          /         \
      <type>   <declarator-list>
        |            |
      adad      <declarator>
               /    |     \
              x     =    <expr>
                           |
                      <add-expr>
                    /     |      \
             <add-expr> <add-op>  <mul-expr>
                 |         |      /    |     \
             <mul-expr>    +  <mul-expr> <mul-op> <unary-expr>
                 |               |        |          |
                 2               3        *          y
```

The tree places `3 * y` **below** `+`, so multiplication is evaluated
first, as required by §5.

---

## 8. Grammar Properties to Fix in Phase 3

The design grammar is unambiguous, but it is **not yet LL(1)**. A
recursive-descent / LL(1) parser needs these transformations, which
Phase 3 will carry out and document.

| Problem | Where | Fix in Phase 3 |
|---|---|---|
| **Immediate left recursion** | `<expr>`, `<and-expr>`, `<eq-expr>`, `<rel-expr>`, `<add-expr>`, `<mul-expr>`, `<params>`, `<declarator-list>`, `<expr-list>`, `<lvalue-list>` | Rewrite `A ::= A α \| β` as `A ::= β A'` and `A' ::= α A' \| ε` |
| **Common prefix `IDENTIFIER`** | `<statement>` (assignment vs. call), `<lvalue>`, `<primary>`, `<declarator>` | Left factoring |
| **Common prefix `illa`** | `<else-part>` | Left factoring: `illa <else-tail>` |
| **Common prefix `-`** | `<case-const>` | Already distinguishable by the next token, so no change needed |

Example of the left-recursion fix for `<add-expr>`:
```
Before:   <add-expr>  ::= <add-expr> <add-op> <mul-expr> | <mul-expr>
After:    <add-expr>  ::= <mul-expr> <add-expr'>
          <add-expr'> ::= <add-op> <mul-expr> <add-expr'> | ε
```

The language stays the same. The left associativity is preserved by
building the AST left-to-right inside the loop of the parser function.

---

## 9. Chomsky Hierarchy Classification

| Type | Name | Production form | Recognizer |
|---|---|---|---|
| 0 | Unrestricted | α → β | Turing machine |
| 1 | Context-sensitive | αAβ → αγβ, \|γ\| ≥ 1 | Linear-bounded automaton |
| **2** | **Context-free** | **A → γ** (one non-terminal on the left) | **Pushdown automaton** |
| 3 | Regular | A → aB or A → a | Finite automaton |

### Classification of Nur

| Part of Nur | Type | Justification |
|---|---|---|
| **Tokens** (lexical grammar, §3) | **Type 3, regular** | Every token is described by a regular expression, so each can be recognized by a DFA. No token needs nesting or counting. |
| **Syntax** (§4) | **Type 2, context-free** | See below |
| **Semantic rules** (declare-before-use, type checks) | context-sensitive | Handled **outside** the grammar by the semantic analyzer (Phase 4) using a symbol table |

**Why Nur's syntactic grammar is Type 2 (context-free):**
1. **Every production has exactly one non-terminal on its left side** (e.g. `<if-stmt> ::= idha ( <expr> ) <block> <else-part>`). The rule can be applied wherever `<if-stmt>` occurs, independent of the surrounding context. That is the definition of a context-free grammar.
2. Some productions have **multiple non-terminals and terminals on the right side** and are self-embedding, e.g. `<primary> ::= ( <expr> )` and `<block> ::= { <stmt-list> }`. These do not fit the Type-3 forms `A → aB` / `A → a`.

**Why it is NOT Type 3 (regular):**
Nur requires **balanced nesting**. For example, the strings
`(` ⁿ `x` `)` ⁿ inside an expression, or n nested `{ }` blocks, must have
matching counts. The language `{ (ⁿ x )ⁿ | n ≥ 0 }` is the textbook
non-regular language (provable with the **pumping lemma for regular
languages**: pumping the `(` part breaks the balance). A finite automaton
has finite memory and cannot count unbounded nesting. A **pushdown
automaton** can, using its stack. That stack is exactly what the parser
(or its recursion) provides.

**Why we do not use Type 1 (context-sensitive):**
Rules such as "a variable must be declared before it is used" or "both
sides of `=` must have compatible types" are context-sensitive (the
language `{ w c w }` is not context-free). Writing them into the grammar
would make parsing impractical. Like all real compilers, Nur keeps the
grammar context-free and checks these rules in the semantic phase.

**Summary:** Nur = **regular** tokens + **context-free** syntax +
**context-sensitive** checks done by the semantic analyzer.

---

## 10. Compiler Architecture

### 10.1 Phase pipeline

```
                          ┌──────────────────────────┐
                          │       SYMBOL TABLE       │
                          │ (names, types, scopes,   │
                          │  functions, arrays)      │
                          └────────────┬─────────────┘
                                       │ used by all phases
  ┌──────────┐   chars   ┌──────────┐  tokens  ┌──────────┐   AST   ┌──────────────┐
  │ .nur     │ ────────▶ │  LEXER   │ ───────▶ │  PARSER  │ ──────▶ │  SEMANTIC    │
  │ source   │           │ Phase 2  │          │ Phase 3  │         │  ANALYZER    │
  └──────────┘           └──────────┘          └──────────┘         │  Phase 4     │
                                                                    └──────┬───────┘
                                                                           │ annotated AST
                                                                           ▼
  ┌──────────┐  output   ┌──────────┐ target   ┌──────────┐ opt TAC ┌──────────────┐
  │ program  │ ◀──────── │SIMULATOR │ ◀─────── │ CODE GEN │ ◀────── │  OPTIMIZER   │ ◀─┐
  │ output   │           │(VM)      │  code    │ Phase 7  │         │  Phase 6     │   │
  └──────────┘           └──────────┘          └──────────┘         └──────────────┘   │
                                                                                       │ TAC
                                                                    ┌──────────────┐   │
                                                                    │ INTERMEDIATE │ ──┘
                                                                    │ CODE GEN (5) │
                                                                    └──────────────┘
                          ┌──────────────────────────┐
                          │      ERROR HANDLER       │
                          │ (line/col, recovery,     │
                          │  collected error list)   │
                          └──────────────────────────┘
```

**Front end** (Phases 2–4, specific to Nur): analysis, i.e. understanding the program.
**Back end** (Phases 5–7, mostly language-independent): synthesis, i.e. producing the target program.

### 10.2 Components

| Component | Phase | Input | Output | Main job |
|---|---|---|---|---|
| Source reader / buffer | 2 | `.nur` file | character stream | Two-buffer input with lookahead, tracks line and column |
| Lexer (scanner) | 2 | characters | token stream | Regex/DFA token recognition, keyword lookup, lexical errors |
| Parser | 3 | tokens | AST | Recursive descent using the LL(1) grammar, syntax errors with panic-mode recovery |
| Semantic analyzer | 4 | AST | annotated AST + symbol table | Scopes, type checking, conversions, overload resolution, semantic errors (SDD/SDT) |
| Intermediate code generator | 5 | annotated AST | three-address code (quadruples) | Translate expressions, control flow, functions, arrays |
| Optimizer | 6 | TAC | optimized TAC | Basic blocks, CFG, DAG, folding/propagation, CSE, dead code, loop optimizations |
| Target code generator | 7 | optimized TAC | target assembly | Instruction selection, cost, register allocation |
| Simulator (virtual machine) | 7 | target assembly | program output | Executes the target instructions to show the program runs |
| Symbol table | shared | — | — | Hash table per scope, organized as a stack of scopes |
| Error handler | shared | — | — | Collects and prints errors with phase name, line, and column |

### 10.3 Pass structure
The Nur compiler is a **multi-pass** compiler:
1. Lexing + parsing → AST
2. Semantic pass 1: collect all function signatures (allows calls before definition)
3. Semantic pass 2: check statement bodies, annotate types
4. TAC generation
5. Optimization (several sub-passes until no change)
6. Target code generation
7. Execution on the simulator

### 10.4 Source layout

The layout planned in Phase 1 is below. The final project follows it, and adds a few helper
modules (binary AST, parse trees, grammar tools, types, DAG, run-time semantics).
The complete, up-to-date file list and the flow between modules are in [README.md](../README.md) §4–5.

```
cc/
├── docs/
│   ├── language_spec.md      ← language rules
│   └── phase1_grammar.md     ← this document
├── src/
│   ├── tokens.py             ← token types + keyword table
│   ├── lexer.py              ← Phase 2
│   ├── ast_nodes.py          ← AST node classes
│   ├── parser.py             ← Phase 3
│   ├── symbol_table.py       ← scopes
│   ├── semantic.py           ← Phase 4
│   ├── tac.py                ← Phase 5
│   ├── optimizer.py          ← Phase 6
│   ├── codegen.py            ← Phase 7
│   ├── vm.py                 ← simulator
│   ├── errors.py             ← error handler
│   └── main.py               ← driver (runs all phases)
├── theory/                   ← LL(1) / LR table demos (Phase 3)
└── tests/                    ← sample .nur programs (valid + error cases)
```
