"""
tac.py — Phase 5: Intermediate Code Generation (Three-Address Code).

Three-address code (TAC): every instruction has at most ONE operator and
at most three addresses (two operands + one result), e.g.

    t1 = b * c
    a  = t1 + d
    if a < 10 goto L1

Instructions are stored as QUADRUPLES (op, arg1, arg2, result) in the class
Instr. The generator walks the annotated AST from Phase 4 (a syntax-directed
translation: each AST node has a translation rule).

Contents
  Const, Instr, TACFunction, TACProgram   the representation
  TACGenerator                            AST → TAC
  TACInterpreter                          runs TAC (to check the translation)
"""

from __future__ import annotations

import re

import ast_nodes as A
from nur_types import BOOL, CHAR, FLOAT, INT, STRING, VOID, is_array
from runtime import (
    InputSource, NurRuntimeError, NEGATE, binop, convert, default_value, fmt, unop, width,
)

_TEMP = re.compile(r"^t\d+$")


def is_temp(x) -> bool:
    return isinstance(x, str) and bool(_TEMP.match(x))


# ============================================================================
# Representation
# ============================================================================

class Const:
    """A constant operand, e.g. 5, 2.5, 'a', "text", sahih."""

    __slots__ = ("value", "ty")

    def __init__(self, value, ty: str):
        self.value = value
        self.ty = ty

    def __eq__(self, other):
        return isinstance(other, Const) and self.ty == other.ty and self.value == other.value \
            and type(self.value) is type(other.value)

    def __hash__(self):
        return hash((self.ty, self.value))

    def __repr__(self):
        return str(self)

    def __str__(self):
        v = self.value
        if self.ty == BOOL:
            return "sahih" if v else "khata"
        if self.ty == STRING:
            return '"' + v.encode("unicode_escape").decode() + '"'
        if self.ty == CHAR:
            return "'" + v.encode("unicode_escape").decode() + "'"
        return repr(v) if self.ty == FLOAT else str(v)


def is_const(x) -> bool:
    return isinstance(x, Const)


