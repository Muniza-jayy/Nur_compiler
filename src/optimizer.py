"""
optimizer.py — Phase 6: Code Optimization (on three-address code).

Structure (Dragon Book chapters 8.4-8.5 and 9):

  1. Basic blocks            build_blocks()       leaders → blocks
  2. Control-flow graph      BasicBlock.succ/pred, format_cfg(), cfg_dot()
  3. DAG of a basic block    BlockDAG             value numbering → local CSE
  4. Machine-independent optimizations (repeated until nothing changes):
       constant propagation       global, iterative data-flow (Kildall)
       constant folding           evaluate operators on constants
       copy propagation           global, "available copies" data-flow
       common subexpression elim. local, using the block DAG
       algebraic simplification   x+0, x*1, x*0, strength reduction x*2 → x+x
       control-flow cleanup       branch folding, jump threading,
                                  unreachable-code elimination, useless labels
       dead-code elimination      global liveness data-flow
  5. Loop optimization       dominators → back edges → natural loops →
                             loop-invariant code motion
  (Machine-DEPENDENT optimization = the peephole pass on target code, codegen.py)

Every change is recorded in a log (technique, function, before → after) so the
report can explain what each technique achieved.
"""

from __future__ import annotations

from runtime import NurRuntimeError, binop, convert, unop
from tac import Const, Instr, TACFunction, TACProgram, format_tac, is_const, is_temp

NAC = "NAC"            # "not a constant" in constant propagation
COMMUTATIVE = {"+", "*", "==", "!="}


class Change:
    def __init__(self, technique, function, before, after):
        self.technique, self.function, self.before, self.after = technique, function, before, after


# ============================================================================
# 1-2. Basic blocks and the control-flow graph
# ============================================================================

class BasicBlock:
    def __init__(self, bid: int, instrs: list):
        self.id = bid
        self.instrs = instrs
        self.succ: list = []
        self.pred: list = []

    @property
    def label(self):
        return self.instrs[0].res if self.instrs and self.instrs[0].op == "label" else None

    def name(self) -> str:
        return f"B{self.id + 1}"


def build_blocks(code: list) -> list:
    """
    Leaders (Dragon Book Algorithm 8.5):
      * the first instruction
      * every label (target of a jump)
      * every instruction right after a jump / return / halt
    A basic block runs from a leader up to (not including) the next leader.
    """
    if not code:
        return []
    leaders = {0}
    for k, ins in enumerate(code):
        if ins.op == "label":
            leaders.add(k)
        if ins.ends_block() and k + 1 < len(code):
            leaders.add(k + 1)
    starts = sorted(leaders)
    blocks = [BasicBlock(n, code[s:e]) for n, (s, e) in
              enumerate(zip(starts, starts[1:] + [len(code)]))]
    by_label = {}
    for b in blocks:
        for ins in b.instrs:
            if ins.op != "label":
                break
            by_label[ins.res] = b.id
    for b in blocks:
        last = b.instrs[-1]
        nxt = [b.id + 1] if b.id + 1 < len(blocks) else []
        if last.op == "goto":
            b.succ = [by_label[last.res]]
        elif last.op in ("if", "iffalse"):
            b.succ = list(dict.fromkeys([by_label[last.res]] + nxt))
        elif last.op in ("return", "halt"):
            b.succ = []
        else:
            b.succ = nxt
    for b in blocks:
        for s in b.succ:
            blocks[s].pred.append(b.id)
    return blocks


def flatten(blocks) -> list:
    return [ins for b in blocks for ins in b.instrs]


def format_cfg(f: TACFunction) -> str:
    blocks = build_blocks(f.code)
    out = [f"{'main' if f.is_main else f.signature}: {len(blocks)} basic blocks"]
    for b in blocks:
        out.append(f"  {b.name()}  (pred: {', '.join(blocks[p].name() for p in b.pred) or 'ENTRY'}"
                   f";  succ: {', '.join(blocks[s].name() for s in b.succ) or 'EXIT'})")
        for ins in b.instrs:
            out.append(f"        {ins}")
    return "\n".join(out)


