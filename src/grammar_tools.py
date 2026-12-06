"""
grammar_tools.py — Parsing-theory toolkit used in Phase 3.

Works on ANY context-free grammar written in the simple text format of
nur_ll1.grammar ("A -> x y | z | ε"). It provides:

  Top-down
    * left-recursion elimination        Grammar.eliminate_left_recursion()
    * left factoring                    Grammar.left_factor()
    * FIRST and FOLLOW sets             Grammar.first / Grammar.follow
    * LL(1) parsing table + conflicts   Grammar.ll1_table()
    * table-driven LL(1) parser         Grammar.ll1_parse()

  Bottom-up
    * LR(0) items, closure, goto, canonical collection
    * LR(0), SLR(1), CLR(1) (canonical LR(1)) and LALR(1) tables
    * shift-reduce parser driven by any of these tables

  Operator precedence
    * LEADING / TRAILING sets, precedence relation table, parser

All algorithms follow the Dragon Book (Aho, Lam, Sethi, Ullman), chapter 4.
"""

from __future__ import annotations

EPS = "ε"
END = "$"


def show_rhs(rhs) -> str:
    return " ".join(rhs) if rhs else EPS


class PNode:
    """
    A parse-tree node. Every grammar symbol of the derivation is a node:
    a non-terminal's children are the right side of the production used,
    a terminal is a leaf (lexeme = the actual text, e.g. 'umr'), and an
    ε-production gets a single ε leaf.
    """

    def __init__(self, symbol: str, children=None, lexeme=None):
        self.symbol = symbol
        self.children = children or []
        self.lexeme = lexeme
        self.attrs = {}          # attribute values (Phase 4: val, inh, syn, type, ...)

    def leaves(self) -> list:
        """The yield of the tree: its leaves from left to right."""
        if not self.children:
            return [self]
        out = []
        for c in self.children:
            out.extend(c.leaves())
        return out

    def count(self) -> int:
        return 1 + sum(c.count() for c in self.children)


# ============================================================================
# Grammar, FIRST/FOLLOW, LL(1)
# ============================================================================

