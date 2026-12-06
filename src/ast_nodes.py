"""
ast_nodes.py — Abstract Syntax Tree (AST) node classes for Nur.

The parser (Phase 3) builds these nodes. Later phases (semantic analysis,
TAC generation) walk the tree.

Every node stores the line/col where it starts, for error messages.
"""

from __future__ import annotations

from dataclasses import dataclass, fields


class Node:
    """Base class of all AST nodes."""


# ============================================================================
# Program structure
# ============================================================================

@dataclass
class Program(Node):
    name: str
    body: list                      # FunctionDef and statement nodes, in order
    line: int = 0
    col: int = 0


@dataclass
class Param(Node):
    param_type: str                 # "adad", "ashri", ...
    name: str
    line: int = 0
    col: int = 0


@dataclass
class FunctionDef(Node):
    return_type: str                # a type name or "farigh"
    name: str
    params: list                    # list[Param]
    body: "Block"
    line: int = 0
    col: int = 0


@dataclass
class Block(Node):
    statements: list
    line: int = 0
    col: int = 0


# ============================================================================
# Statements
# ============================================================================

@dataclass
class Declarator(Node):
    name: str
    is_array: bool = False
    size: int | None = None         # declared array size (None = inferred)
    init: "Node | None" = None      # initializer of a scalar
    init_list: list | None = None   # initializer list of an array
    line: int = 0
    col: int = 0


@dataclass
class Declaration(Node):
    var_type: str
    declarators: list               # list[Declarator]
    line: int = 0
    col: int = 0


@dataclass
class Assign(Node):
    target: Node                    # Var or Index
    op: str                         # "=", "+=", "-=", ...
    value: Node
    line: int = 0
    col: int = 0


@dataclass
class CallStmt(Node):
    call: "Call"
    line: int = 0
    col: int = 0


@dataclass
class IfStmt(Node):
    cond: Node
    then_block: Block
    else_branch: "Block | IfStmt | None" = None
    line: int = 0
    col: int = 0


@dataclass
class Case(Node):
    value: "Literal"
    body: list
    line: int = 0
    col: int = 0


@dataclass
class SwitchStmt(Node):
    expr: Node
    cases: list                     # list[Case]
    default: list | None = None     # statements of iftirad, or None
    line: int = 0
    col: int = 0


@dataclass
class ForStmt(Node):
    init: "Declaration | Assign | None"
    cond: "Node | None"
    update: "Assign | None"
    body: Block
    line: int = 0
    col: int = 0


@dataclass
class WhileStmt(Node):
    cond: Node
    body: Block
    line: int = 0
    col: int = 0


@dataclass
class DoWhileStmt(Node):
    body: Block
    cond: Node
    line: int = 0
    col: int = 0


@dataclass
class Break(Node):
    line: int = 0
    col: int = 0


@dataclass
class Continue(Node):
    line: int = 0
    col: int = 0


@dataclass
class Return(Node):
    value: "Node | None" = None
    line: int = 0
    col: int = 0


@dataclass
class Print(Node):
    args: list
    line: int = 0
    col: int = 0


@dataclass
class Input(Node):
    targets: list                   # Var / Index nodes
    line: int = 0
    col: int = 0


# ============================================================================
# Expressions
# ============================================================================

@dataclass
class Literal(Node):
    lit_type: str                   # "adad", "ashri", "harf", "nass", "mantiqi"
    value: object
    line: int = 0
    col: int = 0


@dataclass
class Var(Node):
    name: str
    line: int = 0
    col: int = 0


@dataclass
class Index(Node):
    name: str
    index: Node
    line: int = 0
    col: int = 0


@dataclass
class Call(Node):
    name: str
    args: list
    line: int = 0
    col: int = 0


@dataclass
class Cast(Node):
    target_type: str
    expr: Node
    line: int = 0
    col: int = 0
    implicit: bool = False          # True = inserted by the semantic phase (coercion)


@dataclass
class Unary(Node):
    op: str                         # "-" or "laysa"
    operand: Node
    line: int = 0
    col: int = 0


@dataclass
class Binary(Node):
    op: str                         # "+", "*", "<", "wa", "aw", ...
    left: Node
    right: Node
    line: int = 0
    col: int = 0


# ============================================================================
# Printing the AST
# ============================================================================

_HIDDEN = {"line", "col"}


def _label(node: Node) -> str:
    """Class name plus the simple (non-node) fields of a node."""
    parts = []
    for f in fields(node):
        if f.name in _HIDDEN:
            continue
        v = getattr(node, f.name)
        if isinstance(v, (Node, list)):
            continue
        if v is None or v is False:
            continue
        if isinstance(node, Literal) and f.name == "value":
            parts.append(repr(v))
        else:
            parts.append(f"{f.name}={v!r}" if f.name not in
                         ("name", "op", "var_type", "return_type", "param_type",
                          "lit_type", "target_type") else str(v))
    text = node.__class__.__name__
    text += (" " + " ".join(parts) if parts else "")
    ty = getattr(node, "ty", None)          # set by the semantic phase
    if ty is not None:
        text += f"  : {ty}"
    return text


def _children(node: Node):
    """(label, child) pairs: child is a Node or a list of nodes."""
    out = []
    for f in fields(node):
        v = getattr(node, f.name)
        if isinstance(v, Node):
            out.append((f.name, v))
        elif isinstance(v, list) and v and any(isinstance(x, Node) for x in v):
            out.append((f.name, v))
    return out


def format_ast(node: Node) -> str:
    """Return the AST as an indented tree, e.g.

    Program NurDemo
    └── body
        └── Declaration adad
            └── declarators
                └── Declarator x
    """
    lines = [_label(node)]

    def walk(n: Node, prefix: str) -> None:
        kids = _children(n)
        for i, (name, child) in enumerate(kids):
            last = i == len(kids) - 1
            branch = "└── " if last else "├── "
            ext = "    " if last else "│   "
            if isinstance(child, list):
                lines.append(f"{prefix}{branch}{name}")
                for j, item in enumerate(child):
                    item_last = j == len(child) - 1
                    b2 = "└── " if item_last else "├── "
                    e2 = "    " if item_last else "│   "
                    lines.append(f"{prefix}{ext}{b2}{_label(item)}")
                    walk(item, prefix + ext + e2)
            else:
                lines.append(f"{prefix}{branch}{name}: {_label(child)}")
                walk(child, prefix + ext)

    walk(node, "")
    return "\n".join(lines)


def to_dot(node: Node) -> str:
    """Return the AST in Graphviz DOT format (render with: dot -Tpng ast.dot -o ast.png)."""
    out = ["digraph AST {", '  node [shape=box, fontname="Helvetica"];']
    counter = [0]

    def new_id() -> str:
        counter[0] += 1
        return f"n{counter[0]}"

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace('"', '\\"')

    def walk(n: Node) -> str:
        me = new_id()
        out.append(f'  {me} [label="{esc(_label(n))}"];')
        for name, child in _children(n):
            items = child if isinstance(child, list) else [child]
            for item in items:
                cid = walk(item)
                out.append(f'  {me} -> {cid} [label="{name}", fontsize=9];')
        return me

    walk(node)
    out.append("}")
    return "\n".join(out)
