# Phase 7 — Target Code Generation

**Code:** [src/codegen.py](../src/codegen.py) (instruction set, code generator, register allocation, peephole, DAG code generation), [src/vm.py](../src/vm.py) (the machine that runs the code)
**Tests:** [tests/test_backend.py](../tests/test_backend.py) (`TestTargetCode` + every program run on the VM with 2, 3, 4 and 8 registers)
**Reference:** Dragon Book Chapter 8: 8.1 issues, 8.2 the target language and costs, 8.5 DAGs, 8.6 a simple code generator (getReg), 8.7 peephole optimization, 8.9 instruction selection

```bash
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --asm               # target code + costs
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --codegen-report    # registers + peephole
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --dag-codegen       # DAG-based code gen
python3 src/main.py tests/programs/practice/p7_codegen.nur --input "1 2 5 3" --trace-vm          # watch it execute
python3 src/main.py tests/programs/algorithms.nur --regs 2                                       # fewer registers
```

---

## 1. Role of the phase

```
optimized TAC ──▶ [ instruction selection + register allocation ] ──▶ target code
                                                                         │
                                       [ peephole (machine-dependent) ] ◀┘
                                                                         │
                                       NVM: the Nur Virtual Machine ◀────┘  → program output
```
The project allows "executable **or simulated** target instructions". We designed our
own register machine, the **NVM**, and wrote a simulator ([vm.py](../src/vm.py)) that executes
it. The VM's output is compared with the TAC interpreter for every test program.

---

## 2. Target instruction set (design)

A **load/store register machine** in the style of the Dragon Book's target
language: arithmetic works on registers, and memory is reached only by `LD`/`ST`.

**Registers:** `R0 … R(k-1)` (default k = 4, change with `--regs`), plus `RV` for function return values.

**Addressing modes:**
| Mode | Written | Meaning | Extra cost |
|---|---|---|---|
| register | `R1` | the register's value | 0 |
| immediate | `#5`, `#2.5`, `#"text"` | a constant inside the instruction | +1 |
| memory | `x` | the variable x | +1 |
| indexed | `arr(R1)`, `arr(#8)` | element of `arr` at a byte offset | +1 |
| label | `L3` | a jump target | +1 |

**Instructions:**
| Group | Instructions | Meaning |
|---|---|---|
| Data | `LD Ri, src` · `ST x, Ri` · `LDX Ri, a(off)` · `STX a(off), Ri` · `ALLOC a, #n, type` | load / store / array element load-store / create array |
| Integer | `ADD SUB MUL DIV MOD  Ri, Rj, src` | `Ri = Rj op src` |
| Float | `FADD FSUB FMUL FDIV  Ri, Rj, src` | floating-point versions |
| Text | `CAT Ri, Rj, src` | string concatenation (`+` on `nass`) |
| Compare | `SLT SLE SGT SGE SEQ SNE  Ri, Rj, src` | `Ri = (Rj rel src)` → sahih/khata |
| Unary | `NEG FNEG NOT  Ri, Rj` | |
| Convert | `I2F F2I I2C C2I C2F F2C STR  Ri, Rj` | type conversions (adad↔ashri↔harf, any→nass) |
| Branch | `BR L` · `BLT BLE BGT BGE BEQ BNE  Rj, src, L` · `BNZ Rj, L` · `BZ Rj, L` | compare-and-branch |
| Calls | `PARAM src` · `CALL f, #n` · `RET [src]` | the result comes back in `RV` |
| I/O | `PRINT src` · `PRINTLN` · `READ x, type` | |
| Other | `HALT` · `INC Ri` · `DEC Ri` · `SHL Ri, Rj, #k` | the last three come from the peephole pass |

## 3. Instruction cost (Dragon Book 8.2.2)

**cost = 1 + one for each operand that is a memory address, an immediate, an indexed address or a label.**
Registers are free, so using registers well makes code cheaper.

| Instruction | Cost | Why |
|---|---|---|
| `ADD R0, R0, R1` | 1 | registers only |
| `ADD R0, R0, #1` | 2 | one immediate |
| `LD R0, x` | 2 | one memory operand |
| `BLT R0, #18, L1` | 3 | immediate + label |
| `INC R0` | 1 | cheaper than `ADD R0, R0, #1` |

`--asm` prints the cost of every instruction and the total static cost. The VM adds up the
**dynamic** cost (the cost of every instruction actually executed).

