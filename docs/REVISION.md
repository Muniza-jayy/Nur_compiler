# Nur Compiler: Revision Guide

> Quick notes for understanding, testing and **viva preparation**.
> One section per phase, added as we finish each one.
> All commands are run from the `cc` folder in the VS Code terminal (**Ctrl + `**).

| Phase | Status | Section |
|---|---|---|
| 1. Language spec & grammar | ✅ | [Phase 1](#phase-1--language-specification--grammar) |
| 2. Lexical analysis | ✅ | [Phase 2](#phase-2--lexical-analysis-the-lexer) |
| 3. Syntax analysis | ✅ | [Phase 3](#phase-3--syntax-analysis-the-parser) |
| 4. Semantic analysis | ✅ | [Phase 4](#phase-4--semantic-analysis) |
| 5. Intermediate code (TAC) | ✅ | [Phase 5](#phase-5--intermediate-code-three-address-code) |
| 6. Optimization | ✅ | [Phase 6](#phase-6--code-optimization) |
| 7. Target code | ✅ | [Phase 7](#phase-7--target-code-generation) |

How to run everything, and how the code flows from one phase to the next: see [README.md](../README.md).
All 109 tests: `python3 -m unittest discover -s tests -v`

---

## The big picture (read this first)

```
  hello.nur  ──▶ [Phase 2: Lexer] ──tokens──▶ [Phase 3: Parser] ──tree──▶ [Phase 4: Semantic] ──▶ ...
  (text)          "split into words"          "check grammar,            "check meaning:
                                               build a tree"              types, declared?"

  Phase 1 is not code: it is the DESIGN (rules + grammar) that phases 2 and 3 are built from.
```

**One sentence per phase:**
- **Phase 1:** decide what Nur looks like, and write its grammar formally (BNF).
- **Phase 2:** turn characters into tokens (`adad umr = 20;` → `ADAD IDENTIFIER ASSIGN INT_LIT SEMI`).
- **Phase 3:** check that the tokens follow the grammar and build a tree.

### Where everything lives

```
cc/
├── docs/                       ← documents (for the report)
│   ├── language_spec.md          Phase 1: the rules of Nur in plain English
│   ├── phase1_grammar.md         Phase 1: BNF grammar, precedence, ambiguity, Chomsky, architecture
│   ├── phase2_lexer.md           Phase 2: regex, DFAs, buffering, errors
│   ├── phase3_parser.md          Phase 3: LL(1), FIRST/FOLLOW, LR tables, trees
│   └── REVISION.md               ← this file
├── src/                        ← the compiler (Python)
│   ├── main.py                   driver: runs the phases in order
│   ├── tokens.py                 Phase 2: list of token types + keyword table
│   ├── errors.py                 all phases: collects and prints errors
│   ├── lexer.py                  Phase 2: input buffer + scanner
│   ├── parser.py ...             Phase 3 (parser, LL(1) parser, trees, grammar tools)
│   ├── semantic.py               Phase 4: type checking, scopes, overloading
│   ├── symbol_table.py           Phase 4: stack of scopes
│   ├── nur_types.py              Phase 4: type rules
│   └── dag.py                    Phase 4: DAG of expressions
├── tests/
│   ├── test_lexer.py             25 automatic tests for Phase 2
│   ├── test_*.py                 tests for Phase 3
│   └── programs/
│       ├── hello.nur, demo.nur   correct sample programs
│       ├── lex_errors.nur        14 lexical errors on purpose
│       └── practice/             small programs for revising each phase
└── theory/                     ← computed tables (FIRST/FOLLOW, LL(1), LR, ...)
```

---

## Phase 1 — Language Specification & Grammar

### What it is
Phase 1 is **design work, not code**. We decided what Nur looks like and wrote
its rules in two forms:
1. **In English** → [language_spec.md](language_spec.md) (keywords, types, operators, statement syntax, error list)
2. **Formally, in BNF** → [phase1_grammar.md](phase1_grammar.md) (grammar rules, precedence, ambiguity, Chomsky type, architecture)

Every later phase is built **from** these documents. The lexer gets its token
list from §2 of the spec. The parser follows the BNF rules. The semantic phase
(Phase 4) checks the type rules in §9.

### Files

| File | What it contains | Used by |
|---|---|---|
| `docs/language_spec.md` | 27 keywords, 5 types, operators, syntax of every statement, scope rules, error list | everyone (the "rulebook") |
| `docs/phase1_grammar.md` | BNF grammar (52 non-terminals), precedence table, ambiguity fixes, Chomsky proof, architecture diagram | Phase 3 parser, report |
| `src/nur_ll1.grammar` | the same grammar, rewritten for the parser (Phase 3) and machine-checkable | `grammar_tools.py`, LL(1) parser |

### Quick revision ⚡
- **BNF:** `<if-stmt> ::= idha ( <expr> ) <block> <else-part>`
  - `<...>` = **non-terminal** (a concept that gets broken down further)
  - plain words/symbols = **terminals** (actual tokens)
  - `|` = or, `ε` = empty
- **Precedence comes from the grammar's levels.** Deeper rule = binds tighter. `<mul-expr>` is inside `<add-expr>`, so `*` happens before `+`.
- **Associativity comes from the direction of recursion.**
  - **Left** recursion `A ::= A op B` → left-associative: `10 - 4 - 3 = (10 - 4) - 3`
  - **Right** recursion `A ::= op A` → right-associative: unary `- - x = -(-x)`
- **Ambiguous grammar:** one sentence has **two parse trees**. We fixed:
  - precedence (`a + b * c`) → one rule per level
  - associativity (`a - b - c`) → left recursion
  - **dangling-else** → braces are **mandatory**, so `illa` always belongs to the `idha` whose `}` it follows
- **Chomsky hierarchy:**
  - tokens = **Type 3 (regular)**, recognized by a DFA
  - syntax = **Type 2 (context-free)**: one non-terminal on the left of every rule, and it needs a stack for nested `{ }` and `( )`
  - "declare before use" and type checks are **context-sensitive**, so they are done in Phase 4, not in the grammar
- **Why not regular?** Balanced brackets `(ⁿ x )ⁿ` need counting. A finite automaton can't count without limit (pumping lemma). A pushdown automaton (a stack) can.

### How to test Phase 1
Phase 1 has no program of its own, so we test that **the grammar behaves as designed**:

**Test 1: precedence and associativity in the tree**
```bash
python3 src/main.py tests/programs/practice/p1_grammar.nur --ast-binary
```
Check:
```
    __=_                    __=____                     _IF_____
   /    \                  /       \                   /        \
