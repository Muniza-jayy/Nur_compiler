# Phase 5 — Intermediate Code Generation (Three-Address Code)

**Code:** [src/tac.py](../src/tac.py) (representation, generator, interpreter), [src/runtime.py](../src/runtime.py) (value semantics)
**Tests:** [tests/test_backend.py](../tests/test_backend.py) (`TestTAC` + the "all executors agree" tests)
**Reference:** Dragon Book, Chapter 6 (6.2 three-address code, 6.3 declarations, 6.4 expressions and arrays, 6.6 control flow, 6.7 backpatching/jumping code, 6.8 switch, 6.9 procedures)

```bash
python3 src/main.py tests/programs/practice/p5_tac.nur --tac --stop-after tac     # TAC + storage layout
python3 src/main.py tests/programs/practice/p5_quads.nur --quads --stop-after tac # quadruple table
python3 src/main.py tests/programs/demo.nur --input "20" --compare                # TAC runs correctly
```

---

## 1. Role of the phase

```
annotated AST (Phase 4) ──▶ [ TAC generator ] ──▶ three-address code ──▶ optimizer (Phase 6)
                                                        │
                                                        └──▶ TAC interpreter (checks the translation)
```

**Three-address code (TAC):** every instruction has **at most one operator** on
the right side and at most **three addresses** (two operands and one result). A
complicated expression becomes a sequence of simple steps using **temporaries**
`t1, t2, …`:

```
a = b * -c + b * -c        ⟶     t1 = minus c
                                 t2 = b * t1
                                 t3 = minus c
                                 t4 = b * t3
                                 a  = t2 + t4
```

Why an intermediate code? It is **machine-independent** (the same TAC could
target any processor), it is simple enough for the **optimizer** to analyse,
and it splits one big problem (AST → machine code) into two smaller ones.

---

## 2. Instruction set and representation

