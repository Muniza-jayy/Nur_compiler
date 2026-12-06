"""
Tests for parse trees (LL(1) and LR builders, drawing, lecture examples).
    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, os.path.join(HERE, "..", "theory"))

from grammar_tools import EPS, Grammar, LRBuilder      # noqa: E402
from lexer import Lexer                                # noqa: E402
from ll1_parser import build_parse_tree, load          # noqa: E402
from parse_tree import draw_sideways, draw_top_down, to_dot  # noqa: E402
from parse_tree_demo import demo, syntax_tree, tokenize, _lr_table  # noqa: E402

PROGRAMS = os.path.join(HERE, "programs")


def check_tree(test, g, node):
    """Every interior node must match a production of the grammar."""
    if not node.children:
        return
    rhs = tuple(c.symbol for c in node.children)
    if rhs == (EPS,):
        rhs = ()
    test.assertIn((node.symbol, rhs), g.productions, node.symbol)
    for c in node.children:
        check_tree(test, g, c)


class TestLL1ParseTree(unittest.TestCase):
    def test_yield_equals_input_for_programs(self):
        g, _ = load()
        for name in ("hello.nur", "demo.nur"):
            with self.subTest(name=name):
                with open(os.path.join(PROGRAMS, name)) as f:
                    toks = Lexer(f.read()).tokenize()
                root = build_parse_tree(toks)
                self.assertEqual(root.symbol, "program")
                leaves = [n.lexeme for n in root.leaves() if n.symbol != EPS]
                self.assertEqual(leaves, [t.lexeme for t in toks[:-1]])
                check_tree(self, g, root)
                self.assertTrue(to_dot(root).startswith("digraph"))
                self.assertIn("program", draw_sideways(root))

    def test_rejected_program_has_no_tree(self):
        toks = Lexer("bidaya T { x = ; } nihaya").tokenize()
        self.assertIsNone(build_parse_tree(toks))

    def test_expression_tree_shape(self):
        g = Grammar.from_text("E -> T E'\nE' -> + T E' | ε\nT -> F T'\n"
                              "T' -> * F T' | ε\nF -> ( E ) | id")
        ok, root = g.ll1_parse_tree("id + id * id".split())
        self.assertTrue(ok)
        self.assertEqual([c.symbol for c in root.children], ["T", "E'"])
        self.assertEqual(root.count(), 19)
        check_tree(self, g, root)


class TestLRParseTree(unittest.TestCase):
    def test_lecture9_example(self):
        # Lecture 9 slide 21: parse tree of 3 * 5 + 4 n
        terms, lex = tokenize("3 * 5 + 4")
        ok, root = _lr_table.parse_tree(terms + ["n"], lex + ["n"])
        self.assertTrue(ok)
        self.assertEqual(root.symbol, "L")
        e = root.children[0]
        self.assertEqual([c.symbol for c in e.children], ["E", "+", "T"])
        self.assertEqual([n.lexeme for n in root.leaves()], ["3", "*", "5", "+", "4", "n"])
        check_tree(self, _lr_table.b.g0, root)

    def test_syntax_tree_from_parse_tree(self):
        for expr, want in [("3 * 5 + 4", "+(*(3, 5), 4)"),
                           ("(3 + 4) * (5 + 6)", "*(+(3, 4), +(5, 6))"),
                           ("8 - 2 - 1", "-(-(8, 2), 1)")]:
            with self.subTest(expr=expr):
                terms, lex = tokenize(expr)
                _, root = _lr_table.parse_tree(terms + ["n"], lex + ["n"])
                self.assertEqual(repr(syntax_tree(root)), want)

    def test_dangling_else_tree_inner(self):
        t = LRBuilder(Grammar.from_text("S -> i S e S | i S | a")).build("SLR")
        ok, root = t.parse_tree("i i a e a".split(), prefer_shift=True)
        self.assertTrue(ok)
        self.assertEqual([c.symbol for c in root.children], ["i", "S"])          # outer: no else
        self.assertEqual([c.symbol for c in root.children[1].children],
                         ["i", "S", "e", "S"])                                    # inner owns else


class TestDrawing(unittest.TestCase):
    def test_top_down_drawing(self):
        terms, lex = tokenize("3 * 5 + 4")
        _, root = _lr_table.parse_tree(terms + ["n"], lex + ["n"])
        text = draw_top_down(root)
        self.assertEqual(text.splitlines()[0].strip(" _"), "L")
        for label in ["E", "T", "F", "+", "*", "3", "5", "4", "n"]:
            self.assertIn(label, text)

    def test_demo_runs(self):
        self.assertIn("SYNTAX TREE", demo("1 + 2"))
        self.assertIn("not a valid", demo("1 +"))


if __name__ == "__main__":
    unittest.main()