def cfg_dot(prog: TACProgram) -> str:
    out = ["digraph CFG {", '  node [shape=box, fontname="Courier", fontsize=10];']
    for f in prog.functions:
        blocks = build_blocks(f.code)
        pre = f.name
        out.append(f'  subgraph "cluster_{pre}" {{ label="{f.signature}";')
        out.append(f'    "{pre}_entry" [label="ENTRY", shape=oval];')
        out.append(f'    "{pre}_exit" [label="EXIT", shape=oval];')
        for b in blocks:
            text = "\\l".join(str(i).replace('"', '\\"') for i in b.instrs) + "\\l"
            out.append(f'    "{pre}_{b.id}" [label="{b.name()}\\n{text}"];')
        if blocks:
            out.append(f'    "{pre}_entry" -> "{pre}_0";')
        for b in blocks:
            for s in b.succ:
                out.append(f'    "{pre}_{b.id}" -> "{pre}_{s}";')
            if not b.succ:
                out.append(f'    "{pre}_{b.id}" -> "{pre}_exit";')
        out.append("  }")
    out.append("}")
    return "\n".join(out)


# ============================================================================
# 3. DAG of a basic block (value numbering)
# ============================================================================

class DagNode:
    def __init__(self, nid, label, kids, leaf):
        self.id, self.label, self.kids, self.leaf = nid, label, kids, leaf
        self.attached: list = []


class BlockDAG:
    """
    Dragon Book 8.5.1. For each instruction  x = y op z:
      * find the nodes holding the CURRENT values of y and z (create a leaf y0 if
        y has not been assigned in this block yet)
      * if a node (op, node(y), node(z)) already exists, it is a COMMON
        SUBEXPRESSION: reuse it instead of creating a new node
      * attach x to that node (and detach x from the node it labelled before)
    """

    def __init__(self, globals_: set, mod_of=None):
        self.nodes: list[DagNode] = []
        self.table: dict = {}
        self.cur: dict = {}
        self.globals = globals_
        self.mod_of = mod_of              # call instruction -> globals it may change

    def _new(self, label, kids=(), leaf=False) -> int:
        n = DagNode(len(self.nodes), label, list(kids), leaf)
        self.nodes.append(n)
        return n.id

    def operand(self, x) -> int:
        if is_const(x):
            key = ("const", x.ty, x.value, type(x.value))
            if key not in self.table:
                self.table[key] = self._new(str(x), leaf=True)
            return self.table[key]
        if x not in self.cur:
            nid = self._new(f"{x}0", leaf=True)
            self.cur[x] = nid
            self.nodes[nid].attached.append(x)
        return self.cur[x]

    def attach(self, name: str, nid: int) -> None:
        old = self.cur.get(name)
        if old is not None and name in self.nodes[old].attached:
            self.nodes[old].attached.remove(name)
        self.cur[name] = nid
        self.nodes[nid].attached.append(name)

    def holder(self, nid: int, exclude=None):
        """A variable that still holds the value of node nid (prefer user variables)."""
        names = [n for n in self.nodes[nid].attached if self.cur.get(n) == nid and n != exclude]
        names.sort(key=lambda n: (is_temp(n), n))
        return names[0] if names else None

    def kill_loads(self, arrays=None) -> None:
        for key in [k for k in self.table if k[0] == "aload" and (arrays is None or k[1] in arrays)]:
            del self.table[key]

    def clobber_globals(self, names) -> None:
        for g in [n for n in self.cur if n in names]:
            self.attach(g, self._new(f"{g}*", leaf=True))

    def key_for(self, ins: Instr, kids):
        if ins.op == "bin":
            k = list(kids)
            if ins.oper in COMMUTATIVE and ins.ty != "nass":
                k.sort()
            return ("bin", ins.oper, ins.ty, tuple(k))
        if ins.op == "un":
            return ("un", ins.oper, ins.ty, tuple(kids))
        if ins.op == "cast":
            return ("cast", ins.ty, tuple(kids))
        return ("aload", ins.a1, tuple(kids))

    def label_for(self, ins: Instr) -> str:
        if ins.op in ("bin", "un"):
            return ins.oper
        if ins.op == "cast":
            return f"({ins.ty})"
        return f"{ins.a1}[]"

    def format(self) -> str:
        lines = []
        for n in self.nodes:
            names = [a for a in n.attached if self.cur.get(a) == n.id]
            if n.leaf and not names and not n.label[0].isalpha():
                names = []
            kids = " ".join(f"n{k + 1}" for k in n.kids)
            lines.append(f"    n{n.id + 1:<3} {'leaf' if n.leaf else 'op  '} {n.label:<10} "
                         f"{kids:<10} {'labels: ' + ', '.join(names) if names else ''}".rstrip())
        return "\n".join(lines)


def block_dags(f: TACFunction, globals_: set) -> list:
    """(block, BlockDAG) for every block, for display."""
    out = []
    for b in build_blocks(f.code):
        dag = BlockDAG(globals_)
        for ins in b.instrs:
            nid, reused = _dag_step(dag, ins)
            if reused:
                dag.attach(ins.res, nid)        # common subexpression: one node, two labels
        out.append((b, dag))
    return out


