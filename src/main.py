"""
main.py — Driver for the Nur compiler (nurc).

    python3 src/main.py <file.nur> [options]

Runs every phase in order and finally EXECUTES the program on the Nur
Virtual Machine:

    Phase 2  lexer        → tokens
    Phase 3  parser       → AST
    Phase 4  semantic     → annotated AST + symbol table
    Phase 5  TAC          → three-address code
    Phase 6  optimizer    → optimized TAC
    Phase 7  code gen     → target code (+ peephole)  → run on the VM

If a phase reports errors, the later phases are skipped.
Run  python3 src/main.py --help  for every option (see also README.md).
"""

from __future__ import annotations

import argparse
import shutil
import sys

from ast_nodes import format_ast, to_dot
from binary_ast import count_nodes, draw, max_children, to_binary
from binary_ast import to_dot as binary_to_dot
from dag import program_dags
from errors import ErrorReporter
from lexer import Lexer
from parser import Parser
from runtime import NurRuntimeError
from semantic import SemanticAnalyzer


def print_tokens(tokens) -> None:
    print(f"{'#':>4}  {'LINE:COL':<9} {'CATEGORY':<11} {'TOKEN':<15} {'LEXEME':<22} VALUE")
    print("-" * 80)
    for i, t in enumerate(tokens, 1):
        value = "" if t.value is None else repr(t.value)
        print(f"{i:>4}  {f'{t.line}:{t.col}':<9} {t.category:<11} "
              f"{t.type.name:<15} {t.lexeme!r:<22} {value}")


def print_identifier_table(lexer: Lexer) -> None:
    print("\nIdentifier table (built by the lexer):")
    print(f"  {'NAME':<20} {'FIRST SEEN':<12} COUNT")
    for name, (line, col, count) in lexer.identifier_table.items():
        print(f"  {name:<20} {f'{line}:{col}':<12} {count}")


def show_parse_tree(tokens, style, dot_file) -> None:
    from ll1_parser import build_parse_tree
    import parse_tree as PT

    root = build_parse_tree(tokens)
    if root is None:
        print("Parse tree: the LL(1) parser rejected the program.")
        return
    if style:
        top = PT.draw_top_down(root)
        cols = shutil.get_terminal_size((120, 24)).columns
        use_top = style == "top" or (style == "auto" and PT.width_of(top) <= cols)
        print(f"\nParse tree ({root.count()} nodes, built by the LL(1) parser, "
              f"{'top-down' if use_top else 'sideways: too wide for the terminal, use --parse-tree top or --parse-tree-dot'}):\n")
        print(top if use_top else PT.draw_sideways(root))
    if dot_file:
        write_file(dot_file, PT.to_dot(root), "Parse tree", "parse_tree.png")


def write_file(path, text, what, png) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{what} written to {path} (render: dot -Tpng {path} -o {png})")


