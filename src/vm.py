"""
vm.py — The Nur Virtual Machine (NVM): executes the target code of Phase 7.

The machine has
  * registers R0..R(k-1) and RV (return value)
  * memory: one global area + one frame (activation record) per function call
  * a parameter stack filled by PARAM and consumed by CALL

It also counts executed instructions and their total COST (same cost model
as the code generator), so optimized and unoptimized code can be compared.
"""

from __future__ import annotations

from codegen import Idx, Imm, Lab, Mem, MProgram, Reg, Word
from runtime import InputSource, NurRuntimeError, binop, convert, fmt, unop
from tac import ArrayValue

INT_OPS = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "MOD": "%"}
FLOAT_OPS = {"FADD": "+", "FSUB": "-", "FMUL": "*", "FDIV": "/"}
SET_OPS = {"SLT": "<", "SLE": "<=", "SGT": ">", "SGE": ">=", "SEQ": "==", "SNE": "!="}
BRANCHES = {"BLT": "<", "BLE": "<=", "BGT": ">", "BGE": ">=", "BEQ": "==", "BNE": "!="}
CONVERSIONS = {"I2F": "ashri", "F2I": "adad", "I2C": "harf", "C2I": "adad",
               "C2F": "ashri", "F2C": "harf", "STR": "nass"}


class VMFrame:
    def __init__(self, fn, env, return_pc=None):
        self.fn, self.env, self.pc = fn, env, 0
        self.labels = {i.args[0].name: k for k, i in enumerate(fn.code) if i.op == "LABEL"}


class VM:
    def __init__(self, mp: MProgram, inputs=None, max_steps: int = 2_000_000, trace: bool = False,
                 stream=None):
        self.mp = mp
        # stream: if given (e.g. sys.stdout), output is written IMMEDIATELY, so a
        # prompt printed by itba appears before iqra waits for the user's input.
        self.stream = stream
        self.input = InputSource(inputs)
        self.max_steps = max_steps
        self.trace = trace
        self.regs: dict = {}
        self.globals: dict = {}
        self.out: list = []
        self.line: list = []
        self.steps = 0
        self.cost = 0
        self.trace_lines: list = []

    # ---------------- operands ----------------

    def value(self, fr, a):
        if isinstance(a, Reg):
            if a.name not in self.regs:
                raise NurRuntimeError(f"register {a.name} is read before it is set")
            return self.regs[a.name]
        if isinstance(a, Imm):
            return a.const.value
        if isinstance(a, Mem):
            return self.load(fr, a.name)
        raise ValueError(a)

    def load(self, fr, name):
        if name in fr.env:
            return fr.env[name]
        if name in self.globals:
            return self.globals[name]
        raise NurRuntimeError(f"'{name}' is used before it has a value")

    def store(self, fr, name, v):
        if name in self.mp.globals and name not in fr.env:
            self.globals[name] = v
        else:
            fr.env[name] = v

    def element(self, fr, idx: Idx):
        arr = self.load(fr, idx.array)
        return arr, arr.index(self.value(fr, idx.offset))

    # ---------------- execution ----------------

    def run(self) -> str:
        main = self.mp.functions[0]
        frames = [VMFrame(main, self.globals)]
        params = []
        returns = []                                   # caller frames to go back to
        while True:
            fr = frames[-1]
            if fr.pc >= len(fr.fn.code):
                raise NurRuntimeError(f"fell off the end of {fr.fn.name}")
            i = fr.fn.code[fr.pc]
            fr.pc += 1
            if i.op == "LABEL":
                continue
            self.steps += 1
            self.cost += i.cost()
            if self.steps > self.max_steps:
                raise NurRuntimeError(f"stopped after {self.max_steps} instructions (infinite loop?)")
            if self.trace:
                self.trace_lines.append(f"{fr.fn.name:>12} | {str(i).strip()}")
            op, a = i.op, i.args
            v = lambda x: self.value(fr, x)
            if op == "LD":
                self.regs[a[0].name] = self.regs["RV"] if isinstance(a[1], Reg) and a[1].name == "RV" \
                    else v(a[1])
            elif op == "ST":
                self.store(fr, a[0].name, v(a[1]))
            elif op == "LDX":
                arr, k = self.element(fr, a[1])
                self.regs[a[0].name] = arr.data[k]
            elif op == "STX":
                arr, k = self.element(fr, a[0])
                arr.data[k] = v(a[1])
            elif op == "ALLOC":
                self.store(fr, a[0].name, ArrayValue(a[0].name, a[2].text, a[1].const.value))
            elif op in INT_OPS:
                self.regs[a[0].name] = binop(INT_OPS[op], v(a[1]), v(a[2]), "adad")
            elif op in FLOAT_OPS:
                self.regs[a[0].name] = binop(FLOAT_OPS[op], v(a[1]), v(a[2]), "ashri")
            elif op == "CAT":
                self.regs[a[0].name] = v(a[1]) + v(a[2])
            elif op in SET_OPS:
                self.regs[a[0].name] = binop(SET_OPS[op], v(a[1]), v(a[2]), None)
            elif op in ("NEG", "FNEG"):
                self.regs[a[0].name] = unop("-", v(a[1]))
            elif op == "NOT":
                self.regs[a[0].name] = unop("laysa", v(a[1]))
            elif op in CONVERSIONS:
                self.regs[a[0].name] = convert(v(a[1]), CONVERSIONS[op])
            elif op == "INC":
                self.regs[a[0].name] = v(a[0]) + 1
            elif op == "DEC":
                self.regs[a[0].name] = v(a[0]) - 1
            elif op == "SHL":
                self.regs[a[0].name] = v(a[1]) << v(a[2])
            elif op == "BR":
                fr.pc = fr.labels[a[0].name]
            elif op in BRANCHES:
                if binop(BRANCHES[op], v(a[0]), v(a[1]), None):
                    fr.pc = fr.labels[a[2].name]
            elif op in ("BNZ", "BZ"):
                if bool(v(a[0])) == (op == "BNZ"):
                    fr.pc = fr.labels[a[1].name]
            elif op == "PARAM":
                params.append(v(a[0]))
            elif op == "CALL":
                fn = self.mp.function(a[0].text)
                n = a[1].const.value
                args = params[len(params) - n:] if n else []
                del params[len(params) - n:]
                frames.append(VMFrame(fn, dict(zip(fn.params, args))))
            elif op == "RET":
                self.regs["RV"] = v(a[0]) if a else None
                frames.pop()
            elif op == "PRINT":
                text = fmt(v(a[0]))
                self.line.append(text)
                if self.stream is not None:
                    self.stream.write(text)
                    self.stream.flush()
            elif op == "PRINTLN":
                self.out.append("".join(self.line))
                self.line = []
                if self.stream is not None:
                    self.stream.write("\n")
                    self.stream.flush()
            elif op == "READ":
                self.store(fr, a[0].name, self.input.next(a[1].text))
            elif op == "HALT":
                break
            else:
                raise ValueError(op)
        if self.line:
            self.out.append("".join(self.line))
        return "\n".join(self.out)


def run_vm(mp: MProgram, inputs=None, max_steps: int = 2_000_000, trace: bool = False,
           stream=None):
    """Returns (output, executed instructions, dynamic cost, vm).
    With stream=sys.stdout the output also appears while the program runs."""
    vm = VM(mp, inputs, max_steps, trace, stream)
    text = vm.run()
    return text, vm.steps, vm.cost, vm
