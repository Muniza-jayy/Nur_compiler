"""
lexer.py — Phase 2: Lexical Analysis for the Nur language.

Two parts:
  1. InputBuffer : the classic "buffer pair with sentinels" scheme
                   (Aho, Sethi, Ullman, Dragon Book, section 3.2).
  2. Lexer       : a hand-written scanner. Each token kind is recognized by
                   code that follows a finite automaton (DFA). The state
                   numbers in the comments match docs/phase2_lexer.md.

Error recovery: the lexer never stops at the first error.
  - Invalid characters are reported and skipped.
  - Malformed literals are reported, and a "best effort" literal token is
    still produced so later phases do not get a flood of extra errors.
"""

from __future__ import annotations

import string

from errors import ErrorReporter
from tokens import (
    BOOL_WORDS, KEYWORDS, ONE_CHAR_SYMBOLS, TWO_CHAR_SYMBOLS, Token, TokenType,
)


# ============================================================================
# 1. Input buffering: buffer pair with sentinels
# ============================================================================

class InputBuffer:
    """
    Two halves of N characters each. Each half ends with a SENTINEL slot:

        index:  0 ............ N-1 | N  | N+1 .......... 2N | 2N+1
                [  first half     ] [#] [  second half     ] [#]

    The `forward` pointer moves through the buffer. When it reaches the
    sentinel at the end of a half, the *other* half is refilled from the
    source and `forward` jumps there. A sentinel that is NOT at the end of a
    half marks the real end of the input (EOF).

    The sentinel means the scanner does only ONE test per character
    ("is this the sentinel?") instead of two ("end of buffer?" and "EOF?").
    """

    SENTINEL = "\0"

    def __init__(self, text: str, half_size: int = 4096):
        if half_size < 1:
            raise ValueError("half_size must be >= 1")
        # A raw NUL in the source would look like the sentinel. Replace it
        # with U+FFFD so the lexer reports it as an invalid character.
        self._src = text.replace("\0", "�")
        self._src_pos = 0
        self.N = half_size
        self._buf = [self.SENTINEL] * (2 * half_size + 2)
        self._end = (half_size, 2 * half_size + 1)   # sentinel slot of each half
        self.loads = 0            # how many times a half was (re)filled
        self._other_ready = False  # other half already pre-loaded by peek()
        self._fill(0)
        self.forward = 0

    def _start(self, half: int) -> int:
        return 0 if half == 0 else self.N + 1

    def _fill(self, half: int) -> None:
        """Load the next N source characters into one half."""
        start = self._start(half)
        chunk = self._src[self._src_pos:self._src_pos + self.N]
        self._src_pos += len(chunk)
        for i, ch in enumerate(chunk):
            self._buf[start + i] = ch
        # If chunk is shorter than N this sentinel is inside the half = EOF.
        self._buf[start + len(chunk)] = self.SENTINEL
        self.loads += 1

    def _switch_if_at_half_end(self) -> None:
        """If forward is on an end-of-half sentinel, move into the other half."""
        if self._buf[self.forward] != self.SENTINEL:
            return
        if self.forward == self._end[0]:
            nxt = 1
        elif self.forward == self._end[1]:
            nxt = 0
        else:
            return                      # sentinel inside a half: real EOF
        if not self._other_ready:
            self._fill(nxt)
        self._other_ready = False
        self.forward = self._start(nxt)

    def current(self) -> str:
        """Character at `forward`, or '' at end of input."""
        self._switch_if_at_half_end()
        c = self._buf[self.forward]
        return "" if c == self.SENTINEL else c

    def peek(self) -> str:
        """One character of lookahead after `forward` (does not move)."""
        self._switch_if_at_half_end()
        if self._buf[self.forward] == self.SENTINEL:
            return ""
        i = self.forward + 1
        if self._buf[i] == self.SENTINEL and i in self._end:
            nxt = 1 if i == self._end[0] else 0
            if not self._other_ready:
                self._fill(nxt)
                self._other_ready = True
            i = self._start(nxt)
        c = self._buf[i]
        return "" if c == self.SENTINEL else c

    def advance(self) -> None:
        self._switch_if_at_half_end()
        if self._buf[self.forward] != self.SENTINEL:
            self.forward += 1


# ============================================================================
# 2. The lexer
# ============================================================================

ID_START = set(string.ascii_letters + "_")
ID_CHARS = ID_START | set(string.digits)
DIGITS = set(string.digits)
WHITESPACE = {" ", "\t", "\r", "\n"}
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0",
           "'": "'", '"': '"', "\\": "\\"}

# Helpful hints for characters that are not part of Nur.
INVALID_CHAR_HINTS = {
    "!": "did you mean '!=' (not equal) or 'laysa' (NOT)?",
    "&": "use 'wa' for logical AND",
    "|": "use 'aw' for logical OR",
    "#": "comments start with '##' (line) or '#*' (block)",
    ".": "'.' is only allowed inside a float like 3.14",
}