| Form | Meaning | Example |
|---|---|---|
| `x = y op z` | binary operation (`+ - * / %`, relational `< <= > >= == !=`) | `t2 = b * t1` |
| `x = op y` | unary (`-`, `laysa`) | `t1 = - c` |
| `x = y` | copy | `a = 5` |
| `x = (type) y` | type conversion (from Phase 4's implicit `Cast` nodes and explicit casts) | `t1 = (ashri) a` |
| `x = a[i]` / `a[i] = x` | indexed load / store (`i` is a **byte offset**) | `t2 = arr[t1]` |
| `array a[n] : type` | allocate an array | `array arr[3] : adad` |
| `goto L` | unconditional jump | `goto L4` |
| `if x relop y goto L` / `ifFalse x relop y goto L` | conditional jump | `ifFalse i < 3 goto L10` |
| `if x goto L` / `ifFalse x goto L` | jump on a boolean | `ifFalse talib goto L1` |
| `param x` / `x = call f, n` / `return x` | procedure call | `t7 = call murabba_adad, 1` |
| `print x` / `println` / `read x` | I/O (`itba`, `iqra`) | `print t6` |
| `L:` / `halt` | label / end of the main program | |

**Representation: quadruples.** Each instruction is an `Instr` object with the
fields `(op, arg1, arg2, result)`, exactly the quadruple record of the textbook.
`--quads` prints them as a table:

```
  #  op       arg1  arg2  result
  0  =        2           b
  1  =        3           c
  2  minus    c           t1
  3  *        b     t1    t2
  4  minus    c           t3
  5  *        b     t3    t4
  6  +        t2    t4    a
```
For comparison, the same code as **triples** refers to results by position, with no
result field: `(2) minus c`, `(3) * b (2)`, `(4) minus c`, `(5) * b (4)`, `(6) + (3) (5)`,
`(7) = a (6)`. **Indirect triples** add a separate list of pointers to the triples, so the
optimizer can reorder instructions without renumbering. We use quadruples because
the optimizer moves and deletes instructions a lot, and with quadruples nothing has to be renumbered.

Constants are `Const` objects (value + type), temporaries are named `t1, t2, …`, and labels `L1, L2, …`.

---

## 3. Syntax-directed translation rules

The generator ([TACGenerator](../src/tac.py)) is an SDT over the AST. Each node type has a
rule that emits code and returns the **address** holding its value (the
`E.addr` attribute of the textbook):

### 3.1 Expressions (Dragon Book 6.4)
| AST node | Translation | Result address |
|---|---|---|
| literal `5` | nothing | the constant `5` |
| variable `x` | nothing | `x` |
| `E1 op E2` | code(E1); code(E2); `t = E1.addr op E2.addr` | new temp `t` |
| `- E` / `laysa E` | code(E); `t = op E.addr` | `t` |
| cast / implicit conversion | code(E); `t = (type) E.addr` | `t` |
| `f(a1..an)` | code(a1..an) **all first**; `param a1 … param an`; `t = call f, n` | `t` |

**Assignment shortcut:** in `x = a + b`, the last instruction `t1 = a + b` is rewritten
as `x = a + b`, which avoids a useless temporary and copy.

### 3.2 Declarations and storage layout (Dragon Book 6.3)
Every declared name gets a **width** (adad 4, ashri 8, harf 1, mantiqi 1,
nass 8 = a reference, array = n × element width) and an **offset** in its
scope. `--tac` prints the layout:
```
SCOPE          NAME  TYPE     WIDTH  OFFSET
global         a     adad     4      0
global         b     adad     4      4
global         f     ashri    8      8
global         arr   adad[3]  12     16
global         i     adad     4      28
murabba(adad)  n     adad     4      0
```
A declaration without an initializer gets the default value (`adad x;` → `x = 0`).
Shadowed names are renamed so that every TAC name is unique: an inner `x` becomes `x_2`.

### 3.3 Arrays (Dragon Book 6.4.3)
The address of `a[i]` is `base(a) + i × w`, where `w` is the element width. The TAC uses the
**byte offset** `i × w`:
```
arr[1] = arr[0] + arr[2]        t2 = arr[0]          (constant index → offset folded: 0×4)
                                t3 = arr[8]          (2×4)
                                t4 = t2 + t3
                                arr[4] = t4
itba(arr[i])                    t5 = i * 4           (variable index → multiply by the width)
                                t6 = arr[t5]
```
Whole-array copy `b = a` (equivalent types) becomes a small TAC loop over the offsets.

### 3.4 Boolean expressions: jumping code with short-circuit (Dragon Book 6.6)
A condition is **not** computed into a value. It is translated into **jumps**, with a
*true* and a *false* label (either can be "fall through"):

| Condition B | Code (B.true = fall through, B.false = L) |
|---|---|
| `E1 relop E2` | `ifFalse E1 relop E2 goto L` |
| `B1 wa B2` | code(B1) with false = L; code(B2) with false = L (B2 is **skipped** if B1 is false) |
| `B1 aw B2` | code(B1) with true = Lt; code(B2); `Lt:` (B2 skipped if B1 is true) |
| `laysa B` | code(B) with true and false **swapped** (no instruction at all!) |
| `sahih` / `khata` | `goto` the right label, or nothing |

`idha (a > b wa b > 0)` from the practice program:
```
13:  ifFalse a > b goto L1       ← if the first part is false, b > 0 is never evaluated
14:  ifFalse b > 0 goto L1
     ... then-part ...
18:  goto L2
L1:  ... else-part ...
L2:
```
A boolean **value** with `wa`/`aw` (`mantiqi m = x > 1 wa y < 2;`) uses the same jumping
code to set `t = sahih` or `t = khata`.

### 3.5 Statements (Dragon Book 6.6 / 6.8)
| Statement | TAC layout |
|---|---|
| `idha (B) S1` | `code(B, false→Lnext)` ; S1 ; `Lnext:` |
| `idha (B) S1 illa S2` | `code(B, false→Lelse)` ; S1 ; `goto Lnext` ; `Lelse:` S2 ; `Lnext:` |
| `talama (B) S` | `Lbegin:` `code(B, false→Lend)` ; S ; `goto Lbegin` ; `Lend:` |
| `ifal S talama (B);` | `Lbegin:` S ; `Lcont:` `code(B, true→Lbegin)` ; `Lend:` |
| `likull (I; B; U) S` | I ; `Lbegin:` `code(B, false→Lend)` ; S ; `Lcont:` U ; `goto Lbegin` ; `Lend:` |
| `qif` / `istamir` | `goto Lend` / `goto Lcont` of the innermost loop (`qif` also leaves `ikhtar`) |
| `ikhtar (E) { hala v1: … }` | `t = E` ; `if t == v1 goto L1` … ; `goto Ldefault` ; `L1:` body1 ; `L2:` body2 … ; `Lend:` |

In `ikhtar`, the case bodies are placed one after another, so **fall-through** happens
naturally, and `qif` jumps to `Lend`.

### 3.6 Procedures (Dragon Book 6.9)
```
func murabba_adad(n):          ← one TAC function per Nur function; the label includes the
    t8 = n * n                    parameter types, so overloads get different names
    return t8                     (jama_adad_adad vs jama_ashri_ashri)

call site:  param a
            t7 = call murabba_adad, 1
```
All arguments are evaluated **before** the `param` instructions, so nested calls like
`f(g(1), 2)` work correctly.

---

## 4. Complete example: every construct

[tests/programs/practice/p5_tac.nur](../tests/programs/practice/p5_tac.nur) has every construct the project asks for.
`python3 src/main.py tests/programs/practice/p5_tac.nur --tac --stop-after tac`:

```
main:
    1:  a = 5                         ← declarations
    2:  b = 3
    3:  t1 = (ashri) a                ← implicit conversion (from Phase 4)
    4:  f = t1 * 2.5
    5:  array arr[3] : adad           ← array declaration + initialization
    6:  arr[0] = 1
    7:  arr[4] = 2
    8:  arr[8] = 3
    9:  t2 = arr[0]                   ← arr[1] = arr[0] + arr[2]
   10:  t3 = arr[8]
   11:  t4 = t2 + t3
   12:  arr[4] = t4
   13:  ifFalse a > b goto L1         ← if-else with short-circuit 'wa'
   14:  ifFalse b > 0 goto L1
   15:  ifFalse a == 5 goto L3        ← nested if
   16:  print "panch"
   17:  println
L3:
   18:  goto L2
L1:
   19:  print "chhota"
   20:  println
L2:
   21:  if b == 1 goto L5             ← switch: tests first
   22:  if b == 3 goto L6
   23:  goto L7                       ← default
L5:
   24:  print "ek"
   25:  println
   26:  goto L4                       ← qif
L6:
   27:  print "teen"
   28:  println
   29:  goto L4
L7:
   30:  print "koi aur"
   31:  println
L4:
   32:  i = 0                         ← for loop
L8:
   33:  ifFalse i < 3 goto L10
   34:  t5 = i * 4
   35:  t6 = arr[t5]
   36:  print t6
   37:  println
L9:
   38:  i = i + 1
   39:  goto L8
L10:
L11:
   40:  ifFalse a > 3 goto L12        ← while loop
   41:  a = a - 1
   42:  goto L11
L12:
L13:
   43:  b = b + 1                     ← do-while loop: the body runs first
L14:
   44:  if b < 5 goto L13
L15:
   45:  param a                       ← function call
   46:  t7 = call murabba_adad, 1
   47:  print t7
   48:  print " "
   49:  print f
   50:  println
   51:  halt

func murabba_adad(n):      # murabba(adad)   ← function definition
    1:  t8 = n * n
    2:  return t8
```

---

## 5. Checking the translation: the TAC interpreter

The `TACInterpreter` class **executes** TAC directly: global memory, one frame per call,
and a parameter stack. Running the TAC proves that the translation keeps the meaning
of the program. `--compare` runs the TAC, the optimized TAC and the target code, and
checks that all three outputs are identical:

```
CHECK: every stage gives the same output
  TAC (Phase 5)                 162 instructions executed
  optimized TAC (Phase 6)       145 instructions executed
  target code on VM (7)         232 instructions executed, cost 433
  outputs identical: YES
```

The test suite does this for every sample program **and** for 40 randomly generated
programs. Runtime errors (division by zero, array index out of bounds) are
detected while the program runs: `[Runtime Error] array index 5 is out of bounds for 'arr' (size 3)`.
