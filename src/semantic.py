"""
semantic.py — Phase 4: Semantic Analysis for Nur.

Walks the AST built by the parser and checks MEANING:
  * every name is declared before use, and not declared twice in a scope
  * types match (type checking), with implicit widening (coercion) where allowed
  * function calls: argument count/types, overload resolution, return types
  * qif / istamir / arji are used in valid places
  * array indexing, sizes, constant bounds, switch labels

It is a syntax-directed translation over the AST with two kinds of attribute:
  * SYNTHESIZED  (flow UP):   the type of each expression, `node.ty`
                              e.g. Binary.ty is computed from left.ty and right.ty
  * INHERITED    (flow DOWN): the current scope, the enclosing function's
                              return type, "are we inside a loop?"
Because inherited information only comes from the parent and from
statements to the LEFT (earlier declarations), the scheme is L-attributed
and can be evaluated in one left-to-right pass.

Results written into the AST for later phases:
  node.ty         type of every expression
  node.symbol     the Symbol a Var / Index refers to
  call.function   the FunctionSymbol chosen by overload resolution
  Cast(implicit)  inserted wherever a value is implicitly converted
"""

from __future__ import annotations

import ast_nodes as A
from errors import ErrorReporter
from nur_types import (
    BOOL, CHAR, ERROR, FLOAT, INT, STRING, VOID, ArrayType, arithmetic_result,
    assignable, castable, equivalent, is_array, is_numeric,
)
from symbol_table import FunctionSymbol, Symbol, SymbolTable

ARITH_OPS = {"+", "-", "*", "/"}


_STEPS = {("harf", "adad"): 1, ("adad", "ashri"): 1, ("harf", "ashri"): 2}


def widening_cost(src, dst) -> int:
    """0 for an exact match, otherwise the number of widening steps."""
    return 0 if equivalent(src, dst) else _STEPS.get((src, dst), 99)


def art(t) -> str:
    """'adad' -> 'an adad', 'harf' -> 'a harf' (for error messages)."""
    t = str(t)
    return ("an " if t[:1] in "aeiou" else "a ") + t

REL_OPS = {"<", "<=", ">", ">="}
EQ_OPS = {"==", "!="}
LOGIC_OPS = {"wa", "aw"}


