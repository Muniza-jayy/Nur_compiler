"""
codegen.py — Phase 7: Target Code Generation for the NVM (Nur Virtual Machine).

1. TARGET INSTRUCTION SET  (a register machine, Dragon Book 8.2 style)

   Operands:  Ri   register (R0 .. R(k-1)),  RV = return-value register
              #c   immediate constant          x     memory (a variable)
              a(Ri) / a(#c)  array element at a byte offset          L   label

   Data      LD  Ri, src        Ri = src (src: x, #c, Rj, RV)
             ST  x, Ri          x = Ri
             LDX Ri, a(off)     Ri = a[off]            STX a(off), Ri     a[off] = Ri
             ALLOC a, #n, type  create an array of n elements
   Integer   ADD SUB MUL DIV MOD   Ri, Rj, src
   Float     FADD FSUB FMUL FDIV   Ri, Rj, src
   Text      CAT Ri, Rj, src       (string concatenation)
   Compare   SLT SLE SGT SGE SEQ SNE   Ri, Rj, src   (Ri = sahih/khata)
   Unary     NEG FNEG NOT  Ri, Rj
   Convert   I2F F2I I2C C2I C2F F2C STR   Ri, Rj
   Branch    BR L ;  BLT BLE BGT BGE BEQ BNE  Rj, src, L ;  BNZ Rj, L ;  BZ Rj, L
   Calls     PARAM src ;  CALL f, #n ;  RET [src]
   I/O       PRINT src ;  PRINTLN ;  READ x, type
   Other     HALT ;  INC Ri ; DEC Ri ; SHL Ri, Rj, #k   (produced by the peephole pass)

2. INSTRUCTION COST (Dragon Book 8.2.2): cost = 1 + 1 for every operand that is a
   memory address, an immediate constant, an indexed address or a label.
   Registers are free.  e.g.  LD R0, x = 2 ;  ADD R0, R0, R1 = 1 ;  ADD R0, R0, #1 = 2

3. CODE GENERATION (Dragon Book 8.6 "a simple code generator"), block by block:
   * register descriptors  (which names each register holds)
   * address descriptors   (where the current value of each name is: memory / registers)
   * getReg chooses registers; liveness says which values are dead
   * temporaries live only in registers unless they are live across blocks
   * at the end of a block, changed (dirty) values that are still needed are stored

4. MACHINE-DEPENDENT OPTIMIZATION: a peephole pass over the target code.

5. DAG-BASED CODE GENERATION (dag_codegen): a block is turned into a DAG, the
   nodes are ordered with the heuristic node-listing algorithm, and code is
   generated in that order (often fewer loads/stores than the original order).
"""

from __future__ import annotations

from optimizer import BlockDAG, Optimizer, build_blocks, _dag_step
from runtime import NEGATE
from tac import Const, Instr, TACFunction, TACProgram, is_const, is_temp

ARITH = {("+", "adad"): "ADD", ("-", "adad"): "SUB", ("*", "adad"): "MUL",
         ("/", "adad"): "DIV", ("%", "adad"): "MOD",
         ("+", "ashri"): "FADD", ("-", "ashri"): "FSUB", ("*", "ashri"): "FMUL",
         ("/", "ashri"): "FDIV", ("+", "nass"): "CAT"}
SET = {"<": "SLT", "<=": "SLE", ">": "SGT", ">=": "SGE", "==": "SEQ", "!=": "SNE"}
BRANCH = {"<": "BLT", "<=": "BLE", ">": "BGT", ">=": "BGE", "==": "BEQ", "!=": "BNE"}
CONVERT = {("adad", "ashri"): "I2F", ("ashri", "adad"): "F2I", ("adad", "harf"): "I2C",
           ("harf", "adad"): "C2I", ("harf", "ashri"): "C2F", ("ashri", "harf"): "F2C"}


# ============================================================================
# Operands and instructions
# ============================================================================

class Reg:
    def __init__(self, name): self.name = name
    def __str__(self): return self.name
    def __eq__(self, o): return isinstance(o, Reg) and o.name == self.name
    def __hash__(self): return hash(("reg", self.name))


class Imm:
    def __init__(self, const: Const): self.const = const
    def __str__(self): return f"#{self.const}"
    def __eq__(self, o): return isinstance(o, Imm) and o.const == self.const
    def __hash__(self): return hash(("imm", self.const))