class Grammar:
    def __init__(self, productions, start=None):
        # productions: list of (lhs, tuple(rhs)); rhs == () means ε
        self.productions = [(a, tuple(r)) for a, r in productions]
        self.nonterminals = []
        for a, _ in self.productions:
            if a not in self.nonterminals:
                self.nonterminals.append(a)
        self.start = start or self.nonterminals[0]
        nts = set(self.nonterminals)
        self.terminals = []
        for _, rhs in self.productions:
            for s in rhs:
                if s not in nts and s not in self.terminals:
                    self.terminals.append(s)
        self._first = None
        self._follow = None

    # ---------------- reading / printing ----------------

    @classmethod
    def from_text(cls, text: str) -> "Grammar":
        prods, lhs = [], None
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "->" in line:
                left, rest = line.split("->", 1)
                lhs = left.strip()
            elif line.startswith("|") and lhs is not None:
                rest = line[1:]
            else:
                raise ValueError(f"bad grammar line: {raw!r}")
            for alt in rest.split("|"):
                syms = alt.split()
                prods.append((lhs, () if syms in ([], [EPS]) else tuple(syms)))
        return cls(prods)

    @classmethod
    def from_file(cls, path: str) -> "Grammar":
        with open(path, encoding="utf-8") as f:
            return cls.from_text(f.read())

    def is_nonterminal(self, s: str) -> bool:
        return s in self.nonterminals

    def prods_of(self, a: str):
        return [i for i, (lhs, _) in enumerate(self.productions) if lhs == a]

    def show_production(self, i: int) -> str:
        lhs, rhs = self.productions[i]
        return f"{lhs} -> {show_rhs(rhs)}"

    def __str__(self) -> str:
        out = []
        for a in self.nonterminals:
            alts = [show_rhs(self.productions[i][1]) for i in self.prods_of(a)]
            out.append(f"{a} -> " + " | ".join(alts))
        return "\n".join(out)

    # ---------------- FIRST and FOLLOW ----------------

    def first_of(self, seq) -> set:
        """FIRST of a sequence of symbols (may contain ε)."""
        first = self.first
        result = set()
        for s in seq:
            fs = first.get(s, {s})          # terminal (or $): FIRST = {itself}
            result |= fs - {EPS}
            if EPS not in fs:
                return result
        result.add(EPS)
        return result

    @property
    def first(self) -> dict:
        if self._first is None:
            first = {a: set() for a in self.nonterminals}
            for t in self.terminals:
                first[t] = {t}
            self._first = first              # first_of() reads it while iterating
            changed = True
            while changed:
                changed = False
                for a, rhs in self.productions:
                    before = len(first[a])
                    first[a] |= self.first_of(rhs)
                    changed |= len(first[a]) != before
        return self._first

    @property
    def follow(self) -> dict:
        if self._follow is None:
            follow = {a: set() for a in self.nonterminals}
            follow[self.start].add(END)
            changed = True
            while changed:
                changed = False
                for a, rhs in self.productions:
                    for i, b in enumerate(rhs):
                        if not self.is_nonterminal(b):
                            continue
                        before = len(follow[b])
                        f = self.first_of(rhs[i + 1:])
                        follow[b] |= f - {EPS}
                        if EPS in f:
                            follow[b] |= follow[a]
                        changed |= len(follow[b]) != before
            self._follow = follow
        return self._follow

    # ---------------- LL(1) ----------------

    def ll1_table(self) -> dict:
        """(nonterminal, terminal) -> list of production indices."""
        table = {}
        for i, (a, rhs) in enumerate(self.productions):
            f = self.first_of(rhs)
            targets = f - {EPS}
            if EPS in f:
                targets |= self.follow[a]
            for t in targets:
                cell = table.setdefault((a, t), [])
                if i not in cell:
                    cell.append(i)
        return table

    def ll1_conflicts(self, table=None) -> dict:
        table = table or self.ll1_table()
        return {k: v for k, v in table.items() if len(v) > 1}

    def ll1_parse(self, tokens, table=None, max_steps=100000):
        """
        Table-driven predictive parse of a list of terminal names.
        Returns (accepted, steps, error_index). Each step is
        (stack, remaining input, action).
        """
        ok, steps, err, _ = self._ll1_run(tokens, table, max_steps)
        return ok, steps, err

    def ll1_parse_tree(self, tokens, lexemes=None, table=None):
        """Parse and build the PARSE TREE top-down. Returns (accepted, root)."""
        ok, _, _, root = self._ll1_run(tokens, table, 100000, lexemes, build=True)
        return ok, root

    def _ll1_run(self, tokens, table, max_steps, lexemes=None, build=False):
        table = table or self.ll1_table()
        root = PNode(self.start) if build else None
        # Each stack entry is (symbol, parse-tree node or None).
        stack = [(END, None), (self.start, root)]
        inp = list(tokens) + [END]
        i, steps = 0, []
        while len(steps) < max_steps:
            (top, node), a = stack[-1], inp[i]
            snap = (" ".join(s for s, _ in stack),
                    " ".join(inp[i:i + 8]) + (" ..." if len(inp) - i > 8 else ""))
            if top == END and a == END:
                steps.append(snap + ("accept",))
                return True, steps, None, root
            if not self.is_nonterminal(top):
                if top == a:
                    steps.append(snap + (f"match {a}",))
                    if node is not None and lexemes is not None:
                        node.lexeme = lexemes[i]
                    stack.pop()
                    i += 1
                    continue
                steps.append(snap + (f"ERROR: expected {top}",))
                return False, steps, i, root
            cell = table.get((top, a))
            if not cell:
                steps.append(snap + (f"ERROR: no rule M[{top}, {a}]",))
                return False, steps, i, root
            p = cell[0]
            steps.append(snap + (self.show_production(p),))
            stack.pop()
            rhs = self.productions[p][1]
            if node is not None:
                # Expanding A -> X1..Xn creates the children of node A.
                node.children = [PNode(s) for s in rhs] if rhs else [PNode(EPS)]
                kids = node.children if rhs else []
            else:
                kids = [None] * len(rhs)
            stack.extend(reversed(list(zip(rhs, kids))))
        return False, steps, i, root

    # ---------------- grammar transformations ----------------

    def _fresh(self, base: str, taken: set) -> str:
        name = base + "'"
        while name in taken:
            name += "'"
        taken.add(name)
        return name

    def eliminate_left_recursion(self) -> "Grammar":
        """Dragon Book Algorithm 4.19 (handles indirect left recursion too)."""
        order = list(self.nonterminals)
        rules = {a: [list(self.productions[i][1]) for i in self.prods_of(a)] for a in order}
        taken = set(order) | set(self.terminals)
        final_order = []
        for i, ai in enumerate(order):
            for aj in order[:i]:
                new = []
                for r in rules[ai]:
                    if r and r[0] == aj:
                        new.extend(d + r[1:] for d in rules[aj])
                    else:
                        new.append(r)
                rules[ai] = new
            rec = [r[1:] for r in rules[ai] if r and r[0] == ai]
            non = [r for r in rules[ai] if not (r and r[0] == ai)]
            final_order.append(ai)
            if rec:
                a2 = self._fresh(ai, taken)
                rules[ai] = [b + [a2] for b in non]
                rules[a2] = [r + [a2] for r in rec] + [[]]
                final_order.append(a2)
        prods = [(a, tuple(r)) for a in final_order for r in rules[a]]
        return Grammar(prods, self.start)

    def left_factor(self) -> "Grammar":
        """Repeatedly factor out the longest common prefix of alternatives."""
        order = list(self.nonterminals)
        rules = {a: [list(self.productions[i][1]) for i in self.prods_of(a)] for a in order}
        taken = set(order) | set(self.terminals)
        changed = True
        while changed:
            changed = False
            for a in list(order):
                groups = {}
                for idx, r in enumerate(rules[a]):
                    if r:
                        groups.setdefault(r[0], []).append(idx)
                for idxs in groups.values():
                    if len(idxs) < 2:
                        continue
                    group = [rules[a][k] for k in idxs]
                    prefix = []
                    for col in zip(*group):
                        if all(s == col[0] for s in col):
                            prefix.append(col[0])
                        else:
                            break
                    a2 = self._fresh(a, taken)
                    new_alts, done = [], False
                    for k, r in enumerate(rules[a]):
                        if k in idxs:
                            if not done:
                                new_alts.append(prefix + [a2])
                                done = True
                        else:
                            new_alts.append(r)
                    rules[a] = new_alts
                    rules[a2] = [r[len(prefix):] for r in group]
                    order.insert(order.index(a) + 1, a2)
                    changed = True
                    break
                if changed:
                    break
        prods = [(a, tuple(r)) for a in order for r in rules[a]]
        return Grammar(prods, self.start)