class Lexer:
    MAX_ID_LEN = 31
    INT_MAX = 2**31 - 1

    def __init__(self, source: str, reporter: ErrorReporter | None = None,
                 buffer_size: int = 4096):
        self.buf = InputBuffer(source, buffer_size)
        self.reporter = reporter if reporter is not None else ErrorReporter()
        self.line = 1
        self.col = 1
        self.tokens: list[Token] = []
        # Identifier table: name -> [first line, first col, occurrences]
        self.identifier_table: dict[str, list[int]] = {}

    # ---------------- character helpers ----------------

    def _cur(self) -> str:
        return self.buf.current()

    def _peek(self) -> str:
        return self.buf.peek()

    def _advance(self) -> str:
        """Consume one character and keep line/column up to date."""
        c = self.buf.current()
        if c == "":
            return ""
        self.buf.advance()
        if c == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return c

    def _consume_while(self, allowed: set) -> str:
        out = []
        while self._cur() in allowed:
            out.append(self._advance())
        return "".join(out)

    def _error(self, message: str, line: int, col: int) -> None:
        self.reporter.report("Lexical", message, line, col)

    # ---------------- public API ----------------

    def tokenize(self) -> list[Token]:
        """Scan the whole input and return the token list (ending with EOF)."""
        while True:
            tok = self.next_token()
            if tok is None:          # an invalid character was skipped
                continue
            self.tokens.append(tok)
            if tok.type is TokenType.EOF:
                return self.tokens

    def next_token(self) -> Token | None:
        self._skip_whitespace_and_comments()
        line, col = self.line, self.col
        c = self._cur()

        if c == "":
            return Token(TokenType.EOF, "", None, line, col)
        if c in ID_START:
            return self._identifier_or_keyword(line, col)
        if c in DIGITS:
            return self._number(line, col)
        if c == "'":
            return self._char_literal(line, col)
        if c == '"':
            return self._string_literal(line, col)
        return self._operator_or_delimiter(line, col)

    # ---------------- whitespace and comments ----------------

    def _skip_whitespace_and_comments(self) -> None:
        while True:
            c = self._cur()
            if c in WHITESPACE:
                self._advance()
            elif c == "#" and self._peek() == "#":         # ## line comment
                while self._cur() not in ("", "\n"):
                    self._advance()
            elif c == "#" and self._peek() == "*":         # #* block comment *#
                line, col = self.line, self.col
                self._advance()
                self._advance()
                while True:
                    if self._cur() == "":
                        self._error("unterminated block comment (missing '*#')",
                                    line, col)
                        return
                    if self._cur() == "*" and self._peek() == "#":
                        self._advance()
                        self._advance()
                        break
                    self._advance()
            else:
                return

    # ---------------- identifiers and keywords ----------------
    # DFA:  q0 --(letter|_)--> q1 ;  q1 --(letter|digit|_)--> q1 ;  q1 accepts.

    def _identifier_or_keyword(self, line: int, col: int) -> Token:
        lexeme = self._consume_while(ID_CHARS)

        # Keyword priority: check the reserved-word table first.
        if lexeme in KEYWORDS:
            return Token(KEYWORDS[lexeme], lexeme, None, line, col)
        if lexeme in BOOL_WORDS:
            return Token(TokenType.BOOL_LIT, lexeme, BOOL_WORDS[lexeme], line, col)

        if len(lexeme) > self.MAX_ID_LEN:
            self._error(f"identifier '{lexeme[:20]}...' is {len(lexeme)} characters "
                        f"long (maximum is {self.MAX_ID_LEN})", line, col)

        entry = self.identifier_table.get(lexeme)
        if entry is None:
            self.identifier_table[lexeme] = [line, col, 1]
        else:
            entry[2] += 1
        return Token(TokenType.IDENTIFIER, lexeme, None, line, col)

    # ---------------- numbers ----------------
    # DFA:
    #   q0 --digit--> q1                      (q1 accepts INT_LIT)
    #   q1 --digit--> q1 ;  q1 --'.'--> q2
    #   q2 --digit--> q3                      (q2 is NOT accepting)
    #   q3 --digit--> q3                      (q3 accepts FLOAT_LIT)

    def _number(self, line: int, col: int) -> Token:
        chars = [self._advance()]          # q0 -> q1 on the first digit
        state = 1
        while True:
            c = self._cur()
            if state == 1:
                if c in DIGITS:
                    chars.append(self._advance())
                elif c == ".":
                    chars.append(self._advance())
                    state = 2
                else:
                    break
            elif state == 2:
                if c in DIGITS:
                    chars.append(self._advance())
                    state = 3
                else:
                    break
            else:  # state 3
                if c in DIGITS:
                    chars.append(self._advance())
                else:
                    break
        text = "".join(chars)

        # A number immediately followed by letters, '_' or another '.'
        # (e.g. 12abc, 1.2.3) is one malformed lexeme.
        if self._cur() in ID_CHARS or self._cur() == ".":
            text += self._consume_while(ID_CHARS | {"."})
            self._error(f"malformed number '{text}'", line, col)
            kind = TokenType.FLOAT_LIT if "." in text else TokenType.INT_LIT
            return Token(kind, text, 0.0 if kind is TokenType.FLOAT_LIT else 0,
                         line, col)

        if state == 2:                    # ended in non-accepting state q2
            self._error(f"malformed number '{text}': expected a digit after '.'",
                        line, col)
            return Token(TokenType.FLOAT_LIT, text, float(text + "0"), line, col)

        if state == 3:
            return Token(TokenType.FLOAT_LIT, text, float(text), line, col)

        value = int(text)
        if value > self.INT_MAX:
            self._error(f"integer literal {text} is too large "
                        f"(maximum is {self.INT_MAX})", line, col)
        return Token(TokenType.INT_LIT, text, value, line, col)

    # ---------------- escape sequences ----------------

    def _escape(self) -> tuple[str, str]:
        """Read '\\x'. Returns (raw text, character value)."""
        line, col = self.line, self.col
        raw = self._advance()                       # the backslash
        c = self._cur()
        if c in ESCAPES:
            raw += self._advance()
            return raw, ESCAPES[c]
        self._error(f"invalid escape sequence '\\{c}'", line, col)
        if c not in ("", "\n"):
            raw += self._advance()
        return raw, c

    # ---------------- character literals ----------------
    # DFA:  q0 --'--> q1 ;  q1 --(char except ' \ newline)--> q2
    #       q1 --\--> q3 --(n t r 0 ' " \)--> q2 ;  q2 --'--> q4 (accept)

    def _char_literal(self, line: int, col: int) -> Token:
        raw = [self._advance()]                     # opening '
        c = self._cur()

        if c in ("", "\n"):
            self._error("unterminated character literal", line, col)
            return Token(TokenType.CHAR_LIT, "".join(raw), "\0", line, col)
        if c == "'":
            raw.append(self._advance())
            self._error("empty character literal ''", line, col)
            return Token(TokenType.CHAR_LIT, "".join(raw), "\0", line, col)

        if c == "\\":
            r, value = self._escape()
            raw.append(r)
        else:
            raw.append(self._advance())
            value = c

        if self._cur() == "'":
            raw.append(self._advance())
            return Token(TokenType.CHAR_LIT, "".join(raw), value, line, col)

        # More than one character, or no closing quote on this line.
        while self._cur() not in ("", "\n", "'"):
            raw.append(self._advance())
        if self._cur() == "'":
            raw.append(self._advance())
            self._error(f"character literal {''.join(raw)} has more than one "
                        f"character (use a nass \"...\" for text)", line, col)
        else:
            self._error("unterminated character literal", line, col)
        return Token(TokenType.CHAR_LIT, "".join(raw), value, line, col)

    # ---------------- string literals ----------------
    # DFA:  q0 --"--> q1 ;  q1 --(char except " \ newline)--> q1
    #       q1 --\--> q2 --(escape char)--> q1 ;  q1 --"--> q3 (accept)

    def _string_literal(self, line: int, col: int) -> Token:
        raw = [self._advance()]                     # opening "
        value = []
        while True:
            c = self._cur()
            if c in ("", "\n"):
                self._error("unterminated string literal (missing closing '\"')",
                            line, col)
                break
            if c == '"':
                raw.append(self._advance())
                break
            if c == "\\":
                r, v = self._escape()
                raw.append(r)
                value.append(v)
            else:
                raw.append(self._advance())
                value.append(c)
        return Token(TokenType.STRING_LIT, "".join(raw), "".join(value), line, col)

    # ---------------- operators and delimiters ----------------
    # Longest match: try the two-character symbols (==, <=, +=, ...) first.

    def _operator_or_delimiter(self, line: int, col: int) -> Token | None:
        c = self._cur()
        two = c + self._peek()

        if two in TWO_CHAR_SYMBOLS:
            self._advance()
            self._advance()
            return Token(TWO_CHAR_SYMBOLS[two], two, None, line, col)

        if c in ONE_CHAR_SYMBOLS:
            self._advance()
            return Token(ONE_CHAR_SYMBOLS[c], c, None, line, col)

        if c == "." and self._peek() in DIGITS:     # e.g. .5
            text = self._advance() + self._consume_while(ID_CHARS | {"."})
            self._error(f"malformed number '{text}': a float needs a digit "
                        f"before '.' (write 0{text})", line, col)
            return Token(TokenType.FLOAT_LIT, text, 0.0, line, col)

        # Anything else is an invalid character: report it and skip it.
        self._advance()
        if c in INVALID_CHAR_HINTS:
            detail = INVALID_CHAR_HINTS[c]
        elif ord(c) > 127:
            detail = f"U+{ord(c):04X}; Nur source code must be ASCII"
        else:
            detail = "this character is not part of Nur"
        self._error(f"invalid character {c!r} ({detail})", line, col)
        return None


def tokenize(source: str, reporter: ErrorReporter | None = None,
             buffer_size: int = 4096) -> list[Token]:
    """Convenience function: tokenize a whole source string."""
    return Lexer(source, reporter, buffer_size).tokenize()
