# Nur (نور): A Programming Language and Its Compiler

**CS 4031 Compiler Construction: Final Semester Project**

**Nur** ("light") is a small, statically-typed, C-style language whose keywords are
Romanized Arabic (`idha` = if, `talama` = while, `itba` = print, …). This folder contains:
- the language design
- a complete **7-phase compiler** written in Python
- a **virtual machine** that runs the generated target code
- documentation for every phase

```
bidaya Salam {                       ## bidaya = program start
    adad umr = 20;                   ## adad = integer
    idha (umr >= 18) {               ## idha = if
        itba("Eligible");            ## itba = print
    } illa {                         ## illa = else
        itba("Not Eligible");
    }
} nihaya                             ## nihaya = program end
```

---

## 1. Requirements

| Need | Version | Used for |
|---|---|---|
| **Python 3** | 3.9 or newer, no extra packages | the whole compiler |
| Graphviz (optional) | any (`brew install graphviz`) | turning `.dot` files into pictures |

Everything uses only the Python standard library. Run all commands from this folder (`cc/`).

---

## 2. Quick start

```bash
python3 src/main.py tests/programs/hello.nur
```
This compiles the program through all 7 phases and **runs it**:
```
Phase 2 (lexical analysis): 32 tokens, 0 error(s), buffer reloads: 1
Phase 3 (recursive-descent parser): 0 error(s)
Phase 4 (semantic analysis): 0 error(s), 0 implicit conversion(s)
Phase 5 (intermediate code): 8 TAC instructions in 1 function(s) (main + 0)
Phase 6 (optimization): 8 → 3 TAC instructions, 5 change(s)
Phase 7 (target code): 3 instructions, static cost 4 → 4 after peephole (0 change(s)), 4 registers

PROGRAM OUTPUT
Eligible
```

Programs that read input (`iqra`) ask you while they run. The prompt is printed first,
then the program waits for you to type a value and press Enter:
```bash
python3 src/main.py tests/programs/demo.nur
```
```
Salam, Ali!
Umr likhiye:
20            ← you type this
age: 20
...
```
For automatic runs (tests, demos), give the values up front with `--input`:
```bash
python3 src/main.py tests/programs/demo.nur --input "20"
```

Run all **109 automatic tests**:
```bash
python3 -m unittest discover -s tests -v
```

---

## 3. How to run each part

Every phase has options that show what it produces. Combine them freely, and use
`--stop-after <phase>` to stop early. `python3 src/main.py --help` lists all options.

### Phase 1: language design and grammar (documents)
| What | Where |
|---|---|
| The language rules (keywords, types, statements) | [docs/language_spec.md](docs/language_spec.md) |
| BNF grammar, precedence, ambiguity, Chomsky type, architecture | [docs/phase1_grammar.md](docs/phase1_grammar.md) |
| The grammar in machine-checkable form | [src/nur_ll1.grammar](src/nur_ll1.grammar) |

### Phase 2: lexical analysis
```bash
python3 src/main.py tests/programs/practice/p2_tokens.nur --tokens --stop-after lex        # token table
python3 src/main.py tests/programs/lex_errors.nur                                          # 14 lexical errors
python3 src/main.py tests/programs/demo.nur --buffer-size 4 --stop-after lex                # input buffering
```

### Phase 3: syntax analysis
```bash
python3 src/main.py tests/programs/hello.nur --ast                                          # AST
python3 src/main.py tests/programs/hello.nur --ast-binary                                   # binary AST
python3 src/main.py tests/programs/hello.nur --parse-tree                                   # parse tree
python3 src/main.py tests/programs/hello.nur --ll1 --trace --stop-after parse               # LL(1) table parser, step by step
python3 src/main.py tests/programs/syntax_errors.nur                                        # 9 syntax errors + recovery
python3 theory/run_demos.py                                                                 # FIRST/FOLLOW, LL(1), LR(0), SLR, CLR, LALR...
python3 theory/parse_tree_demo.py "3 * 5 + 4"                                               # lecture-style parse trees
```

### Phase 4: semantic analysis
```bash
python3 src/main.py tests/programs/practice/p4_semantic.nur --symbols --typed-ast --stop-after semantic
python3 src/main.py tests/programs/semantic_errors.nur                                     # 20 semantic errors
python3 src/main.py tests/programs/practice/p4_dag.nur --dag --stop-after semantic          # expression DAG
python3 theory/sdd_demo.py                                                                  # SDD/SDT, annotated parse trees
```

