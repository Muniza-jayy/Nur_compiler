"""
parser.py — Phase 3: Syntax Analysis for Nur (recursive-descent parser).

The parser follows the LL(1) grammar in src/nur_ll1.grammar (see
docs/phase3_parser.md). Each non-terminal becomes one method:

    if_stmt   → idha ( expr ) block else_part        →  parse_if_stmt()
    add_expr  → mul_expr add_expr'                    →  parse_add_expr()
    add_expr' → add_op mul_expr add_expr' | ε          (a while-loop inside it)

The parser looks at ONE token of lookahead (self.cur) to choose a
production, which is what makes it a predictive LL(1) parser. Left-recursive
rules were rewritten as loops. The loop builds the tree left-to-right, so
operators stay LEFT-associative.

Error handling:
  * Phrase-level recovery: a missing ';' is reported and then assumed to be
    there, so parsing continues normally.
  * Panic-mode recovery: on any other syntax error, skip tokens until a
    synchronizing token (';', '}', or a token that starts a statement), then
    continue. Many errors can be reported in one run.
"""

from __future__ import annotations

from ast_nodes import (
    Assign, Binary, Block, Break, Call, CallStmt, Case, Cast, Continue,
    Declaration, Declarator, DoWhileStmt, ForStmt, FunctionDef, IfStmt, Index,
    Input, Literal, Param, Print, Program, Return, SwitchStmt, Unary, Var,
    WhileStmt,
)
from errors import ErrorReporter
from tokens import Token, TokenType as T


class ParseError(Exception):
    """Raised to unwind to the nearest recovery point."""


TYPE_TOKENS = {T.ADAD, T.ASHRI, T.HARF, T.NASS, T.MANTIQI}

ASSIGN_OPS = {T.ASSIGN, T.PLUS_ASSIGN, T.MINUS_ASSIGN, T.STAR_ASSIGN,
              T.SLASH_ASSIGN, T.PERCENT_ASSIGN}

# FIRST(statement): tokens that can start a statement.
STATEMENT_START = TYPE_TOKENS | {
    T.IDENTIFIER, T.IDHA, T.IKHTAR, T.LIKULL, T.TALAMA, T.IFAL, T.QIF,
    T.ISTAMIR, T.ARJI, T.ITBA, T.IQRA, T.LBRACE,
}

LITERAL_TYPE = {
    T.INT_LIT: "adad", T.FLOAT_LIT: "ashri", T.CHAR_LIT: "harf",
    T.STRING_LIT: "nass", T.BOOL_LIT: "mantiqi",
}

# Binary operator levels, lowest precedence first: (token types, next method).
EQ_OPS = {T.EQ, T.NEQ}
REL_OPS = {T.LT, T.LE, T.GT, T.GE}
ADD_OPS = {T.PLUS, T.MINUS}
MUL_OPS = {T.STAR, T.SLASH, T.PERCENT}


def describe(tok: Token) -> str:
    """Human-friendly name of a token for error messages."""
    if tok.type is T.EOF:
        return "end of file"
    if tok.type is T.IDENTIFIER:
        return f"identifier '{tok.lexeme}'"
    if tok.type in LITERAL_TYPE:
        return f"literal {tok.lexeme}"
    return f"'{tok.lexeme}'"


