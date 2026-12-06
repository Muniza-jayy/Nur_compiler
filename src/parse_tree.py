"""
parse_tree.py — Building and drawing PARSE TREES (derivation trees) for Nur.

A parse tree is different from the AST:
  * Every grammar symbol used in the derivation is a node (including
    E', T', ε, ';', '(' ...), so a node has as many children as the right
    side of its production (3 for E -> E + T, 1 for T -> F, ...).
  * The leaves, read left to right, give back the input tokens.

Two builders:
  * LL(1) (top-down)  — grammar_tools.Grammar.ll1_parse_tree, on the Nur
    LL(1) grammar. Trees contain E'/T'-style nodes like the lecture slides on
    inherited attributes.
  * LR (bottom-up)    — grammar_tools.LRTable.parse_tree, on left-recursive
    grammars such as E -> E + T (like the annotated-parse-tree slides).
"""

from __future__ import annotations

from grammar_tools import EPS, PNode

CLASS_TOKENS = {"IDENTIFIER", "INT_LIT", "FLOAT_LIT", "CHAR_LIT", "STRING_LIT", "BOOL_LIT"}


def node_label(n: PNode) -> str:
    """Leaves of token classes show the actual text (umr, 18, "Eligible")."""
    if n.symbol in CLASS_TOKENS and n.lexeme is not None:
        return n.lexeme
    if n.lexeme is not None and n.symbol not in (n.lexeme,) and not n.children:
        return n.lexeme
    return n.symbol


# ============================================================================
# Text drawings
# ============================================================================

def draw_top_down(root: PNode, label=node_label, gap: int = 2) -> str:
    """
    Classic top-down drawing, like the lecture slides:

                 E
               / | \\
              E  +  T
              |     |
              T     F
              |     |
              F     id
              |
              id
    """
    def render(n: PNode):
        s = label(n)
        if not n.children:
            return [s], len(s), len(s) // 2
        parts = [render(c) for c in n.children]
        height = max(len(p[0]) for p in parts)
        rows = [""] * height
        mids, off = [], 0
        for k, (lines, w, m) in enumerate(parts):
            if k:
                rows = [r + " " * gap for r in rows]
                off += gap
            for r in range(height):
                rows[r] += (lines[r] if r < len(lines) else "").ljust(w)
            mids.append(off + m)
            off += w
        width = off
        center = (mids[0] + mids[-1]) // 2
        start = center - len(s) // 2
        if start < 0:                                  # label wider on the left
            shift = -start
            rows = [" " * shift + r for r in rows]
            mids = [m + shift for m in mids]
            center += shift
            width += shift
            start = 0
        width = max(width, start + len(s))
        # Label row: underscores lead from the label to the outer children.
        first = [" "] * width
        for x in range(mids[0] + 1, start):
            first[x] = "_"
        for x in range(start + len(s), mids[-1]):
            first[x] = "_"
        first[start:start + len(s)] = list(s)
        first = "".join(first)
        conn = [" "] * width
        for k, m in enumerate(mids):
            if len(mids) == 1 or 0 < k < len(mids) - 1:
                conn[m] = "|"                    # only child or a middle child
            else:
                conn[m] = "/" if k == 0 else "\\"
        return [first, "".join(conn)] + [r.ljust(width) for r in rows], width, center

    lines, _, _ = render(root)
    return "\n".join(ln.rstrip() for ln in lines)


def draw_sideways(root: PNode, label=node_label) -> str:
    """Indented drawing for trees that are too wide for the terminal."""
    out = [label(root)]

    def walk(n: PNode, prefix: str) -> None:
        for i, c in enumerate(n.children):
            last = i == len(n.children) - 1
            out.append(prefix + ("└── " if last else "├── ") + label(c))
            walk(c, prefix + ("    " if last else "│   "))

    walk(root, "")
    return "\n".join(out)


def width_of(text: str) -> int:
    return max((len(line) for line in text.splitlines()), default=0)


# ============================================================================
# Graphviz
# ============================================================================

def to_dot(root: PNode, label=node_label) -> str:
    out = ["digraph ParseTree {",
           '  node [fontname="Helvetica"];',
           "  ordering=out;"]
    counter = [0]

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace('"', '\\"')

    def walk(n: PNode) -> str:
        counter[0] += 1
        me = f"n{counter[0]}"
        if n.children:
            out.append(f'  {me} [label="{esc(label(n))}", shape=ellipse];')
        else:
            style = ', fontcolor="gray40"' if n.symbol == EPS else ""
            out.append(f'  {me} [label="{esc(label(n))}", shape=plaintext{style}];')
        for c in n.children:
            out.append(f"  {me} -> {walk(c)};")
        return me

    walk(root)
    out.append("}")
    return "\n".join(out)
