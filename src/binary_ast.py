"""
binary_ast.py — Binary form of the Nur AST (every node has at most 2 children).

The parser builds an n-ary AST (ast_nodes.py). This module converts it into
a BINARY tree, the form used in class. Statements become part of the tree
through helper nodes:

    statement list  s1 s2 s3          →  SEQ(s1, SEQ(s2, s3))
    idha (c) {A}                      →  IF(c, A)
    idha (c) {A} illa {B}             →  IF(c, ELSE(A, B))
    talama (c) {B}                    →  WHILE(c, B)
    ifal {B} talama (c);              →  DO-WHILE(B, c)
    likull (i; c; u) {B}              →  FOR(HEAD(i, c), LOOP(B, u))
    ikhtar (e) { hala.. iftirad.. }   →  SWITCH(e, CASES(CASE(v, body), ...))
    dalla adad f(a, b) {B}            →  FUNC adad f(PARAMS, B)
    f(a, b, c)                        →  CALL f(,(a, ,(b, c)))
    x = e                             →  =(x, e)
    a + b                             →  +(a, b)
    arr[i]                            →  [](arr, i)

A missing part (e.g. an empty 'for' condition) is shown as the leaf ε, so
that left and right positions keep their meaning.
"""

from __future__ import annotations

import ast_nodes as A


class BNode:
    """A node of the binary AST."""

    def __init__(self, label: str, left: BNode | None = None, right: BNode | None = None):
        self.label = label
        self.left = left
        self.right = right

    def children(self):
        return [c for c in (self.left, self.right) if c is not None]

    def __repr__(self) -> str:
        if not self.children():
            return self.label
        return f"{self.label}({', '.join(repr(c) for c in (self.left, self.right) if c)})"


EPS = "ε"


def leaf(label: str) -> BNode:
    return BNode(label)


def chain(items: list, label: str) -> BNode | None:
    """[a, b, c] → label(a, label(b, c)). One item → itself. Empty → None."""
    nodes = [x for x in items if x is not None]
    if not nodes:
        return None
    node = nodes[-1]
    for item in reversed(nodes[:-1]):
        node = BNode(label, item, node)
    return node


def _literal_text(lit: A.Literal) -> str:
    v = lit.value
    if lit.lit_type == "mantiqi":
        return "sahih" if v else "khata"
    if lit.lit_type == "nass":
        return '"' + v.encode("unicode_escape").decode() + '"'
    if lit.lit_type == "harf":
        return "'" + v.encode("unicode_escape").decode() + "'"
    return str(v)


# ============================================================================
# Conversion
# ============================================================================

def to_binary(node) -> BNode | None:
    """Convert an n-ary AST node (from ast_nodes.py) into a BNode tree."""
    if node is None:
        return None
    method = globals().get("_conv_" + type(node).__name__)
    if method is None:
        raise TypeError(f"no binary conversion for {type(node).__name__}")
    return method(node)


def _stmts(stmts: list) -> BNode:
    """A statement list as a SEQ chain. An empty list is the leaf '{ }'."""
    return chain([to_binary(s) for s in stmts], "SEQ") or leaf("{ }")


def _opt(node) -> BNode:
    """A part that may be missing: ε if absent."""
    return to_binary(node) if node is not None else leaf(EPS)


# ---------------- program structure ----------------

def _conv_Program(n: A.Program) -> BNode:
    return BNode(f"bidaya {n.name}", _stmts(n.body))


def _conv_FunctionDef(n: A.FunctionDef) -> BNode:
    params = chain([leaf(f"{p.param_type} {p.name}") for p in n.params], ",") or leaf("( )")
    return BNode(f"dalla {n.return_type} {n.name}", params, _stmts(n.body.statements))


def _conv_Block(n: A.Block) -> BNode:
    return _stmts(n.statements)


# ---------------- declarations ----------------

def _conv_Declaration(n: A.Declaration) -> BNode:
    return chain([_declarator(n.var_type, d) for d in n.declarators], ",")


def _declarator(var_type: str, d: A.Declarator) -> BNode:
    if d.is_array:
        size = "" if d.size is None else str(d.size)
        target = leaf(f"{var_type} {d.name}[{size}]")
        if d.init_list is None:
            return target
        items = chain([to_binary(e) for e in d.init_list], ",")
        return BNode("=", target, BNode("{ }", items))
    target = leaf(f"{var_type} {d.name}")
    if d.init is None:
        return target
    return BNode("=", target, to_binary(d.init))


# ---------------- simple statements ----------------

def _conv_Assign(n: A.Assign) -> BNode:
    return BNode(n.op, to_binary(n.target), to_binary(n.value))


def _conv_CallStmt(n: A.CallStmt) -> BNode:
    return to_binary(n.call)


def _conv_Print(n: A.Print) -> BNode:
    return BNode("itba", chain([to_binary(a) for a in n.args], ","))


def _conv_Input(n: A.Input) -> BNode:
    return BNode("iqra", chain([to_binary(t) for t in n.targets], ","))


def _conv_Break(n: A.Break) -> BNode:
    return leaf("qif")


def _conv_Continue(n: A.Continue) -> BNode:
    return leaf("istamir")


