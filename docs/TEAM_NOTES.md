# Nur Compiler: Team Notes

> **For all three of us.** Read these notes **in order, from top to bottom**. They tell
> one story: a small program enters the compiler as plain text, and each chapter
> picks it up where the previous chapter stopped, until it finally runs and prints
> its answer. Every output shown here is **real**: you can reproduce it with the
> command next to it.
>
> 🔵 Member 1 = Phases 1–3 · 🟢 Member 2 = Phases 4–5 · 🟠 Member 3 = Phases 6–7
> (who is who: see [TEAM.md](TEAM.md)). **Everyone reads everything.** The viva can
> ask any of us about any phase.

---

## Contents
0. [The big picture](#0-the-big-picture)
1. 🔵 [Designing the language (Phase 1)](#1--designing-the-language-phase-1)
2. 🔵 [Lexer: characters → tokens (Phase 2)](#2--lexer-characters--tokens-phase-2)
3. 🔵 [Parser: tokens → tree (Phase 3)](#3--parser-tokens--tree-phase-3)
   — 🔁 [Hand-off 1 → 2](#-hand-off-member-1--member-2)
4. 🟢 [Semantic analysis: does it make sense? (Phase 4)](#4--semantic-analysis-does-it-make-sense-phase-4)
5. 🟢 [Three-address code (Phase 5)](#5--three-address-code-phase-5)
   — 🔁 [Hand-off 2 → 3](#-hand-off-member-2--member-3)
6. 🟠 [Optimization (Phase 6)](#6--optimization-phase-6)
7. 🟠 [Target code and the virtual machine (Phase 7)](#7--target-code-and-the-virtual-machine-phase-7)
8. [Putting it all together](#8-putting-it-all-together)
9. [How the code is organized](#9-how-the-code-is-organized)
10. [How we study as a team](#10-how-we-study-as-a-team)
11. [Glossary](#11-glossary)

---

## 0. The big picture

A **compiler** is a translator. It takes a program written in a language people can read
(our language, **Nur**) and turns it into instructions a machine can execute. It
can't do this in one jump, so it works in **phases**, like an assembly line. Each phase
does one job and hands its result to the next:

```
  program text
      │  🔵 Phase 2  Lexer          "split into words"              → tokens
      │  🔵 Phase 3  Parser         "check the grammar, build a tree" → AST
      │  🟢 Phase 4  Semantic       "check the meaning"              → AST + types + symbol table
      │  🟢 Phase 5  TAC generator  "rewrite as simple steps"        → three-address code
      │  🟠 Phase 6  Optimizer      "remove wasted work"             → better three-address code
      │  🟠 Phase 7  Code generator "machine instructions"           → target code
      ▼
  our virtual machine runs it → the program's output

  (🔵 Phase 1 is the DESIGN, not code: the rules and the grammar everything else follows.)
```

There are two halves:
- **Analysis (front end, Phases 2–4):** understand the program and find every mistake.
- **Synthesis (back end, Phases 5–7):** produce good code for the machine.

### Our running example
We follow this one program through the whole compiler
([tests/programs/practice/notes_example.nur](../tests/programs/practice/notes_example.nur)):

```
bidaya Misal {
    dalla adad murabba(adad n) {       ## a function: the square of n
        arji n * n;
    }

    adad a;
    iqra(a);                           ## read a number from the user
    adad b = a * 2 + murabba(3);
    idha (b > 10) {
        itba("bara: ", b);             ## "big"
    } illa {
        itba("chhota");                ## "small"
    }
} nihaya
```
If the user types **4**: `b = 4 × 2 + 3² = 8 + 9 = 17`, which is more than 10, so it prints **`bara: 17`**.
Keep that number in mind: at the very end, the machine must print exactly this.

Run the whole journey yourself:
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --input 4
```

---

## 1. 🔵 Designing the language (Phase 1)

**Before** any code is written, we must decide what Nur looks like. That is Phase 1, and
its results are two documents that every later phase obeys:

| Document | What it decides |
|---|---|
| [language_spec.md](language_spec.md) | The words: 27 keywords (`idha` = if, `talama` = while, `dalla` = function…), 5 types (`adad` int, `ashri` float, `harf` char, `nass` string, `mantiqi` bool), operators, the syntax of every statement, the error list |
| [phase1_grammar.md](phase1_grammar.md) | The **grammar** in BNF: the exact rules for a valid program |

A grammar rule looks like this:
```
<if-stmt> ::= idha ( <expr> ) <block> <else-part>
```
which reads: "an if-statement is the word `idha`, then `(`, an expression, `)`, a block, and an optional else part".

**Three design ideas everyone must know:**
1. **Precedence lives in the grammar's levels.** `*` is defined at a *deeper* level than `+`, so in `a * 2 + murabba(3)` the multiplication groups first. Nobody "checks" precedence later: the grammar shape forces it.
2. **No dangling-else.** Nur **requires** braces `{ }` after `idha` and `illa`, so it's always clear which `idha` an `illa` belongs to.
3. **Chomsky type:** tokens are **regular** (Type 3, recognized by finite automata). The syntax is **context-free** (Type 2, it needs a stack for nested brackets). Rules like "declare before use" are **context-sensitive**, so they are checked later, in Phase 4, not by the grammar.

➡️ **Connection:** the token list from the spec tells the **lexer** what words exist. The
grammar tells the **parser** what order they may come in.

---

## 2. 🔵 Lexer: characters → tokens (Phase 2)

**Input:** the program as one long string of characters.
**Output:** a list of **tokens**, the "words" of the program.

The lexer reads one character at a time and groups characters into meaningful pieces.
Line 9 of our example, `adad b = a * 2 + murabba(3);`, becomes:

```
   #  LINE:COL  CATEGORY    TOKEN           LEXEME
  26  9:5       KEYWORD     ADAD            'adad'
  27  9:10      IDENTIFIER  IDENTIFIER      'b'
  28  9:12      OPERATOR    ASSIGN          '='
  29  9:14      IDENTIFIER  IDENTIFIER      'a'
  30  9:16      OPERATOR    STAR            '*'
  31  9:18      LITERAL     INT_LIT         '2'        (value 2)
  32  9:20      OPERATOR    PLUS            '+'
  33  9:22      IDENTIFIER  IDENTIFIER      'murabba'
  34  9:29      DELIMITER   LPAREN          '('
  35  9:30      LITERAL     INT_LIT         '3'        (value 3)
  36  9:31      DELIMITER   RPAREN          ')'
  37  9:32      DELIMITER   SEMI            ';'
```
The whole program becomes **63 tokens**. Comments (`## …`) and spaces disappear.

**How it decides (one finite automaton per token kind):**
- It starts with a **letter**, so it reads the whole word (`adad`), then looks it up in the **keyword table**. Found → keyword. Not found (`murabba`) → identifier.
- It starts with a **digit**: the number automaton reads `2`. A `.` would continue it as a float like `2.5`.
- It's a symbol: it tries **two characters first** (`>=`, `+=`), then one (`>`, `+`). This is the **longest-match** rule.
- **Input buffering:** the text is read in two halves, each ending with a sentinel character, so the lexer checks for "end of buffer" with one test per character.

**Errors it catches:** characters that aren't part of Nur, broken numbers, unclosed strings…
```
adad b = a @ 2 + murabba(3);
[Lexical Error] line 9, col 16: invalid character '@' (this character is not part of Nur)
```
The lexer does **not** check order: `= adad 5 b ;` is made of valid tokens. Order is Phase 3's job.

📁 Code: [src/lexer.py](../src/lexer.py), [src/tokens.py](../src/tokens.py) · 📖 Details: [phase2_lexer.md](phase2_lexer.md)
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --tokens --stop-after lex
```

➡️ **Connection:** the token list goes to the parser. Every token remembers its
line and column, so every later error message can point to the exact spot.

---

## 3. 🔵 Parser: tokens → tree (Phase 3)

**Input:** the 63 tokens.
**Output:** an **Abstract Syntax Tree (AST)**: the structure of the program.

The parser checks that the tokens follow the grammar and builds a tree. Our example as a
**binary AST** (the style from our lectures, where every node has at most 2 children):

```
                     bidaya Misal
                          |
                         SEQ ─────────────────────────────┐
                          |                               |
                dalla adad murabba                       SEQ ──────────┐
                  /            \                          |            |
              adad n          arji                     adad a         SEQ ──────────────┐
                                |                                     |                 |
                                *                                   iqra a             SEQ
                               / \                                                   /     \
                              n   n                                                 =        IF
                                                                                  /   \     /    \
                                                                             adad b    +   >      ELSE
                                                                                      / \  / \    /    \
                                                                                     *  CALL b 10 itba  itba
                                                                                    / \  murabba   ...   ...
                                                                                   a   2    |
                                                                                            3
```
Look at `b = a * 2 + murabba(3)`: `*` sits **below** `+`, so it is done first. That's the
precedence from Phase 1's grammar, now visible as the tree's shape.

**How the parser works: recursive descent.** Each grammar rule is one Python function
(`parse_if_stmt()`, `parse_add_expr()`, …). It looks at the **current token** to decide what to do:
`idha` means an if-statement, a type word means a declaration. To make this possible, the
grammar was rewritten (**left recursion removed**, **left factoring**) into an **LL(1)**
grammar. Our tool computed its whole parsing table and found **0 conflicts**.

**Two trees, don't mix them up:**
| | Parse tree | AST |
|---|---|---|
| contains | every grammar symbol (`expr`, `add_expr'`, `;`, `(`, `ε`…) | only what matters (operators, names, statements) |
| shape | n-ary, very large (59 nodes just for `id1 = id2 + id3 * 60;`) | compact; binary in our `--ast-binary` view |
| used for | theory, lecture exercises | everything after Phase 3 |

**The theory part** (very likely in the viva): FIRST/FOLLOW sets, the LL(1) table, and
bottom-up parsing (shift-reduce, LR(0), SLR, CLR, LALR tables). It's all **computed** by
`theory/run_demos.py` into `theory/output/`.

**Errors it catches,** and it keeps going after each one:
```
adad b = a * 2 + murabba(3)          ← semicolon forgotten
[Syntax Error] line 9, col 32: missing ';' after ')'
```

📁 Code: [src/parser.py](../src/parser.py), [src/ast_nodes.py](../src/ast_nodes.py), [src/binary_ast.py](../src/binary_ast.py), [src/grammar_tools.py](../src/grammar_tools.py) · 📖 [phase3_parser.md](phase3_parser.md)
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --ast-binary --stop-after parse
```

### 🔁 Hand-off: Member 1 → Member 2
At this point we **know the program is shaped correctly**. Member 1 hands over the
**AST**: a `Program` node containing a `FunctionDef` (murabba), two `Declaration`s, an
`Input` and an `IfStmt`. Every node carries its line and column.
**What is NOT known yet:** whether the names exist and whether the types make sense.

---

## 4. 🟢 Semantic analysis: does it make sense? (Phase 4)

**Input:** the AST.
**Output:** the **same AST, annotated** (every expression now knows its type), plus a **symbol table**.

A program can be grammatically perfect and still meaningless: `adad b = "do";` puts text
into a number. Phase 4 walks the tree and checks the **meaning**.

**Step 1: the symbol table.** Every declaration is recorded, scope by scope:
```
NAME     KIND       TYPE         SCOPE                   LEVEL  DECLARED
murabba  function   adad (adad)  global                  0      3:5
a        variable   adad         global                  0      7:10
b        variable   adad         global                  0      9:10
n        parameter  adad         function murabba(adad)  1      3:24
```
Scopes form a **stack**: a function or a `{ }` block opens a new level. To find a name, we
look in the current scope first, then outward. That's how an inner variable can
**shadow** an outer one with the same name.

**Step 2: types flow up the tree.** For `b = a * 2 + murabba(3)`:
```
a : adad,  2 : adad           →  a * 2 : adad
murabba(3) : adad             ←  the call matches murabba(adad), which returns adad
adad + adad                   →  adad
b is adad, value is adad      →  OK ✔
b > 10                        →  mantiqi (boolean), so it is a valid condition for idha ✔
```
In theory language: an expression's **type** is a **synthesized attribute** (computed from
the children). The **current scope** and the **function's return type** are **inherited
attributes** (passed down from above or from the left). This is exactly the SDD/SDT
material from Lecture 9, and `theory/sdd_demo.py` shows the teacher's own examples
(`3 * 5 + 4` giving `L.val = 19`, `T'.inh`/`T'.syn`, `D → T L`).

**Other jobs of this phase:**
- **Conversions:** an `adad` used where an `ashri` is needed is automatically widened. The compiler inserts a hidden cast node.
- **Overloading:** two functions may share a name (`jama(adad, adad)` and `jama(ashri, ashri)`). The call picks the best match.
- **DAG:** an AST where repeated subexpressions are shared, e.g. `(b - c)` used twice → one node.

**Errors it catches** (and only one message per mistake):
```
adad b = "do" + murabba(3, 1);
[Semantic Error] line 9, col 21: 'murabba(adad)' expects 1 argument(s) but got 2
```
This line has two problems, but we see only one message. Once the call fails, its type
becomes a special **error type** that stays silent, so one mistake never causes a flood
of follow-up errors.

📁 Code: [src/semantic.py](../src/semantic.py), [src/symbol_table.py](../src/symbol_table.py), [src/nur_types.py](../src/nur_types.py), [src/dag.py](../src/dag.py) · 📖 [phase4_semantic.md](phase4_semantic.md)
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --symbols --typed-ast --stop-after semantic
```

➡️ **Connection:** after Phase 4 the program is **guaranteed correct**: no more compile
errors can happen. From here on, the compiler only **translates** and **improves**.

---

## 5. 🟢 Three-address code (Phase 5)

**Input:** the annotated AST.
**Output:** **three-address code (TAC)**, a flat list of simple instructions.

A tree is hard to execute directly. TAC flattens it: each instruction does **one**
operation, and intermediate results go into temporaries `t1, t2, …`. Our example:

```
main:
    1:  a = 0                          ← "adad a;" gives the default value 0
    2:  read a                         ← iqra(a)
    3:  t1 = a * 2                     ← the tree's  *  node
    4:  param 3                        ← call murabba(3): pass the argument…
    5:  t2 = call murabba_adad, 1      ← …call with 1 argument, result in t2
    6:  b = t1 + t2                    ← the tree's  +  node
    7:  ifFalse b > 10 goto L1         ← idha (b > 10): if NOT true, jump to the else part
    8:  print "bara: "
    9:  print b
   10:  println
   11:  goto L2                        ← skip the else part
L1:
   12:  print "chhota"
   13:  println
L2:
   14:  halt

func murabba_adad(n):
    1:  t3 = n * n
    2:  return t3
```
Compare with the tree in Chapter 3: the `*` node became line 3, the `+` node line 6.
The tree is read **bottom-up**, children before parents.

**The key ideas:**
- **Control flow becomes jumps.** An `idha … illa` becomes `ifFalse … goto L1` + `goto L2` + labels. Loops become a label at the top and a jump back.
- **Short-circuit:** in `x > 0 wa y > 0` (wa = and), if the first part is false the second part is **never computed**. This falls out of the jumps naturally.
- **Function calls:** evaluate the arguments, `param` each one, then `call`. The function name includes its parameter types (`murabba_adad`), which keeps overloads apart.
- **Arrays:** `arr[i]` becomes `t = i * 4; x = arr[t]`. Each `adad` takes 4 bytes, so the index is turned into a byte offset.
- **Storage layout:** every variable gets a width (adad 4, ashri 8…) and an offset in memory.
- Instructions are stored as **quadruples** (op, arg1, arg2, result): `(*, a, 2, t1)`.

**Why TAC at all?** It doesn't depend on any real machine, and its simple shape is
perfect for the optimizer to analyse.

📁 Code: [src/tac.py](../src/tac.py) (it also contains a **TAC interpreter** that can run this code directly) · 📖 [phase5_tac.md](phase5_tac.md)
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --tac --stop-after tac
```

### 🔁 Hand-off: Member 2 → Member 3
Member 2 hands over the **TAC program**: one list of instructions for `main` and one for each
function, plus the set of global variable names. Because the TAC interpreter can run it,
we already know this code prints `bara: 17` for input 4. **Member 3's job:** make it
better (Phase 6), then turn it into real machine instructions (Phase 7), **without ever
changing what it prints.**

---

## 6. 🟠 Optimization (Phase 6)

**Input:** TAC.
**Output:** TAC that does **less work** but prints **exactly the same thing**.

**Step 1: cut the code into basic blocks** (straight pieces with no jumps in the middle)
and connect them into a **control-flow graph (CFG)**. For our example:
```
B1: read a … ifFalse b > 10 goto L1   ──┬──▶ B2: print "bara: " … goto L2 ──┐
                                        └──▶ B3: L1: print "chhota" ────────┴──▶ B4: L2: halt
```

**Step 2: analyse and improve.** For our small example, the optimizer made 2 changes:
```
[strength reduction]      t1 = a * 2   →  t1 = a + a          (adding is cheaper than multiplying)
[dead code elimination]   a = 0        →  removed             (the 0 is never used: "read a" overwrites it)
```
How does it *know* `a = 0` is useless? **Liveness analysis:** reading backwards from the end,
the next thing that happens to `a` is `read a`, which overwrites it. So the value 0 is never
read, the assignment is "dead" and is deleted.

Our example is small. [practice/p6_optimize.nur](../tests/programs/practice/p6_optimize.nur) shows **every** technique:

| Technique | What it does |
|---|---|
| constant propagation + folding | `a = 4; b = a * 2` → the compiler computes `b = 8` itself |
| copy propagation | after `x = y`, uses of x read y directly |
| common subexpression elimination | `x * y` computed twice → computed once (the **DAG** idea again, now on TAC) |
| algebraic simplification | `y + 0` → `y`, `y * 1` → `y` |
| dead code elimination | delete assignments nobody reads |
| unreachable code elimination | `idha (4 > 10) {…}` can never run → deleted |
| loop-invariant code motion | a calculation giving the same value every iteration is moved **before** the loop |

The global techniques use **data-flow analysis** on the CFG: information flows along
the edges and is repeated until nothing changes. Loops are found with **dominators** and
**back edges**.

**How do we know the optimizer didn't break anything?** The original TAC and the optimized TAC
are both executed, and the report checks `program output identical: yes`.

📁 Code: [src/optimizer.py](../src/optimizer.py) · 📖 [phase6_optimization.md](phase6_optimization.md)
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --input 4 --opt-report --no-run
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --opt-report
```

➡️ **Connection:** the optimized TAC still has unlimited variables and temporaries.
A real machine has only a few **registers**, which is the problem Phase 7 solves.

---

## 7. 🟠 Target code and the virtual machine (Phase 7)

**Input:** optimized TAC.
**Output:** **machine instructions** for our own processor design (the **NVM**), which our
**virtual machine** then runs.

**Our machine:** 4 registers `R0–R3` (fast storage inside the processor) plus `RV` for function
results. Arithmetic works **only on registers**: `LD` brings a value from memory into a
register, and `ST` puts it back. Every instruction has a **cost**: 1, plus 1 for each
memory/constant/label operand. Registers are free.

Our example, line by line (the cost is in brackets):
```
main:
        READ  a, adad              [2]   ; read a
        LD    R0, a                [2]   ; bring a into register R0
        ADD   R0, R0, R0           [1]   ; t1 = a + a           (t1 now lives in R0)
        PARAM #3                   [2]   ; param 3
        ST    t1, R0               [2]   ; save t1 BEFORE the call ← !
        CALL  murabba_adad, #1     [2]   ; the function may overwrite every register
        LD    R0, RV               [1]   ; t2 = the returned value
        LD    R1, t1               [2]   ; get t1 back
        ADD   R1, R1, R0           [1]   ; b = t1 + t2
        ST    b, R1                [2]   ; store b (end of the block)
        BLE   R1, #10, L1          [3]   ; ifFalse b > 10 goto L1  →  "branch if b <= 10"
        PRINT #"bara: "            [2]
        LD    R0, b                [2]
        PRINT R0                   [1]
        PRINTLN                    [1]
        BR    L2                   [2]
L1:
        PRINT #"chhota"            [2]
        PRINTLN                    [1]
L2:
        HALT                       [1]

murabba_adad:        ; params: n
        LD    R0, n                [2]
        MUL   R0, R0, R0           [1]   ; t3 = n * n
        RET   R0                   [1]   ; return t3 (the caller finds it in RV)
```

**What to notice (likely viva questions):**
- **Instruction selection:** `ifFalse b > 10` became **one** instruction, `BLE` ("branch if ≤"). The condition was flipped, because "not greater" means "less or equal".
- **Register allocation:** the code generator tracks *which register holds which value* (register and address descriptors) and only loads a value if it isn't already in a register. `t1`, `t2`, `t3` got registers and never needed their own memory, **except** `t1`, which had to be saved because a **call** came in between and the called function may overwrite every register.
- **Peephole optimization** (machine-dependent) improves the final instructions, e.g. `MUL R0, R0, #4` → `SHL R0, R0, #2` (shift instead of multiply), `ADD R1, R1, #1` → `INC R1`. Our small example didn't need any.
- **DAG-based code generation:** `--dag-codegen` reorders a block's calculations using its DAG and compares the cost.

**The virtual machine** ([src/vm.py](../src/vm.py)) executes these instructions. It has registers,
memory, a new **frame** for every function call (which is what makes recursion work) and
input/output. With input 4:

```
PROGRAM OUTPUT
bara: 17

[VM: 20 instructions executed, total cost 33]
```
**`bara: 17`**: exactly what we predicted in Chapter 0. 🎉

📁 Code: [src/codegen.py](../src/codegen.py), [src/vm.py](../src/vm.py) · 📖 [phase7_codegen.md](phase7_codegen.md)
```bash
python3 src/main.py tests/programs/practice/notes_example.nur --input 4 --asm --codegen-report
python3 src/main.py tests/programs/practice/notes_example.nur --input 4 --trace-vm
```

---

## 8. Putting it all together

### The whole journey of `adad b = a * 2 + murabba(3);`

| Phase | Owner | What this line has become |
|---|---|---|
| 1. Design | 🔵 | the rules: `<declarator> ::= IDENTIFIER = <expr>`, and `*` is deeper than `+` |
| 2. Lexer | 🔵 | `ADAD  IDENTIFIER(b)  ASSIGN  IDENTIFIER(a)  STAR  INT_LIT(2)  PLUS  IDENTIFIER(murabba)  LPAREN  INT_LIT(3)  RPAREN  SEMI` |
| 3. Parser | 🔵 | the tree `=(adad b, +(*(a, 2), CALL murabba(3)))` |
| 4. Semantic | 🟢 | `b : adad` in the symbol table; every node typed `adad`; the call matched `murabba(adad)` |
| 5. TAC | 🟢 | `t1 = a * 2` · `param 3` · `t2 = call murabba_adad, 1` · `b = t1 + t2` |
| 6. Optimizer | 🟠 | `t1 = a + a` (strength reduction) |
| 7. Target code | 🟠 | `LD R0, a` · `ADD R0, R0, R0` · `PARAM #3` · `ST t1, R0` · `CALL …` · `LD R0, RV` · `LD R1, t1` · `ADD R1, R1, R0` · `ST b, R1` |
| run | | `b` holds 17 |

### Each phase catches its own kind of mistake, and stops the line
| Mistake in line 9 | Caught by | Message |
|---|---|---|
| `a @ 2` | 🔵 Phase 2 | `invalid character '@'` |
| missing `;` | 🔵 Phase 3 | `missing ';' after ')'` |
| `murabba(3, 1)` | 🟢 Phase 4 | `'murabba(adad)' expects 1 argument(s) but got 2` |
| `b / (a - 4)` with input 4 | the VM, while running | `[Runtime Error] division by zero` |

If a phase finds errors, the compiler **stops there**: there is no point generating code
for a broken program. Errors found while the program **runs** (division by zero, a bad
array index) can only be found by the machine, because they depend on the input.

### The proof that the whole chain is correct
```bash
python3 src/main.py tests/programs/algorithms.nur --compare
```
This runs the program **three times**: as TAC (end of 🟢), as optimized TAC (🟠 Phase 6) and as
machine code on the VM (🟠 Phase 7). If any phase had a bug, the outputs would differ.
It prints `outputs identical: YES`. Our **109 automatic tests** do the same for every
sample program and 40 random ones:
```bash
python3 -m unittest discover -s tests -v
```

---

## 9. How the code is organized

`src/main.py` runs the phases in order. Each phase is a class that receives the previous
phase's result:

```
main.py
  Lexer(source).tokenize()            → list of Token            🔵 lexer.py
  Parser(tokens).parse()              → Program (AST)            🔵 parser.py
  SemanticAnalyzer().analyze(program) → typed AST + SymbolTable  🟢 semantic.py
  TACGenerator().generate(program)    → TACProgram               🟢 tac.py
  Optimizer(tac).run()                → optimized TACProgram     🟠 optimizer.py
  CodeGenerator(tac).generate()       → MProgram (+ peephole)    🟠 codegen.py
  VM(mprogram).run()                  → output                   🟠 vm.py
```
The **data structures passed between phases** are the "contracts" between us:

| Structure | Made by | Used by | Defined in |
|---|---|---|---|
| `Token` (type, lexeme, value, line, col) | 🔵 lexer | 🔵 parser | `tokens.py` |
| AST nodes (`Program`, `IfStmt`, `Binary`…) | 🔵 parser | 🟢 semantic, TAC | `ast_nodes.py` |
| `.ty`, `.symbol`, implicit `Cast` on AST nodes | 🟢 semantic | 🟢 TAC | `semantic.py` |
| `Instr` quadruples in a `TACProgram` | 🟢 TAC | 🟠 optimizer, code gen | `tac.py` |
| `MInstr` in an `MProgram` | 🟠 code gen | 🟠 VM | `codegen.py` |

Shared helpers: `errors.py` (collects all error messages) and `runtime.py` (how values
behave: integer division, conversions, printing). Both the TAC interpreter and the VM
use `runtime.py`, so they always compute the same results.

---

## 10. How we study as a team

1. **Everyone runs the example first:** `python3 src/main.py tests/programs/practice/notes_example.nur --input 4` and the 109 tests.
2. **Each owner teaches their part** to the other two (about 20 minutes each), using this file's chapter, their `phaseN_*.md` document and the commands. Explain with the running example.
3. **Swap questions.** Each member answers the questions about the **other** parts:

| Asked to | Questions from the other parts |
|---|---|
| 🔵 Member 1 | What does semantic analysis check that the parser can't? What is TAC, and why use it? What is dead code, and how is it found? What does a register allocator do? |
| 🟢 Member 2 | How does the lexer recognize a keyword? How does the grammar give `*` higher precedence? What is a basic block? Why is `t1` stored before the `CALL` in our example? |
| 🟠 Member 3 | Token vs lexeme? What is the dangling-else problem? Synthesized vs inherited attributes? How is `idha … illa` translated into TAC? |

4. **Viva questions with answers** for every phase are in [REVISION.md](REVISION.md). Each member should read **all** of them, not just their own.
5. **Practise "change it and predict it":** edit the running example (e.g. change `murabba(3)` to `murabba(1)`), say what the output will be, then run it and check.

---

## 11. Glossary

| Term | Meaning |
|---|---|
| **token / lexeme** | the category of a word (`IDENTIFIER`) / its actual text (`murabba`) |
| **DFA** | finite automaton; the lexer's "machine" for recognizing one kind of token |
| **grammar, BNF** | the rules of valid programs, written as `A ::= …` |
| **terminal / non-terminal** | an actual token / a concept that is broken down further (`<expr>`) |
| **precedence / associativity** | which operator binds first / which side groups first (`a - b - c` = `(a - b) - c`) |
| **ambiguous grammar** | a sentence with two different trees |
| **FIRST / FOLLOW** | tokens that can start a rule / tokens that can come right after it |
| **LL(1) / recursive descent** | top-down parsing with one token of lookahead / one function per rule |
| **LR, SLR, LALR, CLR** | bottom-up (shift-reduce) parsing methods, from weakest to strongest |
| **parse tree / AST** | the tree with every grammar symbol / the compact tree of what matters |
| **symbol table, scope** | the record of declared names / the region where a name is visible |
| **synthesized / inherited attribute** | a value computed from the children / from the parent or left siblings |
| **SDD / SDT** | grammar + semantic rules / rules with actions placed inside productions |
| **coercion** | an automatic type conversion (adad → ashri) |
| **overloading** | several functions with one name, chosen by argument types |
| **DAG** | a tree in which identical subexpressions are shared |
| **TAC, quadruple** | three-address code / its storage as (op, arg1, arg2, result) |
| **temporary** | a compiler-made variable `t1` for an intermediate result |
| **jumping code, short-circuit** | conditions translated into jumps / skipping the second half of `wa`/`aw` when the answer is already known |
| **basic block, CFG** | straight code with no jumps inside / the graph of blocks and jumps |
| **data-flow analysis** | facts propagated along the CFG until they stop changing |
| **liveness** | whether a variable's value may still be read later |
| **dominator, back edge, natural loop** | how loops are found in a CFG |
| **register allocation, spill** | deciding which values live in registers / saving one to memory when registers run out |
| **instruction cost** | 1 + 1 per memory/constant/label operand (our model) |
| **peephole optimization** | replacing short instruction patterns with cheaper ones |
| **virtual machine (VM)** | our program that executes the target instructions |