def _dag_step(dag: BlockDAG, ins: Instr):
    """Add one instruction to the DAG. Returns (node id, reused?) for value ops."""
    if ins.op in ("bin", "un", "cast", "aload"):
        kids = [dag.operand(x) for x in ([ins.a2] if ins.op == "aload" else
                                         [ins.a1, ins.a2] if ins.op == "bin" else [ins.a1])]
        key = dag.key_for(ins, kids)
        if key in dag.table:
            return dag.table[key], True
        nid = dag._new(dag.label_for(ins), kids)
        dag.table[key] = nid
        dag.attach(ins.res, nid)
        return nid, False
    if ins.op == "copy":
        dag.attach(ins.res, dag.operand(ins.a1))
    elif ins.op == "astore":
        dag.kill_loads({ins.res})
    elif ins.op == "call":
        mod = dag.mod_of(ins) if dag.mod_of else dag.globals
        dag.kill_loads(mod)
        dag.clobber_globals(mod)
        if ins.res:
            dag.attach(ins.res, dag._new(f"call {ins.a1}", leaf=True))
    elif ins.op == "read":
        dag.attach(ins.res, dag._new(f"read {ins.res}", leaf=True))
    return None, False


# ============================================================================
# The optimizer
# ============================================================================

class Optimizer:
    def __init__(self, prog: TACProgram):
        self.prog = prog.copy()
        self.globals = prog.globals
        self.log: list[Change] = []
        self.loops_found: list = []
        self.mod, self.ref = self.side_effects()

    def side_effects(self):
        """
        Interprocedural MOD/REF sets: which globals a function (and everything it
        calls) may MODify or REFerence. A call then only invalidates MOD(callee)
        instead of every global.
        """
        mod, ref, calls = {}, {}, {}
        for f in self.prog.functions:
            m, r, c = set(), set(), set()
            for ins in f.code:
                d = ins.defs()
                if d in self.globals:
                    m.add(d)
                if ins.op == "astore" and ins.res in self.globals:
                    m.add(ins.res)
                r |= set(ins.uses()) & self.globals
                if ins.op == "aload" and ins.a1 in self.globals:
                    r.add(ins.a1)
                if ins.op == "call":
                    c.add(ins.a1)
            mod[f.name], ref[f.name], calls[f.name] = m, r, c
        changed = True
        while changed:                                   # close over the call graph
            changed = False
            for f in self.prog.functions:
                for g in calls[f.name]:
                    for table in (mod, ref):
                        if not table[g] <= table[f.name]:
                            table[f.name] |= table[g]
                            changed = True
        return mod, ref

    def call_mod(self, ins: Instr) -> set:
        return self.mod.get(ins.a1, self.globals)

    def call_ref(self, ins: Instr) -> set:
        return self.ref.get(ins.a1, self.globals)

    def note(self, technique, f, before, after) -> None:
        self.log.append(Change(technique, f.signature if not f.is_main else "main", before, after))

    def run(self) -> TACProgram:
        for f in self.prog.functions:
            self.fixpoint(f)
            if self.loop_invariant_code_motion(f):
                self.fixpoint(f)
        return self.prog

    def fixpoint(self, f) -> None:
        for _ in range(25):
            changed = False
            for p in (self.constant_propagation, self.copy_propagation,
                      self.common_subexpressions, self.global_cse, self.algebraic_simplification,
                      self.cleanup_control_flow, self.dead_code_elimination):
                changed |= p(f)
            if not changed:
                break

    # ---------------- 4a. constant propagation + folding ----------------

    def _value(self, x, env):
        if is_const(x):
            return x
        return env.get(x)            # Const, NAC, or None (= undefined)

    def _fold(self, ins: Instr, vals):
        """Compute the instruction on constant operands, or None if not possible."""
        try:
            if ins.op == "bin":
                if ins.oper in ("/", "%") and vals[1].value == 0:
                    return None                           # keep the run-time error
                return Const(binop(ins.oper, vals[0].value, vals[1].value, ins.ty), ins.ty)
            if ins.op == "un":
                return Const(unop(ins.oper, vals[0].value), ins.ty)
            if ins.op == "cast":
                return Const(convert(vals[0].value, ins.ty), ins.ty)
        except (NurRuntimeError, TypeError, ValueError, OverflowError):
            return None
        return None

    def _cp_transfer(self, ins: Instr, env: dict) -> None:
        d = ins.defs()
        if ins.op == "call":
            for g in self.call_mod(ins):
                env[g] = NAC
        if d is None:
            return
        if ins.op == "copy":
            v = self._value(ins.a1, env)
            env[d] = v if v is not None else NAC
        elif ins.op in ("bin", "un", "cast"):
            ops = [ins.a1, ins.a2] if ins.op == "bin" else [ins.a1]
            vals = [self._value(x, env) for x in ops]
            folded = self._fold(ins, vals) if all(is_const(v) for v in vals) else None
            env[d] = folded if folded is not None else NAC
        else:                                              # aload, read, call
            env[d] = NAC

    @staticmethod
    def _meet(envs: list) -> dict:
        out = {}
        for k in set().union(*envs) if envs else set():
            vals = [e[k] for e in envs if k in e]
            if any(v == NAC for v in vals):
                out[k] = NAC
            elif all(v == vals[0] for v in vals):
                out[k] = vals[0]
            else:
                out[k] = NAC
        return out

    def constant_propagation(self, f) -> bool:
        blocks = build_blocks(f.code)
        if not blocks:
            return False
        entry = {} if f.is_main else {n: NAC for n in list(f.params) + list(self.globals)}
        outs = [None] * len(blocks)
        ins_env = [None] * len(blocks)
        changed = True
        while changed:
            changed = False
            for b in blocks:
                preds = [outs[p] for p in b.pred if outs[p] is not None]
                env = self._meet(preds + ([entry] if b.id == 0 else []))
                ins_env[b.id] = dict(env)
                for ins in b.instrs:
                    self._cp_transfer(ins, env)
                if env != outs[b.id]:
                    outs[b.id] = env
                    changed = True

        modified = False
        for b in blocks:
            env = dict(ins_env[b.id] or {})
            new = []
            for ins in b.instrs:
                before = str(ins)
                # propagate: replace variables whose value is a known constant
                for fld in ins.operand_fields():
                    x = getattr(ins, fld)
                    if isinstance(x, str) and is_const(env.get(x)):
                        setattr(ins, fld, env[x])
                if str(ins) != before:
                    self.note("constant propagation", f, before, str(ins))
                    modified = True
                # fold: evaluate operators whose operands are all constants
                before = str(ins)
                if ins.op in ("bin", "un", "cast"):
                    ops = [ins.a1, ins.a2] if ins.op == "bin" else [ins.a1]
                    if all(is_const(x) for x in ops):
                        c = self._fold(ins, ops)
                        if c is not None:
                            ins.op, ins.a1, ins.a2, ins.oper = "copy", c, None, None
                            self.note("constant folding", f, before, str(ins))
                            modified = True
                elif ins.op in ("if", "iffalse") and is_const(ins.a1) and \
                        (ins.oper is None or is_const(ins.a2)):
                    try:
                        c = binop(ins.oper, ins.a1.value, ins.a2.value, None) if ins.oper \
                            else ins.a1.value
                    except (TypeError, ValueError):
                        c = None
                    if c is not None:
                        taken = bool(c) == (ins.op == "if")
                        if taken:
                            ins.op, ins.a1, ins.a2, ins.oper = "goto", None, None, None
                            self.note("constant folding (branch)", f, before, str(ins))
                        else:
                            self.note("constant folding (branch)", f, before, "(removed: never taken)")
                            self._cp_transfer(ins, env)
                            modified = True
                            continue
                        modified = True
                self._cp_transfer(ins, env)
                new.append(ins)
            b.instrs = new
        f.code = flatten(blocks)
        return modified

    # ---------------- 4b. copy propagation ----------------

    def _copy_transfer(self, ins: Instr, avail: set) -> set:
        d = ins.defs()
        if d is not None:
            avail = {(a, b) for (a, b) in avail if a != d and b != d}
        if ins.op == "call":
            mod = self.call_mod(ins)
            avail = {(a, b) for (a, b) in avail if a not in mod and b not in mod}
        if ins.op == "copy" and isinstance(ins.a1, str) and ins.a1 != ins.res:
            avail = avail | {(ins.res, ins.a1)}
        return avail

    def copy_propagation(self, f) -> bool:
        blocks = build_blocks(f.code)
        if not blocks:
            return False
        outs = [None] * len(blocks)
        ins_sets = [set()] * len(blocks)
        changed = True
        while changed:
            changed = False
            for b in blocks:
                preds = [outs[p] for p in b.pred if outs[p] is not None]
                if b.id == 0 or not preds:
                    avail = set()
                else:
                    avail = set.intersection(*preds)
                ins_sets[b.id] = avail
                for ins in b.instrs:
                    avail = self._copy_transfer(ins, avail)
                if avail != outs[b.id]:
                    outs[b.id] = avail
                    changed = True
        modified = False
        for b in blocks:
            avail = set(ins_sets[b.id])
            for ins in b.instrs:
                copies = dict(avail)
                before = str(ins)
                for fld in ins.operand_fields():
                    x = getattr(ins, fld)
                    if isinstance(x, str) and x in copies:
                        setattr(ins, fld, copies[x])
                if str(ins) != before:
                    self.note("copy propagation", f, before, str(ins))
                    modified = True
                avail = self._copy_transfer(ins, avail)
        f.code = flatten(blocks)
        return modified

    # ---------------- 4c. common subexpressions (block DAG) ----------------

    def common_subexpressions(self, f) -> bool:
        modified = False
        blocks = build_blocks(f.code)
        for b in blocks:
            dag = BlockDAG(self.globals, self.call_mod)
            for ins in b.instrs:
                if ins.op in ("bin", "un", "cast", "aload"):
                    nid, reused = _dag_step(dag, ins)
                    if reused:
                        h = dag.holder(nid, exclude=ins.res)
                        if h is not None:
                            before = str(ins)
                            ins.op, ins.a1, ins.a2, ins.oper = "copy", h, None, None
                            self.note("common subexpression elimination", f, before, str(ins))
                            modified = True
                            dag.attach(ins.res, nid)
                        else:                      # value no longer held by anyone
                            fresh = dag._new(dag.label_for(ins), dag.nodes[nid].kids)
                            dag.table[dag.key_for(ins, dag.nodes[nid].kids)] = fresh
                            dag.attach(ins.res, fresh)
                else:
                    _dag_step(dag, ins)
        f.code = flatten(blocks)
        return modified

    # ---------------- 4c'. global CSE (available expressions) ----------------

    @staticmethod
    def _expr_key(ins: Instr):
        if ins.op == "bin":
            a, b = ins.a1, ins.a2
            if ins.oper in COMMUTATIVE and ins.ty != "nass":
                a, b = sorted([a, b], key=lambda x: (is_const(x), str(x)))
            return ("bin", ins.oper, ins.ty, a, b)
        if ins.op == "un":
            return ("un", ins.oper, ins.ty, ins.a1)
        if ins.op == "cast":
            return ("cast", ins.ty, ins.a1)
        return ("aload", ins.a1, ins.a2)

    @staticmethod
    def _key_names(key) -> set:
        parts = {"bin": key[3:5], "un": key[3:4], "cast": key[2:3], "aload": key[1:3]}[key[0]]
        return {x for x in parts if isinstance(x, str)}

    def _ae_transfer(self, ins: Instr, avail: set, def_count: dict) -> set:
        d = ins.defs()
        if d is not None:
            avail = {(k, t) for (k, t) in avail if d not in self._key_names(k) and t != d}
        if ins.op == "astore":
            avail = {(k, t) for (k, t) in avail if not (k[0] == "aload" and k[1] == ins.res)}
        if ins.op == "call":
            mod = self.call_mod(ins)
            avail = {(k, t) for (k, t) in avail if not (self._key_names(k) & mod)}
        if ins.op in ("bin", "un", "cast", "aload") and is_temp(ins.res) and \
                def_count.get(ins.res) == 1:
            key = self._expr_key(ins)
            if ins.res not in self._key_names(key):
                avail = avail | {(key, ins.res)}
        return avail

    def global_cse(self, f) -> bool:
        """
        Available expressions (forward data flow, meet = intersection).
        Fact (e, t): expression e was computed into temporary t on EVERY path
        and none of its operands changed since. A later  x = e  becomes  x = t.
        """
        blocks = build_blocks(f.code)
        if not blocks:
            return False
        def_count = {}
        for ins in f.code:
            if ins.defs():
                def_count[ins.defs()] = def_count.get(ins.defs(), 0) + 1
        outs, ins_sets = [None] * len(blocks), [set()] * len(blocks)
        changed = True
        while changed:
            changed = False
            for b in blocks:
                preds = [outs[p] for p in b.pred if outs[p] is not None]
                avail = set() if b.id == 0 or not preds else set.intersection(*preds)
                ins_sets[b.id] = avail
                for ins in b.instrs:
                    avail = self._ae_transfer(ins, avail, def_count)
                if avail != outs[b.id]:
                    outs[b.id] = avail
                    changed = True
        modified = False
        for b in blocks:
            avail = set(ins_sets[b.id])
            for ins in b.instrs:
                if ins.op in ("bin", "un", "cast", "aload"):
                    key = self._expr_key(ins)
                    holders = sorted(t for (k, t) in avail if k == key and t != ins.res)
                    if holders:
                        before = str(ins)
                        ins.op, ins.a1, ins.a2, ins.oper = "copy", holders[0], None, None
                        self.note("common subexpression elimination", f, before,
                                  f"{ins}   (global: already computed on every path)")
                        modified = True
                avail = self._ae_transfer(ins, avail, def_count)
        f.code = flatten(blocks)
        return modified

    # ---------------- 4d. algebraic simplification ----------------

    def algebraic_simplification(self, f) -> bool:
        modified = False
        for ins in f.code:
            if ins.op != "bin" or ins.ty not in ("adad", "ashri"):
                continue
            a, b, op = ins.a1, ins.a2, ins.oper
            zero = lambda x: is_const(x) and x.value == 0 and not isinstance(x.value, bool)
            one = lambda x: is_const(x) and x.value == 1 and not isinstance(x.value, bool)
            two = lambda x: is_const(x) and x.value == 2 and not isinstance(x.value, bool)
            before, new, tech = str(ins), None, "algebraic simplification"
            if op == "+" and zero(b) or op == "-" and zero(b) or op in ("*", "/") and one(b):
                new = ("copy", a)
            elif op == "+" and zero(a) or op == "*" and one(a):
                new = ("copy", b)
            elif op == "*" and (zero(a) or zero(b)) and ins.ty == "adad":
                new = ("copy", Const(0, "adad"))
            elif op == "*" and two(b) and isinstance(a, str):
                ins.a2, ins.oper = a, "+"
                tech = "strength reduction"
            elif op == "*" and two(a) and isinstance(b, str):
                ins.a1, ins.oper = b, "+"
                tech = "strength reduction"
            if new:
                ins.op, ins.a1, ins.a2, ins.oper = new[0], new[1], None, None
            if str(ins) != before:
                self.note(tech, f, before, str(ins))
                modified = True
        return modified

    # ---------------- 4e. control-flow cleanup ----------------

    def cleanup_control_flow(self, f) -> bool:
        modified = False
        code = f.code

        # Jump threading: a jump to a label whose next instruction is "goto M" → jump to M.
        position = {ins.res: k for k, ins in enumerate(code) if ins.op == "label"}

        def final_target(label, hops=0):
            k = position[label] + 1
            while k < len(code) and code[k].op == "label":
                k += 1
            if hops < 10 and k < len(code) and code[k].op == "goto" and code[k].res != label:
                return final_target(code[k].res, hops + 1)
            return label

        for ins in code:
            if ins.is_jump():
                t = final_target(ins.res)
                if t != ins.res:
                    before = str(ins)
                    ins.res = t
                    self.note("jump optimization", f, before, str(ins))
                    modified = True

        # Jumps to the very next instruction are useless.
        new = []
        for k, ins in enumerate(code):
            if ins.is_jump():
                j = k + 1
                labels_after = set()
                while j < len(code) and code[j].op == "label":
                    labels_after.add(code[j].res)
                    j += 1
                if ins.res in labels_after:
                    self.note("jump optimization", f, str(ins), "(removed: jumps to the next line)")
                    modified = True
                    continue
            new.append(ins)
        code = new

        # Unreachable-code elimination: blocks not reachable from the entry.
        blocks = build_blocks(code)
        seen, work = set(), [0] if blocks else []
        while work:
            b = work.pop()
            if b not in seen:
                seen.add(b)
                work.extend(blocks[b].succ)
        kept = []
        for b in blocks:
            if b.id in seen:
                kept.append(b)
            else:
                real = [i for i in b.instrs if i.op != "label"]
                if real:
                    self.note("unreachable code elimination", f,
                              "; ".join(map(str, real)), "(removed: can never run)")
                    modified = True
        code = flatten(kept)

        # Remove labels that no jump uses.
        targets = {ins.res for ins in code if ins.is_jump()}
        code2 = [ins for ins in code if ins.op != "label" or ins.res in targets]
        if len(code2) != len(code):
            modified = True
        f.code = code2
        return modified

    # ---------------- 4f. dead-code elimination (liveness) ----------------

    def liveness(self, f, blocks):
        """Global live-variable analysis (backward). Returns live-out sets."""
        exit_live = set() if f.is_main else set(self.globals)
        use, defs = [], []
        for b in blocks:
            u, d = set(), set()
            for ins in b.instrs:
                used = set(ins.uses())
                if ins.op == "call":
                    used |= self.call_ref(ins)
                u |= used - d
                if ins.defs():
                    d.add(ins.defs())
            use.append(u)
            defs.append(d)
        live_in = [set() for _ in blocks]
        live_out = [set() for _ in blocks]
        changed = True
        while changed:
            changed = False
            for b in reversed(blocks):
                out = set().union(*[live_in[s] for s in b.succ]) if b.succ else set(exit_live)
                inn = use[b.id] | (out - defs[b.id])
                if out != live_out[b.id] or inn != live_in[b.id]:
                    live_out[b.id], live_in[b.id] = out, inn
                    changed = True
        return live_in, live_out

    def dead_code_elimination(self, f) -> bool:
        blocks = build_blocks(f.code)
        if not blocks:
            return False
        _, live_out = self.liveness(f, blocks)
        modified = False
        for b in blocks:
            live = set(live_out[b.id])
            kept = []
            for ins in reversed(b.instrs):
                d = ins.defs()
                if d is not None and d not in live and ins.op in ("copy", "bin", "un", "cast", "aload"):
                    self.note("dead code elimination", f, str(ins), "(removed: value never used)")
                    modified = True
                    continue
                if ins.op == "call" and ins.res is not None and ins.res not in live:
                    before = str(ins)
                    ins.res = None
                    self.note("dead code elimination", f, before, str(ins))
                    modified = True
                if ins.op == "copy" and ins.a1 == ins.res:
                    self.note("dead code elimination", f, str(ins), "(removed: x = x)")
                    modified = True
                    continue
                if d is not None:
                    live.discard(d)
                live |= set(ins.uses())
                if ins.op == "call":
                    live |= self.call_ref(ins)
                kept.append(ins)
            b.instrs = list(reversed(kept))
        f.code = flatten(blocks)
        return modified

    # ---------------- 5. loops: dominators, natural loops, invariant code motion ----------------

    @staticmethod
    def dominators(blocks) -> list:
        n = len(blocks)
        full = set(range(n))
        dom = [full.copy() for _ in range(n)]
        dom[0] = {0}
        changed = True
        while changed:
            changed = False
            for b in blocks[1:]:
                preds = [dom[p] for p in b.pred]
                new = (set.intersection(*preds) if preds else set()) | {b.id}
                if new != dom[b.id]:
                    dom[b.id] = new
                    changed = True
        return dom

    @staticmethod
    def natural_loops(blocks, dom) -> list:
        """Back edge n → h (h dominates n) gives the loop {h} ∪ {blocks reaching n without h}."""
        loops = []
        for b in blocks:
            for h in b.succ:
                if h in dom[b.id]:
                    body, work = {h, b.id}, [b.id]
                    while work:
                        x = work.pop()
                        if x == h:
                            continue
                        for p in blocks[x].pred:
                            if p not in body:
                                body.add(p)
                                work.append(p)
                    loops.append((h, b.id, body))
        return loops

    def loop_invariant_code_motion(self, f) -> bool:
        blocks = build_blocks(f.code)
        if not blocks:
            return False
        dom = self.dominators(blocks)
        loops = self.natural_loops(blocks, dom)
        def_count = {}
        for ins in f.code:
            if ins.defs():
                def_count[ins.defs()] = def_count.get(ins.defs(), 0) + 1
        modified = False
        for h, tail, body in sorted(loops, key=lambda l: len(l[2])):      # inner loops first
            self.loops_found.append((f.signature if not f.is_main else "main",
                                     blocks[h].name(), blocks[tail].name(),
                                     sorted(blocks[x].name() for x in body)))
            outside = [p for p in blocks[h].pred if p not in body]
            prev = blocks[h - 1] if h > 0 else None
            if outside != [h - 1] or prev is None or \
                    (prev.instrs[-1].op == "goto" and prev.instrs[-1].res == blocks[h].label):
                continue                                   # no safe pre-header position
            loop_defs = {ins.defs() for x in body for ins in blocks[x].instrs if ins.defs()}
            for x in body:
                for ins in blocks[x].instrs:
                    if ins.op == "call":
                        loop_defs |= self.call_mod(ins)
            hoisted, invariant = [], set()
            progress = True
            while progress:
                progress = False
                for x in sorted(body):
                    for ins in list(blocks[x].instrs):
                        if ins.op not in ("bin", "un", "cast") or not is_temp(ins.res):
                            continue
                        if def_count.get(ins.res) != 1 or ins.res in invariant:
                            continue
                        if ins.op == "bin" and ins.oper in ("/", "%") and \
                                not (is_const(ins.a2) and ins.a2.value != 0):
                            continue
                        ops = [ins.a1, ins.a2] if ins.op == "bin" else [ins.a1]
                        if all(is_const(o) or (o not in loop_defs or o in invariant) for o in ops):
                            blocks[x].instrs.remove(ins)
                            hoisted.append(ins)
                            invariant.add(ins.res)
                            progress = True
            if hoisted:
                prev.instrs.extend(hoisted)
                for ins in hoisted:
                    self.note("loop-invariant code motion", f, str(ins),
                              f"moved out of the loop (before {blocks[h].label})")
                modified = True
                f.code = flatten(blocks)
                blocks = build_blocks(f.code)                # re-index for the next loop
                dom = self.dominators(blocks)
                break                                        # one loop per call; fixpoint repeats
        f.code = flatten(blocks)
        return modified