adad x  +_              adad y    _-                   >     _ELSE_
       /  \                       /  \                        ...
       2  *         ← * is BELOW +   -  3    ← left -  is below: (10 - 4) - 3
         / \                     / \
         3 4                    10 4
```
✅ `*` is deeper than `+` (precedence). ✅ The first `-` is the left child (left-associative). ✅ `ELSE` is under the **inner** `IF` (dangling-else resolved by braces).

**Test 2: the grammar is unambiguous and LL(1), proved by computation**
```bash
python3 theory/run_demos.py
```
Open `theory/output/04_nur_first_follow_ll1.txt`. Line 6 says:
`LL(1) conflicts: 0  →  the Nur grammar IS LL(1)`. An LL(1) grammar can
never be ambiguous, so this proves the grammar has exactly one parse tree
per program.

**Test 3: see a leftmost derivation step by step**
```bash
python3 src/main.py tests/programs/hello.nur --ll1 --trace
```
Each row like `declaration -> type declarator decl_tail` is one derivation step, always expanding the **leftmost** non-terminal.

**Test 4: the automatic tests for precedence and dangling-else**
```bash
python3 -m unittest tests.test_parser -v
```
Look for `test_cases` (14 precedence/associativity checks), `test_dangling_else_inner` and `test_dangling_else_outer`.

### Try it yourself
| Change in `p1_grammar.nur` | Expected result in `--ast-binary` |
|---|---|
| `adad x = (2 + 3) * 4;` | now `+` is **below** `*` (parentheses override precedence) |
| `adad y = 10 - (4 - 3);` | the right child of the top `-` is now a `-` |
| move `illa { x = 2; }` after the **outer** `}` | `ELSE` moves to the outer `IF` |

### Viva questions (Phase 1)
1. **What is BNF? Terminal vs non-terminal?** BNF is a notation for grammar rules. Non-terminals (`<expr>`) are replaced by rules. Terminals (`idha`, `;`) are the actual tokens and can't be replaced.
2. **How does your grammar give `*` higher precedence than `+`?** By levels: `*` is in `<mul-expr>`, which sits inside `<add-expr>`, so `*` is grouped first.
3. **How do you get left associativity?** With left recursion: `<add-expr> ::= <add-expr> + <mul-expr>`.
4. **What is an ambiguous grammar? Give an example.** A sentence with two parse trees. `E ::= E + E | E * E | id` gives two trees for `a + b * c`.
5. **What is the dangling-else problem and how did you solve it?** In `if a if b s1 else s2`, which `if` owns the `else`? Nur requires braces, so the structure is always written out explicitly.
6. **Which Chomsky type is your grammar? Why not Type 3?** Type 2 (context-free). It needs balanced nesting, which a finite automaton can't count (pumping lemma).
7. **Why aren't type rules in the grammar?** They are context-sensitive ("x must be declared earlier"). A CFG can't express them efficiently, so the semantic phase checks them with a symbol table.
8. **Leftmost derivation of `adad x = 2 + 3 * y;`?** See `phase1_grammar.md` §7.

---

## Phase 2 — Lexical Analysis (the Lexer)

### What it is
The lexer reads the program **character by character** and groups characters into
**tokens**. It is the only phase that sees raw text. Everything after it sees tokens.

```
adad umr = 20;   ──lexer──▶   ADAD   IDENTIFIER(umr)   ASSIGN   INT_LIT(20)   SEMI
```
It also: skips spaces and comments, records **line:column** for every token,
builds the **identifier table**, and reports **lexical errors** (then keeps going).

### Files and what each one does

| File | Role | Key parts |
|---|---|---|
| `src/tokens.py` | **Dictionary of all token kinds** | `TokenType` (every keyword/operator/literal kind), `KEYWORDS` (the keyword table: `"idha" → IDHA`), `BOOL_WORDS` (`sahih`/`khata`), `TWO_CHAR_SYMBOLS` (`>=`, `+=` …), `ONE_CHAR_SYMBOLS`, the `Token` class (type, lexeme, value, line, col) |
| `src/lexer.py` | **The lexer itself** | `InputBuffer` (two-buffer scheme with sentinels) and `Lexer` (one function per token DFA) |
| `src/errors.py` | **Shared error collector** | `ErrorReporter.report()` stores errors; `print_all()` prints them as `[Lexical Error] line 3, col 16: ...` |
| `src/main.py` | **Driver** | creates the `Lexer`, calls `tokenize()`, prints the token table (`--tokens`) |
| `tests/test_lexer.py` | **25 automatic tests** | keywords, numbers, strings, comments, operators, positions, buffer |
| `tests/programs/practice/p2_*.nur` | **Practice inputs** | `p2_tokens.nur` (clean), `p2_errors.nur` (4 mistakes) |
| `docs/phase2_lexer.md` | **Theory write-up** | regex table, DFA diagrams, buffering, error table |

### Inside `lexer.py`: which function does what

```
Lexer.tokenize()                      loop: call next_token() until EOF
  └── next_token()                    skip spaces/comments, then look at ONE char and dispatch:
        ├── letter or _   → _identifier_or_keyword()   DFA: letter (letter|digit|_)*  → keyword table lookup
        ├── digit         → _number()                  DFA states 1 → 2 → 3  (INT or FLOAT)
        ├── '             → _char_literal()            'a'  '\n'
        ├── "             → _string_literal()          "text"
        ├── + - < = ; ...  → _operator_or_delimiter()   tries 2-char symbols first (>=), then 1-char
        └── anything else → report "invalid character", skip it
  _skip_whitespace_and_comments()     handles  ##...  and  #* ... *#
  _escape()                           handles  \n \t \" \\ ...

InputBuffer                           feeds characters to the lexer
  current()   char at the forward pointer
  peek()      the NEXT char (lookahead), needed for  >=  ##  #*
  advance()   move forward; at a sentinel, reload the other half