# ============================================================================
# LR parsing: LR(0), SLR(1), CLR(1), LALR(1)
# ============================================================================

class LRBuilder:
    def __init__(self, grammar: Grammar):
        self.g0 = grammar
        taken = set(grammar.nonterminals) | set(grammar.terminals)
        start2 = grammar.start + "'"
        while start2 in taken:
            start2 += "'"
        self.g = Grammar([(start2, (grammar.start,))] + grammar.productions, start2)
        self.prods = self.g.productions
        self.terminals = self.g.terminals + [END]
        self.nonterminals = [a for a in self.g.nonterminals if a != start2]

    # ---------- LR(0) items: (production index, dot position) ----------

    def closure0(self, items) -> frozenset:
        result = set(items)
        work = list(items)
        while work:
            p, d = work.pop()
            rhs = self.prods[p][1]
            if d < len(rhs) and self.g.is_nonterminal(rhs[d]):
                for q in self.g.prods_of(rhs[d]):
                    if (q, 0) not in result:
                        result.add((q, 0))
                        work.append((q, 0))
        return frozenset(result)

    def goto0(self, state, x) -> frozenset:
        moved = {(p, d + 1) for p, d in state
                 if d < len(self.prods[p][1]) and self.prods[p][1][d] == x}
        return self.closure0(moved) if moved else frozenset()

    # ---------- LR(1) items: (production index, dot, lookahead) ----------

    def closure1(self, items) -> frozenset:
        result = set(items)
        work = list(items)
        while work:
            p, d, a = work.pop()
            rhs = self.prods[p][1]
            if d < len(rhs) and self.g.is_nonterminal(rhs[d]):
                lookaheads = self.g.first_of(rhs[d + 1:] + (a,))
                for q in self.g.prods_of(rhs[d]):
                    for b in lookaheads:
                        if (q, 0, b) not in result:
                            result.add((q, 0, b))
                            work.append((q, 0, b))
        return frozenset(result)

    def goto1(self, state, x) -> frozenset:
        moved = {(p, d + 1, a) for p, d, a in state
                 if d < len(self.prods[p][1]) and self.prods[p][1][d] == x}
        return self.closure1(moved) if moved else frozenset()

    # ---------- canonical collections ----------

    def _collection(self, start_state, goto):
        states, index, trans = [start_state], {start_state: 0}, {}
        i = 0
        while i < len(states):
            st = states[i]
            symbols = []
            for item in sorted(st):
                p, d = item[0], item[1]
                rhs = self.prods[p][1]
                if d < len(rhs) and rhs[d] not in symbols:
                    symbols.append(rhs[d])
            for x in symbols:
                nxt = goto(st, x)
                if nxt not in index:
                    index[nxt] = len(states)
                    states.append(nxt)
                trans[(i, x)] = index[nxt]
            i += 1
        return states, trans

    def lr0_collection(self):
        return self._collection(self.closure0({(0, 0)}), self.goto0)

    def lr1_collection(self):
        return self._collection(self.closure1({(0, 0, END)}), self.goto1)

    def lalr_collection(self):
        states1, trans1 = self.lr1_collection()
        core_index, merged, mapping = {}, [], {}
        for i, st in enumerate(states1):
            core = frozenset((p, d) for p, d, _ in st)
            if core not in core_index:
                core_index[core] = len(merged)
                merged.append(set())
            mapping[i] = core_index[core]
            merged[mapping[i]] |= st
        trans = {(mapping[i], x): mapping[j] for (i, x), j in trans1.items()}
        return [frozenset(s) for s in merged], trans, mapping

    # ---------- parsing tables ----------

    def build(self, kind: str):
        """kind: 'LR0', 'SLR', 'CLR', 'LALR'. Returns an LRTable."""
        kind = kind.upper()
        merge_info = None
        if kind in ("LR0", "SLR"):
            states, trans = self.lr0_collection()
        elif kind == "CLR":
            states, trans = self.lr1_collection()
        elif kind == "LALR":
            states, trans, merge_info = self.lalr_collection()
        else:
            raise ValueError(kind)

        action = [dict() for _ in states]
        goto = [dict() for _ in states]

        def add(i, t, act):
            cell = action[i].setdefault(t, [])
            if act not in cell:
                cell.append(act)

        for i, st in enumerate(states):
            for item in st:
                p, d = item[0], item[1]
                lhs, rhs = self.prods[p]
                if d < len(rhs):
                    x = rhs[d]
                    if not self.g.is_nonterminal(x):
                        add(i, x, ("s", trans[(i, x)]))
                elif p == 0:
                    add(i, END, ("acc",))
                elif kind == "LR0":
                    for t in self.terminals:
                        add(i, t, ("r", p))
                elif kind == "SLR":
                    for t in self.g.follow[lhs]:
                        add(i, t, ("r", p))
                else:                                  # CLR / LALR: lookahead
                    add(i, item[2], ("r", p))
            for a in self.nonterminals:
                if (i, a) in trans:
                    goto[i][a] = trans[(i, a)]
        return LRTable(self, kind, states, trans, action, goto, merge_info)


