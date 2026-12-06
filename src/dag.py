"""
dag.py — Directed Acyclic Graph (DAG) for expressions (Phase 4).

A DAG is an AST in which IDENTICAL SUBEXPRESSIONS ARE SHARED: a node with
the same operator and the same children is created only once.

    a + a * (b - c) + (b - c) * d

    AST: (b - c) appears twice, 'a' appears twice      → 13 nodes
    DAG: each is built once and pointed to twice        →  9 nodes

Construction uses the VALUE-NUMBER method (Dragon Book 6.1.2): before
creating a node (op, left, right), look the triple up in a hash table; if it
exists, return the existing node instead of creating a new one.

The DAG shows which values are computed more than once, which is exactly
what the optimizer (Phase 6) removes as common subexpressions.
"""

from __future__ import annotations

import ast_nodes as A


class DagNode:
    def __init__(self, nid: int, label: str, kids=()):
        self.id = nid
        self.label = label           # operator, variable name or constant
        self.kids = list(kids)       # ids of the children
        self.parents = 0             # how many edges point to this node

    @property
    def is_leaf(self) -> bool:
        return not self.kids


class DAG:
    def __init__(self):
        self.nodes: list[DagNode] = []
        self.table: dict = {}        # value-number table: key -> node id
        self.ast_nodes = 0           # size the plain AST would have

    def _node(self, key, label, kids=()) -> int:
        self.ast_nodes += 1
        if key in self.table:        # already built: share it
            return self.table[key]
        n = DagNode(len(self.nodes) + 1, label, kids)
        self.nodes.append(n)
        self.table[key] = n.id
        for k in kids:
            self.nodes[k - 1].parents += 1
        return n.id

    def build(self, e) -> int:
        """Add an AST expression; returns the id of its root node."""
        if isinstance(e, A.Literal):
            text = repr(e.value) if e.lit_type in ("nass", "harf") else str(e.value)
            if e.lit_type == "mantiqi":
                text = "sahih" if e.value else "khata"
            return self._node(("const", e.lit_type, e.value), text)
        if isinstance(e, A.Var):
            return self._node(("var", e.name), e.name)
        if isinstance(e, A.Index):
            i = self.build(e.index)
            arr = self._node(("var", e.name), e.name)
            return self._node(("[]", arr, i), "[ ]", (arr, i))
        if isinstance(e, A.Binary):
            left, right = self.build(e.left), self.build(e.right)
            return self._node(("bin", e.op, left, right), e.op, (left, right))
        if isinstance(e, A.Unary):
            x = self.build(e.operand)
            return self._node(("un", e.op, x), e.op, (x,))
        if isinstance(e, A.Cast):
            x = self.build(e.expr)
            return self._node(("cast", e.target_type, x), f"{e.target_type}()", (x,))
        if isinstance(e, A.Call):
            # Calls are never shared: a function may return different values.
            args = [self.build(a) for a in e.args]
            self.ast_nodes += 1
            n = DagNode(len(self.nodes) + 1, f"call {e.name}", args)
            self.nodes.append(n)
            for k in args:
                self.nodes[k - 1].parents += 1
            return n.id
        raise TypeError(type(e).__name__)

    # ---------------- output ----------------

    def shared(self) -> list:
        return [n for n in self.nodes if n.parents > 1]

    def format(self) -> str:
        lines = []
        for n in self.nodes:
            kids = "  ".join(f"n{k}" for k in n.kids)
            note = f"   ← shared ({n.parents} parents)" if n.parents > 1 else ""
            kind = "leaf" if n.is_leaf else "op  "
            lines.append(f"  n{n.id:<3} {kind}  {n.label:<8} {kids}{note}")
        saved = self.ast_nodes - len(self.nodes)
        lines.append(f"  AST nodes: {self.ast_nodes}, DAG nodes: {len(self.nodes)} "
                     f"({saved} saved by sharing)")
        return "\n".join(lines)

    def to_dot(self) -> str:
        out = ["digraph DAG {", '  node [fontname="Helvetica"];', "  ordering=out;"]
        for n in self.nodes:
            shape = "plaintext" if n.is_leaf else "circle"
            color = ', style=filled, fillcolor="#ffe9a8"' if n.parents > 1 else ""
            label = n.label.replace('"', '\\"')
            out.append(f'  n{n.id} [label="{label}", shape={shape}{color}];')
            for k in n.kids:
                out.append(f"  n{n.id} -> n{k};")
        out.append("}")
        return "\n".join(out)


def expression_text(e) -> str:
    """Re-create readable source text for an expression (for headings)."""
    if isinstance(e, A.Literal):
        if e.lit_type == "nass":
            return '"' + e.value + '"'
        if e.lit_type == "harf":
            return repr(e.value)
        if e.lit_type == "mantiqi":
            return "sahih" if e.value else "khata"
        return str(e.value)
    if isinstance(e, A.Var):
        return e.name
    if isinstance(e, A.Index):
        return f"{e.name}[{expression_text(e.index)}]"
    if isinstance(e, A.Call):
        return f"{e.name}({', '.join(expression_text(a) for a in e.args)})"
    if isinstance(e, A.Cast):
        return expression_text(e.expr) if e.implicit else f"{e.target_type}({expression_text(e.expr)})"
    if isinstance(e, A.Unary):
        sep = " " if e.op == "laysa" else ""
        inner = _strip(e.operand)
        text = expression_text(inner)
        return f"{e.op}{sep}({text})" if isinstance(inner, A.Binary) else f"{e.op}{sep}{text}"
    if isinstance(e, A.Binary):
        p = PREC[e.op]
        left, right = _strip(e.left), _strip(e.right)
        lt, rt = expression_text(left), expression_text(right)
        if isinstance(left, A.Binary) and PREC[left.op] < p:
            lt = f"({lt})"
        if isinstance(right, A.Binary) and PREC[right.op] <= p:     # left-associative
            rt = f"({rt})"
        return f"{lt} {e.op} {rt}"
    return "?"


PREC = {"aw": 1, "wa": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4,
        "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}


def _strip(e):
    """Skip implicit conversions when printing."""
    while isinstance(e, A.Cast) and e.implicit:
        e = e.expr
    return e


def program_dags(program: A.Program):
    """(heading, DAG) for every assignment / initializer / return with an operator."""
    found = []

    def has_operator(e) -> bool:
        return isinstance(e, (A.Binary, A.Unary))

    def visit(node) -> None:
        if isinstance(node, A.Assign) and has_operator(node.value):
            name = expression_text(node.target)
            found.append((f"line {node.line}: {name} {node.op} {expression_text(node.value)}",
                          node.value))
        elif isinstance(node, A.Declarator) and node.init is not None and has_operator(node.init):
            found.append((f"line {node.line}: {node.name} = {expression_text(node.init)}",
                          node.init))
        elif isinstance(node, A.Return) and node.value is not None and has_operator(node.value):
            found.append((f"line {node.line}: arji {expression_text(node.value)}", node.value))
        for f in getattr(node, "__dataclass_fields__", {}):
            v = getattr(node, f)
            if isinstance(v, A.Node):
                visit(v)
            elif isinstance(v, list):
                for x in v:
                    if isinstance(x, A.Node):
                        visit(x)

    visit(program)
    out = []
    for heading, e in found:
        d = DAG()
        d.build(e)
        out.append((heading, d))
    return out