class Mem:
    def __init__(self, name): self.name = name
    def __str__(self): return self.name
    def __eq__(self, o): return isinstance(o, Mem) and o.name == self.name
    def __hash__(self): return hash(("mem", self.name))


class Idx:
    def __init__(self, array, offset): self.array, self.offset = array, offset
    def __str__(self): return f"{self.array}({self.offset})"


class Lab:
    def __init__(self, name): self.name = name
    def __str__(self): return self.name


class Word:
    """A plain word operand (function name, type name)."""
    def __init__(self, text): self.text = text
    def __str__(self): return self.text


class MInstr:
    def __init__(self, op: str, *args, note: str = ""):
        self.op, self.args, self.note = op, list(args), note

    def cost(self) -> int:
        if self.op == "LABEL":
            return 0
        return 1 + sum(1 for a in self.args if isinstance(a, (Mem, Imm, Idx, Lab)))

    def text(self) -> str:
        return f"{self.op:<6}{', '.join(map(str, self.args))}".rstrip()

    def __str__(self):
        if self.op == "LABEL":
            return f"{self.args[0]}:"
        text = f"        {self.text()}"
        return f"{text:<40}; {self.note}" if self.note else text


class MFunction:
    def __init__(self, name, params, is_main, signature):
        self.name, self.params, self.is_main, self.signature = name, params, is_main, signature
        self.code: list[MInstr] = []


class MProgram:
    def __init__(self, globals_: set):
        self.functions: list[MFunction] = []
        self.globals = globals_

    def function(self, name):
        for f in self.functions:
            if f.name == name:
                return f
        raise KeyError(name)

    def instructions(self):
        return [i for f in self.functions for i in f.code if i.op != "LABEL"]

    def cost(self) -> int:
        return sum(i.cost() for i in self.instructions())


def format_asm(mp: MProgram, costs: bool = True) -> str:
    out = []
    for f in mp.functions:
        out.append(f"; ---------- {'main program' if f.is_main else f.signature} ----------")
        out.append(f"{f.name}:" if f.is_main else f"{f.name}:        ; params: {', '.join(f.params) or '-'}")
        for i in f.code:
            if i.op == "LABEL":
                out.append(str(i))
                continue
            line = f"        {i.text():<30}"
            if costs:
                line += f" [{i.cost()}]"
            if i.note:
                line += f"   ; {i.note}"
            out.append(line.rstrip())
        out.append("")
    n = len(mp.instructions())
    out.append(f"; {n} instructions, total static cost {mp.cost()}")
    return "\n".join(out)


# ============================================================================
# The code generator
# ============================================================================