def optimize(prog: TACProgram):
    """Returns (optimized program, optimizer with .log and .loops_found)."""
    opt = Optimizer(prog)
    opt.run()
    return opt.prog, opt


# ============================================================================
# Report: original vs optimized
# ============================================================================

def side_by_side(before: TACProgram, after: TACProgram) -> str:
    out = []
    for fb, fa in zip(before.functions, after.functions):
        left = [str(i) if i.op == "label" else "    " + str(i) for i in fb.code]
        right = [str(i) if i.op == "label" else "    " + str(i) for i in fa.code]
        w = max([len(x) for x in left] + [30])
        out.append(f"{fb.header()}")
        out.append(f"  {'ORIGINAL'.ljust(w)} | OPTIMIZED")
        out.append(f"  {'-' * w}-+-{'-' * 30}")
        for k in range(max(len(left), len(right))):
            l = left[k] if k < len(left) else ""
            r = right[k] if k < len(right) else ""
            out.append(f"  {l.ljust(w)} | {r}")
        nb = sum(1 for i in fb.code if i.op != "label")
        na = sum(1 for i in fa.code if i.op != "label")
        out.append(f"  instructions: {nb} → {na}\n")
    return "\n".join(out)


WHY = {
    "constant propagation": "a variable known to hold a constant is replaced by that constant",
    "constant folding": "an operation on constants is computed at compile time",
    "constant folding (branch)": "a condition known at compile time becomes goto / disappears",
    "copy propagation": "after x = y, uses of x read y directly (x may become dead)",
    "common subexpression elimination": "a value already computed is reused (block DAG locally, "
                                        "available expressions globally)",
    "algebraic simplification": "identities such as x+0, x*1, x*0 remove work",
    "strength reduction": "x*2 is replaced by the cheaper x+x",
    "jump optimization": "jumps to jumps are shortened; jumps to the next line are deleted",
    "unreachable code elimination": "blocks that no path from the entry can reach are deleted",
    "dead code elimination": "assignments whose value is never used are deleted (liveness)",
    "loop-invariant code motion": "a computation giving the same value in every iteration is moved before the loop",
}