class LRTable:
    def __init__(self, builder, kind, states, trans, action, goto, merge_info=None):
        self.b = builder
        self.kind = kind
        self.states = states
        self.trans = trans
        self.action = action
        self.goto = goto
        self.merge_info = merge_info

    # ---------- display helpers ----------

    def prod_str(self, p: int) -> str:
        lhs, rhs = self.b.prods[p]
        return f"{lhs} -> {show_rhs(rhs)}"

    def item_str(self, p, d) -> str:
        lhs, rhs = self.b.prods[p]
        syms = list(rhs)
        syms.insert(d, "•")
        return f"{lhs} -> {' '.join(syms)}"

    def format_states(self) -> str:
        out = []
        for i, st in enumerate(self.states):
            out.append(f"I{i}:")
            if self.kind in ("LR0", "SLR"):
                for p, d in sorted(st):
                    out.append(f"    {self.item_str(p, d)}")
            else:
                cores = {}
                for p, d, a in st:
                    cores.setdefault((p, d), set()).add(a)
                for (p, d), las in sorted(cores.items()):
                    out.append(f"    [{self.item_str(p, d)},  {' / '.join(sorted(las))}]")
            moves = [f"{x}→I{j}" for (k, x), j in self.trans.items() if k == i]
            if moves:
                out.append(f"    goto: {', '.join(moves)}")
        return "\n".join(out)

    @staticmethod
    def act_str(acts) -> str:
        parts = []
        for a in acts:
            parts.append("acc" if a[0] == "acc" else f"{a[0]}{a[1]}")
        return "/".join(parts)

    def format_table(self) -> str:
        terms, nts = self.b.terminals, self.b.nonterminals
        header = ["state"] + terms + ["|"] + nts
        rows = []
        for i in range(len(self.states)):
            row = [str(i)]
            row += [self.act_str(self.action[i].get(t, [])) for t in terms]
            row += ["|"]
            row += [str(self.goto[i].get(a, "")) for a in nts]
            rows.append(row)
        widths = [max(len(r[c]) for r in [header] + rows) for c in range(len(header))]
        fmt = lambda r: "  ".join(v.center(w) for v, w in zip(r, widths))
        lines = ["ACTION".center(sum(widths[:len(terms) + 1]) + 2 * len(terms))
                 + "    GOTO", fmt(header), "-" * len(fmt(header))]
        lines += [fmt(r) for r in rows]
        return "\n".join(lines)

    def conflicts(self):
        out = []
        for i, row in enumerate(self.action):
            for t, acts in row.items():
                if len(acts) > 1:
                    kinds = sorted({a[0] for a in acts})
                    kind = "shift-reduce" if "s" in kinds else "reduce-reduce"
                    out.append((i, t, kind, self.act_str(acts)))
        return out

    # ---------- shift-reduce parser ----------

    def parse(self, tokens, prefer_shift: bool = False):
        """
        Returns (accepted, steps). Each step: (stack, input, action).
        prefer_shift resolves shift-reduce conflicts by shifting (this is how
        YACC/Bison resolve the dangling-else conflict).
        """
        ok, steps, _ = self._run(tokens, prefer_shift)
        return ok, steps

    def parse_tree(self, tokens, lexemes=None, prefer_shift: bool = False):
        """Parse and build the PARSE TREE bottom-up. Returns (accepted, root)."""
        ok, _, root = self._run(tokens, prefer_shift, lexemes)
        return ok, root

    def _run(self, tokens, prefer_shift=False, lexemes=None):
        states, symbols = [0], []
        nodes = []       # parse-tree nodes, parallel to `symbols`
        inp = list(tokens) + [END]
        i, steps = 0, []
        while True:
            s, a = states[-1], inp[i]
            stack_txt = str(states[0]) + "".join(
                f" {sym} {st}" for sym, st in zip(symbols, states[1:]))
            in_txt = " ".join(inp[i:])
            acts = self.action[s].get(a, [])
            if not acts:
                steps.append((stack_txt, in_txt, f"ERROR (no action for state {s}, '{a}')"))
                return False, steps, None
            if len(acts) > 1:
                shifts = [x for x in acts if x[0] == "s"]
                if prefer_shift and shifts:
                    act, note = shifts[0], f"  (conflict {self.act_str(acts)} → shift)"
                else:
                    steps.append((stack_txt, in_txt, f"ERROR: conflict {self.act_str(acts)}"))
                    return False, steps, None
            else:
                act, note = acts[0], ""
            if act[0] == "acc":
                steps.append((stack_txt, in_txt, "accept"))
                return True, steps, nodes[-1] if nodes else None
            if act[0] == "s":
                steps.append((stack_txt, in_txt, f"shift {act[1]}{note}"))
                states.append(act[1])
                symbols.append(a)
                nodes.append(PNode(a, lexeme=lexemes[i] if lexemes else None))
                i += 1
            else:
                p = act[1]
                lhs, rhs = self.b.prods[p]
                steps.append((stack_txt, in_txt, f"reduce {self.prod_str(p)}{note}"))
                # Reducing A -> X1..Xn: the popped nodes become A's children.
                kids = nodes[len(nodes) - len(rhs):] if rhs else [PNode(EPS)]
                for _ in rhs:
                    states.pop()
                    symbols.pop()
                    nodes.pop()
                states.append(self.goto[states[-1]][lhs])
                symbols.append(lhs)
                nodes.append(PNode(lhs, kids))