---

## 4. Instruction selection

Each TAC instruction is matched to a pattern. The choice depends on operand types and constants:

| TAC | Target code | Notes |
|---|---|---|
| `x = y + z` (adad) | `ADD Rx, Ry, Rz` | `FADD` for ashri, `CAT` for nass |
| `x = y + 5` | `ADD Rx, Ry, #5` | constant as an **immediate** (no load) |
| `x = y < z` | `SLT Rx, Ry, Rz` | relational value |
| `if a < b goto L` | `BLT Ra, Rb, L` | **one** compare-and-branch instruction |
| `ifFalse a < b goto L` | `BGE Ra, Rb, L` | the relation is **negated** |
| `x = (ashri) y` | `I2F Rx, Ry` | conversion chosen from (from-type, to-type) |
| `x = a[i]` / `a[i] = x` | `LDX Rx, a(Ri)` / `STX a(Ri), Rx` | constant offsets become `a(#8)` |
| `x = y` | *(no instruction)* | x is just added to y's register descriptor |
| `param x` / `t = call f, n` | `PARAM Rx` / `CALL f, #n` + `LD Rt, RV` | |
| `return x` | `RET Rx` (or `RET #c`) | |

---

## 5. Register allocation (Dragon Book 8.6, "a simple code generator")

Code is generated **one basic block at a time** with two tables:
- **Register descriptor:** for each register, which names it currently holds.
- **Address descriptor:** for each name, where its current value is (memory and/or registers).

**getReg** (choosing a register):
1. If the value is **already in a register**, use it (no load).
2. Otherwise take a **free** register.
3. Otherwise take a register whose values are **safe to drop** (also in memory, or dead according to **liveness** from Phase 6).
4. Otherwise **spill**: store the values that are still needed, then reuse the register.

For a result `x = y op z`: if y is **dead** afterwards (or x is y itself, as in `i = i + 1`),
y's register is reused for x.

**Temporaries get registers only:** a temporary that is not live at the end of its block
is **never stored** to memory. **At the end of a block**, changed values that are still
needed (user variables, live temporaries) are stored. **Before a call**, everything still
needed is saved (caller-saved registers), and after the call the registers are assumed clobbered.

`--codegen-report` for the practice program:
```
Registers available: 4 (R0..R3) + RV for return values
Loads: 10   Stores: 5   Spills: 0
Temporaries and the registers assigned to them:
  t1     → R0
  t2     → R2
  t3     → R1
  t5     → R0      ← R0 reused: t1 was dead after "t5 = t1 * 4"
```

Effect of the number of registers (algorithms.nur):
| Registers | Static cost | Executed cost |
|---|---|---|
| 2 | 436 | 6952 |
| 3 | 426 | 6954 |
| 4 | 422 | 6922 |
| 8 | 424 | 6934 |

With only 2 registers, values must be spilled and reloaded more often, so the code is more
expensive. The register-allocation heuristic is local (per block), so having more than 4
registers barely helps on these programs. The output is identical in every case, which the tests check.

---

## 6. Complete example

`tests/programs/practice/p7_codegen.nur` (input `1 2 5 3`):
```
e = (a + b) * (c - d) + (a + b) * 4;
adad f = e - (c - d);
likull (adad i = 0; i < 3; i += 1) { f += i; }
```
`--asm`:
```
main:
        READ  a, adad                  [2]   ; read a
        ...
        LD    R0, a                    [2]
        LD    R1, b                    [2]
        ADD   R0, R0, R1               [1]   ; t1 = a + b        (a + b computed ONCE: CSE in Phase 6)
        LD    R2, c                    [2]
        LD    R3, d                    [2]
        SUB   R2, R2, R3               [1]   ; t2 = c - d
        MUL   R1, R0, R2               [1]   ; t3 = t1 * t2
        SHL   R0, R0, #2               [2]   ; t5 = t1 * 4        (peephole: MUL by 4 → shift)
        ADD   R1, R1, R0               [1]   ; e = t3 + t5
        SUB   R0, R1, R2               [1]   ; f = e - t2         (t2 still in R2: no reload)
        LD    R2, #0                   [2]   ; i = 0
        ST    f, R0                    [2]   ; end of block
        ST    e, R1                    [2]   ; end of block
        ST    i, R2                    [2]   ; end of block       (temporaries t1..t5 never stored)
L1:
        LD    R0, i                    [2]
        BGE   R0, #3, L3               [3]   ; ifFalse i < 3 goto L3
        LD    R0, f                    [2]
        LD    R1, i                    [2]
        ADD   R0, R0, R1               [1]   ; f = f + i
        INC   R1                       [1]   ; i = i + 1          (peephole: ADD #1 → INC)
        ST    f, R0                    [2]
        ST    i, R1                    [2]
        BR    L1                       [2]
L3:
        ...
        HALT                           [1]

; 34 instructions, total static cost 58
```