```

### Walkthrough: how `adad umr = 20;` becomes tokens
| Step | Current char | Function called | What happens | Token |
|---|---|---|---|---|
| 1 | `a` (letter) | `_identifier_or_keyword` | reads `adad`, finds it **in KEYWORDS** | `ADAD` |
| 2 | space | `_skip_whitespace…` | skipped | — |
| 3 | `u` (letter) | `_identifier_or_keyword` | reads `umr`, **not** a keyword → added to the identifier table | `IDENTIFIER(umr)` |
| 4 | `=` | `_operator_or_delimiter` | `"= "` is not a 2-char symbol; `=` is a 1-char one | `ASSIGN` |
| 5 | `2` (digit) | `_number` | state 1: `2`, `0`; next is `;` → stop, accept INT | `INT_LIT(20)` |
| 6 | `;` | `_operator_or_delimiter` | delimiter | `SEMI` |

### Quick revision ⚡
- **Token vs lexeme vs pattern:** token = category (`IDENTIFIER`), lexeme = actual text (`umr`), pattern = rule (`[a-zA-Z_][a-zA-Z0-9_]*`).
- **Each token kind is a DFA.** Example, numbers: `q0 -digit-> q1 (INT) -'.'-> q2 (not accepting!) -digit-> q3 (FLOAT)`. So `12.` ends in q2, which is an error.
- **Longest match:** `>=` is one token. `adadx` is one identifier, not `adad` + `x`.
- **Keyword priority:** read the whole word first, then look it up in `KEYWORDS`. That's how `idha` becomes a keyword and `idha2` an identifier.
- **Input buffering:** two halves, each ending in a **sentinel** (`\0`). When `forward` hits a sentinel at the end of a half, the other half is reloaded. A sentinel in the *middle* means end of file. **Why a sentinel?** One check per character instead of two.
- **Error recovery:** report the error, skip the bad character (or the whole bad lexeme), and **keep scanning**, so all errors appear in one run.
- **The lexer does NOT check order.** `= adad 5 umr ;` is fine for the lexer (all valid tokens). The parser rejects it.

### How to test Phase 2

**Test 1: see every token (run ONLY Phase 2)**
```bash
python3 src/main.py tests/programs/practice/p2_tokens.nur --tokens --stop-after lex
```
Part of the output:
```
   #  LINE:COL  CATEGORY    TOKEN           LEXEME                 VALUE
   4  3:5       KEYWORD     ADAD            'adad'
   5  3:10      IDENTIFIER  IDENTIFIER      'umr'
   6  3:14      OPERATOR    ASSIGN          '='
   7  3:16      LITERAL     INT_LIT         '20'                   20
  12  4:18      LITERAL     FLOAT_LIT       '5.7'                  5.7
  17  5:15      OPERATOR    GE              '>='          ← one token, not two (longest match)
  19  5:21      KEYWORD     WA              'wa'          ← logical AND is a keyword
  27  6:14      LITERAL     STRING_LIT      '"Baligh"'             'Baligh'   ← value has no quotes

Identifier table (built by the lexer):
  NAME                 FIRST SEEN   COUNT
  Mashq                2:8          1
  umr                  3:10         2
  tool                 4:11         2

Phase 2 (lexical analysis): 33 tokens, 0 error(s), buffer reloads: 1
```
Check: 33 tokens, the last is `EOF`. Comments (`## ...`) produce **no** tokens.

**Test 2: lexical errors**
```bash
python3 src/main.py tests/programs/practice/p2_errors.nur --stop-after lex
```
```
Phase 2 (lexical analysis): 27 tokens, 5 error(s), buffer reloads: 1
[Lexical Error] line 3, col 16: invalid character '@' (this character is not part of Nur)
[Lexical Error] line 4, col 15: malformed number '12.': expected a digit after '.'
[Lexical Error] line 5, col 14: unterminated string literal (missing closing '"')
[Lexical Error] line 6, col 19: invalid character '&' (use 'wa' for logical AND)
[Lexical Error] line 6, col 20: invalid character '&' (use 'wa' for logical AND)
```
Check: 4 broken lines give 5 errors (`&&` is two bad characters), and scanning **continued** after each one. The bigger version is `tests/programs/lex_errors.nur` (14 errors).

**Test 3: input buffering**
```bash
python3 src/main.py tests/programs/practice/p2_tokens.nur --buffer-size 4 --stop-after lex
```
```
Phase 2 (lexical analysis): 33 tokens, 0 error(s), buffer reloads: 44
```
Check: with halves of only 4 characters the buffer reloads **44 times**, but the result is still **33 tokens, 0 errors**, the same as with the normal size. That proves tokens split across buffer halves are joined correctly.

**Test 4: all 25 automatic lexer tests**
```bash
python3 -m unittest tests.test_lexer -v
```
Every line should end with `ok`.

### Try it yourself
Edit `tests/programs/practice/p2_tokens.nur`, run Test 1 again, and compare:

| Change | What you should see |
|---|---|
| `adad umr = 20;` → `adadumr = 20;` | `adadumr` is **one IDENTIFIER** (longest match) |
| `>=` → `> =` | two tokens: `GT` and `ASSIGN` |
| `5.7` → `5.` | error: `expected a digit after '.'` |
| add `## hello` at the end of a line | token count does **not** change |
| `itba("Baligh");` → `itba('Baligh');` | error: char literal has more than one character |
| `Idha` instead of `idha` | `IDENTIFIER`, not a keyword (case-sensitive) |
| add `$` anywhere | `invalid character '$'`, and the rest still tokenizes |

### Viva questions (Phase 2)
1. **What does a lexer do?** Converts characters into tokens, removes whitespace/comments, records positions, builds the identifier table, reports lexical errors.
2. **Token vs lexeme vs pattern?** Category / actual text / rule (regex).
3. **How does your lexer know `idha` is a keyword and not an identifier?** It reads the whole word with the identifier DFA, then looks it up in the keyword table (`KEYWORDS` in `tokens.py`). Found → keyword token.
4. **What is longest match? Example?** Always take the longest possible lexeme: `>=` not `>` `=`; `adadx` not `adad` `x`.
5. **Draw the DFA for numbers.** `q0 -digit-> q1 (accept INT), q1 -digit-> q1, q1 -.-> q2, q2 -digit-> q3 (accept FLOAT), q3 -digit-> q3`. Show `_number()` in `lexer.py`; it has exactly these states.
6. **Explain input buffering and the sentinel.** Two halves of N characters, each ending with a sentinel. Reaching a sentinel at a half's end reloads the other half. The sentinel means only one test per character.
7. **Why do you need lookahead?** To decide between `>` and `>=`, `#` and `##`/`#*`. `peek()` gives one character of lookahead.
8. **What lexical errors do you detect? How do you recover?** Invalid characters, malformed numbers, bad char/string literals, invalid escapes, unterminated comments, long identifiers. We report, skip the bad text, and continue.
9. **Is `adad = 5 x;` a lexical error?** No. All its tokens are valid. It is a **syntax** error, caught by the parser.
10. **Hand-written lexer or Flex? Why?** Hand-written. Each DFA maps directly to a function, error messages can include hints, and Python has no standard Flex.