class Instr:
    """
    One TAC instruction (quadruple).

    op        meaning                         printed as
    -------   -----------------------------   -----------------------------
    copy      res = a1                        x = y
    bin       res = a1 oper a2                t1 = a + b      (oper: + - * / % < <= > >= == !=)
    un        res = oper a1                   t1 = - a        (oper: - laysa)
    cast      res = (ty) a1                   t1 = (ashri) x  (a2 = source type)
    aload     res = a1[a2]                    t1 = arr[t2]    (a2 = byte offset)
    astore    res[a1] = a2                    arr[t2] = x
    array     allocate array res              array arr[5] : adad   (a1 = element count)
    label     res:                            L1:
    goto      goto res                        goto L1
    if        if a1 [oper a2] goto res        if a < b goto L1
    iffalse   ifFalse a1 [oper a2] goto res   ifFalse a < b goto L2
    param     param a1                        param x
    call      res = call a1, a2               t1 = call jama_adad_adad, 2
    return    return [a1]                     return t1
    print     print a1                        print x
    println   println                         println
    read      read res                        read x          (ty = type to read)
    halt      halt                            halt
    """

    __slots__ = ("op", "a1", "a2", "res", "oper", "ty")

    def __init__(self, op, a1=None, a2=None, res=None, oper=None, ty=None):
        self.op, self.a1, self.a2, self.res, self.oper, self.ty = op, a1, a2, res, oper, ty

    def copy(self) -> "Instr":
        return Instr(self.op, self.a1, self.a2, self.res, self.oper, self.ty)

    # -------- data-flow helpers (used by the optimizer and code generator) --------

    def defs(self):
        """The scalar name this instruction assigns, or None."""
        if self.op in ("copy", "bin", "un", "cast", "aload", "read") or \
                (self.op == "call" and self.res is not None):
            return self.res
        return None

    def uses(self) -> list:
        """Scalar names this instruction reads (array names excluded)."""
        if self.op in ("copy", "un", "cast", "param", "print", "return", "if", "iffalse"):
            ops = [self.a1, self.a2] if self.op in ("if", "iffalse") else [self.a1]
        elif self.op == "bin":
            ops = [self.a1, self.a2]
        elif self.op == "aload":
            ops = [self.a2]
        elif self.op == "astore":
            ops = [self.a1, self.a2]
        else:
            ops = []
        return [x for x in ops if isinstance(x, str)]

    def operand_fields(self) -> list:
        """Names of the fields holding scalar operands that may be replaced."""
        if self.op in ("copy", "un", "cast", "param", "print", "return"):
            return ["a1"]
        if self.op in ("bin", "if", "iffalse"):
            return ["a1", "a2"]
        if self.op == "aload":
            return ["a2"]
        if self.op == "astore":
            return ["a1", "a2"]
        return []

    def is_jump(self) -> bool:
        return self.op in ("goto", "if", "iffalse")

    def ends_block(self) -> bool:
        return self.op in ("goto", "if", "iffalse", "return", "halt")

    def has_side_effect(self) -> bool:
        return self.op in ("call", "read", "print", "println", "astore", "param",
                           "return", "halt", "array", "label", "goto", "if", "iffalse")

    def __str__(self):
        o = self.op
        if o == "copy":
            return f"{self.res} = {self.a1}"
        if o == "bin":
            return f"{self.res} = {self.a1} {self.oper} {self.a2}"
        if o == "un":
            return f"{self.res} = {self.oper} {self.a1}"
        if o == "cast":
            return f"{self.res} = ({self.ty}) {self.a1}"
        if o == "aload":
            return f"{self.res} = {self.a1}[{self.a2}]"
        if o == "astore":
            return f"{self.res}[{self.a1}] = {self.a2}"
        if o == "array":
            return f"array {self.res}[{self.a1}] : {self.ty}"
        if o == "label":
            return f"{self.res}:"
        if o == "goto":
            return f"goto {self.res}"
        if o in ("if", "iffalse"):
            kw = "if" if o == "if" else "ifFalse"
            cond = f"{self.a1} {self.oper} {self.a2}" if self.oper else f"{self.a1}"
            return f"{kw} {cond} goto {self.res}"
        if o == "param":
            return f"param {self.a1}"
        if o == "call":
            call = f"call {self.a1}, {self.a2}"
            return f"{self.res} = {call}" if self.res else call
        if o == "return":
            return f"return {self.a1}" if self.a1 is not None else "return"
        if o == "print":
            return f"print {self.a1}"
        if o == "read":
            return f"read {self.res}"
        return o                                   # println, halt


class TACFunction:
    def __init__(self, name: str, params: list, is_main: bool = False, signature: str = ""):
        self.name = name                  # label, e.g. "main", "jama_adad_adad"
        self.params = params              # formal parameter names
        self.is_main = is_main
        self.signature = signature or name
        self.code: list[Instr] = []
        self.layout = []                  # (name, type, width, offset) for declarations

    def header(self) -> str:
        if self.is_main:
            return "main:"
        return f"func {self.name}({', '.join(self.params)}):      # {self.signature}"


class TACProgram:
    def __init__(self):
        self.functions: list[TACFunction] = []
        self.globals: set = set()          # names stored in global memory

    @property
    def main(self) -> TACFunction:
        return self.functions[0]

    def function(self, name: str) -> TACFunction:
        for f in self.functions:
            if f.name == name:
                return f
        raise KeyError(name)

    def count(self) -> int:
        return sum(1 for f in self.functions for i in f.code if i.op != "label")

    def copy(self) -> "TACProgram":
        p = TACProgram()
        p.globals = set(self.globals)
        for f in self.functions:
            g = TACFunction(f.name, list(f.params), f.is_main, f.signature)
            g.code = [i.copy() for i in f.code]
            g.layout = list(f.layout)
            p.functions.append(g)
        return p


def format_tac(prog: TACProgram, numbered: bool = True) -> str:
    out = []
    for f in prog.functions:
        out.append(f.header())
        n = 0
        for ins in f.code:
            if ins.op == "label":
                out.append(f"{ins}")
            else:
                n += 1
                out.append(f"  {n:>3}:  {ins}" if numbered else f"        {ins}")
        out.append("")
    return "\n".join(out).rstrip()