# ============================================================================
# Operator-precedence parsing
# ============================================================================

def leading_trailing(g: Grammar):
    lead = {a: set() for a in g.nonterminals}
    trail = {a: set() for a in g.nonterminals}
    changed = True
    while changed:
        changed = False
        for a, rhs in g.productions:
            if not rhs:
                continue
            nl, nt = len(lead[a]), len(trail[a])
            x = rhs[0]
            if g.is_nonterminal(x):
                lead[a] |= lead[x]
                if len(rhs) > 1 and not g.is_nonterminal(rhs[1]):
                    lead[a].add(rhs[1])
            else:
                lead[a].add(x)
            y = rhs[-1]
            if g.is_nonterminal(y):
                trail[a] |= trail[y]
                if len(rhs) > 1 and not g.is_nonterminal(rhs[-2]):
                    trail[a].add(rhs[-2])
            else:
                trail[a].add(y)
            changed |= (len(lead[a]), len(trail[a])) != (nl, nt)
    return lead, trail


def precedence_relations(g: Grammar):
    """(a, b) -> set of '<', '=', '>'  (a ⋖ b, a ≐ b, a ⋗ b)."""
    lead, trail = leading_trailing(g)
    rel = {}

    def add(a, b, r):
        rel.setdefault((a, b), set()).add(r)

    nt = g.is_nonterminal
    for _, rhs in g.productions:
        for i in range(len(rhs) - 1):
            x, y = rhs[i], rhs[i + 1]
            if not nt(x) and not nt(y):
                add(x, y, "=")
            if i + 2 < len(rhs) and not nt(x) and nt(y) and not nt(rhs[i + 2]):
                add(x, rhs[i + 2], "=")
            if not nt(x) and nt(y):
                for b in lead[y]:
                    add(x, b, "<")
            if nt(x) and not nt(y):
                for a in trail[x]:
                    add(a, y, ">")
    for b in lead[g.start]:
        add(END, b, "<")
    for a in trail[g.start]:
        add(a, END, ">")
    return rel, lead, trail


