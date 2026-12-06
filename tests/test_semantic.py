"""
Tests for Phase 4: semantic analysis, symbol table, types, DAG, SDD demos.
    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, os.path.join(HERE, "..", "theory"))

import ast_nodes as A                         # noqa: E402
from dag import DAG, program_dags             # noqa: E402
from errors import ErrorReporter              # noqa: E402
from lexer import Lexer                       # noqa: E402
from nur_types import ArrayType, assignable, equivalent  # noqa: E402
from parser import Parser                     # noqa: E402
from semantic import SemanticAnalyzer         # noqa: E402
import sdd_demo                               # noqa: E402

PROGRAMS = os.path.join(HERE, "programs")


def check(src: str, wrap: bool = True):
    """Run Phases 2-4. Returns (program, analyzer, semantic error messages)."""
    if wrap:
        src = f"bidaya T {{ {src} }} nihaya"
    rep = ErrorReporter()
    prog = Parser(Lexer(src, rep).tokenize(), rep).parse()
    assert not rep.has_errors(), [str(e) for e in rep.errors]
    sa = SemanticAnalyzer(rep)
    sa.analyze(prog)
    return prog, sa, [e.message for e in rep.errors]


class TestValidPrograms(unittest.TestCase):
    def test_samples_have_no_errors(self):
        for name in ("hello.nur", "demo.nur", os.path.join("practice", "p4_semantic.nur")):
            with self.subTest(name=name):
                with open(os.path.join(PROGRAMS, name)) as f:
                    _, _, errs = check(f.read(), wrap=False)
                self.assertEqual(errs, [])

    def test_semantic_errors_file(self):
        with open(os.path.join(PROGRAMS, "semantic_errors.nur")) as f:
            _, _, errs = check(f.read(), wrap=False)
        self.assertEqual(len(errs), 20, "\n".join(errs))


class TestDeclarationsAndScopes(unittest.TestCase):
    def test_undeclared_and_redeclared(self):
        self.assertIn("'y' is not declared", check("y = 1; adad x;")[2][0])
        self.assertIn("already declared", check("adad x; ashri x;")[2][0])

    def test_shadowing_in_inner_scope_is_allowed(self):
        _, sa, errs = check("adad x = 1; { ashri x = 2.5; itba(x); } itba(x);")
        self.assertEqual(errs, [])
        scopes = {s.name.split(" @")[0]: s for s in sa.symtab.all_scopes}
        self.assertEqual(scopes["global"].symbols["x"].type, "adad")
        self.assertEqual(scopes["block"].symbols["x"].type, "ashri")

    def test_variable_out_of_scope(self):
        errs = check("{ adad inner = 1; } inner = 2;")[2]
        self.assertIn("'inner' is not declared", errs[0])

    def test_for_variable_scope(self):
        self.assertEqual(check("likull (adad i = 0; i < 3; i += 1) { itba(i); }")[2], [])
        self.assertIn("not declared", check("likull (adad i = 0; i < 3; i += 1) { } i = 5;")[2][0])

    def test_parameter_redeclared_in_body(self):
        errs = check("dalla adad f(adad a) { adad a = 1; arji a; }")[2]
        self.assertIn("already declared", errs[0])

    def test_global_after_function_not_visible(self):
        errs = check("dalla adad f() { arji g; } adad g = 1;")[2]
        self.assertIn("'g' is not declared", errs[0])

    def test_function_can_be_called_before_definition(self):
        self.assertEqual(check("itba(f(2)); dalla adad f(adad x) { arji x; }")[2], [])


class TestTypes(unittest.TestCase):
    def test_widening_inserts_implicit_cast(self):
        prog, sa, errs = check("adad x = 2; ashri y = x;")
        self.assertEqual(errs, [])
        init = prog.body[1].declarators[0].init
        self.assertIsInstance(init, A.Cast)
        self.assertTrue(init.implicit)
        self.assertEqual(init.ty, "ashri")
        self.assertEqual(len(sa.conversions), 1)

    def test_narrowing_needs_cast(self):
        self.assertIn("use a cast", check("ashri y = 2.5; adad x = y;")[2][0])
        self.assertEqual(check("ashri y = 2.5; adad x = adad(y);")[2], [])

    def test_expression_types(self):
        prog, _, _ = check("adad a = 1; ashri b = 2.0; harf c = 'z'; "
                           "x1 = a + b; x2 = c + 1; x3 = a < b; x4 = \"n\" + a;", )
        # the assignments fail (x1.. undeclared) but types are still synthesized
        types = [s.value.ty for s in prog.body[3:]]
        self.assertEqual(types, ["ashri", "adad", "mantiqi", "nass"])

    def test_operator_errors(self):
        cases = {
            "nass s = \"a\" * 2;": "cannot be applied",
            "adad x = 5 % 2.0;": "needs adad operands",
            "mantiqi b = 1 wa sahih;": "needs mantiqi",
            "mantiqi b = laysa 1;": "'laysa' needs",
            "mantiqi b = \"a\" < \"b\";": "cannot compare",
            "mantiqi b = \"a\" == 1;": "cannot compare",
            "adad x = -sahih;": "unary '-'",
            "adad x = adad(\"5\");": "cannot cast",
            "adad x = 3 / 0;": "division by zero",
        }
        for src, msg in cases.items():
            with self.subTest(src=src):
                errs = check(src)[2]
                self.assertTrue(errs, "no error")
                self.assertIn(msg, errs[0])

    def test_compound_assignment(self):
        self.assertEqual(check("nass s = \"a\"; s += \"b\"; ashri f = 1.0; f += 2;")[2], [])
        self.assertIn("cannot be stored", check("adad x = 1; x += 1.5;")[2][0])

    def test_conditions_must_be_mantiqi(self):
        for src in ["idha (1) { }", "talama (1) { }", "ifal { } talama (1);",
                    "likull (; 1; ) { }"]:
            with self.subTest(src=src):
                self.assertIn("must be mantiqi", check(src)[2][0])

    def test_type_equivalence(self):
        self.assertTrue(equivalent(ArrayType("adad", 3), ArrayType("adad", 3)))
        self.assertFalse(equivalent(ArrayType("adad", 3), ArrayType("adad", 4)))
        self.assertFalse(equivalent("adad", "ashri"))
        self.assertTrue(assignable("harf", "adad"))
        self.assertFalse(assignable("ashri", "adad"))
        self.assertEqual(check("adad a[3]; adad b[3]; b = a;")[2], [])
        self.assertIn("not equivalent", check("adad a[3]; adad b[4]; b = a;")[2][0])


class TestArraysAndSwitch(unittest.TestCase):
    def test_array_rules(self):
        cases = {
            "adad a[3] = {1, 2, 3, 4};": "too many initializers",
            "adad a[0];": "positive size",
            "adad a[3]; a[3] = 1;": "out of bounds",
            "adad a[3]; a[-1] = 1;": "out of bounds",
            "adad a[3]; adad x = a;": "must be indexed",
            "adad x; x[0] = 1;": "is not an array",
            "adad a[2] = {1, \"x\"};": "element 2",
            "adad a[3]; iqra(a);": "whole array",
        }
        for src, msg in cases.items():
            with self.subTest(src=src):
                self.assertIn(msg, check(src)[2][0])

    def test_switch_rules(self):
        self.assertIn("duplicate", check("ikhtar (1) { hala 1: hala 1: }")[2][0])
        self.assertIn("is harf", check("ikhtar (1) { hala 'a': }")[2][0])
        self.assertIn("adad or harf", check("ikhtar (\"s\") { }")[2][0])

    def test_break_continue_placement(self):
        self.assertEqual(check("talama (sahih) { qif; istamir; } ikhtar (1) { hala 1: qif; }")[2], [])
        self.assertIn("'qif'", check("qif;")[2][0])
        self.assertIn("'istamir'", check("ikhtar (1) { hala 1: istamir; }")[2][0])


class TestFunctions(unittest.TestCase):
    OVERLOADS = ("dalla adad jama(adad a, adad b) { arji a + b; } "
                 "dalla ashri jama(ashri a, ashri b) { arji a + b; } ")

    def call_target(self, call_src):
        prog, _, errs = check(self.OVERLOADS + f"itba({call_src});")
        self.assertEqual(errs, [])
        return prog.body[-1].args[0].function.signature

    def test_overload_resolution(self):
        self.assertEqual(self.call_target("jama(1, 2)"), "jama(adad, adad)")
        self.assertEqual(self.call_target("jama(1.5, 2.5)"), "jama(ashri, ashri)")
        self.assertEqual(self.call_target("jama(1, 2.5)"), "jama(ashri, ashri)")
        self.assertEqual(self.call_target("jama('a', 'b')"), "jama(adad, adad)")

    def test_overload_errors(self):
        self.assertIn("no version", check(self.OVERLOADS + "itba(jama(\"a\", 1));")[2][0])
        self.assertIn("already defined", check(self.OVERLOADS + self.OVERLOADS)[2][0])
        errs = check("dalla adad f(adad a) { arji a; } dalla ashri f(adad b) { arji 1.0; }")[2]
        self.assertIn("only in the return type", errs[0])

    def test_argument_checks(self):
        f = "dalla adad f(adad a, nass b) { arji a; } "
        self.assertIn("expects 2", check(f + "itba(f(1));")[2][0])
        self.assertIn("argument 2", check(f + "itba(f(1, 2));")[2][0])

    def test_return_checks(self):
        cases = {
            "dalla adad f() { }": "every path",
            "dalla adad f() { arji; }": "must return an adad value",
            "dalla adad f() { arji \"x\"; }": "must return adad",
            "dalla farigh f() { arji 1; }": "cannot return a value",
            "arji 1;": "inside a function",
        }
        for src, msg in cases.items():
            with self.subTest(src=src):
                self.assertIn(msg, check(src)[2][0])
        ok = ("dalla adad f(adad x) { idha (x > 0) { arji 1; } illa { arji 2; } } "
              "dalla ashri g() { arji 1; }")                    # 1 is widened to ashri
        self.assertEqual(check(ok)[2], [])

    def test_void_and_name_misuse(self):
        f = "dalla farigh p() { } "
        self.assertIn("does not produce a value", check(f + "adad x = p();")[2][0])
        self.assertIn("is a function", check(f + "adad x = p;")[2][0])
        self.assertIn("is a variable", check("adad v; v(1);")[2][0])
        self.assertIn("name of a function", check(f + "adad p;")[2][0])


class TestDAG(unittest.TestCase):
    def test_textbook_expression(self):
        prog, _, _ = check("adad a; adad b; adad c; adad d; adad x = a + a * (b - c) + (b - c) * d;")
        (_, d), = program_dags(prog)
        self.assertEqual((d.ast_nodes, len(d.nodes)), (13, 9))
        self.assertEqual(sorted(n.label for n in d.shared()), ["-", "a"])

    def test_calls_are_not_shared(self):
        prog, _, _ = check("dalla adad f() { arji 1; } adad x = f() + f();")
        (_, d), = program_dags(prog)
        self.assertEqual([n.label for n in d.nodes].count("call f"), 2)

    def test_dot_output(self):
        d = DAG()
        self.assertTrue(d.to_dot().startswith("digraph"))


class TestSDD(unittest.TestCase):
    def test_s_attributed_values(self):
        self.assertIn("L prints 19", sdd_demo.s_attributed("3 * 5 + 4"))
        self.assertIn("L prints 77", sdd_demo.s_attributed("(3 + 4) * (5 + 6)"))

    def test_l_attributed_term(self):
        text = sdd_demo.l_attributed_term("3 * 5")
        self.assertIn("T.val=15", text)
        self.assertIn("T'.inh=3 T'.syn=15", text)

    def test_l_attributed_declaration(self):
        text = sdd_demo.l_attributed_decl("ashri p , q")
        self.assertIn("addtype(p, ashri)", text)
        self.assertIn("addtype(q, ashri)", text)

    def test_sdt_postfix(self):
        self.assertIn("Output: 3 5 * 4 +", sdd_demo.sdt_postfix("3 * 5 + 4"))
        self.assertIn("Output: 9 5 2 - -", sdd_demo.sdt_postfix("9 - (5 - 2)"))


if __name__ == "__main__":
    unittest.main()