def quad(ins: Instr):
    """(op, arg1, arg2, result) — the quadruple form of one instruction."""
    s = lambda x: "" if x is None else str(x)
    o = ins.op
    if o == "bin":
        return ins.oper, s(ins.a1), s(ins.a2), s(ins.res)
    if o == "un":
        return ("minus" if ins.oper == "-" else ins.oper), s(ins.a1), "", s(ins.res)
    if o == "copy":
        return "=", s(ins.a1), "", s(ins.res)
    if o == "cast":
        return f"({ins.ty})", s(ins.a1), "", s(ins.res)
    if o == "aload":
        return "=[]", s(ins.a1), s(ins.a2), s(ins.res)
    if o == "astore":
        return "[]=", s(ins.a1), s(ins.a2), s(ins.res)
    if o in ("if", "iffalse"):
        return (o if not ins.oper else f"{o} {ins.oper}"), s(ins.a1), s(ins.a2), s(ins.res)
    if o == "call":
        return "call", s(ins.a1), s(ins.a2), s(ins.res)
    if o in ("goto", "label", "read", "array"):
        return o, s(ins.a1) if o == "array" else "", "", s(ins.res)
    return o, s(ins.a1), "", ""


def format_quads(prog: TACProgram) -> str:
    out = []
    for f in prog.functions:
        out.append(f.header())
        rows = [(str(k), *quad(i)) for k, i in enumerate(f.code)]
        headers = ("#", "op", "arg1", "arg2", "result")
        w = [max(len(r[c]) for r in rows + [headers]) for c in range(5)]
        line = lambda r: "  " + "  ".join(v.ljust(x) for v, x in zip(r, w)).rstrip()
        out += [line(headers), "  " + "-" * (sum(w) + 8)] + [line(r) for r in rows] + [""]
    return "\n".join(out).rstrip()


def format_layout(prog: TACProgram) -> str:
    """Storage layout (Dragon Book 6.3): every declared name gets a width and an offset."""
    rows = []
    for f in prog.functions:
        scope = "global" if f.is_main else f.signature
        for name, ty, w, off in f.layout:
            rows.append((scope, name, ty, str(w), str(off)))
    if not rows:
        return "(no declarations)"
    headers = ("SCOPE", "NAME", "TYPE", "WIDTH", "OFFSET")
    widths = [max(len(r[i]) for r in rows + [headers]) for i in range(5)]
    line = lambda r: "  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip()
    return "\n".join([line(headers), "-" * len(line(headers))] + [line(r) for r in rows])


# ============================================================================
# Generator: AST → TAC
# ============================================================================

