"""
Unit tests for Phase 3 (parser, LL(1) table parser, parsing theory tools).
    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

import ast_nodes as A                      # noqa: E402
from errors import ErrorReporter           # noqa: E402
from grammar_tools import Grammar, LRBuilder  # noqa: E402
from lexer import Lexer                    # noqa: E402
from ll1_parser import ll1_check, load     # noqa: E402
from parser import Parser                  # noqa: E402

PROGRAMS = os.path.join(HERE, "programs")


def parse_src(src):
    rep = ErrorReporter()
    toks = Lexer(src, rep).tokenize()
    prog = Parser(toks, rep).parse()
    return prog, [e for e in rep.errors if e.phase == "Syntax"], toks


def body(stmts):
    """Parse statements wrapped in a program; return (body list, errors)."""
    prog, errs, _ = parse_src(f"bidaya T {{ {stmts} }} nihaya")
    return prog.body, errs


def expr(text):
    stmts, errs = body(f"x = {text};")
    assert not errs, errs
    return stmts[0].value


def show(e):
    """Fully parenthesized form of an expression AST."""
    if isinstance(e, A.Binary):
        return f"({show(e.left)} {e.op} {show(e.right)})"
    if isinstance(e, A.Unary):
        return f"({e.op} {show(e.operand)})"
    if isinstance(e, A.Var):
        return e.name
    if isinstance(e, A.Literal):
        return str(e.value)
    if isinstance(e, A.Call):
        return f"{e.name}({', '.join(show(a) for a in e.args)})"
    if isinstance(e, A.Index):
        return f"{e.name}[{show(e.index)}]"
    if isinstance(e, A.Cast):
        return f"{e.target_type}({show(e.expr)})"
    raise TypeError(e)


class TestPrecedenceAndAssociativity(unittest.TestCase):
    def test_cases(self):
        cases = {
            "a + b * c": "(a + (b * c))",
            "a * b + c": "((a * b) + c)",
            "a - b - c": "((a - b) - c)",
            "a / b * c": "((a / b) * c)",
            "(a + b) * c": "((a + b) * c)",
            "- - x": "(- (- x))",
            "-a * b": "((- a) * b)",
            "laysa a wa b": "((laysa a) wa b)",
            "a aw b wa c": "(a aw (b wa c))",
            "x > 1 wa x < 10 aw y == 0": "(((x > 1) wa (x < 10)) aw (y == 0))",
            "a + b < c * d": "((a + b) < (c * d))",
            "a == b != c": "((a == b) != c)",
            "f(1, a + 2) * arr[i - 1]": "(f(1, (a + 2)) * arr[(i - 1)])",
            "adad(3.9) + 1": "(adad(3.9) + 1)",
        }
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(show(expr(src)), want)


class TestStatements(unittest.TestCase):
    def test_declarations(self):
        stmts, errs = body("adad a, b = 2; adad arr[3] = {1, 2, 3}; harf v[] = {'a'}; nass s;")
        self.assertEqual(errs, [])
        d0, d1, d2, d3 = stmts
        self.assertEqual([d.name for d in d0.declarators], ["a", "b"])
        self.assertTrue(d1.declarators[0].is_array)
        self.assertEqual(d1.declarators[0].size, 3)
        self.assertEqual(len(d1.declarators[0].init_list), 3)
        self.assertIsNone(d2.declarators[0].size)
        self.assertEqual(d3.var_type, "nass")

    def test_assignments_and_calls(self):
        stmts, errs = body("x = 1; x += 2; arr[0] = 5; f(); g(1, 2);")
        self.assertEqual(errs, [])
        self.assertEqual([type(s).__name__ for s in stmts],
                         ["Assign", "Assign", "Assign", "CallStmt", "CallStmt"])
        self.assertEqual(stmts[1].op, "+=")
        self.assertIsInstance(stmts[2].target, A.Index)

    def test_dangling_else_inner(self):
        stmts, errs = body("idha (a) { idha (b) { x = 1; } illa { x = 2; } }")
        self.assertEqual(errs, [])
        outer = stmts[0]
        self.assertIsNone(outer.else_branch)
        self.assertIsNotNone(outer.then_block.statements[0].else_branch)

    def test_dangling_else_outer(self):
        stmts, _ = body("idha (a) { idha (b) { x = 1; } } illa { x = 2; }")
        outer = stmts[0]
        self.assertIsInstance(outer.else_branch, A.Block)
        self.assertIsNone(outer.then_block.statements[0].else_branch)

    def test_else_if_chain(self):
        stmts, _ = body("idha (a) { } illa idha (b) { } illa idha (c) { } illa { }")
        s = stmts[0]
        self.assertIsInstance(s.else_branch, A.IfStmt)
        self.assertIsInstance(s.else_branch.else_branch, A.IfStmt)
        self.assertIsInstance(s.else_branch.else_branch.else_branch, A.Block)

    def test_switch(self):
        stmts, errs = body("ikhtar (x) { hala 1: qif; hala -2: hala 'c': x = 1; iftirad: x = 0; }")
        self.assertEqual(errs, [])
        sw = stmts[0]
        self.assertEqual([c.value.value for c in sw.cases], [1, -2, "c"])
        self.assertEqual(sw.cases[1].body, [])          # fall-through case
        self.assertEqual(len(sw.default), 1)

    def test_loops(self):
        stmts, errs = body("likull (adad i = 0; i < 3; i += 1) { } likull (;;) { qif; } "
                           "talama (sahih) { istamir; } ifal { x = 1; } talama (x < 3);")
        self.assertEqual(errs, [])
        f1, f2, w, d = stmts
        self.assertIsInstance(f1.init, A.Declaration)
        self.assertIsNone(f2.init)
        self.assertIsNone(f2.cond)
        self.assertIsNone(f2.update)
        self.assertIsInstance(w, A.WhileStmt)
        self.assertIsInstance(d, A.DoWhileStmt)

    def test_functions_and_io(self):
        prog, errs, _ = parse_src("bidaya T { dalla farigh f() { arji; } "
                                  "dalla adad g(adad a, ashri b) { arji a; } "
                                  "iqra(x, arr[1]); itba(\"a\", 1); } nihaya")
        self.assertEqual(errs, [])
        f, g, inp, out = prog.body
        self.assertEqual((f.return_type, f.params), ("farigh", []))
        self.assertEqual([p.param_type for p in g.params], ["adad", "ashri"])
        self.assertEqual(len(inp.targets), 2)
        self.assertEqual(len(out.args), 2)


class TestSyntaxErrors(unittest.TestCase):
    def test_missing_semicolon_recovers(self):
        stmts, errs = body("adad x = 5 adad y = 6;")
        self.assertEqual(len(errs), 1)
        self.assertEqual(len(stmts), 2)              # both statements kept

    def test_error_messages(self):
        cases = {
            "idha (x) itba(1);": "must be a block",
            "illa { }": "without a matching 'idha'",
            "hala 1: x = 1;": "only appear inside 'ikhtar'",
            "x + 1;": "assignment operator",
            "itba();": "at least one value",
            "adad a[];": "needs an initializer",
            "adad a[n];": "integer constant",
            "{ dalla adad f() { } }": "top level",
            "x = (1 + 2;": "')'",
        }
        for src, msg in cases.items():
            with self.subTest(src=src):
                _, errs = body(src)
                self.assertTrue(errs, "no error reported")
                self.assertIn(msg, errs[0].message)

    def test_program_structure_errors(self):
        for src in ["T { } nihaya", "bidaya { } nihaya", "bidaya T { }", "bidaya T { } nihaya x"]:
            with self.subTest(src=src):
                _, errs, _ = parse_src(src)
                self.assertEqual(len(errs), 1, errs)

    def test_syntax_errors_file(self):
        with open(os.path.join(PROGRAMS, "syntax_errors.nur")) as f:
            _, errs, _ = parse_src(f.read())
        self.assertEqual(len(errs), 9, "\n".join(map(str, errs)))


class TestLL1(unittest.TestCase):
    def test_nur_grammar_is_ll1(self):
        g, table = load()
        self.assertEqual(g.ll1_conflicts(table), {})

    def test_both_parsers_agree(self):
        snippets = [
            "adad x = 1 + 2 * 3;", "idha (a) { } illa idha (b) { } illa { }",
            "ikhtar (x) { hala 1: qif; iftirad: }", "likull (;;) { }",
            "ifal { } talama (x);", "adad a[] = {1, 2};", "f(1)(2);",
            "x = ;", "adad 5;", "idha x { }", "ikhtar (x) { iftirad: hala 1: }",
            "x[1] += f(a[2], -b);", "itba(laysa (a wa b));", "arji;",
        ]
        for s in snippets:
            with self.subTest(s=s):
                _, rd_errs, toks = parse_src(f"bidaya T {{ {s} }} nihaya")
                self.assertEqual(ll1_check(toks), not rd_errs)

    def test_sample_programs(self):
        for name, ok in [("demo.nur", True), ("hello.nur", True), ("syntax_errors.nur", False)]:
            with self.subTest(name=name):
                with open(os.path.join(PROGRAMS, name)) as f:
                    _, errs, toks = parse_src(f.read())
                self.assertEqual(ll1_check(toks), ok)
                self.assertEqual(not errs, ok)


class TestParsingTheory(unittest.TestCase):
    EXPR = "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id"

    def test_left_recursion_elimination(self):
        g = Grammar.from_text(self.EXPR).eliminate_left_recursion()
        self.assertEqual(str(g), "E -> T E'\nE' -> + T E' | ε\nT -> F T'\n"
                                 "T' -> * F T' | ε\nF -> ( E ) | id")

    def test_first_follow(self):
        g = Grammar.from_text(self.EXPR).eliminate_left_recursion()
        self.assertEqual(g.first["E"], {"(", "id"})
        self.assertEqual(g.first["E'"], {"+", "ε"})
        self.assertEqual(g.follow["T"], {"+", ")", "$"})
        self.assertEqual(g.follow["F"], {"+", "*", ")", "$"})

    def test_left_factoring(self):
        g = Grammar.from_text("S -> i E t S | i E t S e S | a").left_factor()
        self.assertEqual(str(g), "S -> i E t S S' | a\nS' -> ε | e S")

    def test_lr_tables(self):
        b = LRBuilder(Grammar.from_text(self.EXPR))
        t = {k: b.build(k) for k in ("LR0", "SLR", "CLR", "LALR")}
        self.assertTrue(t["LR0"].conflicts())              # not LR(0)
        for k in ("SLR", "CLR", "LALR"):
            self.assertEqual(t[k].conflicts(), [], k)
        self.assertEqual([len(t[k].states) for k in ("SLR", "CLR", "LALR")], [12, 22, 12])
        for k in ("SLR", "CLR", "LALR"):
            self.assertTrue(t[k].parse("id + id * id".split())[0])
            self.assertFalse(t[k].parse("id + * id".split())[0])

    def test_lalr_stronger_than_slr(self):
        b = LRBuilder(Grammar.from_text("S -> L = R | R\nL -> * R | id\nR -> L"))
        self.assertTrue(b.build("SLR").conflicts())
        self.assertEqual(b.build("LALR").conflicts(), [])
        self.assertEqual(b.build("CLR").conflicts(), [])

    def test_dangling_else_conflict(self):
        t = LRBuilder(Grammar.from_text("S -> i S e S | i S | a")).build("SLR")
        kinds = {c[2] for c in t.conflicts()}
        self.assertEqual(kinds, {"shift-reduce"})
        ok, steps = t.parse("i i a e a".split(), prefer_shift=True)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