class Parser:
    def __init__(self, tokens: list[Token], reporter: ErrorReporter | None = None):
        self.tokens = tokens
        self.pos = 0
        self.reporter = reporter if reporter is not None else ErrorReporter()
        self._last_error_pos = -1

    # ================================================================
    # Token helpers
    # ================================================================

    @property
    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, k: int = 1) -> Token:
        i = min(self.pos + k, len(self.tokens) - 1)
        return self.tokens[i]

    @property
    def prev(self) -> Token:
        return self.tokens[max(self.pos - 1, 0)]

    def check(self, *types: T) -> bool:
        return self.cur.type in types

    def advance(self) -> Token:
        tok = self.cur
        if tok.type is not T.EOF:
            self.pos += 1
        return tok

    def match(self, *types: T) -> Token | None:
        if self.cur.type in types:
            return self.advance()
        return None

    def error(self, message: str, tok: Token | None = None) -> None:
        tok = tok or self.cur
        # Report at most one error per token position (avoids cascades).
        if self.pos == self._last_error_pos:
            return
        self._last_error_pos = self.pos
        self.reporter.report("Syntax", message, tok.line, tok.col)

    def expect(self, ttype: T, what: str | None = None) -> Token:
        if self.cur.type is ttype:
            return self.advance()
        what = what or f"'{ttype.value}'"
        self.error(f"expected {what} but found {describe(self.cur)}")
        raise ParseError()

    def expect_semi(self) -> None:
        """Phrase-level recovery: a missing ';' is reported, then assumed."""
        if self.match(T.SEMI):
            return
        p = self.prev
        self.reporter.report("Syntax", f"missing ';' after {describe(p)}",
                             p.line, p.col + max(len(p.lexeme), 1))
        self._last_error_pos = self.pos

    def synchronize(self) -> None:
        """Panic mode: skip tokens until a safe point to restart."""
        while not self.check(T.EOF):
            if self.match(T.SEMI):
                return
            if self.check(T.RBRACE, T.DALLA, T.HALA, T.IFTIRAD) or \
                    self.cur.type in STATEMENT_START:
                return
            self.advance()

    # ================================================================
    # program → bidaya IDENTIFIER { top_list } nihaya
    # ================================================================

    def parse(self) -> Program:
        start = self.cur
        name = "?"
        try:
            self.expect(T.BIDAYA, "'bidaya' at the start of the program")
        except ParseError:
            pass
        if self.check(T.IDENTIFIER):
            name = self.advance().lexeme
        else:
            self.error(f"expected the program name after 'bidaya' but found "
                       f"{describe(self.cur)}")
        if not self.match(T.LBRACE):
            self.error(f"expected '{{' after the program name but found "
                       f"{describe(self.cur)}")

        body = self.parse_top_list()

        if not self.match(T.RBRACE):
            self.error(f"expected '}}' to close the program but found "
                       f"{describe(self.cur)}")
        if not self.match(T.NIHAYA):
            self.error(f"expected 'nihaya' at the end of the program but found "
                       f"{describe(self.cur)}")
        if not self.check(T.EOF):
            self.error(f"unexpected {describe(self.cur)} after 'nihaya'")
        return Program(name, body, start.line, start.col)

    # top_list → top_item top_list | ε          top_item → function_def | statement
    def parse_top_list(self) -> list:
        items = []
        while not self.check(T.EOF, T.NIHAYA):
            if self.check(T.RBRACE):
                # The program's own '}' is the one right before 'nihaya'.
                # Any other '}' here is unmatched: report it and skip it.
                if self.peek().type in (T.NIHAYA, T.EOF):
                    break
                self.error("unmatched '}' (no block is open here)")
                self.advance()
                continue
            start_pos = self.pos
            try:
                if self.check(T.DALLA):
                    items.append(self.parse_function_def())
                else:
                    items.append(self.parse_statement())
            except ParseError:
                self.synchronize()
            if self.pos == start_pos:          # guarantee progress
                self.advance()
        return items

    # ================================================================
    # Functions
    # function_def → dalla return_type IDENTIFIER ( param_list ) block
    # ================================================================

    def parse_function_def(self) -> FunctionDef:
        start = self.expect(T.DALLA)
        if self.check(*TYPE_TOKENS, T.FARIGH):
            ret = self.advance().lexeme
        else:
            self.error(f"expected a return type (adad, ashri, harf, nass, mantiqi "
                       f"or farigh) after 'dalla' but found {describe(self.cur)}")
            raise ParseError()
        name = self.expect(T.IDENTIFIER, "a function name").lexeme
        self.expect(T.LPAREN)
        params = self.parse_param_list()
        self.expect(T.RPAREN, "')' after the parameters")
        body = self.parse_block()
        return FunctionDef(ret, name, params, body, start.line, start.col)

    # param_list → param params_tail | ε      params_tail → , param params_tail | ε
    def parse_param_list(self) -> list:
        params = []
        if self.check(T.RPAREN):
            return params
        params.append(self.parse_param())
        while self.match(T.COMMA):
            params.append(self.parse_param())
        return params

    # param → type IDENTIFIER
    def parse_param(self) -> Param:
        if not self.check(*TYPE_TOKENS):
            self.error(f"expected a parameter type but found {describe(self.cur)}")
            raise ParseError()
        t = self.advance()
        name = self.expect(T.IDENTIFIER, "a parameter name")
        return Param(t.lexeme, name.lexeme, t.line, t.col)

    # ================================================================
    # Blocks and statements
    # ================================================================

    # block → { stmt_list }
    def parse_block(self) -> Block:
        start = self.expect(T.LBRACE)
        stmts = self.parse_stmt_list({T.RBRACE})
        self.expect(T.RBRACE, "'}' to close the block")
        return Block(stmts, start.line, start.col)

    # stmt_list → statement stmt_list | ε     (stops at a token in FOLLOW)
    def parse_stmt_list(self, stop: set) -> list:
        stmts = []
        while not self.check(*stop, T.EOF):
            start_pos = self.pos
            try:
                stmts.append(self.parse_statement())
            except ParseError:
                self.synchronize()
            if self.pos == start_pos:
                self.advance()
        return stmts

    def parse_statement(self):
        t = self.cur.type

        if t in TYPE_TOKENS:                         # declaration ;
            decl = self.parse_declaration()
            self.expect_semi()
            return decl
        if t is T.IDENTIFIER:                        # IDENTIFIER id_stmt_tail ;
            stmt = self.parse_id_statement()
            self.expect_semi()
            return stmt
        if t is T.IDHA:
            return self.parse_if_stmt()
        if t is T.IKHTAR:
            return self.parse_switch_stmt()
        if t is T.LIKULL:
            return self.parse_for_stmt()
        if t is T.TALAMA:
            return self.parse_while_stmt()
        if t is T.IFAL:
            return self.parse_do_while_stmt()
        if t in (T.QIF, T.ISTAMIR, T.ARJI):
            return self.parse_jump_stmt()
        if t is T.ITBA:
            return self.parse_print_stmt()
        if t is T.IQRA:
            return self.parse_input_stmt()
        if t is T.LBRACE:
            return self.parse_block()

        # ---------- helpful messages for common mistakes ----------
        if t is T.ILLA:
            self.error("'illa' without a matching 'idha' (check the braces "
                       "before it)")
        elif t in (T.HALA, T.IFTIRAD):
            self.error(f"'{self.cur.lexeme}' can only appear inside 'ikhtar'")
        elif t is T.DALLA:
            self.error("functions can only be defined at the top level, "
                       "not inside another block")
        elif t is T.FARIGH:
            self.error("'farigh' can only be used as a function return type")
        else:
            self.error(f"expected a statement but found {describe(self.cur)}")
        raise ParseError()

    # IDENTIFIER ( arg_list )            → call statement
    # IDENTIFIER index_opt assign_op expr → assignment          (left-factored)
    def parse_id_statement(self):
        if self.peek().type is T.LPAREN:
            call = self.parse_call()
            return CallStmt(call, call.line, call.col)
        return self.parse_assignment()

    # ================================================================
    # Declarations
    # declaration → type declarator decl_tail
    # ================================================================

    def parse_declaration(self) -> Declaration:
        t = self.advance()                           # the type keyword
        decls = [self.parse_declarator()]
        while self.match(T.COMMA):
            decls.append(self.parse_declarator())
        return Declaration(t.lexeme, decls, t.line, t.col)

    # declarator      → IDENTIFIER declarator_rest
    # declarator_rest → = expr | [ array_rest | ε
    # array_rest      → INT_LIT ] array_init_opt | ] = array_init
    def parse_declarator(self) -> Declarator:
        name = self.expect(T.IDENTIFIER, "a variable name")
        d = Declarator(name.lexeme, line=name.line, col=name.col)
        if self.match(T.ASSIGN):
            d.init = self.parse_expr()
        elif self.match(T.LBRACKET):
            d.is_array = True
            if self.check(T.INT_LIT):
                d.size = self.advance().value
                self.expect(T.RBRACKET, "']' after the array size")
                if self.match(T.ASSIGN):
                    d.init_list = self.parse_array_init()
            elif self.match(T.RBRACKET):
                if not self.check(T.ASSIGN):
                    self.error(f"array '{d.name}[]' without a size needs an "
                               f"initializer list, e.g. {d.name}[] = {{1, 2, 3}}")
                    raise ParseError()
                self.advance()
                d.init_list = self.parse_array_init()
            else:
                self.error(f"array size must be an integer constant, found "
                           f"{describe(self.cur)}")
                raise ParseError()
        return d

    # array_init → { expr expr_list_tail }
    def parse_array_init(self) -> list:
        self.expect(T.LBRACE, "'{' to start the array initializer")
        items = self.parse_expr_list()
        self.expect(T.RBRACE, "'}' to close the array initializer")
        return items

    # expr_list → expr expr_list_tail       expr_list_tail → , expr expr_list_tail | ε
    def parse_expr_list(self) -> list:
        items = [self.parse_expr()]
        while self.match(T.COMMA):
            items.append(self.parse_expr())
        return items

    # ================================================================
    # Assignment
    # assignment → lvalue assign_op expr      lvalue → IDENTIFIER index_opt
    # ================================================================

    def parse_lvalue(self):
        name = self.expect(T.IDENTIFIER, "a variable name")
        if self.match(T.LBRACKET):
            idx = self.parse_expr()
            self.expect(T.RBRACKET, "']' after the index")
            return Index(name.lexeme, idx, name.line, name.col)
        return Var(name.lexeme, name.line, name.col)

    def parse_assignment(self) -> Assign:
        target = self.parse_lvalue()
        if not self.check(*ASSIGN_OPS):
            self.error(f"expected an assignment operator (=, +=, -=, *=, /=, %=) "
                       f"after '{target.name}' but found {describe(self.cur)}")
            raise ParseError()
        op = self.advance().lexeme
        value = self.parse_expr()
        return Assign(target, op, value, target.line, target.col)

    # call → IDENTIFIER ( arg_list )       arg_list → expr_list | ε
    def parse_call(self) -> Call:
        name = self.expect(T.IDENTIFIER)
        self.expect(T.LPAREN)
        args = [] if self.check(T.RPAREN) else self.parse_expr_list()
        self.expect(T.RPAREN, f"')' to close the call to '{name.lexeme}'")
        return Call(name.lexeme, args, name.line, name.col)

    # ================================================================
    # if_stmt   → idha ( expr ) block else_part
    # else_part → illa else_tail | ε          else_tail → block | if_stmt
    # ================================================================

    def parse_condition(self, keyword: str):
        # Phrase-level recovery: if '(' is missing, report it and parse the
        # condition anyway, e.g.  idha x > 5 { ... }
        has_paren = self.match(T.LPAREN) is not None
        if not has_paren:
            self.error(f"expected '(' after '{keyword}' but found "
                       f"{describe(self.cur)} (conditions are written "
                       f"{keyword} ( ... ))")
        cond = self.parse_expr()
        if has_paren:
            self.expect(T.RPAREN, f"')' after the condition of '{keyword}'")
        else:
            self.match(T.RPAREN)
        return cond

    def parse_if_stmt(self) -> IfStmt:
        start = self.expect(T.IDHA)
        cond = self.parse_condition("idha")
        if not self.check(T.LBRACE):
            self.error("the body of 'idha' must be a block in braces { ... }")
            raise ParseError()
        then_block = self.parse_block()
        else_branch = None
        if self.match(T.ILLA):
            if self.check(T.IDHA):
                else_branch = self.parse_if_stmt()           # else-if
            elif self.check(T.LBRACE):
                else_branch = self.parse_block()
            else:
                self.error("'illa' must be followed by a block { ... } or "
                           "by 'idha'")
                raise ParseError()
        return IfStmt(cond, then_block, else_branch, start.line, start.col)

    # ================================================================
    # switch_stmt → ikhtar ( expr ) { case_list default_part }
    # ================================================================

    def parse_switch_stmt(self) -> SwitchStmt:
        start = self.expect(T.IKHTAR)
        expr = self.parse_condition("ikhtar")
        self.expect(T.LBRACE, "'{' after 'ikhtar (...)'")
        cases, default = [], None
        stop = {T.HALA, T.IFTIRAD, T.RBRACE}
        while self.check(T.HALA, T.IFTIRAD):
            # Phrase-level recovery: a misplaced or repeated 'iftirad' is
            # reported, and the rest of the switch is still parsed.
            if self.check(T.IFTIRAD):
                d = self.advance()
                if default is not None:
                    self.reporter.report("Syntax", "'iftirad' can appear only "
                                         "once in 'ikhtar'", d.line, d.col)
                self.expect(T.COLON, "':' after 'iftirad'")
                default = self.parse_stmt_list(stop)
                continue
            h = self.advance()
            if default is not None:
                self.reporter.report("Syntax", "'iftirad' must be the last label "
                                     "in 'ikhtar' (found 'hala' after it)",
                                     h.line, h.col)
            value = self.parse_case_const()
            self.expect(T.COLON, "':' after the case value")
            body = self.parse_stmt_list(stop)
            cases.append(Case(value, body, h.line, h.col))
        if not self.check(T.RBRACE):
            self.error(f"expected 'hala', 'iftirad' or '}}' inside 'ikhtar' but "
                       f"found {describe(self.cur)}")
            raise ParseError()
        self.advance()
        return SwitchStmt(expr, cases, default, start.line, start.col)

    # case_const → INT_LIT | - INT_LIT | CHAR_LIT
    def parse_case_const(self) -> Literal:
        tok = self.cur
        if self.match(T.INT_LIT):
            return Literal("adad", tok.value, tok.line, tok.col)
        if self.match(T.CHAR_LIT):
            return Literal("harf", tok.value, tok.line, tok.col)
        if self.match(T.MINUS):
            num = self.expect(T.INT_LIT, "an integer after '-'")
            return Literal("adad", -num.value, tok.line, tok.col)
        self.error(f"a 'hala' label must be an integer or character constant, "
                   f"found {describe(tok)}")
        raise ParseError()

    # ================================================================
    # Loops
    # for_stmt → likull ( for_init ; opt_expr ; for_update ) block
    # ================================================================

    def parse_for_stmt(self) -> ForStmt:
        start = self.expect(T.LIKULL)
        self.expect(T.LPAREN, "'(' after 'likull'")

        # for_init → type IDENTIFIER = expr | assignment | ε
        init = None
        if self.check(*TYPE_TOKENS):
            t = self.advance()
            name = self.expect(T.IDENTIFIER, "a loop variable name")
            self.expect(T.ASSIGN, f"'=' (the loop variable '{name.lexeme}' needs "
                                  f"an initial value)")
            value = self.parse_expr()
            init = Declaration(t.lexeme, [Declarator(name.lexeme, init=value,
                                                     line=name.line, col=name.col)],
                               t.line, t.col)
        elif self.check(T.IDENTIFIER):
            init = self.parse_assignment()
        self.expect(T.SEMI, "';' after the loop initialization")

        cond = None if self.check(T.SEMI) else self.parse_expr()
        self.expect(T.SEMI, "';' after the loop condition")

        update = None if self.check(T.RPAREN) else self.parse_assignment()
        self.expect(T.RPAREN, "')' to close the 'likull' header")
        body = self.parse_block()
        return ForStmt(init, cond, update, body, start.line, start.col)

    # while_stmt → talama ( expr ) block
    def parse_while_stmt(self) -> WhileStmt:
        start = self.expect(T.TALAMA)
        cond = self.parse_condition("talama")
        body = self.parse_block()
        return WhileStmt(cond, body, start.line, start.col)

    # do_while_stmt → ifal block talama ( expr ) ;
    def parse_do_while_stmt(self) -> DoWhileStmt:
        start = self.expect(T.IFAL)
        body = self.parse_block()
        self.expect(T.TALAMA, "'talama (...)' after the 'ifal' block")
        cond = self.parse_condition("talama")
        self.expect_semi()
        return DoWhileStmt(body, cond, start.line, start.col)

    # ================================================================
    # jump_stmt → qif ; | istamir ; | arji opt_expr ;
    # ================================================================

    def parse_jump_stmt(self):
        tok = self.advance()
        if tok.type is T.QIF:
            node = Break(tok.line, tok.col)
        elif tok.type is T.ISTAMIR:
            node = Continue(tok.line, tok.col)
        else:
            value = None if self.check(T.SEMI) else self.parse_expr()
            node = Return(value, tok.line, tok.col)
        self.expect_semi()
        return node

    # print_stmt → itba ( expr_list ) ;
    def parse_print_stmt(self) -> Print:
        start = self.expect(T.ITBA)
        self.expect(T.LPAREN, "'(' after 'itba'")
        if self.check(T.RPAREN):
            self.error("'itba' needs at least one value to print")
            raise ParseError()
        args = self.parse_expr_list()
        self.expect(T.RPAREN, "')' to close 'itba(...)'")
        self.expect_semi()
        return Print(args, start.line, start.col)

    # input_stmt → iqra ( lvalue lvalue_tail ) ;
    def parse_input_stmt(self) -> Input:
        start = self.expect(T.IQRA)
        self.expect(T.LPAREN, "'(' after 'iqra'")
        if not self.check(T.IDENTIFIER):
            self.error(f"'iqra' needs a variable to read into, found "
                       f"{describe(self.cur)}")
            raise ParseError()
        targets = [self.parse_lvalue()]
        while self.match(T.COMMA):
            targets.append(self.parse_lvalue())
        self.expect(T.RPAREN, "')' to close 'iqra(...)'")
        self.expect_semi()
        return Input(targets, start.line, start.col)

    # ================================================================
    # Expressions: one method per precedence level (lowest first).
    #   X  → Y X'     X' → op Y X' | ε      is implemented as:
    #   node = Y(); while cur is op: node = Binary(op, node, Y())
    # ================================================================

    def _binary_level(self, ops: set, next_level):
        node = next_level()
        while self.cur.type in ops:
            op = self.advance()
            right = next_level()
            node = Binary(op.lexeme, node, right, op.line, op.col)
        return node

    def parse_expr(self):                       # expr     → and_expr expr'
        return self._binary_level({T.AW}, self.parse_and_expr)

    def parse_and_expr(self):                   # and_expr → eq_expr and_expr'
        return self._binary_level({T.WA}, self.parse_eq_expr)

    def parse_eq_expr(self):                    # eq_expr  → rel_expr eq_expr'
        return self._binary_level(EQ_OPS, self.parse_rel_expr)

    def parse_rel_expr(self):                   # rel_expr → add_expr rel_expr'
        return self._binary_level(REL_OPS, self.parse_add_expr)

    def parse_add_expr(self):                   # add_expr → mul_expr add_expr'
        return self._binary_level(ADD_OPS, self.parse_mul_expr)

    def parse_mul_expr(self):                   # mul_expr → unary_expr mul_expr'
        return self._binary_level(MUL_OPS, self.parse_unary_expr)

    # unary_expr → - unary_expr | laysa unary_expr | primary   (right-assoc)
    def parse_unary_expr(self):
        if self.check(T.MINUS, T.LAYSA):
            op = self.advance()
            operand = self.parse_unary_expr()
            return Unary(op.lexeme, operand, op.line, op.col)
        return self.parse_primary()

    # primary → literal | IDENTIFIER id_tail | type ( expr ) | ( expr )
    # id_tail → [ expr ] | ( arg_list ) | ε
    def parse_primary(self):
        tok = self.cur
        if tok.type in LITERAL_TYPE:
            self.advance()
            return Literal(LITERAL_TYPE[tok.type], tok.value, tok.line, tok.col)

        if tok.type is T.IDENTIFIER:
            if self.peek().type is T.LPAREN:
                return self.parse_call()
            self.advance()
            if self.match(T.LBRACKET):
                idx = self.parse_expr()
                self.expect(T.RBRACKET, "']' after the index")
                return Index(tok.lexeme, idx, tok.line, tok.col)
            return Var(tok.lexeme, tok.line, tok.col)

        if tok.type in TYPE_TOKENS:                 # cast: adad(x)
            self.advance()
            self.expect(T.LPAREN, f"'(' after '{tok.lexeme}' (a cast is written "
                                  f"{tok.lexeme}(value))")
            inner = self.parse_expr()
            self.expect(T.RPAREN, "')' to close the cast")
            return Cast(tok.lexeme, inner, tok.line, tok.col)

        if self.match(T.LPAREN):
            inner = self.parse_expr()
            self.expect(T.RPAREN, "')' to close '('")
            return inner

        self.error(f"expected an expression but found {describe(tok)}")
        raise ParseError()


def parse(tokens: list[Token], reporter: ErrorReporter | None = None) -> Program:
    return Parser(tokens, reporter).parse()