### Phase 5: intermediate code (three-address code)
```bash
python3 src/main.py tests/programs/practice/p5_tac.nur --tac --stop-after tac              # TAC + storage layout
python3 src/main.py tests/programs/practice/p5_quads.nur --quads --stop-after tac          # quadruples
```

### Phase 6: optimization
```bash
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --opt-report     # every change + comparison
python3 src/main.py tests/programs/practice/p6_optimize.nur --cfg --stop-after opt         # basic blocks + CFG
python3 src/main.py tests/programs/practice/p6_optimize.nur --block-dags --stop-after opt   # DAG per block
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --O0             # without optimization
```

### Phase 7: target code
```bash
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --asm               # target code + costs
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --codegen-report    # registers + peephole
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --dag-codegen       # DAG-based code generation
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --trace-vm          # every executed instruction
python3 src/main.py tests/programs/algorithms.nur --regs 2                                        # only 2 registers
```

### Checking that every phase keeps the meaning
```bash
python3 src/main.py tests/programs/algorithms.nur --compare
```
This runs the TAC, the optimized TAC and the target code, and checks that all three print the same output.

### Pictures (needs Graphviz)
```bash
python3 src/main.py tests/programs/hello.nur --ast-binary-dot ast.dot --parse-tree-dot pt.dot --cfg-dot cfg.dot --no-run
dot -Tpng ast.dot -o ast.png && dot -Tpng pt.dot -o parse_tree.png && dot -Tpng cfg.dot -o cfg.png
```

### Writing your own program
Create `myprog.nur` (see [docs/language_spec.md](docs/language_spec.md) §13 for a quick reference card) and run
`python3 src/main.py myprog.nur`. Errors are reported with line and column, for example
`[Semantic Error] line 4, col 10: 'y' is not declared`.

---

## 4. Flow of the code

### 4.1 The pipeline (what `src/main.py` does)

```
 source text (.nur)
      │   Lexer.tokenize()                                  src/lexer.py      (+ tokens.py)
      ▼
 list[Token]                       ADAD  IDENTIFIER(x)  ASSIGN  ...
      │   Parser.parse()                                    src/parser.py     (+ ast_nodes.py)
      ▼
 Program (AST)                     Declaration(adad, [Declarator x, init=Binary(+)])
      │   SemanticAnalyzer.analyze()                        src/semantic.py   (+ symbol_table.py, nur_types.py)
      ▼
 annotated AST + SymbolTable       every expression has .ty; implicit Cast nodes inserted
      │   TACGenerator.generate()                           src/tac.py
      ▼
 TACProgram (quadruples)           t1 = a * 2 ; x = a + t1
      │   Optimizer.run()                                   src/optimizer.py
      ▼
 optimized TACProgram (+ log)      t1 = a + a ; x = a + t1
      │   CodeGenerator.generate() + peephole()             src/codegen.py
      ▼
 MProgram (target code)            LD R0, a ; ADD R1, R0, R0 ; ADD R0, R0, R1
      │   VM.run()                                          src/vm.py
      ▼
 program output                    15
```

`errors.py` collects the errors of every phase. If a phase reports errors, the later phases are skipped.
`runtime.py` holds the value semantics (arithmetic, conversions, printing) shared by the TAC interpreter and the VM, so both always compute the same results.

### 4.2 One statement through every phase

[tests/programs/practice/journey.nur](tests/programs/practice/journey.nur), with input `5`:

| Phase | Result for `adad x = a + a * 2;` |
|---|---|
| 2. Tokens | `ADAD  IDENTIFIER(x)  ASSIGN  IDENTIFIER(a)  PLUS  IDENTIFIER(a)  STAR  INT_LIT(2)  SEMI` |
| 3. Binary AST | `=(adad x, +(a, *(a, 2)))`, so `*` sits below `+` (precedence) |
| 4. Types | `Binary + : adad`, `Binary * : adad`, `a : adad` (all declared, types match) |
| 5. TAC | `t1 = a * 2` ; `x = a + t1` |
| 6. Optimized | `t1 = a + a` (strength reduction); the unused default `a = 0` is removed (dead code) |
| 7. Target code | `LD R0, a` ; `ADD R1, R0, R0` ; `ADD R0, R0, R1` ; `PRINT R0` |
| Run | prints `15` |

```bash
python3 src/main.py tests/programs/practice/journey.nur --input 5 --tokens --ast-binary --typed-ast --tac --opt-report --asm
```

### 4.3 Who calls whom