def heading(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="nurc", description="Compiler for the Nur language",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="Example: python3 src/main.py tests/programs/demo.nur --input \"20\"")
    ap.add_argument("file", help="Nur source file (.nur)")
    g = ap.add_argument_group("Phase 2: lexer")
    g.add_argument("--tokens", action="store_true", help="print the token stream")
    g.add_argument("--buffer-size", type=int, default=4096,
                   help="size of each input-buffer half (default 4096)")
    g = ap.add_argument_group("Phase 3: parser")
    g.add_argument("--ast", action="store_true", help="print the abstract syntax tree")
    g.add_argument("--ast-dot", metavar="FILE", help="write the AST as a Graphviz .dot file")
    g.add_argument("--ast-binary", action="store_true",
                   help="draw the BINARY AST (statements included) top-down")
    g.add_argument("--ast-binary-dot", metavar="FILE",
                   help="write the binary AST as a Graphviz .dot file")
    g.add_argument("--parse-tree", nargs="?", const="auto", choices=["auto", "top", "side"],
                   help="draw the PARSE TREE: top-down, sideways, or auto")
    g.add_argument("--parse-tree-dot", metavar="FILE",
                   help="write the parse tree as a Graphviz .dot file")
    g.add_argument("--ll1", action="store_true",
                   help="also check the program with the table-driven LL(1) parser")
    g.add_argument("--trace", action="store_true",
                   help="with --ll1: print every step of the LL(1) parse")
    g = ap.add_argument_group("Phase 4: semantic analysis")
    g.add_argument("--symbols", action="store_true", help="print the symbol table")
    g.add_argument("--typed-ast", action="store_true", help="print the AST annotated with types")
    g.add_argument("--dag", action="store_true", help="print the DAG of every expression")
    g = ap.add_argument_group("Phase 5: intermediate code")
    g.add_argument("--tac", action="store_true",
                   help="print the three-address code and the storage layout")
    g.add_argument("--quads", action="store_true",
                   help="print the TAC as a quadruple table (op, arg1, arg2, result)")
    g = ap.add_argument_group("Phase 6: optimization")
    g.add_argument("--O0", dest="no_opt", action="store_true",
                   help="do NOT optimize (compile the TAC as it is)")
    g.add_argument("--opt-report", action="store_true",
                   help="every optimization, why, and ORIGINAL vs OPTIMIZED TAC")
    g.add_argument("--tac-opt", action="store_true", help="print the optimized TAC")
    g.add_argument("--cfg", action="store_true", help="print basic blocks and the control-flow graph")
    g.add_argument("--cfg-dot", metavar="FILE", help="write the CFG as a Graphviz .dot file")
    g.add_argument("--block-dags", action="store_true", help="print the DAG of every basic block")
    g = ap.add_argument_group("Phase 7: target code")
    g.add_argument("--asm", action="store_true", help="print the target code with instruction costs")
    g.add_argument("--regs", type=int, default=4, help="number of registers (default 4)")
    g.add_argument("--no-peephole", action="store_true",
                   help="skip the machine-dependent (peephole) optimization")
    g.add_argument("--codegen-report", action="store_true",
                   help="register allocation, peephole changes and costs")
    g.add_argument("--dag-codegen", action="store_true",
                   help="code for each straight-line block: original order vs DAG order")
    g = ap.add_argument_group("Running")
    g.add_argument("--input", metavar="VALUES",
                   help="values for iqra(...), separated by spaces (otherwise typed in)")
    g.add_argument("--no-run", action="store_true", help="compile only, do not run")
    g.add_argument("--trace-vm", action="store_true", help="print every executed target instruction")
    g.add_argument("--compare", action="store_true",
                   help="run TAC, optimized TAC and target code; check all outputs agree")
    g.add_argument("--max-steps", type=int, default=2_000_000, help="stop runaway programs")
    g.add_argument("--stop-after", choices=["lex", "parse", "semantic", "tac", "opt", "codegen"],
                   help="run only up to this phase")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        with open(args.file, encoding="utf-8") as f:
            source = f.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"nurc: cannot read '{args.file}': {e}")
        return 2
    inputs = args.input.split() if args.input is not None else None
    reporter = ErrorReporter()

    # ---------------- Phase 2: lexical analysis ----------------
    lexer = Lexer(source, reporter, args.buffer_size)
    tokens = lexer.tokenize()
    if args.tokens:
        print_tokens(tokens)
        print_identifier_table(lexer)
    print(f"Phase 2 (lexical analysis): {len(tokens)} tokens, "
          f"{reporter.count('Lexical')} error(s), buffer reloads: {lexer.buf.loads}")
    if reporter.has_errors():
        reporter.print_all()
        return 1
    if args.stop_after == "lex":
        print("Stopped after Phase 2 (--stop-after lex).")
        return 0

    # ---------------- Phase 3: syntax analysis ----------------
    if args.ll1:
        from ll1_parser import ll1_check
        ok = ll1_check(tokens, reporter, trace=args.trace)
        print(f"Phase 3 (table-driven LL(1) parser): {'ACCEPTED' if ok else 'REJECTED'}")
    program = Parser(tokens, reporter).parse()
    print(f"Phase 3 (recursive-descent parser): {reporter.count('Syntax')} error(s)")
    if not reporter.has_errors():
        if args.ast:
            print()
            print(format_ast(program))
        if args.ast_dot:
            write_file(args.ast_dot, to_dot(program), "AST", "ast.png")
        if args.ast_binary or args.ast_binary_dot:
            broot = to_binary(program)
            if args.ast_binary:
                print(f"\nBinary AST ({count_nodes(broot)} nodes, every node has at most "
                      f"{max_children(broot)} children):\n")
                print(draw(broot))
            if args.ast_binary_dot:
                write_file(args.ast_binary_dot, binary_to_dot(broot), "Binary AST", "binary_ast.png")
        if args.parse_tree or args.parse_tree_dot:
            show_parse_tree(tokens, args.parse_tree, args.parse_tree_dot)
    if reporter.has_errors():
        reporter.print_all()
        return 1
    if args.stop_after == "parse":
        print("Stopped after Phase 3 (--stop-after parse).")
        return 0

    # ---------------- Phase 4: semantic analysis ----------------
    sa = SemanticAnalyzer(reporter)
    sa.analyze(program)
    print(f"Phase 4 (semantic analysis): {reporter.count('Semantic')} error(s), "
          f"{len(sa.conversions)} implicit conversion(s)")
    if args.symbols:
        print("\nSymbol table (all scopes):")
        print(sa.symtab.format())
    if args.typed_ast:
        print("\nAnnotated AST (every expression shows its type; implicit=True marks a coercion):\n")
        print(format_ast(program))
    if args.dag:
        dags = program_dags(program)
        print(f"\nDAGs of expressions ({len(dags)}):")
        for title, d in dags:
            print(f"\n{title}")
            print(d.format())
    if reporter.has_errors():
        reporter.print_all()
        return 1
    if args.stop_after == "semantic":
        print("Stopped after Phase 4 (--stop-after semantic).")
        return 0

    # ---------------- Phase 5: three-address code ----------------
    from tac import format_layout, format_quads, format_tac, generate as generate_tac, run_tac
    tac = generate_tac(program)
    print(f"Phase 5 (intermediate code): {tac.count()} TAC instructions in "
          f"{len(tac.functions)} function(s) (main + {len(tac.functions) - 1})")
    if args.tac:
        heading("THREE-ADDRESS CODE")
        print(format_tac(tac))
        heading("STORAGE LAYOUT (width and offset of every declared name)")
        print(format_layout(tac))
    if args.quads:
        heading("QUADRUPLES")
        print(format_quads(tac))
    if args.stop_after == "tac":
        print("Stopped after Phase 5 (--stop-after tac).")
        return 0

    # ---------------- Phase 6: optimization ----------------
    from optimizer import cfg_dot, format_block_dags, format_cfg, format_report, optimize
    if args.no_opt:
        final, opt = tac, None
        print("Phase 6 (optimization): skipped (--O0)")
    else:
        final, opt = optimize(tac)
        print(f"Phase 6 (optimization): {tac.count()} → {final.count()} TAC instructions, "
              f"{len(opt.log)} change(s)")
    if args.cfg:
        heading("BASIC BLOCKS AND CONTROL-FLOW GRAPH" + ("" if args.no_opt else " (optimized code)"))
        print("\n\n".join(format_cfg(f) for f in final.functions))
    if args.cfg_dot:
        write_file(args.cfg_dot, cfg_dot(final), "CFG", "cfg.png")
    if args.block_dags:
        heading("DAG OF EACH BASIC BLOCK (original TAC)")
        print(format_block_dags(tac))
    if args.tac_opt:
        heading("OPTIMIZED THREE-ADDRESS CODE")
        print(format_tac(final))
    if args.opt_report and opt is not None:
        dynamic = None
        if inputs is not None or "iqra" not in source:
            try:
                a, sa_ = run_tac(tac, inputs, args.max_steps)
                b, sb_ = run_tac(final, inputs, args.max_steps)
                dynamic = (sa_, sb_, a == b)
            except NurRuntimeError:
                dynamic = None
        heading("PHASE 6 REPORT")
        print(format_report(tac, final, opt, dynamic))
        if dynamic is None and "iqra" in source:
            print("\n(give --input to also compare the number of executed instructions)")
    if args.stop_after == "opt":
        print("Stopped after Phase 6 (--stop-after opt).")
        return 0

    # ---------------- Phase 7: target code ----------------
    from codegen import dag_codegen_report, format_asm, generate as generate_code
    mp, cg, peep_log, cost_before = generate_code(final, args.regs, not args.no_peephole)
    print(f"Phase 7 (target code): {len(mp.instructions())} instructions, static cost "
          f"{cost_before} → {mp.cost()} after peephole ({len(peep_log)} change(s)), "
          f"{args.regs} registers")
    if args.asm:
        heading("TARGET CODE  (cost of each instruction in brackets)")
        print(format_asm(mp))
    if args.codegen_report:
        heading("REGISTER ALLOCATION")
        print(cg.allocation_report())
        heading("MACHINE-DEPENDENT OPTIMIZATION (peephole)")
        if peep_log:
            for rule, before, after in peep_log:
                print(f"  [{rule}]  {before}  →  {after}")
        else:
            print("  (no changes)")
        print(f"\n  static cost: {cost_before} → {mp.cost()}")
    if args.dag_codegen:
        heading("DAG-BASED CODE GENERATION (per straight-line block)")
        print(dag_codegen_report(final, args.regs))
    if args.stop_after == "codegen" or args.no_run:
        return 0

    # ---------------- run ----------------
    from vm import run_vm
    try:
        # The program's output is written WHILE it runs (stream=sys.stdout), so a
        # prompt like itba("Umr likhiye:") appears before iqra waits for input.
        heading("PROGRAM OUTPUT")
        out, steps, cost, vm = run_vm(mp, inputs, args.max_steps, args.trace_vm,
                                      stream=sys.stdout)
        if args.compare:
            # Replay exactly the input the user typed, so it is asked only once.
            used = vm.input.consumed
            o1, s1 = run_tac(tac, used, args.max_steps)
            o2, s2 = run_tac(final, used, args.max_steps)
            heading("CHECK: every stage gives the same output")
            print(f"  TAC (Phase 5)            {s1:>8} instructions executed")
            print(f"  optimized TAC (Phase 6)  {s2:>8} instructions executed")
            print(f"  target code on VM (7)    {steps:>8} instructions executed, cost {cost}")
            same = o1 == o2 == out
            print(f"  outputs identical: {'YES' if same else 'NO'}")
            return 0 if same else 1
        if args.trace_vm:
            heading("VM TRACE")
            print("\n".join(vm.trace_lines))
        print(f"\n[VM: {steps} instructions executed, total cost {cost}]")
    except NurRuntimeError as e:
        print(f"\n[Runtime Error] {e}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