class CodeGenerator:
    def __init__(self, prog: TACProgram, nregs: int = 4):
        if nregs < 2:
            raise ValueError("at least 2 registers are needed")
        self.prog = prog
        self.nregs = nregs
        self.info = Optimizer(prog)              # liveness + MOD/REF of calls
        self.mp = MProgram(prog.globals)
        self.stats = {"loads": 0, "stores": 0, "spills": 0}
        self.temp_regs: dict = {}                # temporary -> registers it was given
        self.peephole_log: list = []

    # ---------------- driver ----------------

    def generate(self) -> MProgram:
        for f in self.prog.functions:
            mf = MFunction(f.name, f.params, f.is_main, f.signature)
            self.mp.functions.append(mf)
            self.mf, self.f = mf, f
            blocks = build_blocks(f.code)
            _, live_out = self.info.liveness(f, blocks)
            for b in blocks:
                self.block(b.instrs, live_out[b.id])
        return self.mp

    def emit(self, op, *args, note=""):
        self.mf.code.append(MInstr(op, *args, note=note))

    # ---------------- descriptors ----------------

    def reset(self):
        self.reg = {f"R{k}": set() for k in range(self.nregs)}   # register descriptors
        self.loc = {}                                             # address descriptors

    def locations(self, x) -> set:
        return self.loc.setdefault(x, {"mem"})

    def in_reg(self, x):
        for r in sorted(self.locations(x) - {"mem"}):
            return r
        return None

    def clear(self, r):
        for n in self.reg[r]:
            self.locations(n).discard(r)
        self.reg[r] = set()

    def store(self, name, r, why=""):
        self.emit("ST", Mem(name), Reg(r), note=why)
        self.locations(name).add("mem")
        self.stats["stores"] += 1

    def needs_saving(self, name, live) -> bool:
        return "mem" not in self.locations(name) and name in live

    def get_reg(self, live, avoid=()) -> str:
        """getReg: a free register, else one whose values are safe to drop, else spill."""
        regs = [r for r in self.reg if r not in avoid]
        if not regs:
            # Every register holds an operand of this instruction. The result may
            # overwrite an operand register (operands are read first), after
            # saving any value in it that is still needed.
            regs = list(self.reg)
        for r in regs:
            if not self.reg[r]:
                return r
        for r in regs:
            if all(not self.needs_saving(n, live) for n in self.reg[r]):
                self.clear(r)
                return r
        # spill: the register needing the fewest stores
        r = min(regs, key=lambda r: (sum(self.needs_saving(n, live) for n in self.reg[r]), r))
        for n in sorted(self.reg[r]):
            if self.needs_saving(n, live):
                self.store(n, r, why="spill")
                self.stats["spills"] += 1
        self.clear(r)
        return r

    def load(self, x, live, avoid=()) -> str:
        """Make sure value x is in a register; return that register."""
        if is_const(x):
            r = self.get_reg(live, avoid)
            self.emit("LD", Reg(r), Imm(x))
            self.stats["loads"] += 1
            return r
        r = self.in_reg(x)
        if r is not None:
            return r
        r = self.get_reg(live, avoid)
        self.emit("LD", Reg(r), Mem(x))
        self.stats["loads"] += 1
        self.reg[r].add(x)
        self.locations(x).add(r)
        return r

    def src(self, x, live, avoid=()):
        """Operand that may be an immediate: constants stay immediates."""
        return Imm(x) if is_const(x) else Reg(self.load(x, live, avoid))

    def define(self, x, r) -> None:
        """x now lives ONLY in register r (memory copy is stale)."""
        for other in self.reg:
            if other != r:
                self.reg[other].discard(x)
        for n in self.reg[r]:
            if n != x:
                self.locations(n).discard(r)
        self.reg[r] = {x}
        self.loc[x] = {r}
        if is_temp(x):
            self.temp_regs.setdefault(x, [])
            if r not in self.temp_regs[x]:
                self.temp_regs[x].append(r)

    def result_reg(self, y_reg, y, live, avoid, res=None) -> str:
        """Reuse y's register for the result when y is dead AFTER this instruction
        (or when the result overwrites y itself, as in x = x + 1)."""
        if is_const(y):
            return y_reg                      # the register only held a loaded constant
        if y_reg is not None and self.reg[y_reg] == {y} and (y not in self.after_now or y == res):
            return y_reg
        return self.get_reg(live, avoid)

    def save_dirty(self, names_to_keep, why):
        for r in sorted(self.reg):
            for n in sorted(self.reg[r]):
                if "mem" not in self.locations(n) and n in names_to_keep:
                    self.store(n, r, why=why)

    # ---------------- one basic block ----------------

    def live_after(self, instrs, live_out):
        live = set(live_out)
        out = [None] * len(instrs)
        for k in range(len(instrs) - 1, -1, -1):
            out[k] = set(live)
            ins = instrs[k]
            if ins.defs():
                live.discard(ins.defs())
            live |= set(ins.uses())
            if ins.op == "call":
                live |= self.info.call_ref(ins)
        return out

    def block(self, instrs, live_out) -> None:
        self.reset()
        after = self.live_after(instrs, live_out)
        # values that must be in memory when the block ends
        keep_at_end = set(live_out) | {n for i in instrs for n in [i.defs()] if n and not is_temp(n)}
        ended = False
        for k, ins in enumerate(instrs):
            # While an instruction executes, its own operands are still needed.
            self.after_now = after[k]
            live = after[k] | set(ins.uses()) | (keep_at_end if ins.ends_block() else set())
            if ins.ends_block():
                ended = True
                self.terminator(ins, live, keep_at_end)
            else:
                self.instruction(ins, live)
        if not ended:
            self.save_dirty(keep_at_end, "end of block")

    def instruction(self, ins: Instr, live) -> None:
        op = ins.op
        if op == "label":
            self.emit("LABEL", Lab(ins.res))
        elif op == "copy":
            if is_const(ins.a1):
                r = self.get_reg(live)
                self.emit("LD", Reg(r), Imm(ins.a1), note=str(ins))
                self.stats["loads"] += 1
                self.define(ins.res, r)
            else:
                r = self.load(ins.a1, live | {ins.a1})
                # no instruction: x simply shares y's register (Dragon 8.6.2)
                for other in self.reg:
                    if other != r:
                        self.reg[other].discard(ins.res)
                self.reg[r].add(ins.res)
                self.loc[ins.res] = {r}
        elif op in ("bin", "un", "cast"):
            ry = self.load(ins.a1, live | {ins.a1} if isinstance(ins.a1, str) else live)
            if op == "bin":
                z = self.src(ins.a2, live | {ins.a1}, avoid=(ry,))
                opcode = SET[ins.oper] if ins.oper in SET else ARITH[(ins.oper, ins.ty)]
                rx = self.result_reg(ry, ins.a1, live, avoid=(ry, getattr(z, "name", None)), res=ins.res)
                self.emit(opcode, Reg(rx), Reg(ry), z, note=str(ins))
            elif op == "un":
                opcode = "NOT" if ins.oper == "laysa" else ("FNEG" if ins.ty == "ashri" else "NEG")
                rx = self.result_reg(ry, ins.a1, live, avoid=(ry,), res=ins.res)
                self.emit(opcode, Reg(rx), Reg(ry), note=str(ins))
            else:
                opcode = "STR" if ins.ty == "nass" else CONVERT.get((ins.a2, ins.ty), "LD")
                rx = self.result_reg(ry, ins.a1, live, avoid=(ry,))
                if opcode == "LD":
                    self.emit("LD", Reg(rx), Reg(ry), note=str(ins))
                else:
                    self.emit(opcode, Reg(rx), Reg(ry), note=str(ins))
            self.define(ins.res, rx)
        elif op == "aload":
            off = self.src(ins.a2, live)
            rx = self.get_reg(live, avoid=(getattr(off, "name", None),))
            self.emit("LDX", Reg(rx), Idx(ins.a1, off), note=str(ins))
            self.define(ins.res, rx)
        elif op == "astore":
            rv = self.load(ins.a2, live | ({ins.a2} if isinstance(ins.a2, str) else set()))
            off = self.src(ins.a1, live, avoid=(rv,))
            self.emit("STX", Idx(ins.res, off), Reg(rv), note=str(ins))
        elif op == "array":
            self.emit("ALLOC", Mem(ins.res), Imm(ins.a1), Word(ins.ty), note=str(ins))
        elif op == "param":
            self.emit("PARAM", self.src(ins.a1, live), note=str(ins))
        elif op == "call":
            # caller-saved: everything still needed must be in memory before the call
            keep = live | self.info.call_ref(ins) | {n for n in self.loc if not is_temp(n)}
            self.save_dirty(keep, "save before call")
            self.emit("CALL", Word(ins.a1), Imm(Const(ins.a2, "adad")), note=str(ins))
            for r in self.reg:
                self.clear(r)
            for n in self.info.call_mod(ins):
                self.loc[n] = {"mem"}
            if ins.res:
                r = self.get_reg(live)
                self.emit("LD", Reg(r), Reg("RV"), note=f"{ins.res} = return value")
                self.define(ins.res, r)
        elif op == "print":
            self.emit("PRINT", self.src(ins.a1, live), note=str(ins))
        elif op == "println":
            self.emit("PRINTLN")
        elif op == "read":
            for r in self.reg:
                self.reg[r].discard(ins.res)
            self.loc[ins.res] = {"mem"}
            self.emit("READ", Mem(ins.res), Word(ins.ty), note=str(ins))
        else:
            raise ValueError(op)

    def terminator(self, ins: Instr, live, keep_at_end) -> None:
        """Last instruction of a block: get operands, store what must survive, then jump."""
        op = ins.op
        if op == "goto":
            self.save_dirty(keep_at_end, "end of block")
            self.emit("BR", Lab(ins.res), note=str(ins))
        elif op in ("if", "iffalse"):
            ra = self.load(ins.a1, live | ({ins.a1} if isinstance(ins.a1, str) else set()))
            b = self.src(ins.a2, live, avoid=(ra,)) if ins.oper else None
            self.save_dirty(keep_at_end, "end of block")
            if ins.oper:
                rel = ins.oper if op == "if" else NEGATE[ins.oper]
                self.emit(BRANCH[rel], Reg(ra), b, Lab(ins.res), note=str(ins))
            else:
                self.emit("BNZ" if op == "if" else "BZ", Reg(ra), Lab(ins.res), note=str(ins))
        elif op == "return":
            value = self.src(ins.a1, live) if ins.a1 is not None else None
            self.save_dirty(self.prog.globals, "store globals before return")
            if value is None:
                self.emit("RET", note=str(ins))
            else:
                self.emit("RET", value, note=str(ins))
        elif op == "halt":
            self.emit("HALT")

    # ---------------- register-allocation report ----------------

    def allocation_report(self) -> str:
        rows = [f"  {t:<6} → {', '.join(rs)}" for t, rs in
                sorted(self.temp_regs.items(), key=lambda kv: int(kv[0][1:]))]
        s = self.stats
        return "\n".join([
            f"Registers available: {self.nregs} (R0..R{self.nregs - 1}) + RV for return values",
            f"Loads: {s['loads']}   Stores: {s['stores']}   Spills: {s['spills']}",
            "Temporaries and the registers assigned to them:",
            *(rows or ["  (none)"]),
        ])


