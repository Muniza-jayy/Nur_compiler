# Phase 6 — Code Optimization

**Code:** [src/optimizer.py](../src/optimizer.py) (machine-independent), plus the peephole pass in [src/codegen.py](../src/codegen.py) (machine-dependent, described in §9 and in Phase 7)
**Tests:** [tests/test_backend.py](../tests/test_backend.py) (`TestOptimizer`, and the check that optimized code gives identical output)
**Reference:** Dragon Book 8.4 (basic blocks, flow graphs), 8.5 (DAGs of basic blocks), 8.7 (peephole), Chapter 9 (data-flow analysis, constant propagation, loops)

```bash
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --opt-report   # full report
python3 src/main.py tests/programs/practice/p6_optimize.nur --cfg --stop-after opt       # blocks + CFG
python3 src/main.py tests/programs/practice/p6_optimize.nur --block-dags --stop-after opt # DAG per block
python3 src/main.py tests/programs/practice/p6_optimize.nur --cfg-dot cfg.dot --stop-after opt
dot -Tpng cfg.dot -o cfg.png                                                             # CFG picture
python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --O0           # without optimization
```

---

## 1. Goal and the golden rule

The optimizer rewrites the TAC so the program does **less work**, but it must never
change what the program **prints**. Every change is checked: the original and the
optimized TAC are both executed, and the outputs must be identical. The report prints
`program output identical: yes`, and the tests check this for every program.

Order of work (repeated until nothing changes, then loops, then repeated again):

```
TAC ─▶ basic blocks ─▶ CFG ─▶ [ constant propagation + folding ]
                              [ copy propagation              ]
                              [ CSE (block DAG + global)      ]  ── repeat until
                              [ algebraic simpl. / strength   ]     no change
                              [ control-flow cleanup          ]
                              [ dead-code elimination         ]
                        ─▶ loops: dominators → back edges → natural loops → code motion
                        ─▶ repeat the passes ─▶ optimized TAC ─▶ Phase 7 (+ peephole)
```

---

## 2. Basic blocks (Dragon Book Algorithm 8.5)

A **basic block** is a maximal sequence of instructions with one entry (the first)
and one exit (the last), with no jumps in or out of the middle.

**Leaders** (the first instruction of each block):
1. the first instruction of the function
2. every label (any jump target)
3. every instruction right after a jump, `return` or `halt`

Each block runs from a leader up to the next leader. In `optimizer.py`: `build_blocks()`.

## 3. Control-flow graph (CFG)

Nodes = basic blocks. An edge B → C means C can run right after B:
- the block **ends with** `goto L` → edge to L's block
- it ends with a conditional jump → edges to L's block **and** to the next block
- otherwise (no jump) → edge to the next block. A block ending in `return`/`halt` goes to EXIT.

`--cfg` for the optimized practice program:
```
main: 4 basic blocks
  B1  (pred: ENTRY;  succ: B2)          read x, read y, t1 = x * y, ..., t4 = x - y
  B2  (pred: B1, B3;  succ: B4, B3)     L1:  ifFalse i < 5 goto L4      ← loop header
  B3  (pred: B2;  succ: B2)             t5 = t4 + i ; total = total + t5 ; i = i + 1 ; goto L1
  B4  (pred: B2;  succ: EXIT)           L4:  print ... ; halt
```
`--cfg-dot cfg.dot` draws it with Graphviz (ENTRY/EXIT nodes, one box per block).

---

## 4. DAG of a basic block → local common subexpressions (Dragon Book 8.5)

For each instruction `x = y op z` in a block:
1. find the nodes holding the **current** values of y and z (a leaf `y0` if y has not been assigned yet in this block)
2. if a node `(op, node(y), node(z))` **already exists**, that is a common subexpression, so reuse it
3. attach the label x to the node (and remove x from the node it labelled before)