def operator_precedence_parse(rel, tokens):
    """Skeletal operator-precedence parser. Returns (accepted, steps)."""
    stack = [END]
    inp = list(tokens) + [END]
    i, steps = 0, []

    def top_terminal():
        for s in reversed(stack):
            if s != "N":
                return s

    while True:
        a, b = top_terminal(), inp[i]
        st, it = " ".join(stack), " ".join(inp[i:])
        if a == END and b == END:
            steps.append((st, it, "", "accept"))
            return True, steps
        r = rel.get((a, b), set())
        if len(r) != 1:
            steps.append((st, it, "?", "ERROR (no relation)" if not r else "ERROR (conflict)"))
            return False, steps
        r = next(iter(r))
        sym = {"<": "⋖", "=": "≐", ">": "⋗"}[r]
        if r in ("<", "="):
            steps.append((st, it, f"{a} {sym} {b}", f"shift {b}"))
            stack.append(b)
            i += 1
        else:
            handle, last = [], None
            while True:
                s = stack.pop()
                handle.insert(0, s)
                if s != "N":
                    last = s
                    if "<" in rel.get((top_terminal(), last), set()):
                        break
            if stack[-1] == "N":
                handle.insert(0, stack.pop())
            steps.append((st, it, f"{a} {sym} {b}", f"reduce {' '.join(handle)} → N"))
            stack.append("N")


# ============================================================================
# Small formatting helper
# ============================================================================

def format_rows(headers, rows) -> str:
    widths = [max(len(str(r[c])) for r in [headers] + list(rows)) for c in range(len(headers))]
    line = lambda r: "  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip()
    return "\n".join([line(headers), "-" * len(line(headers))] + [line(r) for r in rows])