class SemanticAnalyzer:
    def __init__(self, reporter: ErrorReporter | None = None):
        self.reporter = reporter if reporter is not None else ErrorReporter()
        self.symtab = SymbolTable()
        self.current_fn: FunctionSymbol | None = None
        self.loop_depth = 0
        self.switch_depth = 0
        self.conversions = []          # (line, col, from, to): every implicit conversion

    def error(self, message: str, node) -> None:
        self.reporter.report("Semantic", message, node.line, node.col)

    # ======================================================================
    # Entry point: two passes
    # ======================================================================

    def analyze(self, program: A.Program) -> SymbolTable:
        # Pass 1: collect every function signature, so functions can be
        # called before their definition (and call themselves).
        for item in program.body:
            if isinstance(item, A.FunctionDef):
                self.declare_function(item)
        # Pass 2: check everything in program order.
        for item in program.body:
            if isinstance(item, A.FunctionDef):
                self.check_function(item)
            else:
                self.stmt(item)
        return self.symtab

    # ======================================================================
    # Functions
    # ======================================================================

    def declare_function(self, fd: A.FunctionDef) -> None:
        fn = FunctionSymbol(fd.name, fd.return_type, [p.param_type for p in fd.params],
                            [p.name for p in fd.params], fd.line, fd.col)
        old = self.symtab.declare_function(fn)
        if old is not None:
            extra = (" (overloads must differ in their parameter types, not only "
                     "in the return type)") if old.return_type != fn.return_type else ""
            self.error(f"function '{fn.signature}' is already defined at line "
                       f"{old.line}{extra}", fd)
        fd.symbol = fn

    def check_function(self, fd: A.FunctionDef) -> None:
        fn = fd.symbol
        saved = (self.current_fn, self.loop_depth, self.switch_depth)
        self.current_fn, self.loop_depth, self.switch_depth = fn, 0, 0
        self.symtab.enter_scope(f"function {fn.signature}")
        for p in fd.params:
            self.declare_var(p.name, "parameter", p.param_type, p)
        # The body's top level shares the parameters' scope, so redeclaring a
        # parameter there is an error (as in C).
        for s in fd.body.statements:
            self.stmt(s)
        if fn.return_type != VOID and not self.always_returns(fd.body.statements):
            self.error(f"function '{fn.signature}' must return {art(fn.return_type)} "
                       f"value on every path (add 'arji' at the end)", fd)
        self.symtab.exit_scope()
        self.current_fn, self.loop_depth, self.switch_depth = saved

    def always_returns(self, stmts: list) -> bool:
        return any(self.returns(s) for s in stmts)

    def returns(self, s) -> bool:
        if isinstance(s, A.Return):
            return True
        if isinstance(s, A.Block):
            return self.always_returns(s.statements)
        if isinstance(s, A.IfStmt):
            if s.else_branch is None:
                return False
            return self.always_returns(s.then_block.statements) and self.returns(s.else_branch)
        if isinstance(s, A.DoWhileStmt):
            return self.always_returns(s.body.statements)
        if isinstance(s, A.SwitchStmt):
            return (s.default is not None and self.always_returns(s.default)
                    and all(self.always_returns(c.body) for c in s.cases if c.body))
        return False

    # ======================================================================
    # Declarations
    # ======================================================================

    def declare_var(self, name: str, kind: str, ty, node) -> Symbol | None:
        if self.symtab.current is self.symtab.global_scope and self.symtab.overloads(name):
            self.error(f"'{name}' is already the name of a function", node)
            return None
        sym = Symbol(name, kind, ty, self.symtab.current, node.line, node.col)
        old = self.symtab.declare(sym)
        if old is not None:
            self.error(f"'{name}' is already declared in this scope (at line {old.line})", node)
            return None
        node.symbol = sym
        return sym

    def stmt_Declaration(self, d: A.Declaration) -> None:
        t = d.var_type
        for dec in d.declarators:
            if not dec.is_array:
                if dec.init is not None:
                    it = self.value(dec.init)
                    if assignable(it, t):
                        dec.init = self.coerce(dec.init, it, t)
                    else:
                        self.error(f"cannot initialize '{dec.name}' ({t}) with {art(it)} value"
                                   f"{self.cast_hint(it, t)}", dec.init)
                self.declare_var(dec.name, "variable", t, dec)
                continue

            size = dec.size
            if size is None:                                  # adad a[] = {...}
                size = len(dec.init_list)
                dec.size = size
            elif size <= 0:
                self.error(f"array '{dec.name}' must have a positive size, not {size}", dec)
                size = 1
            if dec.init_list is not None:
                if len(dec.init_list) > size:
                    self.error(f"too many initializers for '{dec.name}[{size}]': "
                               f"got {len(dec.init_list)}", dec)
                for k, e in enumerate(dec.init_list):
                    et = self.value(e)
                    if assignable(et, t):
                        dec.init_list[k] = self.coerce(e, et, t)
                    else:
                        self.error(f"element {k + 1} of '{dec.name}' must be {t}, "
                                   f"but it is {et}", e)
            self.declare_var(dec.name, "array", ArrayType(t, size), dec)

    # ======================================================================
    # Statements
    # ======================================================================

    def stmt(self, s) -> None:
        method = getattr(self, "stmt_" + type(s).__name__, None)
        if method is None:
            raise TypeError(f"no semantic rule for {type(s).__name__}")
        method(s)

    def block(self, b: A.Block, name: str) -> None:
        self.symtab.enter_scope(f"{name} @{b.line}")
        for s in b.statements:
            self.stmt(s)
        self.symtab.exit_scope()

    def stmt_Block(self, b: A.Block) -> None:
        self.block(b, "block")

    def stmt_Assign(self, s: A.Assign) -> None:
        target = s.target
        if isinstance(target, A.Var):
            sym = self.symtab.lookup(target.name)
            if sym is None:
                self.undeclared(target)
                self.value(s.value)
                return
            target.symbol, target.ty = sym, sym.type
            if is_array(sym.type):                             # whole-array copy
                self.assign_array(s, sym)
                return
            tt = sym.type
        else:
            tt = self.expr(target)                             # Index
        vt = self.value(s.value)
        if ERROR in (tt, vt):
            return

        if s.op == "=":
            if assignable(vt, tt):
                s.value = self.coerce(s.value, vt, tt)
            else:
                self.error(f"cannot assign {art(vt)} value to '{target.name}' of type {tt}"
                           f"{self.cast_hint(vt, tt)}", s)
            return

        # Compound assignment  x op= v   means   x = x op v
        op = s.op[0]
        result = self.binary_type(op, tt, vt, s, s.value)
        if result == ERROR:
            return
        if not assignable(result, tt):
            self.error(f"'{target.name} {s.op} ...' gives {art(result)} value, which cannot be "
                       f"stored in '{target.name}' of type {tt}{self.cast_hint(result, tt)}", s)
            return
        s.value = self.coerce(s.value, vt, STRING if tt == STRING else tt)

    def assign_array(self, s: A.Assign, sym: Symbol) -> None:
        """a = b  for arrays: allowed only if the types are structurally equivalent."""
        if s.op != "=":
            self.error(f"'{s.op}' cannot be used on a whole array", s)
            return
        vt = self.expr(s.value)
        if vt == ERROR:
            return
        if not is_array(vt):
            self.error(f"cannot assign {art(vt)} value to array '{sym.name}' "
                       f"(did you mean {sym.name}[i] = ...?)", s)
        elif not equivalent(vt, sym.type):
            self.error(f"array types {vt} and {sym.type} are not equivalent "
                       f"(element type and size must both match)", s)

    def stmt_CallStmt(self, s: A.CallStmt) -> None:
        self.expr(s.call)                       # a farigh result is fine here

    def condition(self, e, keyword: str) -> None:
        t = self.value(e)
        if t not in (BOOL, ERROR):
            hint = " (compare it, e.g. x != 0)" if is_numeric(t) else ""
            self.error(f"the condition of '{keyword}' must be mantiqi, but it is {t}{hint}", e)

    def stmt_IfStmt(self, s: A.IfStmt) -> None:
        self.condition(s.cond, "idha")
        self.block(s.then_block, "idha")
        if isinstance(s.else_branch, A.IfStmt):
            self.stmt(s.else_branch)
        elif s.else_branch is not None:
            self.block(s.else_branch, "illa")

    def stmt_WhileStmt(self, s: A.WhileStmt) -> None:
        self.condition(s.cond, "talama")
        self.loop_depth += 1
        self.block(s.body, "talama")
        self.loop_depth -= 1

    def stmt_DoWhileStmt(self, s: A.DoWhileStmt) -> None:
        self.loop_depth += 1
        self.block(s.body, "ifal")
        self.loop_depth -= 1
        self.condition(s.cond, "ifal ... talama")

    def stmt_ForStmt(self, s: A.ForStmt) -> None:
        self.symtab.enter_scope(f"likull @{s.line}")
        if s.init is not None:
            self.stmt(s.init)
        if s.cond is not None:
            self.condition(s.cond, "likull")
        if s.update is not None:
            self.stmt(s.update)
        self.loop_depth += 1
        self.block(s.body, "likull body")
        self.loop_depth -= 1
        self.symtab.exit_scope()

    def stmt_SwitchStmt(self, s: A.SwitchStmt) -> None:
        t = self.value(s.expr)
        if t not in (INT, CHAR, ERROR):
            self.error(f"'ikhtar' needs an adad or harf value, but this is {t}", s.expr)
        seen = {}
        self.symtab.enter_scope(f"ikhtar @{s.line}")
        self.switch_depth += 1
        for case in s.cases:
            lit = case.value
            if t in (INT, CHAR) and lit.lit_type != t:
                self.error(f"case value {lit.value!r} is {lit.lit_type}, but the 'ikhtar' "
                           f"value is {t}", lit)
            if lit.value in seen:
                self.error(f"duplicate case value {lit.value!r} (first used at line "
                           f"{seen[lit.value]})", lit)
            else:
                seen[lit.value] = lit.line
            for st in case.body:
                self.stmt(st)
        for st in s.default or []:
            self.stmt(st)
        self.switch_depth -= 1
        self.symtab.exit_scope()

    def stmt_Break(self, s: A.Break) -> None:
        if self.loop_depth == 0 and self.switch_depth == 0:
            self.error("'qif' can only be used inside a loop or an 'ikhtar'", s)

    def stmt_Continue(self, s: A.Continue) -> None:
        if self.loop_depth == 0:
            self.error("'istamir' can only be used inside a loop", s)

    def stmt_Return(self, s: A.Return) -> None:
        fn = self.current_fn
        if fn is None:
            self.error("'arji' can only be used inside a function (dalla)", s)
            if s.value is not None:
                self.value(s.value)
            return
        if fn.return_type == VOID:
            if s.value is not None:
                self.value(s.value)
                self.error(f"'{fn.name}' is farigh and cannot return a value", s)
            return
        if s.value is None:
            self.error(f"'{fn.name}' must return {art(fn.return_type)} value", s)
            return
        vt = self.value(s.value)
        if assignable(vt, fn.return_type):
            s.value = self.coerce(s.value, vt, fn.return_type)
        else:
            self.error(f"'{fn.name}' must return {fn.return_type}, but this returns "
                       f"{vt}{self.cast_hint(vt, fn.return_type)}", s.value)

    def stmt_Print(self, s: A.Print) -> None:
        for a in s.args:
            self.value(a)

    def stmt_Input(self, s: A.Input) -> None:
        for t in s.targets:
            if isinstance(t, A.Var):
                sym = self.symtab.lookup(t.name)
                if sym is None:
                    self.undeclared(t)
                elif is_array(sym.type):
                    self.error(f"'iqra' cannot read a whole array; read one element, "
                               f"e.g. {t.name}[0]", t)
                else:
                    t.symbol, t.ty = sym, sym.type
            else:
                self.expr(t)

    # ======================================================================
    # Expressions (each returns its type = the synthesized attribute)
    # ======================================================================

    def expr(self, e):
        t = getattr(self, "expr_" + type(e).__name__)(e)
        e.ty = t
        return t

    def value(self, e):
        """An expression that must produce a usable value (not farigh, not a whole array)."""
        t = self.expr(e)
        if t == VOID:
            self.error(f"'{e.name}' is a farigh function and does not produce a value", e)
            return ERROR
        if is_array(t):
            self.error(f"array '{e.name}' must be indexed here, e.g. {e.name}[0]", e)
            return ERROR
        return t

    def coerce(self, node, frm, to):
        """Insert an implicit conversion node when the types differ (coercion)."""
        if frm == to or ERROR in (frm, to) or is_array(frm) or is_array(to):
            return node
        c = A.Cast(to, node, node.line, node.col, implicit=True)
        c.ty = to
        self.conversions.append((node.line, node.col, frm, to))
        return c

    def cast_hint(self, frm, to) -> str:
        return f" (use a cast: {to}(...))" if castable(frm, to) else ""

    def undeclared(self, node) -> None:
        if self.symtab.overloads(node.name):
            self.error(f"'{node.name}' is a function; call it like {node.name}(...)", node)
        else:
            self.error(f"'{node.name}' is not declared", node)

    def expr_Literal(self, e: A.Literal):
        return e.lit_type

    def expr_Var(self, e: A.Var):
        sym = self.symtab.lookup(e.name)
        if sym is None:
            self.undeclared(e)
            return ERROR
        e.symbol = sym
        return sym.type

    def expr_Index(self, e: A.Index):
        sym = self.symtab.lookup(e.name)
        if sym is None:
            self.undeclared(e)
            self.value(e.index)
            return ERROR
        e.symbol = sym
        it = self.value(e.index)
        if not is_array(sym.type):
            self.error(f"'{e.name}' is not an array (it is {sym.type})", e)
            return ERROR
        if it not in (INT, CHAR, ERROR):
            self.error(f"an array index must be adad, but this is {it}", e.index)
        k = self.const_int(e.index)
        if k is not None and not 0 <= k < sym.type.size:
            self.error(f"index {k} is out of bounds for '{e.name}' (size {sym.type.size}, "
                       f"valid indices 0..{sym.type.size - 1})", e.index)
        return sym.type.elem

    def expr_Call(self, e: A.Call):
        arg_types = [self.value(a) for a in e.args]
        candidates = self.symtab.overloads(e.name)
        if not candidates:
            if self.symtab.lookup(e.name) is not None:
                self.error(f"'{e.name}' is a variable, not a function", e)
            else:
                self.error(f"function '{e.name}' is not declared", e)
            return ERROR
        if ERROR in arg_types:
            same = {f.return_type for f in candidates}
            return same.pop() if len(same) == 1 else ERROR

        fn = self.resolve_overload(e, candidates, arg_types)
        if fn is None:
            return ERROR
        e.function = fn
        for k, (at, pt) in enumerate(zip(arg_types, fn.param_types)):
            e.args[k] = self.coerce(e.args[k], at, pt)
        return fn.return_type

    def resolve_overload(self, e: A.Call, candidates, arg_types):
        """
        1. exact match on all argument types
        2. otherwise matches that need only widening; prefer the CLOSEST one
           (each widening step costs 1: harf→adad = 1, adad→ashri = 1,
           harf→ashri = 2), so jama('a','b') picks jama(adad, adad)
        3. none, or a tie  →  error
        """
        n = len(arg_types)
        same_count = [f for f in candidates if len(f.param_types) == n]
        exact = [f for f in same_count
                 if all(equivalent(a, p) for a, p in zip(arg_types, f.param_types))]
        if len(exact) == 1:
            return exact[0]
        widen = [f for f in same_count
                 if all(assignable(a, p) for a, p in zip(arg_types, f.param_types))]
        if widen:
            cost = lambda f: sum(widening_cost(a, p) for a, p in zip(arg_types, f.param_types))
            best = min(cost(f) for f in widen)
            tied = [f for f in widen if cost(f) == best]
            if len(tied) == 1:
                return tied[0]
            self.error(f"call {e.name}({', '.join(map(str, arg_types))}) is ambiguous: "
                       f"it matches {', '.join(f.signature for f in tied)}", e)
            return None

        if len(candidates) == 1:
            f = candidates[0]
            if len(f.param_types) != n:
                self.error(f"'{f.signature}' expects {len(f.param_types)} argument(s) "
                           f"but got {n}", e)
            else:
                for k, (a, p) in enumerate(zip(arg_types, f.param_types), 1):
                    if not assignable(a, p):
                        self.error(f"argument {k} of '{f.name}' must be {p}, but it is "
                                   f"{a}{self.cast_hint(a, p)}", e.args[k - 1])
                        break
        else:
            self.error(f"no version of '{e.name}' accepts ({', '.join(map(str, arg_types))}); "
                       f"available: {', '.join(f.signature for f in candidates)}", e)
        return None

    def expr_Cast(self, e: A.Cast):
        t = self.value(e.expr)
        if t != ERROR and not castable(t, e.target_type):
            self.error(f"cannot cast {t} to {e.target_type} (casts work only between "
                       f"adad, ashri and harf)", e)
        return e.target_type

    def expr_Unary(self, e: A.Unary):
        t = self.value(e.operand)
        if t == ERROR:
            return ERROR
        if e.op == "-":
            if not is_numeric(t):
                self.error(f"unary '-' needs a number, but this is {t}", e)
                return ERROR
            res = INT if t == CHAR else t
            e.operand = self.coerce(e.operand, t, res)
            return res
        if t != BOOL:                                         # laysa
            self.error(f"'laysa' needs a mantiqi value, but this is {t}", e)
            return ERROR
        return BOOL

    def expr_Binary(self, e: A.Binary):
        lt = self.value(e.left)
        rt = self.value(e.right)
        if ERROR in (lt, rt):
            return ERROR
        res = self.binary_type(e.op, lt, rt, e, e.right)
        if res == ERROR:
            return ERROR
        # Coercions: bring both operands to a common type.
        if e.op in ARITH_OPS | {"%"}:
            e.left = self.coerce(e.left, lt, res)
            e.right = self.coerce(e.right, rt, res)
        elif e.op in REL_OPS | EQ_OPS and is_numeric(lt) and is_numeric(rt):
            common = arithmetic_result(lt, rt)
            e.left = self.coerce(e.left, lt, common)
            e.right = self.coerce(e.right, rt, common)
        return res

    def binary_type(self, op, lt, rt, node, right_node):
        """Type rules for binary operators (spec §9.3). Reports errors."""
        if op == "+" and STRING in (lt, rt):                  # overloaded: concatenation
            return STRING
        if op in ARITH_OPS:
            if is_numeric(lt) and is_numeric(rt):
                if op == "/" and self.is_zero(right_node):
                    self.error("division by zero", right_node)
                return arithmetic_result(lt, rt)
            self.error(f"operator '{op}' cannot be applied to {lt} and {rt}", node)
            return ERROR
        if op == "%":
            if lt in (INT, CHAR) and rt in (INT, CHAR):
                if self.is_zero(right_node):
                    self.error("division by zero (in '%')", right_node)
                return INT
            self.error(f"operator '%' needs adad operands, but got {lt} and {rt}", node)
            return ERROR
        if op in REL_OPS:
            if is_numeric(lt) and is_numeric(rt):
                return BOOL
            self.error(f"cannot compare {lt} and {rt} with '{op}'", node)
            return ERROR
        if op in EQ_OPS:
            if (is_numeric(lt) and is_numeric(rt)) or (lt == rt and lt in (STRING, BOOL)):
                return BOOL
            self.error(f"cannot compare {lt} with {rt} using '{op}'", node)
            return ERROR
        if op in LOGIC_OPS:
            if lt == BOOL and rt == BOOL:
                return BOOL
            self.error(f"'{op}' needs mantiqi operands, but got {lt} and {rt}", node)
            return ERROR
        raise ValueError(op)

    @staticmethod
    def is_zero(node) -> bool:
        return isinstance(node, A.Literal) and node.lit_type in (INT, FLOAT) and node.value == 0

    @staticmethod
    def const_int(node):
        if isinstance(node, A.Literal) and node.lit_type == INT:
            return node.value
        if (isinstance(node, A.Unary) and node.op == "-" and isinstance(node.operand, A.Literal)
                and node.operand.lit_type == INT):
            return -node.operand.value
        return None


def analyze(program: A.Program, reporter: ErrorReporter | None = None) -> SemanticAnalyzer:
    sa = SemanticAnalyzer(reporter)
    sa.analyze(program)
    return sa