class TACGenerator:
    def __init__(self):
        self.prog = TACProgram()
        self.ntemp = 0
        self.nlabel = 0
        self.fn: TACFunction | None = None
        self.names: dict = {}            # id(Symbol) -> TAC name
        self.used: set = set()           # names used in the current function
        self.main_names: set = set()
        self.offset = 0
        self.breaks: list = []
        self.conts: list = []

    # ---------------- helpers ----------------

    def temp(self) -> str:
        self.ntemp += 1
        return f"t{self.ntemp}"

    def label(self) -> str:
        self.nlabel += 1
        return f"L{self.nlabel}"

    def emit(self, op, a1=None, a2=None, res=None, oper=None, ty=None) -> Instr:
        ins = Instr(op, a1, a2, res, oper, ty)
        self.fn.code.append(ins)
        return ins

    def name_of(self, sym) -> str:
        """A unique TAC name for a symbol (shadowed names get a suffix: x_2)."""
        key = id(sym)
        if key in self.names:
            return self.names[key]
        base, k = sym.name, 1
        name = base
        while name in self.used or (not self.fn.is_main and name in self.main_names) \
                or _TEMP.match(name) or re.match(r"^L\d+$", name):
            k += 1
            name = f"{base}_{k}"
        self.used.add(name)
        self.names[key] = name
        ty = sym.type
        w = ty.size * width(ty.elem) if is_array(ty) else width(ty)
        self.fn.layout.append((name, str(ty), w, self.offset))
        self.offset += w
        return name

    # ---------------- program ----------------

    def generate(self, program: A.Program) -> TACProgram:
        self.fn = TACFunction("main", [], is_main=True)
        self.prog.functions.append(self.fn)
        for item in program.body:
            if not isinstance(item, A.FunctionDef):
                self.stmt(item)
        self.emit("halt")
        self.main_names = set(self.used)
        self.prog.globals = set(self.used)
        for item in program.body:
            if isinstance(item, A.FunctionDef):
                self.function(item)
        return self.prog

    def function(self, fd: A.FunctionDef) -> None:
        fsym = fd.symbol
        self.fn = TACFunction(fsym.label, [], signature=fsym.signature)
        self.prog.functions.append(self.fn)
        self.used, self.offset = set(), 0
        self.fn.params = [self.name_of(p.symbol) for p in fd.params]
        for s in fd.body.statements:
            self.stmt(s)
        if not self.fn.code or self.fn.code[-1].op != "return":
            self.emit("return")

    # ---------------- statements ----------------

    def stmt(self, s) -> None:
        getattr(self, "s_" + type(s).__name__)(s)

    def s_Block(self, b: A.Block) -> None:
        for s in b.statements:
            self.stmt(s)

    def assign_value(self, name: str, e) -> None:
        """name = expr. Reuse the last instruction if it just computed a fresh temp."""
        v = self.expr(e)
        last = self.fn.code[-1] if self.fn.code else None
        if is_temp(v) and last is not None and last.res == v and \
                last.op in ("bin", "un", "cast", "aload", "call"):
            last.res = name
            self.ntemp -= 1 if v == f"t{self.ntemp}" else 0
        else:
            self.emit("copy", v, res=name)

    def s_Declaration(self, d: A.Declaration) -> None:
        for dec in d.declarators:
            name = self.name_of(dec.symbol)
            if dec.is_array:
                ty = dec.symbol.type
                self.emit("array", Const(ty.size, INT), res=name, ty=ty.elem)
                w = width(ty.elem)
                for k, e in enumerate(dec.init_list or []):
                    self.emit("astore", Const(k * w, INT), self.expr(e), res=name)
            elif dec.init is not None:
                self.assign_value(name, dec.init)
            else:
                self.emit("copy", Const(default_value(d.var_type), d.var_type), res=name)

    def offset_of(self, index_expr, elem_ty: str):
        """Byte offset of an element:  offset = index * width(elem)."""
        i = self.expr(index_expr)
        if getattr(index_expr, "ty", INT) == CHAR:
            t = self.temp()
            self.emit("cast", i, CHAR, res=t, ty=INT)
            i = t
        w = width(elem_ty)
        if is_const(i):
            return Const(i.value * w, INT)
        t = self.temp()
        self.emit("bin", i, Const(w, INT), res=t, oper="*", ty=INT)
        return t

    def s_Assign(self, s: A.Assign) -> None:
        tgt = s.target
        if isinstance(tgt, A.Var):
            name = self.name_of(tgt.symbol)
            if is_array(tgt.symbol.type):
                self.copy_array(name, self.name_of(s.value.symbol), tgt.symbol.type)
                return
            if s.op == "=":
                self.assign_value(name, s.value)
            else:
                v = self.expr(s.value)
                self.emit("bin", name, v, res=name, oper=s.op[0], ty=tgt.ty)
            return
        # array element
        arr = self.name_of(tgt.symbol)
        elem = tgt.symbol.type.elem
        off = self.offset_of(tgt.index, elem)
        v = self.expr(s.value)
        if s.op != "=":
            old = self.temp()
            self.emit("aload", arr, off, res=old, ty=elem)
            new = self.temp()
            self.emit("bin", old, v, res=new, oper=s.op[0], ty=elem)
            v = new
        self.emit("astore", off, v, res=arr)

    def copy_array(self, dst: str, src: str, ty) -> None:
        """b = a  (equivalent arrays): copy element by element with a loop."""
        w = width(ty.elem)
        i, t = self.temp(), self.temp()
        start, end = self.label(), self.label()
        self.emit("copy", Const(0, INT), res=i)
        self.emit("label", res=start)
        self.emit("iffalse", i, Const(ty.size * w, INT), res=end, oper="<")
        self.emit("aload", src, i, res=t, ty=ty.elem)
        self.emit("astore", i, t, res=dst)
        self.emit("bin", i, Const(w, INT), res=i, oper="+", ty=INT)
        self.emit("goto", res=start)
        self.emit("label", res=end)

    def s_CallStmt(self, s: A.CallStmt) -> None:
        self.call(s.call, want_value=False)

    def s_IfStmt(self, s: A.IfStmt) -> None:
        if s.else_branch is None:
            nxt = self.label()
            self.jump(s.cond, None, nxt)
            self.s_Block(s.then_block)
            self.emit("label", res=nxt)
            return
        els, nxt = self.label(), self.label()
        self.jump(s.cond, None, els)
        self.s_Block(s.then_block)
        self.emit("goto", res=nxt)
        self.emit("label", res=els)
        self.stmt(s.else_branch)
        self.emit("label", res=nxt)

    def loop_body(self, body: A.Block, brk: str, cont: str) -> None:
        self.breaks.append(brk)
        self.conts.append(cont)
        self.s_Block(body)
        self.breaks.pop()
        self.conts.pop()

    def s_WhileStmt(self, s: A.WhileStmt) -> None:
        begin, end = self.label(), self.label()
        self.emit("label", res=begin)
        self.jump(s.cond, None, end)
        self.loop_body(s.body, end, begin)
        self.emit("goto", res=begin)
        self.emit("label", res=end)

    def s_DoWhileStmt(self, s: A.DoWhileStmt) -> None:
        begin, cont, end = self.label(), self.label(), self.label()
        self.emit("label", res=begin)
        self.loop_body(s.body, end, cont)
        self.emit("label", res=cont)
        self.jump(s.cond, begin, None)
        self.emit("label", res=end)

    def s_ForStmt(self, s: A.ForStmt) -> None:
        if s.init is not None:
            self.stmt(s.init)
        begin, cont, end = self.label(), self.label(), self.label()
        self.emit("label", res=begin)
        if s.cond is not None:
            self.jump(s.cond, None, end)
        self.loop_body(s.body, end, cont)
        self.emit("label", res=cont)
        if s.update is not None:
            self.stmt(s.update)
        self.emit("goto", res=begin)
        self.emit("label", res=end)

    def s_SwitchStmt(self, s: A.SwitchStmt) -> None:
        """Tests first, then the case bodies in order (fall-through is natural)."""
        v = self.expr(s.expr)
        end = self.label()
        case_labels = [self.label() for _ in s.cases]
        default = self.label() if s.default is not None else end
        for case, lab in zip(s.cases, case_labels):
            c = case.value
            self.emit("if", v, Const(c.value, c.lit_type), res=lab, oper="==")
        self.emit("goto", res=default)
        self.breaks.append(end)
        for case, lab in zip(s.cases, case_labels):
            self.emit("label", res=lab)
            for st in case.body:
                self.stmt(st)
        if s.default is not None:
            self.emit("label", res=default)
            for st in s.default:
                self.stmt(st)
        self.breaks.pop()
        self.emit("label", res=end)

    def s_Break(self, s) -> None:
        self.emit("goto", res=self.breaks[-1])

    def s_Continue(self, s) -> None:
        self.emit("goto", res=self.conts[-1])

    def s_Return(self, s: A.Return) -> None:
        self.emit("return", self.expr(s.value) if s.value is not None else None)

    def s_Print(self, s: A.Print) -> None:
        for a in s.args:
            self.emit("print", self.expr(a), ty=a.ty)
        self.emit("println")

    def s_Input(self, s: A.Input) -> None:
        for t in s.targets:
            if isinstance(t, A.Var):
                self.emit("read", res=self.name_of(t.symbol), ty=t.symbol.type)
            else:
                elem = t.symbol.type.elem
                tmp = self.temp()
                self.emit("read", res=tmp, ty=elem)
                off = self.offset_of(t.index, elem)
                self.emit("astore", off, tmp, res=self.name_of(t.symbol))

    # ---------------- expressions (return an operand) ----------------

    def expr(self, e):
        return getattr(self, "e_" + type(e).__name__)(e)

    def e_Literal(self, e: A.Literal):
        return Const(e.value, e.lit_type)

    def e_Var(self, e: A.Var):
        return self.name_of(e.symbol)

    def e_Index(self, e: A.Index):
        elem = e.symbol.type.elem
        off = self.offset_of(e.index, elem)
        t = self.temp()
        self.emit("aload", self.name_of(e.symbol), off, res=t, ty=elem)
        return t

    def e_Cast(self, e: A.Cast):
        v = self.expr(e.expr)
        t = self.temp()
        self.emit("cast", v, e.expr.ty, res=t, ty=e.target_type)
        return t

    def e_Unary(self, e: A.Unary):
        v = self.expr(e.operand)
        t = self.temp()
        self.emit("un", v, res=t, oper=e.op, ty=e.ty)
        return t

    def e_Binary(self, e: A.Binary):
        if e.op in ("wa", "aw"):
            # A boolean VALUE of a short-circuit expression, via jumping code.
            t, false, end = self.temp(), self.label(), self.label()
            self.jump(e, None, false)
            self.emit("copy", Const(True, BOOL), res=t)
            self.emit("goto", res=end)
            self.emit("label", res=false)
            self.emit("copy", Const(False, BOOL), res=t)
            self.emit("label", res=end)
            return t
        a = self.expr(e.left)
        b = self.expr(e.right)
        t = self.temp()
        self.emit("bin", a, b, res=t, oper=e.op, ty=e.ty)
        return t

    def e_Call(self, e: A.Call):
        return self.call(e, want_value=True)

    def call(self, e: A.Call, want_value: bool):
        args = [self.expr(a) for a in e.args]     # evaluate ALL arguments first
        for a in args:
            self.emit("param", a)
        fn = e.function
        if fn.return_type == VOID or not want_value:
            self.emit("call", fn.label, len(args))
            return None
        t = self.temp()
        self.emit("call", fn.label, len(args), res=t, ty=fn.return_type)
        return t

    # ---------------- jumping code for conditions ----------------

    def jump(self, e, true, false) -> None:
        """
        Translate a boolean expression into jumps (Dragon Book 6.6).
        true / false are labels; None means "fall through to the next instruction".
        wa / aw are short-circuit: the right operand is skipped when possible.
        """
        if isinstance(e, A.Binary) and e.op in NEGATE:
            a, b = self.expr(e.left), self.expr(e.right)
            if true and false:
                self.emit("if", a, b, res=true, oper=e.op)
                self.emit("goto", res=false)
            elif true:
                self.emit("if", a, b, res=true, oper=e.op)
            elif false:
                self.emit("iffalse", a, b, res=false, oper=e.op)
            return
        if isinstance(e, A.Binary) and e.op == "wa":
            f1 = false or self.label()
            self.jump(e.left, None, f1)
            self.jump(e.right, true, false)
            if false is None:
                self.emit("label", res=f1)
            return
        if isinstance(e, A.Binary) and e.op == "aw":
            t1 = true or self.label()
            self.jump(e.left, t1, None)
            self.jump(e.right, true, false)
            if true is None:
                self.emit("label", res=t1)
            return
        if isinstance(e, A.Unary) and e.op == "laysa":
            self.jump(e.operand, false, true)
            return
        if isinstance(e, A.Literal):
            target = true if e.value else false
            if target:
                self.emit("goto", res=target)
            return
        v = self.expr(e)
        if true and false:
            self.emit("if", v, res=true)
            self.emit("goto", res=false)
        elif true:
            self.emit("if", v, res=true)
        elif false:
            self.emit("iffalse", v, res=false)