`--block-dags`, block B1 of the original practice program:
```
    n9   leaf read x                labels: x
    n10  leaf read y                labels: y
    n11  op   *          n9 n10     labels: t1, t2     ← x * y built ONCE, two names
    n12  op   +          n11 n6     labels: p
    n13  op   -          n11 n6     labels: q
```
`t2 = x * y` finds node n11 already there, so the optimizer rewrites it as `t2 = t1`.
**Kill rules:** a store to array `a` kills the remembered loads `a[...]`. A **call**
kills only what the callee can change (see §7).

---

## 5. Data-flow analysis (global = across blocks, Dragon Book Chapter 9)

All global analyses use the same **iterative algorithm**:
```
repeat
    for each block B:
        IN[B]  = meet of OUT[P] over all predecessors P
        OUT[B] = transfer_B(IN[B])
until no IN/OUT changes
```

| Analysis | Direction | Meet | Facts | Used for |
|---|---|---|---|---|
| **Constant propagation** (Kildall) | forward | x is a constant c only if it is c on **every** path; otherwise NAC | variable → constant / NAC | constant propagation + folding |
| **Available copies** | forward | intersection | pairs (x, y) for `x = y` | copy propagation |
| **Available expressions** | forward | intersection | (expression, temp holding it) | global CSE |
| **Liveness** | backward | union | variables that may be used later | dead-code elimination, Phase 7 register allocation |

---

## 6. The machine-independent optimizations

All examples come from [tests/programs/practice/p6_optimize.nur](../tests/programs/practice/p6_optimize.nur), where every
technique has something to do. These are real lines from `--opt-report`:

| Technique | What it does | Example (before → after) |
|---|---|---|
| **Constant propagation** | replaces a variable by its known constant value | `b = a * 2` → `b = 4 * 2` |
| **Constant folding** | computes operations on constants at compile time | `b = 4 * 2` → `b = 8` |
| **Constant folding (branch)** | a condition known at compile time | `ifFalse 4 > 10 goto L4` → `goto L4` |
| **Copy propagation** | after `x = y`, uses of x read y | `q = t2 - 1` → `q = t1 - 1` |
| **Common subexpression elimination** | reuses a value already computed (DAG locally, available expressions globally) | `t2 = x * y` → `t2 = t1` |
| **Algebraic simplification** | identities `x+0 = x`, `x*1 = x`, `x*0 = 0` | `t3 = y + 0` → `t3 = y` |
| **Strength reduction** | replaces an expensive operation by a cheaper one | `r = x * 2` → `r = x + x` |
| **Jump optimization** | jump-to-jump becomes one jump; jump to the next line is deleted | `ifFalse i < 5 goto L3` → `… goto L4` |
| **Unreachable code elimination** | deletes blocks that no path from the entry reaches | `print "never printed"` removed |
| **Dead code elimination** | deletes assignments whose value is never used (liveness) | `unused = 12`, `a = 4`, `t2 = t1` removed |
| **Loop-invariant code motion** | moves a computation that is the same in every iteration before the loop | `t4 = x - y` moved out of the loop |

**Why they work together:** constant propagation turns `a`, `b`, `c`, `d`, `e` into
constants. Folding computes them. Then their assignments are **dead** and
dead-code elimination deletes them. One pass makes the next one possible, which is why the
passes are repeated until nothing changes.

### Safety rules (why the optimizer never breaks a program)
- **No folding of a division by zero:** the run-time error is kept.
- **Calls:** a call only invalidates the globals the callee may change (§7), never the caller's locals.
- **Short-circuit and side effects:** `print`, `read`, `call`, array stores and `param` are never deleted.
- **Code motion** only moves temporaries that are defined once, whose operands do not change in the loop, and that cannot fail (no `/` or `%` by a non-constant).

---

## 7. Global (interprocedural) information: MOD/REF

A function call might change global variables. Assuming "a call changes **every**
global" would block most optimizations in `main`. So the optimizer computes, for each
function, the set of globals it may **MOD**ify and **REF**erence, including
everything it calls (a fixpoint over the call graph). Then:
- after `call f`, only `MOD(f)` stops being constant/copy/available
- for liveness, `call f` uses only `REF(f)`

The test `test_function_calls_limit_constant_propagation` shows both sides: a global changed
by `g()` is **not** treated as a constant after the call, while a global that `g()` never
touches still is.