# ============================================================================
# Machine-dependent optimization: peephole
# ============================================================================

def _imm_value(a):
    return a.const.value if isinstance(a, Imm) and not isinstance(a.const.value, (bool, str)) else None


def peephole(mp: MProgram) -> list:
    """Optimize the target code in place. Returns the list of (rule, before, after)."""
    log = []
    for f in mp.functions:
        changed = True
        while changed:
            changed = False
            code = f.code
            labels = {i.args[0].name: k for k, i in enumerate(code) if i.op == "LABEL"}
            out = []
            k = 0
            while k < len(code):
                i = code[k]
                nxt = code[k + 1] if k + 1 < len(code) else None
                # 1. redundant load after store:  ST x, Ri ; LD Rj, x
                if i.op == "ST" and nxt and nxt.op == "LD" and isinstance(nxt.args[1], Mem) \
                        and nxt.args[1] == i.args[0]:
                    out.append(i)
                    if nxt.args[0] == i.args[1]:
                        log.append(("redundant load eliminated", f"{i.op} {i.args[0]}, {i.args[1]} ; LD {nxt.args[0]}, {nxt.args[1]}", "LD removed"))
                    else:
                        out.append(MInstr("LD", nxt.args[0], i.args[1], note=nxt.note))
                        log.append(("load replaced by register move", f"LD {nxt.args[0]}, {nxt.args[1]}",
                                    f"LD {nxt.args[0]}, {i.args[1]}"))
                    k += 2
                    changed = True
                    continue
                # 2. move to itself
                if i.op == "LD" and isinstance(i.args[1], Reg) and i.args[0] == i.args[1]:
                    log.append(("useless move removed", f"LD {i.args[0]}, {i.args[1]}", "(removed)"))
                    k += 1
                    changed = True
                    continue
                # 3. algebraic identities on target code
                v = _imm_value(i.args[2]) if len(i.args) == 3 and i.op in (
                    "ADD", "SUB", "MUL", "DIV", "FADD", "FSUB", "FMUL", "FDIV") else None
                if v is not None and ((i.op in ("ADD", "SUB", "FADD", "FSUB") and v == 0) or
                                      (i.op in ("MUL", "DIV", "FMUL", "FDIV") and v == 1)):
                    before = f"{i.op} {', '.join(map(str, i.args))}"
                    if i.args[0] != i.args[1]:
                        out.append(MInstr("LD", i.args[0], i.args[1], note=i.note))
                    log.append(("algebraic identity", before, "LD/removed"))
                    k += 1
                    changed = True
                    continue
                # 4. INC / DEC for +1 / -1 on the same register
                if i.op in ("ADD", "SUB") and v == 1 and i.args[0] == i.args[1]:
                    new = MInstr("INC" if i.op == "ADD" else "DEC", i.args[0], note=i.note)
                    log.append(("use of INC/DEC (cheaper instruction)",
                                f"{i.op} {', '.join(map(str, i.args))}", str(new).strip().split(";")[0].strip()))
                    out.append(new)
                    k += 1
                    changed = True
                    continue
                # 5. strength reduction: MUL by a power of two → shift left
                if i.op == "MUL" and v and v > 1 and (v & (v - 1)) == 0:
                    sh = v.bit_length() - 1
                    new = MInstr("SHL", i.args[0], i.args[1], Imm(Const(sh, "adad")), note=i.note)
                    log.append(("strength reduction (MUL → SHL)",
                                f"MUL {', '.join(map(str, i.args))}", f"SHL {i.args[0]}, {i.args[1]}, #{sh}"))
                    out.append(new)
                    k += 1
                    changed = True
                    continue
                # 6. jump to a jump
                if i.op == "BR" or i.op.startswith("B") and i.op not in ("BR",) and isinstance(i.args[-1], Lab):
                    target = i.args[-1].name
                    t = labels.get(target)
                    j = t + 1 if t is not None else None
                    while j is not None and j < len(code) and code[j].op == "LABEL":
                        j += 1
                    if j is not None and j < len(code) and code[j].op == "BR" and \
                            code[j].args[0].name != target:
                        new = MInstr(i.op, *i.args[:-1], code[j].args[0], note=i.note)
                        log.append(("jump to jump", f"{i.op} … {target}", f"{i.op} … {code[j].args[0]}"))
                        out.append(new)
                        k += 1
                        changed = True
                        continue
                # 7. branch to the next instruction
                if i.op == "BR":
                    j = k + 1
                    following = set()
                    while j < len(code) and code[j].op == "LABEL":
                        following.add(code[j].args[0].name)
                        j += 1
                    if i.args[0].name in following:
                        log.append(("branch to next instruction removed", f"BR {i.args[0]}", "(removed)"))
                        k += 1
                        changed = True
                        continue
                out.append(i)
                # 8. unreachable code after an unconditional jump / return / halt
                if i.op in ("BR", "RET", "HALT"):
                    j = k + 1
                    while j < len(code) and code[j].op != "LABEL":
                        log.append(("unreachable instruction removed", str(code[j]).strip(), "(removed)"))
                        j += 1
                        changed = True
                    k = j
                    continue
                k += 1
            # drop labels nobody jumps to
            used = {a.name for i in out if i.op != "LABEL" for a in i.args if isinstance(a, Lab)}
            out = [i for i in out if i.op != "LABEL" or i.args[0].name in used]
            # 9. redundant load: the register still holds that variable
            #    (tracked along straight-line code; reset at labels and calls)
            holds, kept = {}, []
            for i in out:
                if i.op in ("LABEL", "CALL"):
                    holds = {}
                elif i.op == "LD" and isinstance(i.args[1], Mem) and \
                        holds.get(i.args[0].name) == i.args[1].name:
                    log.append(("redundant load eliminated (value still in register)",
                                i.text(), "(removed)"))
                    changed = True
                    continue
                elif i.op == "LD" and isinstance(i.args[1], Mem):
                    holds[i.args[0].name] = i.args[1].name
                elif i.op == "ST":
                    holds = {r: x for r, x in holds.items() if x != i.args[0].name}
                    holds[i.args[1].name] = i.args[0].name
                elif i.op == "READ":
                    holds = {r: x for r, x in holds.items() if x != i.args[0].name}
                elif i.args and isinstance(i.args[0], Reg) and i.op not in (
                        "BLT", "BLE", "BGT", "BGE", "BEQ", "BNE", "BNZ", "BZ", "PARAM", "PRINT", "RET"):
                    holds.pop(i.args[0].name, None)                 # register overwritten
                kept.append(i)
            f.code = kept
    return log