def generate(program: A.Program) -> TACProgram:
    return TACGenerator().generate(program)


# ============================================================================
# TAC interpreter
# ============================================================================

class ArrayValue:
    def __init__(self, name, elem_ty, count):
        self.name, self.elem_ty, self.width = name, elem_ty, width(elem_ty)
        self.data = [default_value(elem_ty)] * count

    def index(self, offset) -> int:
        k, r = divmod(offset, self.width)
        if r or not 0 <= k < len(self.data):
            raise NurRuntimeError(f"array index {offset // self.width} is out of bounds for "
                                  f"'{self.name}' (size {len(self.data)})")
        return k


class Frame:
    def __init__(self, fn, env, ret_to=None):
        self.fn, self.env, self.pc, self.ret_to = fn, env, 0, ret_to
        self.labels = {i.res: k for k, i in enumerate(fn.code) if i.op == "label"}


class TACInterpreter:
    """Executes TAC directly. Used to check that each phase keeps the meaning."""

    def __init__(self, prog: TACProgram, inputs=None, max_steps: int = 2_000_000, out=None):
        self.prog = prog
        self.input = InputSource(inputs)
        self.max_steps = max_steps
        self.out = out if out is not None else []
        self.globals: dict = {}
        self.steps = 0
        self._line = []

    def emit_out(self, text: str) -> None:
        self._line.append(text)

    def run(self) -> str:
        frames = [Frame(self.prog.main, self.globals)]
        params: list = []
        while frames:
            fr = frames[-1]
            if fr.pc >= len(fr.fn.code):                       # fell off the end
                ins = Instr("return")
            else:
                ins = fr.fn.code[fr.pc]
            fr.pc += 1
            if ins.op != "label":
                self.steps += 1
            if self.steps > self.max_steps:
                raise NurRuntimeError(f"stopped after {self.max_steps} steps (infinite loop?)")
            op = ins.op
            val = lambda x: self.read(fr, x)
            if op == "label":
                continue
            if op == "copy":
                self.write(fr, ins.res, val(ins.a1))
            elif op == "bin":
                self.write(fr, ins.res, binop(ins.oper, val(ins.a1), val(ins.a2), ins.ty))
            elif op == "un":
                self.write(fr, ins.res, unop(ins.oper, val(ins.a1)))
            elif op == "cast":
                self.write(fr, ins.res, convert(val(ins.a1), ins.ty))
            elif op == "array":
                self.write(fr, ins.res, ArrayValue(ins.res, ins.ty, ins.a1.value))
            elif op == "aload":
                arr = self.read(fr, ins.a1)
                self.write(fr, ins.res, arr.data[arr.index(val(ins.a2))])
            elif op == "astore":
                arr = self.read(fr, ins.res)
                arr.data[arr.index(val(ins.a1))] = val(ins.a2)
            elif op == "goto":
                fr.pc = fr.labels[ins.res]
            elif op in ("if", "iffalse"):
                c = binop(ins.oper, val(ins.a1), val(ins.a2), None) if ins.oper else val(ins.a1)
                if bool(c) == (op == "if"):
                    fr.pc = fr.labels[ins.res]
            elif op == "param":
                params.append(val(ins.a1))
            elif op == "call":
                fn = self.prog.function(ins.a1)
                n = ins.a2
                args = params[len(params) - n:] if n else []
                del params[len(params) - n:]
                frames.append(Frame(fn, dict(zip(fn.params, args)), ret_to=ins.res))
            elif op == "return":
                v = val(ins.a1) if ins.a1 is not None else None
                done = frames.pop()
                if not frames:
                    break
                if done.ret_to is not None:
                    self.write(frames[-1], done.ret_to, v)
            elif op == "print":
                self.emit_out(fmt(val(ins.a1)))
            elif op == "println":
                self.out.append("".join(self._line))
                self._line = []
            elif op == "read":
                self.write(fr, ins.res, self.input.next(ins.ty))
            elif op == "halt":
                break
            else:
                raise ValueError(op)
        if self._line:
            self.out.append("".join(self._line))
        return "\n".join(self.out)

    def read(self, fr: Frame, x):
        if isinstance(x, Const):
            return x.value
        if x in fr.env:
            return fr.env[x]
        if x in self.globals:
            return self.globals[x]
        raise NurRuntimeError(f"'{x}' is used before it has a value")

    def write(self, fr: Frame, name: str, v) -> None:
        # main's frame IS the global memory; in a function, a name that is not
        # a local/parameter and is a global goes to global memory.
        if name in self.prog.globals and name not in fr.env:
            self.globals[name] = v
        else:
            fr.env[name] = v


def run_tac(prog: TACProgram, inputs=None, max_steps: int = 2_000_000):
    """Run TAC; returns (output text, number of executed instructions)."""
    it = TACInterpreter(prog, inputs, max_steps)
    text = it.run()
    return text, it.steps
