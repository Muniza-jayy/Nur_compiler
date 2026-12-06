"""
tokens.py — Token types and the keyword table for the Nur language.

Every token the lexer produces has:
    type    : a TokenType (what kind of token it is)
    lexeme  : the exact text from the source code
    value   : the Python value for literals (int, float, str, bool), else None
    line/col: where the token starts (1-based)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TokenType(Enum):
    # ---------- keywords (value = the keyword text) ----------
    BIDAYA = "bidaya"      # program start
    NIHAYA = "nihaya"      # program end
    ADAD = "adad"          # int
    ASHRI = "ashri"        # float
    HARF = "harf"          # char
    NASS = "nass"          # string
    MANTIQI = "mantiqi"    # bool
    FARIGH = "farigh"      # void
    IDHA = "idha"          # if
    ILLA = "illa"          # else
    IKHTAR = "ikhtar"      # switch
    HALA = "hala"          # case
    IFTIRAD = "iftirad"    # default
    LIKULL = "likull"      # for
    TALAMA = "talama"      # while
    IFAL = "ifal"          # do
    QIF = "qif"            # break
    ISTAMIR = "istamir"    # continue
    DALLA = "dalla"        # function
    ARJI = "arji"          # return
    ITBA = "itba"          # print
    IQRA = "iqra"          # input
    WA = "wa"              # AND
    AW = "aw"              # OR
    LAYSA = "laysa"        # NOT

    # ---------- identifiers and literals ----------
    IDENTIFIER = "IDENTIFIER"
    INT_LIT = "INT_LIT"
    FLOAT_LIT = "FLOAT_LIT"
    CHAR_LIT = "CHAR_LIT"
    STRING_LIT = "STRING_LIT"
    BOOL_LIT = "BOOL_LIT"          # sahih / khata

    # ---------- arithmetic operators ----------
    PLUS = "+"
    MINUS = "-"
    STAR = "*"
    SLASH = "/"
    PERCENT = "%"

    # ---------- relational operators ----------
    EQ = "=="
    NEQ = "!="
    LT = "<"
    LE = "<="
    GT = ">"
    GE = ">="

    # ---------- assignment operators ----------
    ASSIGN = "="
    PLUS_ASSIGN = "+="
    MINUS_ASSIGN = "-="
    STAR_ASSIGN = "*="
    SLASH_ASSIGN = "/="
    PERCENT_ASSIGN = "%="

    # ---------- delimiters ----------
    SEMI = ";"
    COMMA = ","
    LPAREN = "("
    RPAREN = ")"
    LBRACE = "{"
    RBRACE = "}"
    LBRACKET = "["
    RBRACKET = "]"
    COLON = ":"

    # ---------- end of input ----------
    EOF = "EOF"


# Reserved words that become keyword tokens.
KEYWORD_TYPES = [
    TokenType.BIDAYA, TokenType.NIHAYA,
    TokenType.ADAD, TokenType.ASHRI, TokenType.HARF, TokenType.NASS,
    TokenType.MANTIQI, TokenType.FARIGH,
    TokenType.IDHA, TokenType.ILLA,
    TokenType.IKHTAR, TokenType.HALA, TokenType.IFTIRAD,
    TokenType.LIKULL, TokenType.TALAMA, TokenType.IFAL,
    TokenType.QIF, TokenType.ISTAMIR,
    TokenType.DALLA, TokenType.ARJI,
    TokenType.ITBA, TokenType.IQRA,
    TokenType.WA, TokenType.AW, TokenType.LAYSA,
]

# Keyword table: lexeme -> token type (looked up after scanning an identifier).
KEYWORDS = {t.value: t for t in KEYWORD_TYPES}

# The boolean literals are also reserved words.
BOOL_WORDS = {"sahih": True, "khata": False}

RESERVED_WORDS = set(KEYWORDS) | set(BOOL_WORDS)

LITERAL_TYPES = {
    TokenType.INT_LIT, TokenType.FLOAT_LIT, TokenType.CHAR_LIT,
    TokenType.STRING_LIT, TokenType.BOOL_LIT,
}

OPERATOR_TYPES = {
    TokenType.PLUS, TokenType.MINUS, TokenType.STAR, TokenType.SLASH, TokenType.PERCENT,
    TokenType.EQ, TokenType.NEQ, TokenType.LT, TokenType.LE, TokenType.GT, TokenType.GE,
    TokenType.ASSIGN, TokenType.PLUS_ASSIGN, TokenType.MINUS_ASSIGN,
    TokenType.STAR_ASSIGN, TokenType.SLASH_ASSIGN, TokenType.PERCENT_ASSIGN,
}

DELIMITER_TYPES = {
    TokenType.SEMI, TokenType.COMMA, TokenType.LPAREN, TokenType.RPAREN,
    TokenType.LBRACE, TokenType.RBRACE, TokenType.LBRACKET, TokenType.RBRACKET,
    TokenType.COLON,
}

# Operators/delimiters by their text, used by the lexer.
TWO_CHAR_SYMBOLS = {
    t.value: t for t in OPERATOR_TYPES if len(t.value) == 2
}
ONE_CHAR_SYMBOLS = {
    t.value: t for t in (OPERATOR_TYPES | DELIMITER_TYPES) if len(t.value) == 1
}


@dataclass(frozen=True)
class Token:
    type: TokenType
    lexeme: str
    value: object
    line: int
    col: int

    @property
    def category(self) -> str:
        if self.type in KEYWORDS.values():
            return "KEYWORD"
        if self.type is TokenType.IDENTIFIER:
            return "IDENTIFIER"
        if self.type in LITERAL_TYPES:
            return "LITERAL"
        if self.type in OPERATOR_TYPES:
            return "OPERATOR"
        if self.type in DELIMITER_TYPES:
            return "DELIMITER"
        return "EOF"

    def __str__(self) -> str:
        return f"{self.type.name}({self.lexeme!r}) @ {self.line}:{self.col}"