# ============================================================================
# DAG-based code generation (demonstration on each basic block)
# ============================================================================

def heuristic_order(dag: BlockDAG) -> list:
    """Dragon Book heuristic node listing; evaluation order = reverse of the listing."""
    interior = [n for n in dag.nodes if not n.leaf]
    parents = {n.id: set() for n in dag.nodes}
    for n in dag.nodes:
        for k in n.kids:
            parents[k].add(n.id)
    listed = []
    while len(listed) < len(interior):
        cand = [n for n in interior if n.id not in listed and parents[n.id] <= set(listed)]
        if not cand:
            break
        n = cand[0]
        listed.append(n.id)
        while n.kids:
            m = dag.nodes[n.kids[0]]
            if m.leaf or m.id in listed or not parents[m.id] <= set(listed):
                break
            listed.append(m.id)
            n = m
    return list(reversed(listed))


def dag_block_to_tac(instrs: list, globals_: set) -> list:
    """Rebuild a straight-line block from its DAG in heuristic order."""
    dag = BlockDAG(globals_)
    creator = {}
    for ins in instrs:
        nid, reused = _dag_step(dag, ins)
        if nid is not None and not reused:
            creator[nid] = ins
        elif nid is not None:
            dag.attach(ins.res, nid)
    order = heuristic_order(dag)
    out, name_of, counter = [], {}, [0]

    def operand(nid):
        node = dag.nodes[nid]
        if nid in name_of:
            return name_of[nid]
        if node.leaf:
            text = node.label
            for ins in instrs:
                for x in (ins.a1, ins.a2):
                    if is_const(x) and str(x) == text:
                        return x
            return text[:-1] if text.endswith("0") else text
        raise KeyError(nid)

    # Names whose INITIAL value (leaf "x0") is still read by some node: assigning
    # x early would destroy that value, so such assignments are delayed.
    leaf_names_read = {operand(k) for n in dag.nodes if not n.leaf for k in n.kids
                       if dag.nodes[k].leaf and dag.nodes[k].label.endswith("0")
                       and isinstance(operand(k), str)}
    delayed = []
    for nid in order:
        node = dag.nodes[nid]
        names = [a for a in node.attached if dag.cur.get(a) == nid]
        user = [a for a in names if not is_temp(a)]
        target = user[0] if user else (names[0] if names else None)
        if target is None or target in leaf_names_read:
            counter[0] += 1
            actual = f"t{9000 + counter[0]}"         # a fresh temporary
        else:
            actual = target
        model = creator[nid]
        kids = [operand(k) for k in node.kids]
        second = kids[1] if len(kids) > 1 else (model.a2 if model.op == "cast" else None)
        out.append(Instr(model.op, kids[0], second, actual, oper=model.oper, ty=model.ty))
        name_of[nid] = actual
        for extra in user:
            if extra != actual:
                delayed.append(Instr("copy", actual, res=extra))
    # variables that end up equal to a leaf (x = a, x = 5) read OLD values: before the delayed ones
    for name, nid in dag.cur.items():
        node = dag.nodes[nid]
        if node.leaf and not is_temp(name) and operand(nid) != name:
            out.append(Instr("copy", operand(nid), res=name))
    return out + delayed