---

## 8. Loop optimization (Dragon Book 9.6)

1. **Dominators:** block D dominates B if every path from the entry to B goes through D (iterative data flow).
2. **Back edge:** an edge B → H where H dominates B. H is the **loop header**.
3. **Natural loop** of a back edge B → H: H plus all blocks that can reach B without passing through H.
4. **Loop-invariant code motion:** an instruction `t = y op z` inside the loop is **invariant** if y and z are constants or are not changed anywhere in the loop. It is moved to the **pre-header** (just before the header), so it runs once instead of every iteration.

Report for the practice program:
```
Natural loops found (dominators + back edges):
  main: header B2, back edge B3 → B2, blocks {B2, B3}

[loop-invariant code motion]
    main    t4 = x - y    → moved out of the loop (before L1)
```

---

## 9. Machine-dependent optimization

These optimizations depend on the target machine's instructions and costs, so they
run on the **target code** in Phase 7 (a **peephole** pass, Dragon Book 8.7):

| Rule | Before → after | Why it is better |
|---|---|---|
| redundant load after store | `ST x, R0 ; LD R0, x` → `ST x, R0` | the value is already in R0 |
| redundant reload | `LD R0, i ; BGE R0, #5, L ; LD R0, i` → the second LD is removed | R0 still holds i |
| strength reduction | `MUL R0, R0, #4` → `SHL R0, R0, #2` | a shift is cheaper than a multiply |
| cheaper instruction | `ADD R1, R1, #1` → `INC R1` | cost 1 instead of 2 |
| algebraic identity | `ADD R1, R2, #0` → `LD R1, R2` | |
| jump to jump / to next | `BR L1 … L1: BR L2` → `BR L2` | |
| unreachable code | instructions after `BR`/`RET`/`HALT` before the next label | |

---

## 10. Original vs optimized: the comparison

Command: `python3 src/main.py tests/programs/practice/p6_optimize.nur --input "6 3" --opt-report`
```
Static size: 41 → 27 instructions (14 removed, 34.1% smaller)
Executed instructions (one run): 64 → 48 (16 fewer); program output identical: yes
```
```
  ORIGINAL                       | OPTIMIZED
  -------------------------------+-------------------------------
      a = 4                      |     read x
      b = a * 2                  |     read y
      c = b + 0                  |     t1 = x * y
      d = c                      |     p = t1 + 1
      e = d * 1                  |     q = t1 - 1          ← x * y computed once
      unused = a + b             |     r = x + x           ← strength reduction
      x = 0                      |     total = 0
      y = 0                      |     i = 0
      read x                     |     t4 = x - y          ← moved out of the loop
      read y                     | L1:
      t1 = x * y                 |     ifFalse i < 5 goto L4
      p = t1 + 1                 |     t5 = t4 + i
      t2 = x * y                 |     total = total + t5
      q = t2 - 1                 |     i = i + 1
      r = x * 2                  |     goto L1
      t3 = y + 0                 | L4:
      s = t3 * 1                 |     print 8             ← e folded to the constant 8
      total = 0                  |     print " "
      i = 0                      |     print p
  L1:                            |     print " "
      ifFalse i < 5 goto L3      |     print q
      t4 = x - y                 |     print " "
      t5 = t4 + i                |     print r
      total = total + t5         |     print " "
  L2:                            |     print y             ← s = (y + 0) * 1 is just y
      i = i + 1                  |     print " "
      goto L1                    |     print total
  L3:                            |     println
      ifFalse a > 10 goto L4     |     halt
      print "never printed"      |                          ← unreachable branch removed
      println                    |
  L4:                            |
      print e  ...               |
```

Effect on the other sample programs (`--compare`, executed TAC instructions):

| Program | Original TAC | Optimized TAC |
|---|---|---|
| demo.nur (input 20) | 162 | 145 |
| practice/p5_tac.nur | 66 | 57 |
| practice/p6_optimize.nur (input 6 3) | 64 | 48 |
| practice/p7_codegen.nur (input 1 2 5 3) | 36 | 29 |
| algorithms.nur | 2100 | 2023 |