A function (from demo.nur), showing the calling sequence:
```
factorial_adad:        ; params: n_2
        LD    R0, n_2                  [2]
        BGT   R0, #1, L19              [3]   ; ifFalse n_2 <= 1 goto L19
        RET   #1                       [2]   ; return 1
L19:
        LD    R0, n_2                  [2]
        SUB   R1, R0, #1               [2]   ; t11 = n_2 - 1
        PARAM R1                       [1]   ; param t11
        CALL  factorial_adad, #1       [2]   ; recursive call
        LD    R0, RV                   [1]   ; t12 = return value
        LD    R1, n_2                  [2]
        MUL   R1, R1, R0               [1]   ; t13 = n_2 * t12
        RET   R1                       [1]   ; return t13
```

---

## 7. Machine-dependent optimization (peephole, Dragon Book 8.7)

A small window slides over the target code and replaces instruction patterns with
cheaper ones. See [phase6_optimization.md §9](phase6_optimization.md) for the full rule list.
Output for the practice program:
```
  [strength reduction (MUL → SHL)]  MUL R0, R0, #4  →  SHL R0, R0, #2
  [use of INC/DEC (cheaper instruction)]  ADD R1, R1, #1  →  INC   R1
  static cost: 59 → 58
```
On algorithms.nur the peephole makes 19 changes (static cost 446 → 422). Without the
Phase 6 optimizer (`--O0`) the target code costs 477 (static) and 7036 (executed), versus
422 and 6922 with it.

---

## 8. DAG-based code generation (Dragon Book 8.5 / 8.9)

The order of instructions affects how many registers and loads are needed. For each
straight-line run of arithmetic, `--dag-codegen`:
1. builds the **DAG** of the run (the same `BlockDAG` as in Phase 6)
2. orders the interior nodes with the **heuristic node-listing algorithm**: repeatedly list a node whose parents are all listed, then follow its leftmost child chain; the evaluation order is the **reverse** of the listing
3. rebuilds TAC in that order and generates code for it
4. prints the code for the original order and for the DAG order, with costs

```
main, B1:
  TAC (original order):      t1 = a + b ; t2 = c - d ; t3 = t1 * t2 ; t5 = t1 * 4 ; e = t3 + t5 ; f = e - t2 ; i = 0
  TAC rebuilt from the DAG:  t1 = a + b ; t5 = t1 * 4 ; t2 = c - d ; t3 = t1 * t2 ; e = t3 + t5 ; f = e - t2 ; i = 0
  code in original order (cost 23)   ...
  code in DAG heuristic order (cost 23) ...
```
**Correctness rule:** if a variable's **old** value is still needed by a node (e.g. in
`f = f + i ; i = i + 1`, the old `i` is read by `f + i`), the new value is first
computed into a fresh temporary and assigned at the end:
```
TAC rebuilt from the DAG:  t9001 = i + 1 ; t9002 = f + i ; i = t9001 ; f = t9002
```
A test (`test_dag_reordering_keeps_meaning`) runs both orders and checks that they give the same values.

---

## 9. The virtual machine (simulator)

[vm.py](../src/vm.py) executes the target code:
- **registers:** a table `R0..Rk, RV`
- **memory:** a global area plus one **activation record (frame)** per call, holding parameters and locals. Recursion works because every call gets a new frame.
- **calls:** `PARAM` pushes values; `CALL f, #n` creates a frame binding f's parameter names to the n values; `RET` puts the value in `RV` and returns to the caller.
- **run-time checks:** division by zero and array index out of bounds stop the program with `[Runtime Error] …`.
- **I/O in order:** `PRINT` writes to the screen **immediately** (the output is flushed). So a prompt such as `itba("Umr likhiye:")` appears **before** `iqra(umr)` waits for the user to type, as in any normal language.
- `--trace-vm` prints every executed instruction, and the summary shows `[VM: N instructions executed, total cost C]`.