```
main.py ─┬─ lexer.py ──────────── tokens.py, errors.py
         ├─ parser.py ─────────── ast_nodes.py
         │    ├─ binary_ast.py    (binary AST view)
         │    ├─ ll1_parser.py ── grammar_tools.py, nur_ll1.grammar   (table-driven LL(1))
         │    └─ parse_tree.py ── grammar_tools.py                    (parse trees)
         ├─ semantic.py ───────── symbol_table.py, nur_types.py
         │    └─ dag.py           (expression DAGs)
         ├─ tac.py ────────────── runtime.py                          (+ TAC interpreter)
         ├─ optimizer.py ──────── tac.py, runtime.py
         ├─ codegen.py ────────── optimizer.py (blocks, liveness, DAG), tac.py
         └─ vm.py ─────────────── codegen.py, runtime.py
theory/run_demos.py ─── grammar_tools.py, parse_tree_demo.py, sdd_demo.py   (parsing & SDD theory)
```

---

## 5. Project layout

**Team:** who owns which part (front end / middle / back end) and how we work together on GitHub → [docs/TEAM.md](docs/TEAM.md)
**Start here to understand the project:** one example program followed through every phase → [docs/TEAM_NOTES.md](docs/TEAM_NOTES.md)

```
cc/
├── README.md                  ← this file: how to run, code flow
├── docs/
│   ├── TEAM.md                ← division of work between the three members
│   ├── REVISION.md            ← quick revision + viva questions, phase by phase
│   ├── language_spec.md       Phase 1: the language
│   ├── phase1_grammar.md      Phase 1: BNF, precedence, ambiguity, Chomsky, architecture
│   ├── phase2_lexer.md        Phase 2: regex, DFAs, input buffering, errors
│   ├── phase3_parser.md       Phase 3: LL(1), FIRST/FOLLOW, LR tables, trees, error recovery
│   ├── phase4_semantic.md     Phase 4: SDD/SDT, symbol table, types, overloading, DAG
│   ├── phase5_tac.md          Phase 5: three-address code
│   ├── phase6_optimization.md Phase 6: blocks, CFG, data flow, all optimizations
│   └── phase7_codegen.md      Phase 7: instruction set, costs, registers, peephole, VM
├── src/
│   ├── main.py                driver (runs all phases)
│   ├── tokens.py, lexer.py    Phase 2
│   ├── ast_nodes.py, parser.py, binary_ast.py, parse_tree.py,
│   │   ll1_parser.py, grammar_tools.py, nur_ll1.grammar           Phase 3
│   ├── semantic.py, symbol_table.py, nur_types.py, dag.py          Phase 4
│   ├── tac.py, runtime.py     Phase 5 (+ TAC interpreter)
│   ├── optimizer.py           Phase 6
│   ├── codegen.py, vm.py      Phase 7 (+ virtual machine)
│   └── errors.py              shared error reporter
├── theory/                    parsing / SDD demonstrations and their outputs (theory/output/)
└── tests/
    ├── test_lexer.py, test_parser.py, test_binary_ast.py, test_parse_tree.py,
    │   test_semantic.py, test_backend.py                           109 tests
    └── programs/              sample programs (correct ones, error ones, practice/ per phase)
```

---

## 6. Sample programs

| File | Shows | Run with |
|---|---|---|
| `tests/programs/hello.nur` | the smallest program | |
| `tests/programs/demo.nur` | every construct of the language | `--input "20"` |
| `tests/programs/algorithms.nur` | recursion, sorting, primes, gcd, short-circuit, switch fall-through, floats, chars, array copy | |
| `tests/programs/lex_errors.nur` | 14 lexical errors | |
| `tests/programs/syntax_errors.nur` | 9 syntax errors + recovery | |
| `tests/programs/semantic_errors.nur` | 20 semantic errors | |
| `tests/programs/runtime_error.nur` | array index out of bounds while running | `--input "5"` |
| `tests/programs/practice/pN_*.nur` | one practice program per phase (see docs/REVISION.md) | |

---

## 7. Acknowledgements

- **Course material:** CS 4031 Compiler Construction lecture slides (FAST NUCES, Faryal Saud), Lectures 3–9. The parse-tree, SDD and annotated-parse-tree examples follow these slides.
- **Textbook:** A. V. Aho, M. S. Lam, R. Sethi, J. D. Ullman, *Compilers: Principles, Techniques, and Tools* (2nd ed.), the "Dragon Book". Algorithms used: input buffering (3.2), FIRST/FOLLOW and LL(1) (4.4), LR(0)/SLR/CLR/LALR (4.6–4.7), SDD/SDT (Ch. 5), three-address code (Ch. 6), basic blocks, DAGs, getReg and peephole (Ch. 8), data-flow analysis and loops (Ch. 9).
- **Tools:** Python 3 standard library only. Graphviz (optional) for drawing `.dot` files.