def format_report(before: TACProgram, after: TACProgram, opt: Optimizer, dynamic=None) -> str:
    counts = {}
    for c in opt.log:
        counts[c.technique] = counts.get(c.technique, 0) + 1
    rows = [f"  {t:<34} {counts[t]:>4}   {WHY.get(t, '')}" for t in WHY if t in counts]
    detail = []
    for t in WHY:
        items = [c for c in opt.log if c.technique == t]
        if items:
            detail.append(f"\n[{t}]  — {WHY[t]}")
            for c in items:
                detail.append(f"    {c.function:<18} {c.before:<34} → {c.after}")
    loops = "\n".join(f"  {fn}: header {h}, back edge {t} → {h}, blocks {{{', '.join(body)}}}"
                      for fn, h, t, body in opt.loops_found) or "  (no loops)"
    nb, na = before.count(), after.count()
    lines = [
        "OPTIMIZATION REPORT",
        "===================",
        f"Static size: {nb} → {na} instructions ({nb - na} removed, "
        f"{(100 * (nb - na) / nb) if nb else 0:.1f}% smaller)",
    ]
    if dynamic:
        (b_steps, a_steps, same) = dynamic
        lines.append(f"Executed instructions (one run): {b_steps} → {a_steps} "
                     f"({b_steps - a_steps} fewer); program output identical: {'yes' if same else 'NO'}")
    lines += ["", "Changes per technique:", *rows, "", "Natural loops found (dominators + back edges):",
              loops, "", "What changed:", *detail, "", "ORIGINAL vs OPTIMIZED", "",
              side_by_side(before, after)]
    return "\n".join(lines)


def format_block_dags(prog: TACProgram) -> str:
    out = []
    for f in prog.functions:
        out.append(f"{'main' if f.is_main else f.signature}:")
        for b, dag in block_dags(f, prog.globals):
            if any(not n.leaf for n in dag.nodes):
                out.append(f"  {b.name()}:")
                out.append(dag.format())
    return "\n".join(out)


__all__ = ["optimize", "build_blocks", "format_cfg", "cfg_dot", "format_report",
           "format_block_dags", "Optimizer", "BlockDAG", "format_tac"]