def dag_codegen_report(prog: TACProgram, nregs: int = 4) -> str:
    """For every straight-line block with 2+ operations: original order vs DAG order."""
    out = []
    for f in prog.functions:
        for b in build_blocks(f.code):
            # maximal runs of straight-line arithmetic inside the block
            runs, cur = [], []
            for i in b.instrs:
                if i.op in ("bin", "un", "cast", "copy"):
                    cur.append(i)
                else:
                    runs.append((cur, b.instrs[b.instrs.index(i):]))
                    cur = []
            runs.append((cur, []))
            for body, rest in runs:
                if sum(i.op != "copy" for i in body) < 2:
                    continue
                later = {u for i in rest for u in i.uses()}
                live = {i.res for i in body if not is_temp(i.res)} | \
                    {i.res for i in body if i.res in later}
                out.extend(_dag_compare(f, b, body, live, prog, nregs))
    return "\n".join(out) if out else "(no straight-line runs with two or more operations)"


def _dag_compare(f, b, body, live, prog, nregs) -> list:
    """Code for one straight-line run: in the original order and in DAG order."""
    plain = _block_code(body, live, prog, nregs)
    reordered = dag_block_to_tac(body, prog.globals)
    dagc = _block_code(reordered, live, prog, nregs)
    show = lambda code: [f"    {i.text():<28} [{i.cost()}]" for i in code]
    return [f"{'main' if f.is_main else f.signature}, {b.name()}:",
            "  TAC (original order):      " + " ; ".join(map(str, body)),
            "  TAC rebuilt from the DAG:  " + " ; ".join(map(str, reordered)),
            f"  code in original order (cost {sum(i.cost() for i in plain)}):", *show(plain),
            f"  code in DAG heuristic order (cost {sum(i.cost() for i in dagc)}):", *show(dagc), ""]


def _block_code(instrs, live_out, prog, nregs):
    cg = CodeGenerator(prog, nregs)
    cg.mf = MFunction("tmp", [], True, "tmp")
    cg.f = prog.main
    cg.block(instrs, live_out)
    return [i for i in cg.mf.code]


def generate(prog: TACProgram, nregs: int = 4, optimize_target: bool = True):
    """Returns (MProgram, CodeGenerator, peephole log, cost before peephole)."""
    cg = CodeGenerator(prog, nregs)
    mp = cg.generate()
    before = mp.cost()
    log = peephole(mp) if optimize_target else []
    return mp, cg, log, before