---

## Phase 3 — Syntax Analysis (the Parser)

### What it is
The parser checks that the **order** of tokens follows the grammar and builds a **tree**.
`adad = 5 x;` has only valid tokens (Phase 2 accepts it) but the wrong order, so Phase 3 rejects it.

```
tokens ──▶ [ recursive-descent parser ] ──▶ AST (abstract syntax tree)
       └─▶ [ table-driven LL(1) parser ] ──▶ accept/reject, step trace, parse tree
```

### Files and what each one does
| File | Role | Key parts |
|---|---|---|
| `src/parser.py` | **Main parser** (recursive descent) | one `parse_X()` method per grammar rule; `expect()`, `expect_semi()` (phrase-level recovery), `synchronize()` (panic mode) |
| `src/ast_nodes.py` | AST node classes | `Program`, `IfStmt`, `Binary`, … ; `format_ast()`, `to_dot()` |
| `src/binary_ast.py` | Binary AST view (teacher's style) | `SEQ`, `IF/ELSE`, `FOR(HEAD, LOOP)` helper nodes; `draw()` |
| `src/nur_ll1.grammar` | The LL(1) grammar as text | 65 non-terminals, 136 productions |
| `src/grammar_tools.py` | Parsing theory engine | FIRST/FOLLOW, LL(1) table, left recursion/factoring, LR(0)/SLR/CLR/LALR tables, shift-reduce parser, operator precedence |
| `src/ll1_parser.py` | Table-driven LL(1) parser for Nur | `ll1_check()`, `build_parse_tree()` |
| `src/parse_tree.py` | Draws parse trees | `draw_top_down()`, `to_dot()` |
| `theory/run_demos.py` | Generates the theory tables | writes `theory/output/01…13_*.txt` |
| `theory/parse_tree_demo.py` | Lecture-style trees for an expression | |
| `tests/test_parser.py`, `test_binary_ast.py`, `test_parse_tree.py` | tests | |

### Quick revision ⚡
- **Left recursion** (`E → E + T`) makes a top-down parser loop forever. Rewrite it as `E → T E'`, `E' → + T E' | ε`.
- **Left factoring:** `A → α β1 | α β2` becomes `A → α A'`, `A' → β1 | β2`, so one token of lookahead is enough.
- **FIRST(α):** the terminals that can start α. **FOLLOW(A):** the terminals that can come right after A.
- **LL(1) table:** put `A → α` in `M[A, a]` for each a in FIRST(α), and in FOLLOW(A) if α can be ε. No cell with two rules means the grammar is LL(1). **Nur's grammar: 0 conflicts.**
- **Recursive descent:** one function per non-terminal, choosing the rule by the current token. A left-recursive rule becomes a `while` loop, which keeps operators left-associative.
- **Shift-reduce (LR):** shift tokens onto a stack, reduce handles. LR(0) ⊂ SLR(1) ⊂ LALR(1) ⊂ CLR(1). SLR reduces on FOLLOW, CLR/LALR on lookaheads. LALR merges CLR states with the same core.
- **Dangling-else:** in LR it shows up as a shift-reduce conflict, and YACC prefers shift. Nur avoids it completely with mandatory braces.
- **Parse tree vs AST:** a parse tree has every grammar symbol (n-ary). The AST keeps only meaning. The binary AST is the teacher's style.
- **Error recovery:** phrase-level (insert a missing `;` or `(`) and panic mode (skip to `;`, `}` or a statement start).

### How to test Phase 3
```bash
python3 src/main.py tests/programs/hello.nur --ast-binary --stop-after parse       # binary AST
python3 src/main.py tests/programs/hello.nur --ll1 --trace --stop-after parse      # LL(1) step by step
python3 src/main.py tests/programs/syntax_errors.nur                               # 9 errors, each reported once
python3 theory/run_demos.py                                                        # all theory tables
python3 theory/parse_tree_demo.py "3 * 5 + 4"                                      # parse trees like the slides
python3 -m unittest tests.test_parser tests.test_binary_ast tests.test_parse_tree -v
```
Check: in `theory/output/04_nur_first_follow_ll1.txt`, line 6 says `LL(1) conflicts: 0`. In
`theory/output/06_slr1.txt`, the trace for `id + id * id` shifts `*` before reducing `+` (precedence).

### Try it yourself
| Change (in a copy of hello.nur) | Expected |
|---|---|
| remove a `;` | `missing ';' after …`, then parsing continues |
| `idha umr >= 18 {` (no parentheses) | `expected '(' after 'idha' …`, then parsing continues |
| `adad x = 2 + 3 * 4;` with `--ast-binary` | `*` sits below `+` |
| `python3 theory/parse_tree_demo.py "8 - 2 - 1"` | the syntax tree is `-(-(8, 2), 1)` (left-associative) |

### Viva questions (Phase 3)
1. **Why can't recursive descent handle left recursion? How did you fix it?** `E()` would call `E()` forever without consuming input. We rewrite `A → Aα | β` as `A → βA'`, `A' → αA' | ε`.
2. **What are FIRST and FOLLOW used for?** To build the LL(1) table: which rule to use for each lookahead token.
3. **How do you know your grammar is LL(1)?** `grammar_tools.py` builds the whole table and finds 0 conflicts. The LL(1) parser also checks this every time it loads.
4. **Recursive descent vs table-driven LL(1)?** Same algorithm: one uses the call stack and functions, the other an explicit stack and a table.
5. **LR(0) vs SLR vs CLR vs LALR?** When to reduce: always (LR(0)), on FOLLOW (SLR), on exact lookaheads (CLR), or on merged lookaheads with fewer states (LALR). Show `09_slr_vs_lalr_vs_clr.txt`.
6. **What is a handle? What is a shift-reduce conflict?** A handle is the right side of a production that can be reduced next. A conflict means the table allows both a shift and a reduce in the same cell.
7. **How is dangling-else solved?** Nur uses mandatory braces. In LR parsers generally, the conflict is resolved by preferring shift, which attaches the else to the nearest if (`10_dangling_else.txt`).
8. **Operator-precedence parsing?** Relations ⋖ ≐ ⋗ between terminals (from LEADING/TRAILING): shift on ⋖ or ≐, reduce on ⋗.
9. **Parse tree vs syntax tree?** A parse tree has a node for every grammar symbol. A syntax tree has only operators and operands.
10. **How does your parser recover from errors?** Phrase-level insertion for `;` and `(`, panic mode to synchronizing tokens, and at most one error per token.

---

## Phase 4 — Semantic Analysis

### What it is
The parser checks **form**. Phase 4 checks **meaning**. `adad n = "das";` is
grammatically perfect, but storing text in a number makes no sense.

```
AST ──▶ [Semantic analyzer] ──▶ the same AST, now annotated:
            │      ▲               • every expression has a type   (node.ty)
            ▼      │               • every name points to its declaration
        Symbol table (scopes)      • every call knows which overload it uses
                                   • implicit conversions inserted (Cast implicit=True)
```
Plus the theory the project asks for: **SDD/SDT, S- and L-attributed
definitions, annotated parse trees, dependency graph, DAG.**

### Files and what each one does

| File | Role | Key parts |
|---|---|---|
| `src/semantic.py` | **The analyzer** | `analyze()` (2 passes), one `stmt_X` method per statement, one `expr_X` per expression, `resolve_overload()`, `coerce()`, `binary_type()` |
| `src/symbol_table.py` | **Symbol table** | `Symbol`, `FunctionSymbol`, `Scope`, `SymbolTable.enter_scope / exit_scope / declare / lookup / declare_function` |
| `src/nur_types.py` | **Type rules** | `equivalent()` (name/structural), `can_widen()`, `assignable()`, `arithmetic_result()`, `castable()`, `ArrayType`, `ERROR` |
| `src/dag.py` | **DAG** | `DAG.build()` (value-number table), `program_dags()` |
| `theory/sdd_demo.py` | **Lecture 9 examples** | calculator SDD (S-attributed), `T → F T'` (inh/syn), `D → T L` (L.in), dependency graph, postfix SDT |
| `src/main.py` | driver | `--symbols`, `--typed-ast`, `--dag`, `--stop-after semantic` |
| `tests/test_semantic.py` | **31 tests** | scopes, types, arrays, switch, functions, overloading, DAG, SDD |
| `tests/programs/semantic_errors.nur` | 20 meaning errors on purpose | |
| `tests/programs/practice/p4_*.nur` | practice | `p4_semantic.nur` (correct, uses everything), `p4_dag.nur` |

### How the analyzer works (follow the code)
```
analyze(program)
  PASS 1: every 'dalla' → declare_function()     so f() can be called before it is defined
  PASS 2: walk the program top to bottom
    FunctionDef → check_function(): new scope, declare params, check body,
                  "returns on every path?"
    statement   → stmt_<Kind>()  e.g. stmt_Declaration, stmt_Assign, stmt_IfStmt ...
                     └── expressions → expr_<Kind>() returns the TYPE (synthesized attribute)
                                         e.g. expr_Binary: types of left/right → result type
```

### Walkthrough: how `ashri y = x * 2;` is checked (x is adad)
| Step | Method | What happens |
|---|---|---|
| 1 | `stmt_Declaration` | type `ashri` is **inherited** by the declarator `y` (like `L.in = T.type`) |
| 2 | `expr_Binary` (`*`) | asks for the types of its children |
| 3 | `expr_Var` (`x`) | `lookup("x")` finds global `x : adad` → `ty = adad` |
| 4 | `expr_Literal` (`2`) | `ty = adad` |
| 5 | `binary_type("*", adad, adad)` | numeric × numeric → **synthesized** `ty = adad` |
| 6 | back in `stmt_Declaration` | `assignable(adad, ashri)`? yes, by widening → `coerce()` wraps the value in `Cast ashri implicit=True` |
| 7 | `declare_var("y")` | `y : ashri` goes into the current scope (not already there → OK) |

### Quick revision ⚡
- **Synthesized attribute:** computed from the children (flows **up**). Example: an expression's type.
- **Inherited attribute:** computed from the parent or left siblings (flows **down/right**). Examples: the declared type in `adad a, b`, the current scope, the function's return type.
- **S-attributed:** only synthesized → bottom-up. **L-attributed:** inherited only from parent/left → one left-to-right pass. Our analyzer is **L-attributed**.
- **Symbol table:** a stack of scopes. `declare` checks only the **current** scope (redeclaration). `lookup` searches outward (shadowing).
- **Type equivalence:** name for basic types, structural for arrays (same element type + size).
- **Conversion:** widening is automatic (`harf→adad→ashri`). Narrowing needs an explicit cast (`adad(2.5)`).
- **Overloading:** exact match → closest widening → otherwise error. **Polymorphism:** overloading (ad hoc), `+` for numbers and text (operator overloading), coercion.
- **DAG:** an AST with shared identical subexpressions (value numbering). `a + a*(b-c) + (b-c)*d` → 13 AST nodes, 9 DAG nodes.
- **ERROR type** stops cascades: one mistake, one message.

### How to test Phase 4

**Test 1: symbol table and scopes**
```bash
python3 src/main.py tests/programs/practice/p4_semantic.nur --symbols --stop-after semantic
```
```
Phase 4 (semantic analysis): 0 error(s), 4 implicit conversion(s)

NAME  KIND       TYPE                  SCOPE                        LEVEL  DECLARED
jama  function   adad (adad, adad)     global                       0      3:5
jama  function   ashri (ashri, ashri)  global                       0      4:5
x     variable   adad                  global                       0      6:10
...
a     array      adad[3]               global                       0      22:10
a     parameter  adad                  function jama(adad, adad)    1      3:21
x     variable   ashri                 block @16                    1      17:15
```
Check: two `jama` overloads; two different `x` (global `adad`, block `ashri` = shadowing); parameters live in their function's scope.

**Test 2: types and implicit conversions**
```bash
python3 src/main.py tests/programs/practice/p4_semantic.nur --typed-ast
```
Look for:
```
│       └── Declarator y
│           └── init: Cast ashri implicit=True  : ashri      ← inserted by Phase 4
│               └── expr: Binary *  : adad
```
The 4 implicit conversions are `x*2 → ashri`, `h → adad`, `x → nass` (in `"x = " + x`) and `1 → ashri` (in `jama(1, 2.5)`).

**Test 3: semantic errors**
```bash
python3 src/main.py tests/programs/semantic_errors.nur
```
You should see 20 errors, one per marked line (`E1` … `E20` in the file). The full list is in [phase4_semantic.md §7](phase4_semantic.md).

**Test 4: DAG**
```bash
python3 src/main.py tests/programs/practice/p4_dag.nur --dag
```
```
line 4: x = a + a * (b - c) + (b - c) * d
  n1   leaf  a           ← shared (2 parents)
  n4   op    -        n2  n3   ← shared (2 parents)
  ...
  AST nodes: 13, DAG nodes: 9 (4 saved by sharing)
```

**Test 5: SDD / annotated parse trees (Lecture 9)**
```bash
python3 theory/sdd_demo.py
```
You'll see her `3 * 5 + 4 n` tree with `L.val=19`, the dependency graph table, `T'.inh=3 T'.syn=15`, `addtype(a, adad)…`, and the postfix output `3 5 * 4 +`. Try your own: `python3 theory/sdd_demo.py "2 * (3 + 4)"`.

**Test 6: all 31 automatic tests**
```bash
python3 -m unittest tests.test_semantic -v
```

### Try it yourself
Edit `tests/programs/practice/p4_semantic.nur` and run it again (`python3 src/main.py tests/programs/practice/p4_semantic.nur`):

| Change | Expected error |
|---|---|
| `adad b[3];` → `adad b[4];` | `array types adad[3] and adad[4] are not equivalent` |
| `ashri y = x * 2;` → `adad y = 2.5;` | `cannot initialize 'y' (adad) with an ashri value (use a cast: adad(...))` |
| `jama(1, 2.5)` → `jama("a", 2)` | `no version of 'jama' accepts (nass, adad); available: ...` |
| delete the `{` and `}` around the inner `ashri x` | `'x' is already declared in this scope (at line 6)`, because it's the same scope now |
| last `itba(x);` → `itba(z);` | `'z' is not declared` |

### Viva questions (Phase 4)
1. **What does semantic analysis check that the parser can't?** Meaning: declared-before-use, no redeclaration, type compatibility, correct calls/returns, valid break/continue. These are context-sensitive, so a CFG can't express them.
2. **What is an SDD? An SDT? The difference?** SDD = grammar + attributes + semantic rules (what to compute). SDT = semantic actions embedded in productions (when to compute).
3. **Synthesized vs inherited attribute? Give an example of each from your compiler.** Synthesized: an expression's type (from its operands). Inherited: the declared type passed to each variable in `adad a, b;`, or the current scope.
4. **S-attributed vs L-attributed? Which is your analyzer?** S: only synthesized (bottom-up). L: inherited only from parent/left siblings (one left-to-right pass). Ours is **L-attributed**.
5. **What is an annotated parse tree / dependency graph?** A parse tree with attribute values at each node / a graph of which attribute depends on which. A topological order of it is a valid evaluation order. (Show `sdd_demo.py`.)
6. **How is your symbol table organized? How does scoping work?** A stack of scopes (hash tables with parent links). Declare in the current scope, look up outward, so inner names shadow outer ones.
7. **Name vs structural equivalence?** Name: same type name. Structural: same structure. Nur uses name for basic types and structural for arrays (`adad[3]` ≡ `adad[3]`).
8. **Implicit vs explicit conversion?** Implicit (coercion) = automatic widening, inserted by the compiler. Explicit = the programmer's cast `adad(x)`. Narrowing must be explicit.
9. **How does overload resolution work? What if two overloads match equally?** Exact match first, then closest widening. A tie is an "ambiguous call" error.
10. **What polymorphism does Nur support?** Function overloading (ad hoc), operator overloading (`+` for text), coercion polymorphism.
11. **What is a DAG and how is it built?** An AST that shares identical subexpressions. Built with a value-number hash table. It shows common subexpressions for the optimizer.
12. **How do you avoid many errors from one mistake?** The special `<error>` type is accepted by every rule silently.

---

## Phase 5 — Intermediate Code (Three-Address Code)

### What it is
The annotated AST becomes a **flat list of simple instructions**. Each has at most
one operator, using temporaries `t1, t2, …` and labels/jumps instead of nested structures.
```
adad x = a + a * 2;     ⟶     t1 = a * 2
                              x  = a + t1
```
TAC is machine-independent and easy to optimize.

### Files and what each one does
| File | Role | Key parts |
|---|---|---|
| `src/tac.py` | **Everything about TAC** | `Const`, `Instr` (quadruple: op, arg1, arg2, result), `TACFunction`, `TACProgram`, `TACGenerator` (AST → TAC), `TACInterpreter` (runs TAC), `format_tac`, `format_quads`, `format_layout` |
| `src/runtime.py` | value semantics | `binop` (C-style integer division), `convert` (casts), `fmt` (printing), `InputSource` (iqra) |
| `tests/programs/practice/p5_tac.nur` | every construct | |
| `tests/programs/practice/p5_quads.nur` | the textbook quadruple example | |

### How the generator works (follow the code)
```
generate(program)
  main code:  every top-level statement → s_<Kind>() ; then "halt"
  functions:  function(fd) → new TACFunction, params, body, "return"
  s_<Kind>  (statements)     emit instructions, using labels for control flow
  e_<Kind>  (expressions)    emit instructions and RETURN THE ADDRESS of the value
                             (a constant, a variable name, or a new temp)
  jump(B, true, false)       conditions → jumps (short-circuit wa/aw, laysa swaps labels)
```

### Quick revision ⚡
- **Quadruple** = (op, arg1, arg2, result). **Triple** = no result field; results are referred to by position. **Indirect triples** = a list of pointers to triples. We use quadruples, so instructions can move without renumbering.
- **Declarations:** widths adad 4, ashri 8, harf 1, mantiqi 1, nass 8. Each name gets an **offset** (storage layout).
- **Arrays:** the address of `a[i]` = base + `i × width` → TAC `t = i * 4; x = a[t]`.
- **Conditions are jumping code:** `if a < b` → `ifFalse a < b goto Lelse`. With `wa`, the right side is skipped when the left is false (**short-circuit**). `laysa` just swaps the true and false labels.
- **Loops:** `while` = `Lbegin: ifFalse cond goto Lend; body; goto Lbegin; Lend:`. **do-while** tests at the end. **for** has a separate `Lcont` for `istamir`.
- **Switch:** tests first (`if t == 1 goto L1 …`), then the case bodies in order (fall-through). `qif` = `goto Lend`.
- **Calls:** evaluate all arguments, then `param` each, then `t = call f, n`. Overloads get different labels (`jama_adad_adad`).
- **Checking:** the TAC interpreter runs the TAC, and its output must equal the VM's (`--compare`).

### How to test Phase 5
```bash
python3 src/main.py tests/programs/practice/p5_tac.nur --tac --stop-after tac
python3 src/main.py tests/programs/practice/p5_quads.nur --quads --stop-after tac
python3 src/main.py tests/programs/practice/p5_tac.nur --compare
python3 -m unittest tests.test_backend.TestTAC -v
```
Check in the `--tac` output (all shown in [phase5_tac.md §4](phase5_tac.md)):
- line 3 `t1 = (ashri) a`: the implicit conversion inserted by Phase 4
- lines 13–14: two `ifFalse` for `a > b wa b > 0` (short-circuit)
- lines 21–23: switch tests, then `goto L7` (default)
- line 44 `if b < 5 goto L13`: the do-while jumps back when the condition is TRUE
- `--compare` prints `outputs identical: YES`

### Try it yourself
| Change in p5_tac.nur | What changes in the TAC |
|---|---|
| `a > b wa b > 0` → `a > b aw b > 0` | the first test becomes `if a > b goto …` (jump to "true") |
| `arr[1] = …` → `arr[a - 4] = …` | a multiply by 4 appears (variable index) |
| remove `qif;` after `hala 1:` | that `goto L4` disappears (fall-through) |
| `ashri f = a * 2.5;` → `adad f = a * 2;` | no `(ashri)` conversion any more |

### Viva questions (Phase 5)
1. **What is three-address code? Why use it?** At most one operator per instruction. It is machine-independent, easy to optimize, and splits the translation into two smaller steps.
2. **Quadruples vs triples vs indirect triples?** See above. We chose quadruples because the optimizer moves instructions.
3. **How do you translate `a[i] = x`?** `t = i * width ; a[t] = x`.
4. **What is jumping code / short-circuit evaluation?** A condition becomes jumps to true/false labels. With `wa`, the right operand isn't evaluated if the left is false.
5. **Translate `while (i < n) i += 1;`** → `L1: ifFalse i < n goto L2 ; i = i + 1 ; goto L1 ; L2:`
6. **How is `switch` translated? How does fall-through work?** Tests first, then the bodies placed one after another. Without `qif`, execution continues into the next body.
7. **What is the calling sequence?** Evaluate the arguments, `param` each, `call f, n`. The callee gets a new frame and `return` gives the value back.
8. **How do you know your TAC is correct?** We execute it with the TAC interpreter. 109 tests compare its output with the expected output and with the VM.

---

## Phase 6 — Code Optimization

### What it is
Rewrite the TAC so the program does **less work** while printing **exactly the same output**.
```
adad a = 4; adad b = a * 2; ... itba(e)      ⟶      print 8        (everything computed at compile time)
```

### Files and what each one does
| File | Role | Key parts |
|---|---|---|
| `src/optimizer.py` | **All machine-independent optimizations** | `build_blocks()`, `format_cfg()`, `cfg_dot()`, `BlockDAG`, class `Optimizer`: `constant_propagation`, `copy_propagation`, `common_subexpressions` (block DAG), `global_cse`, `algebraic_simplification`, `cleanup_control_flow`, `dead_code_elimination` (+ `liveness`), `dominators`, `natural_loops`, `loop_invariant_code_motion`, `side_effects` (MOD/REF); `format_report()` |
| `src/codegen.py` → `peephole()` | machine-dependent optimization (on target code) | see Phase 7 |
| `tests/programs/practice/p6_optimize.nur` | every technique has something to do | |

### Quick revision ⚡
- **Basic block:** a straight-line sequence with one entry and one exit. **Leaders:** the first instruction, every label, every instruction after a jump.
- **CFG:** blocks + edges (jump target, fall-through). Used by every global analysis.
- **Data flow (iterative):** `IN[B] = meet(OUT[preds])`, `OUT[B] = transfer(IN[B])`, repeat until stable.

| Optimization | Idea | Analysis |
|---|---|---|
| constant propagation / folding | `x = 4; y = x * 2` → `y = 8` | forward, "constant on every path" |
| copy propagation | after `x = y`, use y | forward, available copies (∩) |
| CSE | `x*y` computed twice → reuse | block DAG (local), available expressions (global) |
| algebraic simplification | `x+0`, `x*1`, `x*0` | none |
| strength reduction | `x*2` → `x+x` | none |
| dead code elimination | delete assignments never used | backward liveness (∪) |
| unreachable code | delete blocks with no path from the entry | CFG reachability |
| loop-invariant code motion | move `t = x - y` out of the loop | dominators → back edges → natural loops |
| machine-dependent (peephole) | `MUL #4` → `SHL #2`, `ADD #1` → `INC` | pattern window on target code |

- **Safety:** never fold a division by zero, never delete print/read/call/array stores, and a call only invalidates what the callee may change (**MOD/REF**).
- **Proof that it's correct:** the original and optimized TAC are both run, and the outputs must be identical.

### How to test Phase 6
```bash
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --opt-report
python3 src/main.py tests/programs/practice/p6_optimize.nur --cfg --stop-after opt
python3 src/main.py tests/programs/practice/p6_optimize.nur --block-dags --stop-after opt
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --O0          # compare: no optimization
python3 -m unittest tests.test_backend.TestOptimizer -v
```
Check in `--opt-report`:
```
Static size: 41 → 27 instructions (14 removed, 34.1% smaller)
Executed instructions (one run): 64 → 48 (16 fewer); program output identical: yes
```
and every technique appears in "Changes per technique" with its before → after lines.
The natural loop is found (`header B2, back edge B3 → B2`), and `t4 = x - y` is moved out of it.

### Try it yourself
| Change in p6_optimize.nur | Expected in the report |
|---|---|
| `adad a = 4;` → `adad a; iqra(a);` (input `"4 6 3"`) | constant propagation/folding disappear (a is no longer known at compile time); copy propagation and algebraic simplification do the work instead |
| inside the loop: `(x - y)` → `(x - i)` | no loop-invariant code motion (i changes in the loop) |
| `idha (a > 10)` → `idha (a > 1)` | the branch is still folded, but now "never printed" IS printed |
| run with `--O0 --compare` | more instructions executed, same output |

### Viva questions (Phase 6)
1. **What is a basic block? How do you find leaders?** See above (first instruction, labels, after jumps).
2. **What is a CFG? Why do you need it?** It shows which blocks can follow which. Global optimizations must consider every path.
3. **Explain constant propagation with data flow. What is the meet?** Forward. x is a constant only if it is the same constant on **all** incoming paths, otherwise NAC.
4. **Explain liveness. Why is it backward?** A variable is live if a later instruction may read it. Information flows from uses back to definitions. Dead = assigned but never read → delete.
5. **How does a DAG find common subexpressions?** Before creating a node (op, left, right), look it up. If it already exists, the value was already computed.
6. **What is a natural loop? How do you find loops?** Compute dominators. An edge B → H where H dominates B is a back edge. The loop = H + the blocks that reach B without passing H.
7. **When is it safe to move code out of a loop?** The operands are not changed in the loop, the value is defined once, and the instruction has no side effects and can't fail.
8. **Machine-independent vs machine-dependent optimization?** The first works on TAC for any machine. The second (peephole) uses knowledge of the target's instructions and costs.
9. **How do you know the optimizer didn't break the program?** Both versions are executed on every test program (and 40 random programs), and the outputs must be identical.

---

## Phase 7 — Target Code Generation

### What it is
Optimized TAC → instructions for a **register machine** we designed (the NVM), plus
a **simulator** that runs it.
```
x = a + t1          ⟶     LD   R0, a          [2]
                          ADD  R0, R0, R1     [1]     (t1 already in R1)
```

### Files and what each one does
| File | Role | Key parts |
|---|---|---|
| `src/codegen.py` | **Code generator** | operand classes (`Reg`, `Imm`, `Mem`, `Idx`, `Lab`), `MInstr.cost()`, `CodeGenerator` (register + address descriptors, `get_reg`, `load`, `define`, `block`, `instruction`, `terminator`), `peephole()`, `heuristic_order()`, `dag_block_to_tac()`, `dag_codegen_report()` |
| `src/vm.py` | **The machine** | registers, global memory + one frame per call, `PARAM/CALL/RET`, counts steps and cost |
| `tests/programs/practice/p7_codegen.nur` | registers, SHL, INC | |

### Quick revision ⚡
- **Instruction set:** load/store machine. `LD/ST`, `LDX/STX` (arrays), `ADD…`, `FADD…`, `CAT`, `SLT…`, `BLT…`, `PARAM/CALL/RET`, `PRINT/READ`, `HALT`.
- **Cost = 1 + 1 per memory/immediate/indexed/label operand.** Registers are free, so keeping values in registers saves cost.
- **Instruction selection:** constants become immediates (`ADD R0, R0, #5`); `if a < b goto L` becomes **one** `BLT`; `ifFalse` uses the negated relation; a copy `x = y` needs **no** instruction.
- **getReg:** already in a register → use it; else a free register; else one whose values are safe (in memory or dead); else **spill**.
- **Descriptors:** the register descriptor says what each register holds; the address descriptor says where each value is.
- **Temporaries** stay in registers (never stored unless live across blocks). Dirty user variables are stored at block ends. Values still needed are saved before calls.
- **Peephole:** redundant load/store, `MUL #2^k → SHL`, `ADD #1 → INC`, jump-to-jump, unreachable code.
- **DAG-based code generation:** build the block's DAG, order the nodes with the heuristic node listing, then generate code. Don't overwrite a value that is still needed (use a fresh temporary).

### How to test Phase 7
```bash
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --asm
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --codegen-report
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --dag-codegen
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --trace-vm
python3 src/main.py tests/programs/algorithms.nur --regs 2 --compare
python3 -m unittest tests.test_backend -v
```
Check: `--asm` ends with `; 34 instructions, total static cost 58`. The report shows
`t1 → R0, t2 → R2, t3 → R1, t5 → R0` and two peephole changes (`SHL`, `INC`). The program prints `18 19`.

### Try it yourself
| Change | Expected |
|---|---|
| `--regs 2` | more loads and stores (spills), higher cost, same output |
| `--no-peephole` | `MUL R0, R0, #4` and `ADD R1, R1, #1` stay; cost 59 instead of 58 |
| `--O0 --asm` on p6_optimize.nur | much longer target code than with optimization |
| `--input "5"` on runtime_error.nur | `[Runtime Error] array index 5 is out of bounds for 'arr' (size 3)` |

### Viva questions (Phase 7)
1. **Describe your target machine.** k general registers + RV, load/store architecture, the addressing modes, a stack of frames for calls. It runs on our simulator (vm.py).
2. **How do you compute instruction cost? Give examples.** 1 + extra for memory/immediate/indexed/label operands: `LD R0, x` = 2, `ADD R0, R0, R1` = 1.
3. **What is instruction selection? Example?** Choosing target instructions for TAC patterns: `if a < b goto L` → `BLT Ra, Rb, L`; a constant becomes an immediate.
4. **How does your register allocator work?** getReg with register and address descriptors per basic block; liveness decides what can be dropped; spill when needed.
5. **What happens to temporaries?** They get registers and are never stored to memory unless they are live after the block.
6. **What do you do at a function call?** Store values still needed (caller-saved), `PARAM`s, `CALL`; registers are invalid afterwards; the result comes from `RV`.
7. **What is peephole optimization? Examples from your output?** Pattern replacement on a small window: `MUL R0, R0, #4 → SHL R0, R0, #2`, `ADD R1, R1, #1 → INC R1`.
8. **What is DAG-based code generation and why reorder?** Generating from the block's DAG in a good node order can reduce registers and loads. We must not overwrite a variable whose old value is still needed.
9. **How do you show the target code really works?** The VM executes it, and the tests compare its output with the TAC interpreter for every program with 2/3/4/8 registers, with and without peephole.