def _conv_Return(n: A.Return) -> BNode:
    return BNode("arji", to_binary(n.value))


# ---------------- control flow ----------------

def _conv_IfStmt(n: A.IfStmt) -> BNode:
    then = _stmts(n.then_block.statements)
    if n.else_branch is None:
        return BNode("IF", to_binary(n.cond), then)
    return BNode("IF", to_binary(n.cond), BNode("ELSE", then, to_binary(n.else_branch)))


def _conv_WhileStmt(n: A.WhileStmt) -> BNode:
    return BNode("WHILE", to_binary(n.cond), _stmts(n.body.statements))


def _conv_DoWhileStmt(n: A.DoWhileStmt) -> BNode:
    return BNode("DO-WHILE", _stmts(n.body.statements), to_binary(n.cond))


def _conv_ForStmt(n: A.ForStmt) -> BNode:
    head = BNode("HEAD", _opt(n.init), _opt(n.cond))
    loop = BNode("LOOP", _stmts(n.body.statements), _opt(n.update))
    return BNode("FOR", head, loop)


def _conv_SwitchStmt(n: A.SwitchStmt) -> BNode:
    parts = [BNode("CASE", to_binary(c.value), _stmts(c.body)) for c in n.cases]
    if n.default is not None:
        parts.append(BNode("DEFAULT", _stmts(n.default)))
    return BNode("SWITCH", to_binary(n.expr), chain(parts, "CASES") or leaf("{ }"))


# ---------------- expressions ----------------

def _conv_Literal(n: A.Literal) -> BNode:
    return leaf(_literal_text(n))


def _conv_Var(n: A.Var) -> BNode:
    return leaf(n.name)


def _conv_Index(n: A.Index) -> BNode:
    return BNode("[ ]", leaf(n.name), to_binary(n.index))


def _conv_Call(n: A.Call) -> BNode:
    return BNode(f"CALL {n.name}", chain([to_binary(a) for a in n.args], ","))


def _conv_Cast(n: A.Cast) -> BNode:
    return BNode(f"{n.target_type}( )", to_binary(n.expr))


def _conv_Unary(n: A.Unary) -> BNode:
    return BNode(n.op, to_binary(n.operand))


def _conv_Binary(n: A.Binary) -> BNode:
    return BNode(n.op, to_binary(n.left), to_binary(n.right))


# ============================================================================
# Drawing
# ============================================================================

def draw(root: BNode) -> str:
    """
    Draw the tree top-down, like a textbook:

              =
            _/ \\_
           x     +
                / \\
               2   y
    """
    def render(node: BNode):
        # Returns (lines, width, middle column of the root label).
        s = node.label
        u = len(s)
        if node.left is None and node.right is None:
            return [s], u, u // 2

        if node.right is None:                      # only a left child
            lines, n, x = render(node.left)
            first = (x + 1) * " " + (n - x - 1) * "_" + s
            second = x * " " + "/" + (n - x - 1 + u) * " "
            return [first, second] + [ln + u * " " for ln in lines], n + u, n + u // 2

        if node.left is None:                       # only a right child
            lines, n, x = render(node.right)
            first = s + x * "_" + (n - x) * " "
            second = (u + x) * " " + "\\" + (n - x - 1) * " "
            return [first, second] + [u * " " + ln for ln in lines], n + u, u // 2

        left, n, x = render(node.left)              # two children
        right, m, y = render(node.right)
        first = (x + 1) * " " + (n - x - 1) * "_" + s + y * "_" + (m - y) * " "
        second = x * " " + "/" + (n - x - 1 + u + y) * " " + "\\" + (m - y - 1) * " "
        if len(left) < len(right):
            left += [n * " "] * (len(right) - len(left))
        elif len(right) < len(left):
            right += [m * " "] * (len(left) - len(right))
        body = [a + u * " " + b for a, b in zip(left, right)]
        return [first, second] + body, n + m + u, n + u // 2

    lines, _, _ = render(root)
    return "\n".join(ln.rstrip() for ln in lines)


def to_dot(root: BNode) -> str:
    """Graphviz DOT. An invisible node keeps a single child on its correct side."""
    out = ["digraph BinaryAST {",
           '  node [shape=ellipse, fontname="Helvetica"];',
           "  ordering=out;"]
    counter = [0]

    def new_id() -> str:
        counter[0] += 1
        return f"n{counter[0]}"

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace('"', '\\"')

    def walk(node: BNode) -> str:
        me = new_id()
        shape = "box" if not node.children() else "ellipse"
        out.append(f'  {me} [label="{esc(node.label)}", shape={shape}];')
        if node.children():
            for child in (node.left, node.right):
                if child is None:
                    ghost = new_id()
                    out.append(f"  {ghost} [label=\"\", style=invis, width=0.2];")
                    out.append(f"  {me} -> {ghost} [style=invis];")
                else:
                    out.append(f"  {me} -> {walk(child)};")
        return me

    walk(root)
    out.append("}")
    return "\n".join(out)


def count_nodes(root: BNode) -> int:
    return 1 + sum(count_nodes(c) for c in root.children())


def max_children(root: BNode) -> int:
    return max([len(root.children())] + [max_children(c) for c in root.children()])
