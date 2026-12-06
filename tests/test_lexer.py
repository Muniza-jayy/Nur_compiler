"""
Unit tests for Phase 2 (lexer). Run from the project folder:
    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from errors import ErrorReporter          # noqa: E402
from lexer import InputBuffer, Lexer      # noqa: E402
from tokens import TokenType as T         # noqa: E402

PROGRAMS = os.path.join(HERE, "programs")


def lex(src, buffer_size=4096):
    rep = ErrorReporter()
    toks = Lexer(src, rep, buffer_size).tokenize()
    return toks, rep.errors


def types(src):
    toks, _ = lex(src)
    return [t.type for t in toks[:-1]]       # drop EOF


class TestKeywordsAndIdentifiers(unittest.TestCase):
    def test_all_keywords_are_reserved(self):
        src = ("bidaya nihaya adad ashri harf nass mantiqi farigh idha illa ikhtar "
               "hala iftirad likull talama ifal qif istamir dalla arji itba iqra wa aw laysa")
        toks, errs = lex(src)
        self.assertEqual(errs, [])
        self.assertTrue(all(t.category == "KEYWORD" for t in toks[:-1]))
        self.assertEqual(len(toks) - 1, 25)

    def test_keyword_case_sensitive_and_longest_match(self):
        self.assertEqual(types("Idha adadx idha_1 _x"), [T.IDENTIFIER] * 4)

    def test_bool_literals(self):
        toks, _ = lex("sahih khata")
        self.assertEqual([(t.type, t.value) for t in toks[:-1]],
                         [(T.BOOL_LIT, True), (T.BOOL_LIT, False)])

    def test_identifier_too_long(self):
        _, errs = lex("a" * 32)
        self.assertEqual(len(errs), 1)
        _, errs = lex("a" * 31)
        self.assertEqual(errs, [])

    def test_identifier_table(self):
        lx = Lexer("x = x + y;")
        lx.tokenize()
        self.assertEqual(lx.identifier_table["x"], [1, 1, 2])
        self.assertEqual(lx.identifier_table["y"][2], 1)


class TestNumbers(unittest.TestCase):
    def test_int_and_float(self):
        toks, errs = lex("0 42 3.14 10.0")
        self.assertEqual(errs, [])
        self.assertEqual([(t.type, t.value) for t in toks[:-1]],
                         [(T.INT_LIT, 0), (T.INT_LIT, 42),
                          (T.FLOAT_LIT, 3.14), (T.FLOAT_LIT, 10.0)])

    def test_malformed_numbers(self):
        for bad in ["12.", ".5", "12abc", "1.2.3"]:
            with self.subTest(bad=bad):
                toks, errs = lex(bad + ";")
                self.assertEqual(len(errs), 1, errs)
                self.assertEqual(toks[-2].type, T.SEMI)   # recovery: ';' still found

    def test_int_too_large(self):
        _, errs = lex("2147483647")
        self.assertEqual(errs, [])
        _, errs = lex("2147483648")
        self.assertEqual(len(errs), 1)

    def test_minus_is_separate_token(self):
        self.assertEqual(types("-5"), [T.MINUS, T.INT_LIT])


class TestCharsAndStrings(unittest.TestCase):
    def test_char_literals(self):
        toks, errs = lex(r"'a' '\n' '\'' '\\'")
        self.assertEqual(errs, [])
        self.assertEqual([t.value for t in toks[:-1]], ["a", "\n", "'", "\\"])

    def test_bad_char_literals(self):
        for bad in ["''", "'ab'", "'a"]:
            with self.subTest(bad=bad):
                _, errs = lex(bad)
                self.assertEqual(len(errs), 1, errs)

    def test_strings(self):
        toks, errs = lex(r'"salam" "a\tb" ""')
        self.assertEqual(errs, [])
        self.assertEqual([t.value for t in toks[:-1]], ["salam", "a\tb", ""])

    def test_unterminated_string_stops_at_newline(self):
        toks, errs = lex('"abc\nadad')
        self.assertEqual(len(errs), 1)
        self.assertEqual(toks[1].type, T.ADAD)
        self.assertEqual(toks[1].line, 2)

    def test_invalid_escape(self):
        _, errs = lex(r'"\q"')
        self.assertEqual(len(errs), 1)


class TestOperatorsAndComments(unittest.TestCase):
    def test_longest_match_operators(self):
        self.assertEqual(types("== != <= >= += -= *= /= %= = < > + - * / %"), [
            T.EQ, T.NEQ, T.LE, T.GE, T.PLUS_ASSIGN, T.MINUS_ASSIGN, T.STAR_ASSIGN,
            T.SLASH_ASSIGN, T.PERCENT_ASSIGN, T.ASSIGN, T.LT, T.GT,
            T.PLUS, T.MINUS, T.STAR, T.SLASH, T.PERCENT])

    def test_no_space_needed(self):
        self.assertEqual(types("x>=1"), [T.IDENTIFIER, T.GE, T.INT_LIT])

    def test_delimiters(self):
        self.assertEqual(types("; , ( ) { } [ ] :"), [
            T.SEMI, T.COMMA, T.LPAREN, T.RPAREN, T.LBRACE, T.RBRACE,
            T.LBRACKET, T.RBRACKET, T.COLON])

    def test_comments_are_skipped(self):
        self.assertEqual(types("a ## line comment\n#* block\ncomment *# b"),
                         [T.IDENTIFIER, T.IDENTIFIER])

    def test_unterminated_block_comment(self):
        _, errs = lex("a #* never closed")
        self.assertEqual(len(errs), 1)

    def test_invalid_characters_are_skipped(self):
        toks, errs = lex("a @ $ ! & b")
        self.assertEqual(len(errs), 4)
        self.assertEqual([t.lexeme for t in toks[:-1]], ["a", "b"])


class TestPositionsAndBuffer(unittest.TestCase):
    def test_line_and_column(self):
        toks, _ = lex("adad x;\n  itba(x);")
        self.assertEqual((toks[0].line, toks[0].col), (1, 1))
        self.assertEqual((toks[1].line, toks[1].col), (1, 6))
        self.assertEqual((toks[3].line, toks[3].col), (2, 3))

    def test_buffer_reads_text_exactly(self):
        text = "abcdefghij\nklmnop"
        for n in (1, 2, 3, 4, 7, 100):
            with self.subTest(n=n):
                b = InputBuffer(text, n)
                out = []
                while b.current():
                    self.assertEqual(b.peek(), text[len(out) + 1: len(out) + 2])
                    out.append(b.current())
                    b.advance()
                self.assertEqual("".join(out), text)

    def test_small_buffer_gives_same_tokens(self):
        with open(os.path.join(PROGRAMS, "demo.nur")) as f:
            src = f.read()
        big, _ = lex(src, 4096)
        for n in (1, 2, 5, 16):
            with self.subTest(n=n):
                small, _ = lex(src, n)
                self.assertEqual(big, small)


class TestSamplePrograms(unittest.TestCase):
    def test_demo_has_no_lexical_errors(self):
        with open(os.path.join(PROGRAMS, "demo.nur")) as f:
            _, errs = lex(f.read())
        self.assertEqual(errs, [])

    def test_lex_errors_file(self):
        with open(os.path.join(PROGRAMS, "lex_errors.nur")) as f:
            _, errs = lex(f.read())
        self.assertEqual(len(errs), 14, "\n".join(map(str, errs)))


if __name__ == "__main__":
    unittest.main()
