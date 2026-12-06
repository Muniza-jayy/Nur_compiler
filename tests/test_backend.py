"""
Tests for Phases 5-7: TAC generation, optimization, target code and the VM.

The most important test: for every program, the three executors
  * the TAC interpreter         (Phase 5 output)
  * the TAC interpreter         (Phase 6 optimized output)
  * the virtual machine         (Phase 7 target code, 2/3/4/8 registers, ± peephole)
must print EXACTLY the same output.

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from codegen import (Imm, Lab, MFunction, MInstr, MProgram, Mem, Reg,  # noqa: E402
                     dag_block_to_tac, generate as gen_code, peephole)
from errors import ErrorReporter                                          # noqa: E402
from lexer import Lexer                                                   # noqa: E402
from optimizer import build_blocks, optimize                              # noqa: E402
from parser import Parser                                                 # noqa: E402
from runtime import NurRuntimeError                                       # noqa: E402
from semantic import analyze                                              # noqa: E402
from tac import Const, Instr, TACFunction, TACProgram, format_tac, generate, run_tac  # noqa: E402
from vm import run_vm                                                     # noqa: E402

PROGRAMS = os.path.join(HERE, "programs")

# (file, input, expected output or None)
SAMPLES = [
    ("hello.nur", None, "Eligible"),
    ("demo.nur", ["20"], None),
    ("demo.nur", ["12"], None),
    ("algorithms.nur", None,
     "fib(10) = 55, calls = 177\ngcd(84, 36) = 12\nprimes: 2 3 5 7 11 13 17 19 23 29 \n"
     "sorted: 12345\nshort-circuit ok, ginti = 0\ntwo\nthree\nodd sum = 25\n"
     "avg = 3.0, next = b, code = 97\n1 100 5\n-3 -1 -3"),
    ("practice/p1_grammar.nur", None, ""),
    ("practice/p2_tokens.nur", None, "Baligh"),
    ("practice/p4_semantic.nur", None, None),
    ("practice/p4_dag.nur", None, ""),
    ("practice/p5_tac.nur", None, "panch\nteen\n1\n4\n3\n9 12.5"),
    ("practice/p6_optimize.nur", ["6", "3"], "8 19 17 12 3 25"),
    ("practice/p7_codegen.nur", ["1", "2", "5", "3"], "18 19"),
]


def compile_src(src: str):
    rep = ErrorReporter()
    prog = Parser(Lexer(src, rep).tokenize(), rep).parse()
    analyze(prog, rep)
    assert not rep.has_errors(), [str(e) for e in rep.errors]
    return generate(prog)


def compile_file(name: str):
    with open(os.path.join(PROGRAMS, name)) as f:
        return compile_src(f.read())


def all_outputs(tac, inputs):
    """Outputs of every executor; they must all be equal."""
    outs = {"tac": run_tac(tac, inputs)[0]}
    opt, _ = optimize(tac)
    outs["opt"] = run_tac(opt, inputs)[0]
    for prog_name, prog in (("tac", tac), ("opt", opt)):
        for regs in (2, 3, 4, 8):
            for peep in (False, True):
                mp, *_ = gen_code(prog, regs, peep)
                outs[f"vm[{prog_name},{regs},{peep}]"] = run_vm(mp, inputs)[0]
    return outs


class TestAllExecutorsAgree(unittest.TestCase):
    def test_sample_programs(self):
        for name, inputs, expected in SAMPLES:
            with self.subTest(name=name, inputs=inputs):
                outs = all_outputs(compile_file(name), inputs)
                reference = outs["tac"]
                for k, v in outs.items():
                    self.assertEqual(v, reference, f"{k} differs")
                if expected is not None:
                    self.assertEqual(reference, expected)

    def test_random_programs(self):
        """Randomly generated programs (fixed seed): every executor must agree."""
        rng = random.Random(4031)
        for n in range(40):
            src = random_program(rng)
            with self.subTest(program=n):
                outs = all_outputs(compile_src(src), None)
                ref = outs["tac"]
                for k, v in outs.items():
                    self.assertEqual(v, ref, f"{k} differs for:\n{src}")


def random_program(rng) -> str:
    names = ["a", "b", "c", "d"]
    lines = [f"adad {v} = {rng.randint(-5, 9)};" for v in names]

    def expr(depth=0):
        if depth > 2 or rng.random() < 0.3:
            return rng.choice(names + [str(rng.randint(0, 9))])
        op = rng.choice(["+", "-", "*", "+", "-"])
        return f"({expr(depth + 1)} {op} {expr(depth + 1)})"

    for _ in range(rng.randint(3, 8)):
        kind = rng.random()
        v = rng.choice(names)
        if kind < 0.5:
            lines.append(f"{v} = {expr()};")
        elif kind < 0.7:
            lines.append(f"idha ({expr()} > {expr()}) {{ {v} = {expr()}; }} illa {{ {v} += 1; }}")
        elif kind < 0.85:
            lines.append(f"likull (adad k = 0; k < {rng.randint(0, 4)}; k += 1) {{ {v} = {v} + k * 2; }}")
        else:
            lines.append(f"{v} = {v} % 7 + {v} / 3;")
    lines.append('itba(a, " ", b, " ", c, " ", d);')
    return "bidaya R { " + "\n".join(lines) + " } nihaya"


class TestTAC(unittest.TestCase):
    def tac_of(self, body):
        return format_tac(compile_src(f"bidaya T {{ {body} }} nihaya"), numbered=False)

    def test_expression_uses_temporaries(self):
        text = self.tac_of("adad a = 1; adad b = 2; adad c = a + b * 3;")
        self.assertIn("t1 = b * 3", text)
        self.assertIn("c = a + t1", text)               # last temp reused as the target

    def test_if_else_uses_jumps(self):
        text = self.tac_of("adad x = 1; idha (x > 0) { x = 2; } illa { x = 3; }")
        self.assertIn("ifFalse x > 0 goto L1", text)
        self.assertIn("goto L2", text)

    def test_short_circuit(self):
        text = self.tac_of("adad x = 1; idha (x > 0 wa x < 5) { x = 2; }")
        self.assertEqual(text.count("ifFalse"), 2)       # second test only if the first passed

    def test_loops_and_switch(self):
        text = self.tac_of("adad i = 0; talama (i < 3) { i += 1; } "
                           "ifal { i -= 1; } talama (i > 0); "
                           "ikhtar (i) { hala 0: i = 5; qif; iftirad: i = 6; }")
        self.assertIn("if i > 0 goto", text)             # do-while jumps back when TRUE
        self.assertIn("if i == 0 goto", text)            # switch test
        self.assertIn("goto L", text)

    def test_arrays_use_byte_offsets(self):
        text = self.tac_of("adad a[3]; adad i = 2; a[i] = 7; ashri f[2]; f[1] = 1.5;")
        self.assertIn("array a[3] : adad", text)
        self.assertIn("t1 = i * 4", text)               # width of adad = 4
        self.assertIn("f[8] = 1.5", text)               # width of ashri = 8, constant offset

    def test_functions(self):
        text = self.tac_of("dalla adad sq(adad n) { arji n * n; } itba(sq(3));")
        self.assertIn("param 3", text)
        self.assertIn("call sq_adad, 1", text)
        self.assertIn("func sq_adad(n):", text)
        self.assertIn("return t", text)

    def test_shadowed_names_are_renamed(self):
        text = self.tac_of("adad x = 1; { ashri x = 2.5; itba(x); } itba(x);")
        self.assertIn("x_2 = 2.5", text)


class TestOptimizer(unittest.TestCase):
    def techniques(self, body, inputs=None):
        tac = compile_src(f"bidaya T {{ {body} }} nihaya")
        opt, o = optimize(tac)
        self.assertEqual(run_tac(tac, inputs)[0], run_tac(opt, inputs)[0])
        return {c.technique for c in o.log}, opt, o

    def test_each_technique(self):
        cases = {
            "constant folding": "adad x = 2 * 3; itba(x);",
            "constant propagation": "adad x = 5; adad y = x + 1; itba(y);",
            "copy propagation": "adad a; iqra(a); adad b = a; itba(b + 1);",
            "common subexpression elimination": "adad a; iqra(a); itba(a * a + a * a);",
            "dead code elimination": "adad a; iqra(a); adad unused = a + 1; itba(a);",
            "algebraic simplification": "adad a; iqra(a); itba(a + 0);",
            "strength reduction": "adad a; iqra(a); itba(a * 2);",
            "unreachable code elimination": "idha (1 > 2) { itba(1); } itba(2);",
            "loop-invariant code motion":
                "adad a; iqra(a); adad s = 0; likull (adad i = 0; i < 3; i += 1) { s += a * a + i; } itba(s);",
        }
        for tech, body in cases.items():
            with self.subTest(tech=tech):
                techs, _, _ = self.techniques(body, ["3"])
                self.assertIn(tech, techs)

    def test_basic_blocks_and_loops(self):
        tac = compile_src("bidaya T { adad i = 0; talama (i < 3) { i += 1; } itba(i); } nihaya")
        blocks = build_blocks(tac.main.code)
        self.assertEqual(len(blocks), 4)                # entry, header, body, exit
        _, _, o = self.techniques("adad i = 0; talama (i < 3) { i += 1; } itba(i);")
        self.assertEqual(len(o.loops_found), 1)

    def test_function_calls_limit_constant_propagation(self):
        # g changes x, so x is NOT a constant after the call (MOD analysis)
        body = "adad x = 1; dalla farigh g() { x = 5; } g(); itba(x);"
        _, opt, _ = self.techniques(body)
        self.assertEqual(run_tac(opt)[0], "5")
        body2 = "adad x = 1; adad y = 2; dalla farigh g() { x = 5; } g(); itba(y);"
        _, opt2, _ = self.techniques(body2)
        self.assertIn("print 2", format_tac(opt2))    # y is untouched by g: still constant


class TestTargetCode(unittest.TestCase):
    def test_cost_model(self):
        self.assertEqual(MInstr("LD", Reg("R0"), Mem("x")).cost(), 2)
        self.assertEqual(MInstr("ADD", Reg("R0"), Reg("R0"), Reg("R1")).cost(), 1)
        self.assertEqual(MInstr("ADD", Reg("R0"), Reg("R0"), Imm(Const(1, "adad"))).cost(), 2)
        self.assertEqual(MInstr("BLT", Reg("R0"), Imm(Const(5, "adad")), Lab("L1")).cost(), 3)

    def test_peephole_rules(self):
        one, four = Imm(Const(1, "adad")), Imm(Const(4, "adad"))
        mp = MProgram(set())
        f = MFunction("main", [], True, "main")
        f.code = [MInstr("ST", Mem("x"), Reg("R0")), MInstr("LD", Reg("R0"), Mem("x")),
                  MInstr("ADD", Reg("R1"), Reg("R1"), one), MInstr("MUL", Reg("R2"), Reg("R2"), four),
                  MInstr("BR", Lab("L1")), MInstr("PRINT", Reg("R0")), MInstr("LABEL", Lab("L1")),
                  MInstr("HALT")]
        mp.functions.append(f)
        rules = {r for r, *_ in peephole(mp)}
        ops = [i.op for i in f.code]
        self.assertEqual(ops, ["ST", "INC", "SHL", "HALT"])
        self.assertIn("redundant load eliminated", rules)
        self.assertIn("unreachable instruction removed", rules)

    def test_runtime_errors(self):
        for body, inp in [("adad a[3]; adad i; iqra(i); a[i] = 1;", ["5"]),
                          ("adad z; iqra(z); itba(10 / z);", ["0"])]:
            with self.subTest(body=body):
                tac = compile_src(f"bidaya T {{ {body} }} nihaya")
                with self.assertRaises(NurRuntimeError):
                    run_tac(tac, inp)
                mp, *_ = gen_code(tac)
                with self.assertRaises(NurRuntimeError):
                    run_vm(mp, inp)

    def test_dag_reordering_keeps_meaning(self):
        blocks = [
            [Instr("bin", "f", "i", "f", "+", "adad"), Instr("bin", "i", Const(1, "adad"), "i", "+", "adad")],
            [Instr("bin", "a", "b", "t1", "+", "adad"), Instr("bin", "a", "b", "t2", "+", "adad"),
             Instr("bin", "t1", "t2", "x", "*", "adad"), Instr("copy", "a", res="y"),
             Instr("bin", "x", "y", "a", "-", "adad")],
            [Instr("copy", "b", res="a"), Instr("copy", "a", res="b")],
        ]
        for block in blocks:
            with self.subTest(block=" ; ".join(map(str, block))):
                rebuilt = dag_block_to_tac(block, set())
                results = []
                for body in (block, rebuilt):
                    p = TACProgram()
                    main = TACFunction("main", [], True)
                    main.code = [Instr("copy", Const(v, "adad"), res=n) for n, v in
                                 (("a", 3), ("b", 4), ("f", 10), ("i", 2), ("x", 0), ("y", 0))]
                    main.code += [i.copy() for i in body]
                    main.code += [Instr("print", n) for n in ("a", "b", "f", "i", "x", "y")]
                    p.functions.append(main)
                    results.append(run_tac(p)[0])
                self.assertEqual(results[0], results[1])


if __name__ == "__main__":
    unittest.main()
