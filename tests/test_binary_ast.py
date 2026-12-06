"""
Tests for the binary AST (src/binary_ast.py).
    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from binary_ast import draw, max_children, to_binary   # noqa: E402
from lexer import Lexer                                 # noqa: E402
from parser import Parser                               # noqa: E402

PROGRAMS = os.path.join(HERE, "programs")


def btree(stmts: str):
    """Binary AST of the program body (below the 'bidaya' root)."""
    prog = Parser(Lexer(f"bidaya T {{ {stmts} }} nihaya").tokenize()).parse()
    return to_binary(prog).left


class TestShapes(unittest.TestCase):
    def check(self, src, want):
        self.assertEqual(repr(btree(src)), want)

    def test_expression_is_binary(self):
        self.check("adad x = 2 + 3 * y;", "=(adad x, +(2, *(3, y)))")
        self.check("x = a - b - c;", "=(x, -(-(a, b), c))")

    def test_statement_sequence(self):
        self.check("a = 1; b = 2; c = 3;", "SEQ(=(a, 1), SEQ(=(b, 2), =(c, 3)))")

    def test_if_and_if_else(self):
        self.check("idha (a) { x = 1; }", "IF(a, =(x, 1))")
        self.check("idha (a) { x = 1; } illa { x = 2; }",
                   "IF(a, ELSE(=(x, 1), =(x, 2)))")
        self.check("idha (a) { } illa idha (b) { } illa { }",
                   "IF(a, ELSE({ }, IF(b, ELSE({ }, { }))))")

    def test_loops(self):
        self.check("talama (i < 3) { i += 1; }", "WHILE(<(i, 3), +=(i, 1))")
        self.check("ifal { i += 1; } talama (i < 3);", "DO-WHILE(+=(i, 1), <(i, 3))")
        self.check("likull (adad i = 0; i < 5; i += 1) { s += i; }",
                   "FOR(HEAD(=(adad i, 0), <(i, 5)), LOOP(+=(s, i), +=(i, 1)))")
        self.check("likull (;;) { qif; }", "FOR(HEAD(ε, ε), LOOP(qif, ε))")

    def test_switch(self):
        self.check("ikhtar (x) { hala 1: qif; hala 2: iftirad: x = 0; }",
                   "SWITCH(x, CASES(CASE(1, qif), CASES(CASE(2, { }), DEFAULT(=(x, 0)))))")

    def test_functions_calls_arrays_io(self):
        self.check("dalla adad f(adad a, adad b) { arji a + b; }",
                   "dalla adad f(,(adad a, adad b), arji(+(a, b)))")
        self.check("f(1, 2, 3);", "CALL f(,(1, ,(2, 3)))")
        self.check("adad m[3] = {1, 2, 3};", "=(adad m[3], { }(,(1, ,(2, 3))))")
        self.check("m[i] = adad(2.5);", "=([ ](m, i), adad( )(2.5))")
        self.check('itba("a", x); iqra(x);', 'SEQ(itba(,("a", x)), iqra(x))')


class TestAlwaysBinary(unittest.TestCase):
    def test_sample_programs(self):
        for name in ("hello.nur", "demo.nur"):
            with self.subTest(name=name):
                with open(os.path.join(PROGRAMS, name)) as f:
                    prog = Parser(Lexer(f.read()).tokenize()).parse()
                root = to_binary(prog)
                self.assertLessEqual(max_children(root), 2)
                self.assertTrue(draw(root))


if __name__ == "__main__":
    unittest.main()
