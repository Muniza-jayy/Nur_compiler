# Team: Division of Work

The compiler is split into **three parts** along its natural boundaries:
**front end** (understanding the source), **middle** (meaning and intermediate code)
and **back end** (optimizing and producing machine code). Each member **owns** one part:
they maintain its code, tests and documents, and present it in the viva.

> The project rules say every member must understand the **whole** project, not only
> their own part. **Start with [TEAM_NOTES.md](TEAM_NOTES.md)**: one program followed through
> every phase, with the hand-off points between our three parts. Then read the other
> parts' sections in [REVISION.md](REVISION.md) and run their tests.

| | Member 1: Front end | Member 2: Middle | Member 3: Back end |
|---|---|---|---|
| **Name** | _(fill in)_ | _(fill in)_ | _(fill in)_ |
| **GitHub** | _(fill in)_ | _(fill in)_ | _(fill in)_ |
| **Phases** | 1, 2, 3 | 4, 5 | 6, 7 |

---

## Member 1: Front end (Phases 1–3)
**Language design, grammar, lexer, parser, parsing theory**

| Kind | Files |
|---|---|
| Documents | `docs/language_spec.md`, `docs/phase1_grammar.md`, `docs/phase2_lexer.md`, `docs/phase3_parser.md` |
| Code | `src/tokens.py`, `src/lexer.py`, `src/ast_nodes.py`, `src/parser.py`, `src/binary_ast.py`, `src/parse_tree.py`, `src/ll1_parser.py`, `src/grammar_tools.py`, `src/nur_ll1.grammar` |
| Theory | `theory/run_demos.py`, `theory/parse_tree_demo.py`, `theory/output/01–12` |
| Tests | `tests/test_lexer.py`, `tests/test_parser.py`, `tests/test_binary_ast.py`, `tests/test_parse_tree.py` |
| Programs | `tests/programs/lex_errors.nur`, `syntax_errors.nur`, `practice/p1_*.nur`, `practice/p2_*.nur` |

**Viva demo:**
```bash
python3 src/main.py tests/programs/practice/p2_tokens.nur --tokens --stop-after lex
python3 src/main.py tests/programs/hello.nur --ast-binary --parse-tree --stop-after parse
python3 src/main.py tests/programs/syntax_errors.nur
python3 theory/run_demos.py
```
**Must be able to explain:** BNF and precedence, ambiguity and dangling-else, the Chomsky
type, the regular expressions and DFAs, input buffering, FIRST/FOLLOW, the LL(1) table,
recursive descent, LR(0)/SLR/CLR/LALR, and syntax error recovery.

---

## Member 2: Middle (Phases 4–5)
**Semantic analysis, symbol table, types, SDD/SDT, three-address code**

| Kind | Files |
|---|---|
| Documents | `docs/phase4_semantic.md`, `docs/phase5_tac.md` |
| Code | `src/semantic.py`, `src/symbol_table.py`, `src/nur_types.py`, `src/dag.py`, `src/tac.py`, `src/runtime.py` |
| Theory | `theory/sdd_demo.py`, `theory/output/13_sdd_sdt.txt` |
| Tests | `tests/test_semantic.py`, `TestTAC` in `tests/test_backend.py` |
| Programs | `tests/programs/semantic_errors.nur`, `practice/p4_*.nur`, `practice/p5_*.nur` |

**Viva demo:**
```bash
python3 src/main.py tests/programs/practice/p4_semantic.nur --symbols --typed-ast --stop-after semantic
python3 src/main.py tests/programs/semantic_errors.nur
python3 theory/sdd_demo.py
python3 src/main.py tests/programs/practice/p5_tac.nur --tac --stop-after tac
python3 src/main.py tests/programs/practice/p5_quads.nur --quads --stop-after tac
```
**Must be able to explain:** synthesized vs inherited attributes, S- and L-attributed
definitions, annotated parse trees and dependency graphs, the symbol table and scopes, type
checking, equivalence and conversion, overloading and polymorphism, the DAG, quadruples,
and the translation of every statement into TAC (including jumping code and short-circuit).

---

## Member 3: Back end (Phases 6–7)
**Optimization, target code, register allocation, virtual machine**

| Kind | Files |
|---|---|
| Documents | `docs/phase6_optimization.md`, `docs/phase7_codegen.md` |
| Code | `src/optimizer.py`, `src/codegen.py`, `src/vm.py` |
| Tests | `TestOptimizer`, `TestTargetCode`, `TestAllExecutorsAgree` in `tests/test_backend.py` |
| Programs | `tests/programs/algorithms.nur`, `runtime_error.nur`, `practice/p6_*.nur`, `practice/p7_*.nur` |

**Viva demo:**
```bash
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --opt-report
python3 src/main.py tests/programs/practice/p6_optimize.nur --cfg --block-dags --stop-after opt
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --asm --codegen-report --dag-codegen
python3 src/main.py tests/programs/algorithms.nur --compare
```
**Must be able to explain:** basic blocks and the CFG, data-flow analysis (constant
propagation, copy propagation, available expressions, liveness), every optimization in the
report, dominators and natural loops, loop-invariant code motion, the instruction set and
cost model, instruction selection, getReg and register allocation, peephole optimization,
DAG-based code generation, and how the VM runs the code.

---

## Shared by everyone
`src/main.py` (driver), `src/errors.py`, `README.md`, `docs/REVISION.md`, `tests/programs/demo.nur`, `hello.nur`.

---

## Working together on GitHub

Repository: <https://github.com/Muniza-jayy/Nur_compiler>

**First time (each teammate):**
```bash
git clone https://github.com/Muniza-jayy/Nur_compiler.git
cd Nur_compiler
python3 -m unittest discover -s tests        # must say: Ran 109 tests ... OK
```

**Making a change in your part:**
```bash
git pull                                      # get everyone's latest work first
git checkout -b member2-tac-comments          # a branch for your change
# ... edit your files, then run the tests again ...
git add <the files you changed>
git commit -m "Explain jumping code in phase5_tac.md"
git push -u origin member2-tac-comments
```
Then open a **Pull Request** on GitHub so the others can review it before it is merged into `main`.

**Rules:**
- run all tests before every push; they must pass
- change mostly the files of **your** part; for shared files, tell the others first
- each member should commit their **own** work, so the history shows everyone's contribution
